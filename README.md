# Competitor Rate Prediction (Tawuniya / MedGulf)

Predicts the per-life rate that **Tawuniya** and **MedGulf** are likely to
quote on a new medical insurance tender, based on ~470 historical price-only
bids Bupa competed in (2021–2025), from `2026_Expro_Extract_v1.xlsx`.

## Data dictionary (important - the source file's naming is misleading)

The raw sheet has two sets of columns per insurer that are easy to mix up:

| Raw column | What it actually is | Renamed to |
|---|---|---|
| `Tawuniya` / `Bupa` / `MedGulf` | **Total premium** bid for the whole contract | `*_total_premium` |
| `Total Tawuniya` / `Total Bupa` / `Total MedGulf` | **Per-life rate** (`total premium / lives`) | `*_rate` |

Everything in this project uses the clear names. A value of `0` in a
`*_rate` column means that insurer **did not submit a bid** on that tender
(not that they quoted zero) - those rows are excluded from training for that
competitor.

Other things cleaned up in `src/pricing/data_prep.py`:
- Two columns were both literally named `Inception` after trimming
  whitespace (one is the real date, one a free-text note) - the text one is
  renamed `inception_text`.
- 2 rows had a negative `Lives` value (sign typo, confirmed by their `Lives
  Range` bucket) - corrected with `abs()`.
- `Region` casing was inconsistent (`southern` vs `Southern`) - normalized.
- `Broker Name` has 57 distinct values; grouped into the top 8 most frequent
  brokers + `Direct` + `Other Broker` to avoid a sparse one-hot explosion.
- Only `Bid Status == Completed` rows are used (9 `In Progress` bids have no
  outcome yet).

## Method

For each competitor, on rows where they actually bid:
- **Target:** `log(rate)` (rates are right-skewed; log stabilizes variance).
- **Features known *before* a bid is due** (i.e. no leakage): lives, lives
  range, region, SME/Corporate, direct/broker, new/renewal, current insurer,
  broker group, inception year/month/quarter, contract length. `Actual
  Lives`, `Actual Payment`, `Winner`, and the price-difference columns are
  all outcome-adjacent and deliberately excluded.
- **Models compared** via 5x repeated 5-fold cross-validation: a
  segment-median baseline (Lives Range × Region × Type), Ridge regression,
  and `HistGradientBoostingRegressor`. The better of the two real models is
  kept per competitor.
- Out-of-fold residual std (in log space) is stored per model to produce
  prediction intervals and win-probability estimates.

Run it yourself:
```bash
pip install -r requirements.txt
python -m src.pricing.train          # trains + saves models/*.joblib, reports/training_metrics.json
python scripts/predict_cli.py --lives 4500 --region Central --type Corporate \
    --direct-or-broker Broker --client-status Renewal --current-insurer Tawuniya \
    --broker-group "Aon Saudi LLC" --inception-year 2026 --inception-month 3 \
    --days-of-coverage 365 --bupa-rate 9500
```

## Results - and the honest limitation

| Competitor | Model | MAE (SAR/life) | MAPE | R² | vs. segment-median baseline |
|---|---|---|---|---|---|
| Tawuniya | Ridge | ~2,980 | ~23.7% | ~0.15 | baseline R² -0.07 |
| MedGulf | Ridge | ~2,900 | ~23.1% | ~0.16 | baseline R² 0.02 |

**Group size (`lives`, log-transformed) is by far the strongest driver** for
both competitors - larger groups get meaningfully lower per-life rates
(risk-pooling economics), which matches intuition. Region, SME/Corporate,
current insurer, and seasonality contribute much smaller effects.

Beyond that, the model explains only a modest share of the variance
(R² ≈ 0.15, error ≈ 23% of the rate). That's a real, useful improvement over
guessing a market average, but it means the fields in this extract - group
size, region, industry type, broker, timing - are **not** the main thing
driving competitor pricing. The bulk of the remaining variation is almost
certainly:
- the group's own **claims history / loss ratio** (renewal groups),
- **plan design** - benefit richness, network tier, deductibles/co-pay,
- **workforce demographics** - age, gender mix, dependents,
- each competitor's own **capacity/appetite** at the time (not observable
  from our side).

None of those are in this extract. If you can get even a rough claims-ratio
or plan-tier field into future exports, it would likely move R² substantially
- that's the highest-leverage next step.

## Using the win-probability estimate

`win_probability(tender, bupa_rate)` turns each competitor's predicted rate
+ residual spread into `P(bupa_rate beats that competitor)`, and multiplies
the two for a combined "beats both" figure. That combination **assumes
Tawuniya's and MedGulf's pricing errors are independent**, which is
optimistic - in practice both react to the same market/medical-trend
conditions, so treat the combined number as an upper bound, not a precise
probability. The two per-competitor probabilities are more trustworthy in
isolation.

## Files

```
data/raw/2026_Expro_Extract_v1.xlsx   source data
src/pricing/data_prep.py              cleaning + feature engineering
src/pricing/train.py                  CV, model selection, training, saves models/ + reports/
src/pricing/predict.py                predict_rate() / win_probability()
scripts/predict_cli.py                command-line predictions
models/*.joblib                       trained pipelines (+ residual std, feature list)
reports/training_metrics.json         CV metrics + permutation feature importance
```

## What would sharpen this next

1. Add a claims/loss-ratio or renewal-history field where available.
2. Add a plan-design tier if tenders specify one (network, deductible level).
3. Re-fit periodically as more completed bids come in - 2025 has only 41
   rows so far, and medical-cost inflation shifts the rate level year to
   year (`inception_year` is already a feature, but a handful of 2025 rows
   can't pin down a strong trend yet).
