"""Reproducible synthetic banking dataset.

Everything here is invented: names are random combinations of common words,
not real people or companies. The same seed always yields identical data.

Normal behaviour: each customer has a segment-dependent transaction rate,
log-normal amount distribution, preferred active hours, a set of regular
counterparties and preferred channels.

Injected anomaly patterns (labelled ground truth, used ONLY for evaluation):
  amount_spike            1–2 transactions 10–25x the customer's typical amount
  frequency_burst         15–25 transactions within ~36 hours
  off_hours               4–6 transactions between 01:00 and 04:00 local time
  counterparty_fanout     12–18 payments to new, distinct counterparties in 3 days
  repeated_near_threshold 4–6 payments just under the 10,000 reporting threshold
  behaviour_shift         8–12 large international wires over 14 days
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

PATTERNS = [
    "amount_spike", "frequency_burst", "off_hours",
    "counterparty_fanout", "repeated_near_threshold", "behaviour_shift",
]

_FIRST = ["Alex", "Sam", "Jamie", "Taylor", "Robin", "Casey", "Drew", "Quinn", "Rowan", "Sky", "Noor",
          "Kiran", "Ari", "Emery", "Remy", "Sasha", "Devon", "Harper", "Indra", "Luca", "Mika", "Nico"]
_LAST = ["Ashford", "Brookline", "Calder", "Dunmore", "Ellery", "Fairbank", "Glenholt", "Harrowgate",
         "Ivers", "Jessamy", "Kestrel", "Langley", "Merrow", "Northam", "Oakhurst", "Pellam", "Quarry",
         "Redfern", "Stanmore", "Thornby", "Underhill", "Vance", "Westcott", "Yardley"]
_BIZ_A = ["Blue", "Granite", "Harbor", "Summit", "Cedar", "Atlas", "Copper", "Lumen", "Meridian",
          "Northwind", "Orchid", "Pioneer", "Quill", "Riverside", "Silver", "Tidal", "Vertex", "Willow"]
_BIZ_B = ["Supplies", "Logistics", "Foods", "Trading", "Studios", "Consulting", "Hardware", "Pharmacy",
          "Motors", "Electronics", "Textiles", "Analytics", "Catering", "Imports", "Labs", "Outfitters"]
_CATEGORIES = ["groceries", "utilities", "retail", "dining", "travel", "payroll", "supplier_payment",
               "rent", "services", "transfer"]
_COUNTRIES = ["GB", "DE", "FR", "NL", "IE", "ES", "IT", "SE"]
_FAR_COUNTRIES = ["AE", "SG", "HK", "PA", "CY", "MT"]
_OCCUPATIONS = ["Engineer", "Teacher", "Retail manager", "Nurse", "Consultant", "Accountant", "Designer",
                "Driver", "Self-employed", "Director"]

REPORTING_THRESHOLD = 10_000.0  # illustrative demo value, not a regulatory requirement

SEGMENTS = {
    #               prob   txn/day range   median amount  sigma  channels (p)
    "retail":         (0.70, (0.6, 2.2),     55.0,         0.85, {"card": 0.8, "ach": 0.15, "wire": 0.03, "cash": 0.02}),
    "small_business": (0.22, (2.0, 5.0),     420.0,        0.90, {"card": 0.35, "ach": 0.45, "wire": 0.15, "cash": 0.05}),
    "corporate":      (0.08, (4.0, 9.0),     2600.0,       0.80, {"card": 0.1, "ach": 0.5, "wire": 0.4, "cash": 0.0}),
}
_ACTIVE_HOURS = {"retail": (8, 22), "small_business": (8, 18), "corporate": (7, 19)}


@dataclass
class GeneratorConfig:
    seed: int = 42
    n_customers: int = 300
    days: int = 180
    end: datetime = datetime(2026, 11, 30, tzinfo=UTC)
    anomalous_customer_share: float = 0.08
    anomaly_window_days: int = 50          # anomalies land in the most recent N days
    watchlist_counterparties: int = 12
    missing_kyc_share: float = 0.06


@dataclass
class SyntheticDataset:
    customers: pd.DataFrame
    profiles: pd.DataFrame
    counterparties: pd.DataFrame
    transactions: pd.DataFrame
    config: GeneratorConfig = field(default_factory=GeneratorConfig)


def generate(cfg: GeneratorConfig | None = None) -> SyntheticDataset:
    cfg = cfg or GeneratorConfig()
    rng = np.random.default_rng(cfg.seed)
    start = cfg.end - timedelta(days=cfg.days)

    # ---- counterparties (shared merchant / business pool) ----
    cps: list[dict] = []
    for i in range(1500):
        cps.append({
            "external_ref": f"CP-{i:05d}",
            "name": f"{rng.choice(_BIZ_A)} {rng.choice(_BIZ_B)} {rng.choice(['Ltd', 'LLC', 'GmbH', 'SA', 'BV'])}",
            "country": str(rng.choice(_COUNTRIES)), "kind": "business",
            "on_synthetic_watchlist": False, "watchlist_reason": None,
        })
    watch_idx = rng.choice(len(cps), cfg.watchlist_counterparties, replace=False)
    for i in watch_idx:
        cps[i].update(on_synthetic_watchlist=True, country=str(rng.choice(_FAR_COUNTRIES)),
                      watchlist_reason="Synthetic sanctions-style list entry (demo data)")
    watchlist_refs = [cps[i]["external_ref"] for i in watch_idx]
    normal_pool = [c["external_ref"] for j, c in enumerate(cps) if j not in set(watch_idx)]

    def new_individual_cp(tag: str) -> str:
        ref = f"CPI-{tag}-{len(cps):05d}"
        cps.append({"external_ref": ref, "name": f"{rng.choice(_FIRST)} {rng.choice(_LAST)}",
                    "country": str(rng.choice(_COUNTRIES + _FAR_COUNTRIES)), "kind": "individual",
                    "on_synthetic_watchlist": False, "watchlist_reason": None})
        return ref

    customers, profiles, txns = [], [], []
    seg_names = list(SEGMENTS)
    seg_probs = [SEGMENTS[s][0] for s in seg_names]
    n_anom = int(round(cfg.n_customers * cfg.anomalous_customer_share))
    anomalous = set(rng.choice(cfg.n_customers, n_anom, replace=False).tolist())
    missing_kyc = set(rng.choice(cfg.n_customers, int(cfg.n_customers * cfg.missing_kyc_share), replace=False).tolist())
    watch_customers = set(rng.choice(cfg.n_customers, 10, replace=False).tolist())
    pattern_cycle = iter(PATTERNS * (n_anom // len(PATTERNS) + 1))

    def add_txn(cust_ref: str, ts: datetime, amount: float, cp: str, channel: str, category: str,
                direction: str = "debit", pattern: str | None = None) -> None:
        txns.append({"customer_ref": cust_ref, "counterparty_ref": cp, "amount": round(float(amount), 2),
                     "currency": "EUR", "timestamp": ts, "direction": direction, "channel": channel,
                     "category": category, "synthetic_anomaly_pattern": pattern})

    for c in range(cfg.n_customers):
        seg = str(rng.choice(seg_names, p=seg_probs))
        _, (rlo, rhi), median, sigma, channels = SEGMENTS[seg]
        rate = rng.uniform(rlo, rhi)
        cust_median = median * rng.uniform(0.6, 1.6)
        h_lo, h_hi = _ACTIVE_HOURS[seg]
        peak = rng.uniform(h_lo + 2, h_hi - 2)
        ch_names, ch_p = list(channels), list(channels.values())
        regular = list(rng.choice(normal_pool, int(rng.integers(5, 25)), replace=False))
        cats = list(rng.choice(_CATEGORIES, 4, replace=False))
        ref = f"CUST-{c + 1:05d}"
        name = (f"{rng.choice(_FIRST)} {rng.choice(_LAST)}" if seg == "retail"
                else f"{rng.choice(_BIZ_A)} {rng.choice(_BIZ_B)} {rng.choice(['Ltd', 'LLC'])}")
        customers.append({
            "external_ref": ref, "full_name": name, "segment": seg, "country": str(rng.choice(_COUNTRIES)),
            "risk_rating": str(rng.choice(["low", "medium", "high"], p=[0.7, 0.25, 0.05])),
            "onboarded_at": start - timedelta(days=int(rng.integers(30, 2000))),
        })
        missing = []
        if c in missing_kyc:
            missing = list(rng.choice(["occupation", "source_of_funds", "address_proof"], int(rng.integers(1, 3)), replace=False))
        profiles.append({
            "external_ref": ref,
            "occupation": None if "occupation" in missing else str(rng.choice(_OCCUPATIONS)),
            "expected_monthly_volume": round(cust_median * rate * 30, 2),
            "expected_monthly_txn_count": int(rate * 30),
            "missing_fields": missing,
        })

        # ---- normal activity ----
        for d in range(cfg.days):
            day = start + timedelta(days=d)
            for _ in range(rng.poisson(rate)):
                hour = float(np.clip(rng.normal(peak, 2.5), h_lo - 1, h_hi + 1))
                ts = day + timedelta(hours=hour, seconds=int(rng.integers(0, 3600)))
                cp = str(rng.choice(regular)) if rng.random() < 0.9 else str(rng.choice(normal_pool))
                add_txn(ref, ts, cust_median * rng.lognormal(0, sigma), cp,
                        str(rng.choice(ch_names, p=ch_p)), str(rng.choice(cats)),
                        direction="credit" if rng.random() < 0.15 else "debit")

        # ---- synthetic watchlist exposure (rule territory, not an anomaly label) ----
        if c in watch_customers:
            for _ in range(int(rng.integers(1, 3))):
                ts = start + timedelta(days=float(rng.uniform(cfg.days - 60, cfg.days - 1)), hours=12)
                add_txn(ref, ts, cust_median * rng.uniform(1, 3), str(rng.choice(watchlist_refs)), "wire", "transfer")

        # ---- injected anomaly ----
        if c in anomalous:
            p = next(pattern_cycle)
            t0 = cfg.end - timedelta(days=float(rng.uniform(5, cfg.anomaly_window_days)))
            if p == "amount_spike":
                for _ in range(int(rng.integers(1, 3))):
                    add_txn(ref, t0 + timedelta(hours=float(rng.uniform(0, 72))),
                            cust_median * rng.uniform(10, 25), str(rng.choice(normal_pool)), "wire", "transfer", pattern=p)
            elif p == "frequency_burst":
                for _ in range(int(rng.integers(15, 26))):
                    add_txn(ref, t0 + timedelta(hours=float(rng.uniform(0, 36))),
                            cust_median * rng.lognormal(0, 0.5), str(rng.choice(regular)), "card", str(rng.choice(cats)), pattern=p)
            elif p == "off_hours":
                for k in range(int(rng.integers(4, 7))):
                    day = (t0 + timedelta(days=k)).replace(hour=0, minute=0, second=0, microsecond=0)
                    add_txn(ref, day + timedelta(hours=float(rng.uniform(1, 4))),
                            cust_median * rng.uniform(2, 5), str(rng.choice(normal_pool)), "card", "transfer", pattern=p)
            elif p == "counterparty_fanout":
                for _ in range(int(rng.integers(12, 19))):
                    add_txn(ref, t0 + timedelta(hours=float(rng.uniform(0, 72))),
                            cust_median * rng.uniform(1, 3), new_individual_cp("F"), str(rng.choice(["wire", "ach"])), "transfer", pattern=p)
            elif p == "repeated_near_threshold":
                for _ in range(int(rng.integers(4, 7))):
                    add_txn(ref, t0 + timedelta(days=float(rng.uniform(0, 7))),
                            rng.uniform(0.90, 0.995) * REPORTING_THRESHOLD, str(rng.choice(normal_pool)),
                            str(rng.choice(["cash", "wire"])), "transfer", pattern=p)
            elif p == "behaviour_shift":
                far = new_individual_cp("B")
                for _ in range(int(rng.integers(8, 13))):
                    add_txn(ref, t0 + timedelta(days=float(rng.uniform(0, 14))),
                            cust_median * rng.uniform(4, 8), far, "wire", "international_transfer", pattern=p)

    tx = pd.DataFrame(txns).sort_values("timestamp", kind="stable").reset_index(drop=True)
    tx.insert(0, "external_id", [f"TXN-{i + 1:07d}" for i in range(len(tx))])
    cp_df = pd.DataFrame(cps)
    used = set(tx["counterparty_ref"])
    cp_df = cp_df[cp_df["external_ref"].isin(used)].reset_index(drop=True)
    return SyntheticDataset(pd.DataFrame(customers), pd.DataFrame(profiles), cp_df, tx, cfg)


def transactions_csv(ds: SyntheticDataset, include_labels: bool = True) -> str:
    """CSV in the upload format accepted by POST /transactions/upload."""
    tx = ds.transactions.merge(
        ds.counterparties[["external_ref", "name"]].rename(columns={"external_ref": "counterparty_ref", "name": "counterparty_name"}),
        on="counterparty_ref", how="left",
    )
    tx["timestamp"] = tx["timestamp"].map(lambda t: t.isoformat())
    cols = ["external_id", "customer_ref", "counterparty_ref", "counterparty_name", "amount", "currency",
            "timestamp", "direction", "channel", "category"]
    if include_labels:
        cols.append("synthetic_anomaly_pattern")
    return tx[cols].to_csv(index=False)
