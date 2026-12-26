# Hourly tier report: no tradable edge found
Train 2024-01-22..2025-07-14 (303 sessions after warm-up). Validate 2025-07-16..2026-04-06 (180). Monthly figures are per 21 sessions.
56 logged configurations (`reports/trials_1h.csv`). Test data not read.

**Verdict.** No configuration is positive on both train and validate at 1/2 tick (ten are at 0 ticks, none above 0.45% a month in both periods). The candidate is submitted because the brief requires one.
Validate at 1/2 tick is +0.37% a month (CI -0.47% to +1.21%), train is -0.21%. It should not be expected to reach 2%.

## Diagnostics (train, liquidity buckets from top 20 to ranks 101-250, bps)
- Overnight +5.3 to +7.8 by liquidity bucket; open to close -6.5 to -10.7. Hold 11:00 to close: -4.9 to -7.1. The last hour is the most reliably negative (-3.2 to -4.3, t -2.0 to -2.9).
- What predicts returns is mostly negative: top-decile volatility, MAX, 5- and 20-day winners lose about 13 to 23 bps from 11:00 or 12:00 to the close.
  The opposite decile is only about zero, and long-only trading cannot collect the short side.

## Hypotheses (monthly %, 0 tick / 0.5 tick; gross bps per trade)
| Idea (representative variant) | Train | bps | Validate | bps |
|---|---|---|---|---|
| H1 volume continuation (H1b) | 0.43 / -1.47 | 11.4 | 0.43 / -1.16 | 10.5 |
| H2 fade sell-off (H2a) | 0.68 / -1.53 | 13.1 | -0.27 / -1.77 | -4.4 |
| H3 first hour to last hour (H3b) | 0.11 / -0.46 | 2.6 | 0.03 / -0.33 | 0.6 |
| H4 anti-lottery portfolio (H4b) | -0.06 / -4.36 | -0.3 | -1.62 / -3.25 | -7.8 |
| H5 breakout + H4 + up market (X2) | 1.25 / 0.47 | 17.7 | -0.46 / -0.99 | -5.6 |
| Relative strength / reversal at 12:00 | -2.32 / -9.47; -1.12 / -11.29 | -11.5; -5.3 | -1.47 / -8.54; -1.68 / -8.57 | -7.0; -7.9 |
| Gap down, hold 1 bar (GAPb) | 0.66 / -1.92 | 22.2 | -0.33 / -1.86 | -11.2 |
| Up market + anti-lottery (X7) | 0.47 / -0.03 | 10.6 | 0.20 / -0.13 | 4.0 |
| LightGBM, purged walk-forward (best on train) | 0.72 / 0.20 | 11.5 | -0.80 / -1.20 | -11.7 |

X2 looked like a plateau on train (15 variants of H5 + H4, all 8 to 22 bps gross). On validate 14 of the 15 lost money before any cost; the other made 0.8 bps.
Rank IC of the models: ridge +0.041 on train folds, -0.031 on validate; LightGBM +0.046 and 0.000.

## Candidate: `src/tasi/strategies/1h.py`
Top 100 by liquidity, tick <= 15 bps. At the 11:00 or 12:00 bar's close: volume > 4x its own hour's 20-session mean, bar return > 1 sigma,
close in the top 20% of the bar. Buy the next open, sell at the 14:00 bar's close. Up to 5 positions of 20%. No stop or target.

| | Train 0 | Train 0.5 | Train 1 | Validate 0 | Validate 0.5 | Validate 1 |
|---|---|---|---|---|---|---|
| Monthly % | 0.06 | -0.21 | -0.48 | 0.63 | 0.37 | 0.11 |
| 95% CI | -0.47, 0.59 | -0.73, 0.31 | -0.99, 0.03 | -0.21, 1.51 | -0.47, 1.21 | -0.73, 0.93 |
| Sharpe (annual) | 0.2 | -0.7 | -1.6 | 1.9 | 1.1 | 0.3 |
| Max drawdown % | 3.0 | 4.3 | 7.6 | 2.4 | 2.5 | 2.9 |

Trades 170 / 164. Break-even 2.3 / 16.6 bps per round trip. DSR on validate at 0.5 tick: 0.007.
Random entry p: 0.21 / 0.004 (any session); 0.76 / 0.23 (same session). Average exposure 6% / 10%; trades on 41% / 50% of sessions.
Benchmarks per month, train / validate: TASI buy and hold -0.69% / +0.24%; equal-weight universe open to close -2.0% / -2.8%.

## Weaknesses
- **Selected with a second look.** The tick filter was added after seeing the first validate batch (4 of 56 configurations). Validate is optimistic.
- One-bar delay cuts validate gross from 16 to 5 bps and turns 0.5 tick to -0.06%. This may be fast decay or a fill artefact; hourly bars cannot tell.
- January 2026 earns more than the whole validate profit (106%), and the top stock 40%. Both breach the 35% limit. The median trade is 0 bps gross.
- Against random entries in the same session it is not significant: the gain may be choice of day, not of stock.
- Capital use: about 0.9 trades a day at 20% each. 2% a month would need roughly 50 bps net per trade.
- Survivorship bias flatters all results. Exits assume the 14:00 bar's last price is tradable.
