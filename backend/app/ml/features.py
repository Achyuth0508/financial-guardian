"""Per-transaction behavioural features.

Every feature for a transaction at time t is computed from that customer's
transactions at or before t only (no look-ahead), so the same code is valid
for both training and live scoring. Labels are never used here.

Input columns: id, customer_id, counterparty_id, amount, ts (tz-aware), channel
"""

from collections import deque

import numpy as np
import pandas as pd

FEATURE_NAMES = [
    "log_amount_ratio",        # log(amount / customer's 30-day median before this txn)
    "txn_count_24h",           # transactions in the trailing 24h (incl. this one)
    "count_ratio_24h",         # txn_count_24h / customer's average daily count (prior 30d)
    "log_velocity_ratio_24h",  # log1p(24h amount sum / average daily amount sum, prior 30d)
    "distinct_cp_7d",          # distinct counterparties in trailing 7 days
    "new_cp_7d",               # counterparties first seen within trailing 7 days
    "is_new_counterparty",     # first ever payment to this counterparty
    "hour_rarity",             # 1 - share of prior txns within ±2h of this hour (0 if <10 prior)
    "repeat_amount_7d",        # prior txns in 7 days with amount within 2% of this one
    "is_wire_or_cash",
]

# Human-readable descriptions used in explanations.
FEATURE_LABELS = {
    "log_amount_ratio": "Amount relative to customer's recent median",
    "txn_count_24h": "Transactions in the last 24 hours",
    "count_ratio_24h": "24h transaction count vs. customer's daily average",
    "log_velocity_ratio_24h": "24h value moved vs. customer's daily average",
    "distinct_cp_7d": "Distinct counterparties in 7 days",
    "new_cp_7d": "New counterparties in 7 days",
    "is_new_counterparty": "First payment to this counterparty",
    "hour_rarity": "Unusual time of day for this customer",
    "repeat_amount_7d": "Similar amounts repeated within 7 days",
    "is_wire_or_cash": "Wire or cash channel",
}

_DAY = np.timedelta64(1, "D")


def _customer_features(g: pd.DataFrame) -> pd.DataFrame:
    s = pd.Series(g["amount"].to_numpy(float), index=pd.DatetimeIndex(g["ts"]))
    amt = s.to_numpy()
    ts = s.index.tz_convert("UTC").tz_localize(None).to_numpy()  # naive UTC datetime64 for fast arithmetic
    n = len(amt)

    # History length in days, capped at 30, so new customers are not
    # compared against a 30-day denominator they don't have.
    hist_days = np.clip((ts - ts[0]) / _DAY, 1.0, 30.0)

    median_30d = s.rolling("30D", closed="left").median().to_numpy()
    median_30d = np.where(np.isnan(median_30d), amt, median_30d)  # first txn: ratio 1
    log_amount_ratio = np.log(np.maximum(amt, 0.01) / np.maximum(median_30d, 1.0))

    cnt_24h = s.rolling("24h").count().to_numpy()
    cnt_30d = np.nan_to_num(s.rolling("30D", closed="left").count().to_numpy())
    count_ratio = cnt_24h / np.maximum(cnt_30d / hist_days, 0.2)

    sum_24h = s.rolling("24h").sum().to_numpy()
    sum_30d = np.nan_to_num(s.rolling("30D", closed="left").sum().to_numpy())
    velocity = np.log1p(sum_24h / np.maximum(sum_30d / hist_days, 1.0))

    # Sliding-window features that pandas can't express directly.
    cps = g["counterparty_id"].to_numpy()
    hours = s.index.hour.to_numpy() + s.index.minute.to_numpy() / 60
    distinct_cp = np.zeros(n)
    new_cp_7d = np.zeros(n)
    is_new = np.zeros(n)
    repeat = np.zeros(n)
    rarity = np.zeros(n)
    first_seen: dict[int, np.datetime64] = {}
    window: deque[int] = deque()
    hour_hist = np.zeros(24)
    week = 7 * _DAY

    for i in range(n):
        while window and ts[i] - ts[window[0]] > week:
            window.popleft()
        if cps[i] not in first_seen:
            first_seen[cps[i]] = ts[i]
            is_new[i] = 1
        prior = list(window)
        repeat[i] = sum(1 for j in prior if abs(amt[j] - amt[i]) <= 0.02 * amt[i])
        window.append(i)
        cps_in_window = {cps[j] for j in window}
        distinct_cp[i] = len(cps_in_window)
        new_cp_7d[i] = sum(1 for c in cps_in_window if ts[i] - first_seen[c] <= week)

        total = hour_hist.sum()
        if total >= 10:
            h = int(hours[i]) % 24
            near = sum(hour_hist[(h + k) % 24] for k in range(-2, 3))
            rarity[i] = 1.0 - near / total
        hour_hist[int(hours[i]) % 24] += 1

    return pd.DataFrame({
        "id": g["id"].to_numpy(),
        "log_amount_ratio": log_amount_ratio,
        "txn_count_24h": cnt_24h,
        "count_ratio_24h": count_ratio,
        "log_velocity_ratio_24h": velocity,
        "distinct_cp_7d": distinct_cp,
        "new_cp_7d": new_cp_7d,
        "is_new_counterparty": is_new,
        "hour_rarity": rarity,
        "repeat_amount_7d": repeat,
        "is_wire_or_cash": g["channel"].isin(["wire", "cash"]).to_numpy(float),
    })


def compute_features(tx: pd.DataFrame) -> pd.DataFrame:
    """Return a DataFrame indexed by transaction id with FEATURE_NAMES columns."""
    if tx.empty:
        return pd.DataFrame(columns=FEATURE_NAMES)
    tx = tx.sort_values(["customer_id", "ts", "id"], kind="stable")
    parts = [_customer_features(g) for _, g in tx.groupby("customer_id", sort=False)]
    return pd.concat(parts, ignore_index=True).set_index("id")[FEATURE_NAMES]
