"""Build the complete synthetic demo workspace, end to end, through the same
code paths the application uses:

  generate dataset -> load reference data -> ingest transactions CSV
  -> train + evaluate Isolation Forest (MLflow) -> run detection -> cases

Usage:  docker compose exec api python -m app.scripts.seed_demo [--seed 42]
Also writes the CSV to /data/storage/demo/ so it can be re-uploaded via the UI.
"""

import argparse
import os
import sys
import time

from sqlalchemy import func, select

from app.config import get_settings
from app.data_gen.generator import GeneratorConfig, generate, transactions_csv
from app.db import SessionLocal
from app.models.monitoring import Transaction
from app.scripts.seed_users import main as seed_users
from app.services import ingestion, monitoring


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    if seed_users() != 0:
        return 1
    t0 = time.time()
    ds = generate(GeneratorConfig(seed=args.seed))
    csv = transactions_csv(ds).encode()
    out_dir = os.path.join(get_settings().storage_dir, "demo")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, f"synthetic_transactions_seed{args.seed}.csv"), "wb") as f:
        f.write(csv)
    print(f"generated {len(ds.customers)} customers, {len(ds.transactions)} transactions "
          f"({int(ds.transactions['synthetic_anomaly_pattern'].notna().sum())} labelled anomalous) "
          f"in {time.time() - t0:.1f}s")

    with SessionLocal() as db:
        print("rules added:", monitoring.ensure_default_rules(db))
        print("reference data:", ingestion.load_reference_data(db, ds))
        if db.scalar(select(func.count()).select_from(Transaction)) == 0:
            batch = ingestion.ingest_transactions_csv(db, csv, f"synthetic_transactions_seed{args.seed}.csv", None)
            print(f"ingested batch {batch.id}: accepted={batch.accepted_count} rejected={batch.rejected_count}")
        else:
            print("transactions already present; skipping ingestion")
        db.commit()

        t1 = time.time()
        run = monitoring.train_and_evaluate(db, None)
        db.commit()
        m = run.metrics["methods"]
        print(f"trained {run.version} in {time.time() - t1:.1f}s (mlflow run: {run.mlflow_run_id})")
        for name in ("isolation_forest", "rules_engine", "union", "intersection"):
            x = m[name]
            pr_auc = f" PR-AUC={x['pr_auc']:.3f}" if x["pr_auc"] is not None else ""
            print(f"  {name:17s} P={x['precision']:.3f} R={x['recall']:.3f} F1={x['f1']:.3f}{pr_auc} {x['confusion_matrix']}")

        t2 = time.time()
        summary = monitoring.run_detection(db, None)
        db.commit()
        print(f"detection in {time.time() - t2:.1f}s: {summary}")
        print("seeded reviewer activity:", seed_review_activity(db))
        db.commit()
    return 0


def seed_review_activity(db) -> dict:
    """Move a handful of cases through the REAL workflow service as the
    synthetic reviewers, so oversight pages have history. Every reason is
    prefixed so this activity is distinguishable from real use."""
    from app.models.auth import User
    from app.models.cases import CaseStatus, Investigation
    from app.services.workflow import apply_action

    if db.scalar(select(func.count()).select_from(Investigation).where(Investigation.status != CaseStatus.new)):
        return {"skipped": "cases already have review activity"}
    users = {u.email.split("@")[0]: u for u in db.scalars(select(User))}
    analyst, senior = users["analyst"], users["senior"]
    tag = "[Seeded demo activity] "
    cases = list(db.scalars(select(Investigation).order_by(Investigation.priority_score.desc()).limit(15)))
    plan = {
        "under_investigation": cases[0:4], "awaiting_review": cases[4:8], "more_info": cases[8:10],
        "escalated": cases[10:13], "closed": cases[13:15],
    }
    for inv in cases:
        apply_action(db, inv, analyst, "start_investigation", tag + "Opened for review")
    for inv in plan["awaiting_review"] + plan["closed"]:
        apply_action(db, inv, analyst, "submit_for_review", tag + "Initial checks complete; ready for decision")
    for inv in plan["more_info"]:
        apply_action(db, inv, analyst, "request_information", tag + "Source of funds documentation needed",
                     notes="Request sent to relationship manager (synthetic).")
    for inv in plan["escalated"]:
        apply_action(db, inv, analyst, "escalate", tag + "Multiple high-severity indicators; senior review needed")
    for inv in plan["closed"]:
        apply_action(db, inv, senior, "approve", tag + "Activity consistent with documented business purpose",
                     outcome="enhanced_monitoring")
    return {k: len(v) for k, v in plan.items()}


if __name__ == "__main__":
    sys.exit(main())
