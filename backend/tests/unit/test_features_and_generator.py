from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from app.data_gen.generator import PATTERNS, GeneratorConfig, generate, transactions_csv
from app.ml.evaluation import binary_metrics, per_pattern_recall
from app.ml.features import FEATURE_NAMES, compute_features
from app.ml.model import explain, score, train

T0 = datetime(2026, 10, 1, 12, tzinfo=UTC)


def tx(rows):
    return pd.DataFrame([{"id": i + 1, "customer_id": c, "counterparty_id": cp, "amount": a,
                          "ts": T0 + timedelta(hours=h), "channel": ch} for i, (c, cp, a, h, ch) in enumerate(rows)])


def test_features_have_no_lookahead():
    """Adding a later transaction must not change features of earlier ones."""
    base = [(1, 100 + i % 3, 50.0, 24 * i, "card") for i in range(20)]
    before = compute_features(tx(base))
    after = compute_features(tx(base + [(1, 999, 5000.0, 24 * 21, "wire")]))
    pd.testing.assert_frame_equal(before, after.loc[before.index])


def test_amount_ratio_new_counterparty_and_channel():
    rows = [(1, 7, 100.0, 24 * i, "card") for i in range(10)] + [(1, 8, 1000.0, 24 * 10, "wire")]
    f = compute_features(tx(rows))
    last = f.iloc[-1]
    assert last["log_amount_ratio"] == pytest.approx(np.log(10))
    assert last["is_new_counterparty"] == 1 and last["is_wire_or_cash"] == 1
    assert f.iloc[1]["is_new_counterparty"] == 0


def test_customers_do_not_leak_into_each_other():
    a = compute_features(tx([(1, 1, 100.0, i, "card") for i in range(5)]))
    both = compute_features(tx([(1, 1, 100.0, i, "card") for i in range(5)] + [(2, 2, 9e5, 1, "wire")]))
    pd.testing.assert_frame_equal(a, both.loc[a.index])


def test_generator_is_reproducible_and_contains_every_pattern():
    cfg = GeneratorConfig(seed=7, n_customers=60, days=60, anomalous_customer_share=0.2)
    a, b = generate(cfg), generate(cfg)
    assert transactions_csv(a) == transactions_csv(b)
    assert set(a.transactions["synthetic_anomaly_pattern"].dropna()) == set(PATTERNS)
    other = generate(GeneratorConfig(seed=8, n_customers=60, days=60, anomalous_customer_share=0.2))
    assert transactions_csv(other) != transactions_csv(a)


def test_isolation_forest_flags_planted_outlier_and_explains_it():
    rng = np.random.default_rng(0)
    normal = pd.DataFrame(rng.normal(1, 0.3, (2000, len(FEATURE_NAMES))), columns=FEATURE_NAMES)
    bundle = train(normal, {"contamination": 0.01})
    typical = normal.median().to_frame().T
    outlier = typical.copy()
    # Several extreme features, like the real patterns. (A single extreme feature
    # is NOT enough: Isolation Forest splits only within the training range, so a
    # value of 12 isolates no faster than the training maximum of ~2.)
    extreme = ["log_amount_ratio", "log_velocity_ratio_24h", "new_cp_7d"]
    outlier[extreme] = 3.0
    s = score(bundle, pd.concat([typical, outlier], ignore_index=True))
    assert not s.iloc[0]["is_anomaly"] and bool(s.iloc[1]["is_anomaly"])
    assert s.iloc[1]["anomaly_score"] > s.iloc[0]["anomaly_score"]
    assert s.iloc[1]["score_percentile"] > 0.99
    assert sorted(e["feature"] for e in explain(bundle, outlier.iloc[0])) == sorted(extreme)


def test_metrics_on_known_confusion_matrix():
    y = np.array([1, 1, 0, 0, 0]); pred = np.array([1, 0, 1, 0, 0])
    m = binary_metrics(y, pred)
    assert m["confusion_matrix"] == {"tn": 2, "fp": 1, "fn": 1, "tp": 1}
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["pr_auc"] is None
    r = per_pattern_recall(pd.Series(["a", "b", None, None, None]), pred)
    assert r == {"a": {"positives": 1, "detected": 1, "recall": 1.0}, "b": {"positives": 1, "detected": 0, "recall": 0.0}}
