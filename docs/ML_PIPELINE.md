# ML Pipeline

The ML here is **one unsupervised anomaly detector (Isolation Forest)** that works next to a
**deterministic rules engine**. Neither one decides anything. Both produce *indicators* that
become investigation cases for a human to review.

## 1. Synthetic data (`app/data_gen/generator.py`)

- Seeded (`seed=42`): 300 customers over 180 days, about 125k transactions. Same seed gives the same data.
- Each customer has a baseline (typical amount, daily rate, active hours, usual counterparties).
- Six patterns are **injected and labelled** so they can be evaluated:

| Pattern | What is injected |
|---|---|
| `amount_spike` | amounts several times the customer's baseline |
| `frequency_burst` | many transactions in a short window |
| `off_hours` | activity at hours the customer never uses |
| `counterparty_fanout` | payments to many new counterparties |
| `repeated_near_threshold` | repeated amounts just under the reporting threshold |
| `behaviour_shift` | a lasting change in amount and timing |

- Also included: 12 watchlist counterparties and about 6% of customers missing KYC fields.
- The labels exist only because *we* injected the patterns. Real AML data has no such ground truth.

## 2. Features (`app/ml/features.py`)

Every feature is computed **only from data before the transaction**, so the model can't see the
future. The customer baseline is a past-only rolling statistic:

| Feature | Meaning |
|---|---|
| `log_amount_ratio` | log(amount / customer's past median) |
| `txn_count_24h`, `count_ratio_24h` | 24 h count, and that count relative to the usual daily rate |
| `log_velocity_ratio_24h` | 24 h money moved compared with normal |
| `distinct_cp_7d`, `new_cp_7d`, `is_new_counterparty` | counterparty fan-out |
| `hour_rarity` | how unusual this hour is for the customer |
| `repeat_amount_7d` | how many near-identical amounts appear in the last 7 days |
| `is_wire_or_cash` | channel flag |

## 3. Model (`app/ml/model.py`)

- `IsolationForest` (sklearn), with a fixed `random_state`.
- **Score = `-score_samples()`**: higher means more isolated. It is *not* a probability, and the UI
  never calls it one.
- **Threshold:** the 99th percentile of training scores (`contamination=0.01`). It is chosen
  **without labels**, so the threshold isn't tuned on the test set.
- **Explanation (`explain`)**: for a flagged transaction, it lists the features whose values sit in the
  extreme tail of the *training distribution* (for example "amount ratio above the 99.8th training percentile").
  This is a percentile comparison, not SHAP, and the UI labels it that way.
- The model is saved with joblib to `/data/storage/models/` and recorded in the `model_runs` table. Only
  one run is `is_active`.

## 4. Rules engine (`app/rules/`)

Eight deterministic rules (TM-001…006 behavioural, WL-001 watchlist, KYC-001 missing data).
Thresholds are **illustrative**, not regulatory values. Admins can edit them in `/admin`;
each change is versioned and written to the audit log. Each rule hit stores its evidence (the numbers
that triggered it).

## 5. Detection and cases (`app/services/monitoring.py`, `case_generation.py`)

`run_detection` scores the most recent 30 days and evaluates the rules, then groups the indicators by customer:

```
priority = 100 × (0.5·rule_part + 0.3·ml_part + min(0.2, 0.05·(distinct indicator types − 1)))
risk band: high ≥ 70, elevated ≥ 45, else moderate
```

This priority only *orders the queue*. It is a heuristic, not a risk probability.

## 6. Runs as background jobs

Training and detection run as jobs (`ml.train_model`, `monitoring.run_detection`) through the
`JobRunner` interface. They can be triggered from Admin, and the UI polls their status.

## 7. Reproduce

```bash
docker compose exec api python -m app.scripts.seed_demo   # generate → ingest → train → evaluate → detect
```

Results go to MLflow (http://localhost:5000, experiment `financial-guardian/isolation-forest`).
See [MODEL_EVALUATION.md](MODEL_EVALUATION.md).
