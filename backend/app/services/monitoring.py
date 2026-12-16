"""Model training/evaluation and the detection run that turns rule hits and
anomaly scores into investigation cases."""

import json
import logging
import os
import tempfile
from datetime import timedelta

import numpy as np
import pandas as pd
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.audit.writer import append_event
from app.config import get_settings
from app.ml import model as ml
from app.ml.evaluation import compare_methods
from app.ml.features import FEATURE_NAMES, compute_features
from app.models.cases import ComplianceRule
from app.models.monitoring import Counterparty, Customer, CustomerProfile, ModelRun, Transaction, TransactionScore
from app.rules.definitions import BEHAVIOURAL_RULES, DEFAULT_RULES
from app.rules.engine import RuleSpec, evaluate_transactions

log = logging.getLogger(__name__)
TRAIN_FRACTION = 0.7


class MonitoringError(RuntimeError):
    pass


def ensure_default_rules(session: Session) -> int:
    existing = set(session.scalars(select(ComplianceRule.id)))
    new = [ComplianceRule(**r) for r in DEFAULT_RULES if r["id"] not in existing]
    session.add_all(new)
    session.flush()
    return len(new)


def load_rule_specs(session: Session) -> list[RuleSpec]:
    return [RuleSpec(r.id, r.name, r.severity, r.scope, r.config, r.enabled)
            for r in session.scalars(select(ComplianceRule).order_by(ComplianceRule.id))]


def load_transaction_frame(session: Session) -> pd.DataFrame:
    q = (
        select(Transaction.id, Transaction.customer_id, Transaction.counterparty_id, Transaction.amount,
               Transaction.ts, Transaction.channel, Transaction.is_injected_anomaly, Transaction.anomaly_pattern,
               Customer.segment, Counterparty.on_synthetic_watchlist.label("on_watchlist"),
               Counterparty.name.label("counterparty_name"))
        .join(Customer, Customer.id == Transaction.customer_id)
        .join(Counterparty, Counterparty.id == Transaction.counterparty_id)
    )
    df = pd.DataFrame(session.execute(q).mappings().all())
    if df.empty:
        raise MonitoringError("No transactions ingested yet")
    df["amount"] = df["amount"].astype(float)
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return df


def _with_features(df: pd.DataFrame) -> pd.DataFrame:
    feats = compute_features(df)
    return df.join(feats, on="id")


# ---------------------------------------------------------------- training ---

def _log_to_mlflow(run_name: str, params: dict, metrics: dict, dataset_hash: str, artifact_path: str) -> str:
    """Log a training run. Imported lazily so the API doesn't depend on MLflow to start."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import mlflow

    mlflow.set_tracking_uri(get_settings().mlflow_tracking_uri)
    mlflow.set_experiment("financial-guardian/isolation-forest")
    with mlflow.start_run(run_name=run_name) as run, tempfile.TemporaryDirectory() as tmp:
        mlflow.log_params({**params, "dataset_hash": dataset_hash, "feature_schema": ml.feature_schema_hash(),
                           "train_fraction": TRAIN_FRACTION, "labels": "synthetic injected patterns"})
        for method, m in metrics["methods"].items():
            for k in ("precision", "recall", "f1", "pr_auc"):
                if m.get(k) is not None:
                    mlflow.log_metric(f"{method}.{k}", m[k])
            for pattern, pr in m["per_pattern_recall"].items():
                mlflow.log_metric(f"{method}.recall.{pattern}", pr["recall"])

        fig, axes = plt.subplots(1, 4, figsize=(16, 3.6))
        for ax, (method, m) in zip(axes, metrics["methods"].items(), strict=True):
            cm = m["confusion_matrix"]
            grid = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]])
            ax.imshow(grid, cmap="Blues")
            for (i, j), v in np.ndenumerate(grid):
                ax.text(j, i, str(v), ha="center", va="center")
            ax.set_title(method)
            ax.set_xticks([0, 1], ["pred 0", "pred 1"])
            ax.set_yticks([0, 1], ["true 0", "true 1"])
        fig.tight_layout()
        fig.savefig(os.path.join(tmp, "confusion_matrices.png"), dpi=110)
        plt.close(fig)

        pr = metrics["methods"]["isolation_forest"]["pr_curve"]
        fig, ax = plt.subplots(figsize=(5, 4))
        ax.plot(pr["recall"], pr["precision"])
        ax.set_xlabel("Recall")
        ax.set_ylabel("Precision")
        ax.set_title(f"Isolation Forest PR curve (AP={metrics['methods']['isolation_forest']['pr_auc']:.3f})")
        fig.savefig(os.path.join(tmp, "pr_curve.png"), dpi=110)
        plt.close(fig)

        rows = [{"method": meth, "pattern": p, **v} for meth, m in metrics["methods"].items()
                for p, v in m["per_pattern_recall"].items()]
        pd.DataFrame(rows).to_csv(os.path.join(tmp, "per_pattern_recall.csv"), index=False)
        with open(os.path.join(tmp, "metrics.json"), "w") as f:
            json.dump(metrics, f, indent=2)
        mlflow.log_artifacts(tmp, "evaluation")
        mlflow.log_artifact(artifact_path, "model")
        return run.info.run_id


def train_and_evaluate(session: Session, user_id: int | None, params: dict | None = None) -> ModelRun:
    df = _with_features(load_transaction_frame(session))
    t_min, t_max = df["ts"].min(), df["ts"].max()
    split = t_min + (t_max - t_min) * TRAIN_FRACTION
    train_df, test_df = df[df["ts"] < split], df[df["ts"] >= split]
    if len(train_df) < 1000 or test_df.empty:
        raise MonitoringError("Not enough data to train and evaluate (need ≥1000 training rows and a test window)")

    bundle = ml.train(train_df.set_index("id")[FEATURE_NAMES], params)
    test_scores = ml.score(bundle, test_df.set_index("id")[FEATURE_NAMES])

    # Rules see full history (TM-004 needs trailing windows) but are scored on the test window only.
    behavioural = [r for r in load_rule_specs(session) if r.id in BEHAVIOURAL_RULES]
    test_ids = set(test_df["id"])
    rule_hit_ids = {h.transaction_id for h in evaluate_transactions(df, behavioural) if h.transaction_id in test_ids}
    rule_flags = pd.Series(True, index=sorted(rule_hit_ids), dtype=bool)

    labels = test_df.set_index("id")[["is_injected_anomaly", "anomaly_pattern"]]
    methods = compare_methods(labels, test_scores, rule_flags)
    dataset_hash = pd.util.hash_pandas_object(df[["id", "amount", "ts"]], index=False).sum().__str__()
    metrics = {
        "methods": methods,
        "split": {"train_end": split.isoformat(), "train_rows": len(train_df), "test_rows": len(test_df),
                  "test_positive_rows": int(labels["is_injected_anomaly"].sum())},
        "threshold": bundle.threshold,
        "label_source": "synthetic generator (injected patterns); not real-world ground truth",
        "rules_compared": sorted(BEHAVIOURAL_RULES),
    }

    version_no = (session.scalar(select(func.count()).select_from(ModelRun)) or 0) + 1
    version = f"if-v{version_no}"
    os.makedirs(get_settings().model_dir, exist_ok=True)
    path = os.path.join(get_settings().model_dir, f"{version}.joblib")
    bundle.save(path)

    mlflow_run_id, mlflow_error = None, None
    try:
        mlflow_run_id = _log_to_mlflow(version, bundle.params, metrics, dataset_hash, path)
    except Exception as exc:  # noqa: BLE001 - training result is still valid; record why tracking failed
        log.exception("MLflow logging failed")
        mlflow_error = f"{type(exc).__name__}: {exc}"[:300]
    if mlflow_error:
        metrics["mlflow_error"] = mlflow_error

    session.execute(update(ModelRun).values(is_active=False))
    run = ModelRun(model_type="isolation_forest", version=version, params=bundle.params, metrics=metrics,
                   feature_names=bundle.feature_names, dataset_hash=dataset_hash[:64], mlflow_run_id=mlflow_run_id,
                   artifact_path=path, is_active=True, trained_by=user_id)
    session.add(run)
    session.flush()
    append_event(session, event_type="model.trained", entity_type="model_run", entity_id=run.id, actor_id=user_id,
                 payload={"version": version, "mlflow_run_id": mlflow_run_id,
                          "if_f1": methods["isolation_forest"]["f1"], "rules_f1": methods["rules_engine"]["f1"]})
    return run


# --------------------------------------------------------------- detection ---

def active_model(session: Session) -> tuple[ModelRun, ml.ModelBundle]:
    run = session.scalar(select(ModelRun).where(ModelRun.is_active))
    if run is None:
        raise MonitoringError("No active model. Train a model first.")
    return run, ml.ModelBundle.load(run.artifact_path)


def score_window(session: Session, df: pd.DataFrame, run: ModelRun, bundle: ml.ModelBundle,
                 window_start: pd.Timestamp) -> pd.DataFrame:
    """Score every transaction in the window and persist the scores."""
    win = df[df["ts"] >= window_start].set_index("id")
    scores = ml.score(bundle, win[FEATURE_NAMES])
    session.execute(delete(TransactionScore).where(TransactionScore.model_run_id == run.id,
                                                   TransactionScore.transaction_id.in_(win.index.tolist())))
    rows = []
    for tid, s in scores.iterrows():
        feats = {k: round(float(win.at[tid, k]), 4) for k in FEATURE_NAMES}
        expl = ml.explain(bundle, win.loc[tid]) if s["is_anomaly"] else []
        rows.append({"transaction_id": int(tid), "model_run_id": run.id, "anomaly_score": float(s["anomaly_score"]),
                     "score_percentile": float(s["score_percentile"]), "is_anomaly": bool(s["is_anomaly"]),
                     "features": feats, "explanation": expl})
    for i in range(0, len(rows), 5000):
        session.execute(insert(TransactionScore), rows[i:i + 5000])
    return scores


def run_detection(session: Session, user_id: int | None, window_days: int = 30) -> dict:
    from app.services.case_generation import create_cases  # avoid import cycle

    run, bundle = active_model(session)
    df = _with_features(load_transaction_frame(session))
    window_start = df["ts"].max() - timedelta(days=window_days)
    scores = score_window(session, df, run, bundle, window_start)

    rules = load_rule_specs(session)
    win_ids = set(df.loc[df["ts"] >= window_start, "id"])
    hits = [h for h in evaluate_transactions(df, rules) if h.transaction_id in win_ids]
    missing = dict(session.execute(select(CustomerProfile.customer_id, CustomerProfile.missing_fields)).all())

    summary = create_cases(session, run=run, scores=scores, rule_hits=hits, missing_fields=missing, rules=rules,
                           window_start=window_start.to_pydatetime(), window_end=df["ts"].max().to_pydatetime())
    summary.update({"model_version": run.version, "window_days": window_days, "scored": int(len(scores)),
                    "ml_flagged": int(scores["is_anomaly"].sum()), "rule_hits": len(hits)})
    append_event(session, event_type="detection.completed", entity_type="model_run", entity_id=run.id,
                 actor_id=user_id, payload=summary)
    return summary
