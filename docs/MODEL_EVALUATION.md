# Model Evaluation

All numbers below come from model run #1, produced by `seed_demo` (seed 42), and are stored in
`model_runs.metrics` and MLflow. **They are measured on synthetic, self-injected labels. They are not
production or real-world performance.**

## Setup
- **Time split:** the first 70% of the timeline trains the model, the last 30% tests it (87,583 / 37,294 rows).
- **Test positives:** 241 labelled transactions (0.65%), a strong class imbalance.
- **The IF threshold** was picked without labels (training 99th percentile), so the test set never tuned it.
- **Rules compared:** TM-001…TM-006. Watchlist and KYC rules are left out because they don't target the injected patterns.

## Overall (test window)

| Method | Flagged | Precision | Recall | F1 | PR-AUC | TP / FP / FN |
|---|---|---|---|---|---|---|
| Isolation Forest | 247 | 0.449 | 0.461 | 0.455 | 0.442 | 111 / 136 / 130 |
| Rules engine | 846 | 0.181 | 0.635 | 0.282 | n/a | 153 / 693 / 88 |
| Union (either) | 932 | 0.176 | 0.680 | 0.280 | n/a | 164 / 768 / 77 |
| Intersection (both) | 161 | 0.621 | 0.415 | 0.498 | n/a | 100 / 61 / 141 |

The random baseline PR-AUC is about the positive rate, **0.0065**. Rules give a yes/no answer, so they have no PR curve.

## Recall per injected pattern

| Pattern (positives) | IF | Rules | Union |
|---|---|---|---|
| amount_spike (5) | 1.00 | 0.80 | 1.00 |
| repeated_near_threshold (21) | 1.00 | 1.00 | 1.00 |
| counterparty_fanout (62) | 0.63 | 0.85 | 0.87 |
| frequency_burst (95) | 0.42 | 0.39 | 0.47 |
| behaviour_shift (37) | 0.14 | 0.51 | 0.54 |
| off_hours (21) | 0.05 | 0.90 | 0.90 |

## What this shows
- **The two methods complement each other.** IF is precise on extreme numeric outliers. Rules catch
  patterns that look normal one feature at a time (off-hours, gradual behaviour shifts).
  The union gives the best recall, and the intersection gives the highest precision. That's why the
  product shows both as separate indicators instead of merging them into one score.
- **IF misses off-hours activity.** A single unusual hour is not isolated enough among ten features.
- **The IF range limitation:** trees split inside the training range, so values far *beyond* it don't
  isolate faster than the training maximum. Scores saturate for extreme outliers.

## Caveats (read before quoting any number)
1. The labels come from our own generator, so the rules and features were written knowing the patterns. This
   inflates the scores of both methods compared with real data.
2. The test set has only 241 positives, and some patterns have only 5. Per-pattern recall is noisy.
3. The case-level false-positive rate is **not reported** in the pilot metrics, because no reviewer
   ground truth exists. The UI says so.

## Reproduce
`docker compose exec api python -m app.scripts.seed_demo`. In MLflow you'll find the confusion matrices
image, the PR curve, `per_pattern_recall.csv` and `metrics.json`.
