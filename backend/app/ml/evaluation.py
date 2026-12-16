"""Detection metrics against synthetic ground-truth labels.

Labels exist only because our generator injected the patterns, so these
numbers measure "can the detector recover the patterns we planted", not
real-world performance. See docs/MODEL_EVALUATION.md.
"""

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score, confusion_matrix, f1_score, precision_recall_curve, precision_score, recall_score,
)


def binary_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_score: np.ndarray | None = None) -> dict:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    out = {
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "flagged": int(tp + fp),
        "positives": int(tp + fn),
        "n": int(len(y_true)),
        # PR-AUC needs a continuous score; binary rule output doesn't have one.
        "pr_auc": float(average_precision_score(y_true, y_score)) if y_score is not None else None,
    }
    return out


def per_pattern_recall(patterns: pd.Series, y_pred: np.ndarray) -> dict:
    """Recall per injected pattern. Precision isn't defined per pattern
    (a false positive doesn't belong to any pattern)."""
    res = {}
    for p in sorted(patterns.dropna().unique()):
        mask = (patterns == p).to_numpy()
        res[p] = {"positives": int(mask.sum()), "detected": int(y_pred[mask].sum()),
                  "recall": float(y_pred[mask].mean()) if mask.any() else None}
    return res


def compare_methods(labels: pd.DataFrame, ml_scores: pd.DataFrame, rule_flags: pd.Series) -> dict:
    """labels: is_injected_anomaly, anomaly_pattern (index = txn id)
    ml_scores: anomaly_score, is_anomaly ; rule_flags: bool (index = txn id)."""
    y = labels["is_injected_anomaly"].astype(int).to_numpy()
    ml = ml_scores.loc[labels.index, "is_anomaly"].astype(int).to_numpy()
    score = ml_scores.loc[labels.index, "anomaly_score"].to_numpy()
    rules = rule_flags.reindex(labels.index, fill_value=False).astype(int).to_numpy()
    methods = {
        "isolation_forest": (ml, score),
        "rules_engine": (rules, None),
        "union": (np.maximum(ml, rules), None),
        "intersection": (np.minimum(ml, rules), None),
    }
    out = {}
    for name, (pred, s) in methods.items():
        m = binary_metrics(y, pred, s)
        m["per_pattern_recall"] = per_pattern_recall(labels["anomaly_pattern"], pred)
        out[name] = m
    p, r, t = precision_recall_curve(y, score)
    out["isolation_forest"]["pr_curve"] = {"precision": p[::max(1, len(p) // 200)].round(4).tolist(),
                                           "recall": r[::max(1, len(r) // 200)].round(4).tolist()}
    return out
