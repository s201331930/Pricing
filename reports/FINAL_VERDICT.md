# TASI long-only scalping: final verdict
Mr. T, 2026-12-26. **REJECT. Do not trade any strategy from this study.**

## Test result (daily candidate, 2023-10-02 to 2026-12-24, opened once, rules committed beforehand in 7cf99f8)
| Case | Validate, monthly | **Test, monthly** | Test 95% CI | Test max drawdown |
|---|---|---|---|---|
| Zero commission, zero spread | 3.40% | **0.85%** | -0.31 to 1.98 | 18.0% |
| Half a tick per side | 1.95% | **-0.06%** | -1.21 to 1.00 | 24.7% |
| One tick per side | 0.52% | **-0.96%** | -2.12 to 0.04 | 40.5% |
| Gate (pre-registered execution) | 1.31% | **-0.36%** | -1.36 to 0.53 | 25.8% |
| Benchmark: 100 most traded, open to close, no cost | -1.04% | -1.67% | -3.12 to -0.55 | 54.2% |
| Benchmark: 100 most traded, close to close, no cost | 1.64% | -0.52% | -2.28 to 0.97 | 40.7% |

Gate: mean >= 2% FAIL; CI above 0 FAIL; DSR >= 0.95 FAIL (0.000); drawdown <= 10% FAIL; trades >= 200 pass (1,975);
beats random entry pass (p = 0.001; 0.036 against the same days); concentration FAIL (no profit to concentrate).

## All tiers (153 logged configurations)
| Tier | Configurations | Outcome |
|---|---|---|
| 5-minute | 54 | Rejected on validation. The best price in the 5 minutes after a random entry is about one tick away. 44 sessions only. |
| Hourly | 56 | Rejected on validation. No configuration positive in both train and validate at half a tick. |
| Daily, open to close | 43 | Passed validation and audit, failed the test. |

## What is real
1. **The day session loses money.** 100 most traded names, mean bps per day:

| | Train 2014-20 | Validate 2020-23 | Test 2023-26 |
|---|---|---|---|
| Overnight | +2.7 | +13.2 | +6.5 |
| Open to close | -4.1 | -5.6 | -8.5 |
| Half-tick round-trip cost | 31.1 | 13.8 | 12.2 |

   Overnight is positive in all three periods but below its own trading cost, so it is not a strategy either.
2. **Stock selection has weak skill.** Picks made 8.3 bps gross per trade in test against 1.0 for random names on the same days.
   About 12 bps is needed to pay the spread. It decayed from 28.4 in validation.

## Limits
- Yahoo data: current listings only (flatters results), no order book, no auction volume. The oldest intraday bars expire daily.
- Hourly cross-check in test: 1.3 bps gross per trade to 15:00, against 8.3 to the official close, so much of what is left depends on
  the closing auction. An entry at 11:00 made -6.7.
- "No edge found" covers these rules on bar data. Queue-based market making needs order-book data and was not testable.
- The daily test period is now spent. Any new daily idea needs fresh data.
