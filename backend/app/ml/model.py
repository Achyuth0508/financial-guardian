"""Isolation Forest training, scoring and per-transaction explanations.

Score convention: anomaly_score = -IsolationForest.score_samples(x), so a
HIGHER score means the transaction is easier to isolate, i.e. statistically
rarer relative to the training data. It is not a probability, and it says
nothing about intent or wrongdoing.
"""

import hashlib
from dataclasses import dataclass

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from app.ml.features import FEATURE_LABELS, FEATURE_NAMES

DEFAULT_PARAMS = {
    "n_estimators": 300,
    "max_samples": 512,
    "contamination": 0.01,   # share of training rows used to set the flag threshold
    "random_state": 42,
}


@dataclass
class ModelBundle:
    model: IsolationForest
    feature_names: list[str]
    threshold: float                       # anomaly_score >= threshold -> flagged
    train_reference: dict[str, np.ndarray]  # sorted training values per feature, for explanations
    train_scores_sorted: np.ndarray         # for score percentiles
    params: dict

    def save(self, path: str) -> None:
        joblib.dump(self, path)

    @staticmethod
    def load(path: str) -> "ModelBundle":
        bundle = joblib.load(path)
        if not isinstance(bundle, ModelBundle):
            raise TypeError("Artifact is not a ModelBundle")
        return bundle


def feature_schema_hash() -> str:
    return hashlib.sha256(",".join(FEATURE_NAMES).encode()).hexdigest()[:16]


def train(features: pd.DataFrame, params: dict | None = None) -> ModelBundle:
    p = {**DEFAULT_PARAMS, **(params or {})}
    X = features[FEATURE_NAMES].to_numpy(float)
    model = IsolationForest(
        n_estimators=p["n_estimators"], max_samples=min(p["max_samples"], len(X)),
        contamination="auto", random_state=p["random_state"], n_jobs=-1,
    ).fit(X)
    train_scores = -model.score_samples(X)
    # Unsupervised threshold: the top `contamination` share of training scores.
    # Labels are NOT used to choose it.
    threshold = float(np.quantile(train_scores, 1 - p["contamination"]))
    rng = np.random.default_rng(p["random_state"])
    sample = X[rng.choice(len(X), min(5000, len(X)), replace=False)]
    reference = {name: np.sort(sample[:, i]) for i, name in enumerate(FEATURE_NAMES)}
    return ModelBundle(model, list(FEATURE_NAMES), threshold, reference, np.sort(train_scores), p)


def score(bundle: ModelBundle, features: pd.DataFrame) -> pd.DataFrame:
    X = features[bundle.feature_names].to_numpy(float)
    s = -bundle.model.score_samples(X)
    pct = np.searchsorted(bundle.train_scores_sorted, s, side="right") / len(bundle.train_scores_sorted)
    return pd.DataFrame(
        {"anomaly_score": s, "score_percentile": pct, "is_anomaly": s >= bundle.threshold},
        index=features.index,
    )


def explain(bundle: ModelBundle, row: pd.Series, top_k: int = 3) -> list[dict]:
    """Which features are most extreme compared with the training data.

    This is a transparent percentile comparison, not SHAP: Isolation Forest
    has no exact per-feature attribution, and we prefer an explanation a
    reviewer can verify by reading the numbers.
    """
    items = []
    for name in bundle.feature_names:
        ref = bundle.train_reference[name]
        v = float(row[name])
        pct = float(np.searchsorted(ref, v, side="right") / len(ref))
        items.append({"feature": name, "label": FEATURE_LABELS[name], "value": round(v, 4),
                      "training_percentile": round(pct, 4),
                      "training_median": round(float(np.median(ref)), 4)})
    # Binary features only count when they are 1 and rare in training.
    items.sort(key=lambda d: d["training_percentile"], reverse=True)
    return [d for d in items if d["training_percentile"] >= 0.95 and d["value"] > d["training_median"]][:top_k]
