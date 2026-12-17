"""Deterministic rules engine.

Pure functions over DataFrames: same input + same config -> same hits. No
ML, no LLM, no database access, which is what makes the rules auditable and
unit-testable.

Transaction frame columns required:
  id, customer_id, amount, ts, segment, on_watchlist, counterparty_name
  plus the feature columns from app.ml.features (log_amount_ratio, ...).
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class RuleHit:
    rule_id: str
    severity: str
    customer_id: int
    transaction_id: int | None
    title: str
    detail: str
    evidence: dict = field(default_factory=dict)


@dataclass(frozen=True)
class RuleSpec:
    id: str
    name: str
    severity: str
    scope: str
    config: dict
    enabled: bool = True


def _near_threshold_counts(tx: pd.DataFrame, lower: float, upper: float) -> pd.Series:
    """For each txn in the band, how many band txns the customer had in the trailing 7 days (incl. itself)."""
    band = tx[(tx["amount"] >= lower) & (tx["amount"] < upper)]
    out = pd.Series(0.0, index=tx["id"])
    for _, g in band.groupby("customer_id"):
        g = g.sort_values("ts", kind="stable")
        counts = pd.Series(1.0, index=pd.DatetimeIndex(g["ts"])).rolling("7D").count().to_numpy()
        out.loc[g["id"].to_numpy()] = counts  # aligned by transaction id, not position
    return out


def _r_tm001(tx, c, rule):
    thr = tx["segment"].map(c["thresholds_by_segment"]).astype(float)
    m = tx["amount"] >= thr
    return [(r, f"Amount {r.amount:,.2f} ≥ {r.segment} threshold {thr[i]:,.0f}",
             {"amount": r.amount, "threshold": thr[i], "segment": r.segment}) for i, r in tx[m].iterrows()]


def _r_tm002(tx, c, rule):
    ratio = np.exp(tx["log_amount_ratio"])
    m = (ratio >= c["min_ratio"]) & (tx["amount"] >= c["min_amount"])
    return [(r, f"Amount {r.amount:,.2f} is {ratio[i]:.1f}x the customer's 30-day median",
             {"amount": r.amount, "ratio_to_median": round(float(ratio[i]), 2), "min_ratio": c["min_ratio"]})
            for i, r in tx[m].iterrows()]


def _r_tm003(tx, c, rule):
    m = (tx["txn_count_24h"] >= c["min_count_24h"]) & (tx["count_ratio_24h"] >= c["min_count_ratio"])
    return [(r, f"{int(r.txn_count_24h)} transactions in 24h ({r.count_ratio_24h:.1f}x daily average)",
             {"txn_count_24h": int(r.txn_count_24h), "count_ratio_24h": round(float(r.count_ratio_24h), 2)})
            for _, r in tx[m].iterrows()]


def _r_tm004(tx, c, rule):
    thr = c["reporting_threshold"]
    counts = _near_threshold_counts(tx, thr * c["band_lower_fraction"], thr)
    tx = tx.assign(_near=counts.reindex(tx["id"]).to_numpy())
    m = tx["_near"] >= c["min_occurrences_7d"]
    return [(r, f"{int(r._near)} transactions between {thr * c['band_lower_fraction']:,.0f} and {thr:,.0f} within 7 days",
             {"amount": r.amount, "occurrences_7d": int(r._near), "reporting_threshold": thr,
              "band_lower_bound": round(thr * c["band_lower_fraction"], 2)})
            for _, r in tx[m].iterrows()]


def _r_tm005(tx, c, rule):
    m = (tx["new_cp_7d"] >= c["min_new_counterparties_7d"]) & (tx["is_new_counterparty"] == 1)
    return [(r, f"{int(r.new_cp_7d)} new counterparties within 7 days",
             {"new_counterparties_7d": int(r.new_cp_7d), "counterparty": r.counterparty_name})
            for _, r in tx[m].iterrows()]


def _r_tm006(tx, c, rule):
    ratio = np.exp(tx["log_amount_ratio"])
    m = (tx["hour_rarity"] >= c["min_hour_rarity"]) & (ratio >= c["min_amount_ratio"])
    return [(r, f"Transaction at {r.ts:%H:%M} UTC; {r.hour_rarity:.0%} of this customer's prior activity is at other times",
             {"hour_rarity": round(float(r.hour_rarity), 3), "amount_ratio": round(float(ratio[i]), 2)})
            for i, r in tx[m].iterrows()]


def _r_wl001(tx, c, rule):
    m = tx["on_watchlist"].astype(bool)
    return [(r, f"Counterparty '{r.counterparty_name}' is on the synthetic watchlist",
             {"counterparty": r.counterparty_name, "amount": r.amount}) for _, r in tx[m].iterrows()]


TRANSACTION_RULES: dict[str, Callable] = {
    "TM-001": _r_tm001, "TM-002": _r_tm002, "TM-003": _r_tm003, "TM-004": _r_tm004,
    "TM-005": _r_tm005, "TM-006": _r_tm006, "WL-001": _r_wl001,
}


def evaluate_transactions(tx: pd.DataFrame, rules: list[RuleSpec]) -> list[RuleHit]:
    hits: list[RuleHit] = []
    tx = tx.reset_index(drop=True)
    for rule in rules:
        fn = TRANSACTION_RULES.get(rule.id)
        if not rule.enabled or rule.scope != "transaction" or fn is None:
            continue
        for row, detail, evidence in fn(tx, rule.config, rule):
            evidence = {k: (round(float(v), 2) if isinstance(v, (float, np.floating)) else v) for k, v in evidence.items()}
            hits.append(RuleHit(rule.id, rule.severity, int(row.customer_id), int(row.id), rule.name, detail,
                                {**evidence, "rule_config": rule.config}))
    return hits


def evaluate_customer(customer_id: int, missing_fields: list[str], rules: list[RuleSpec]) -> list[RuleHit]:
    hits = []
    for rule in rules:
        if rule.id == "KYC-001" and rule.enabled:
            missing = [f for f in rule.config["required_fields"] if f in set(missing_fields)]
            if missing:
                hits.append(RuleHit(rule.id, rule.severity, customer_id, None, rule.name,
                                    f"Missing: {', '.join(missing)}", {"missing_fields": missing}))
    return hits
