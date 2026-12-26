# Daily tier (`1d`): buy the opening auction, sell the same close
Train 2014-01 to 2020-06, validate 2020-06 to 2023-09. Universe: 100 most traded names, point in time. Monthly means in %, "a / b" = 0 / 0.5 tick per side.

**First question.** Intraday drift is negative; what premium there is comes overnight. Equal weight, bps a day, overnight / open-to-close:
train +1.6 / -2.4 (all names; neither significant), validate +13.2 / -5.6 (top 100). Train top-30 names: +3.3 / -6.0. Every long-only intraday rule starts behind.
Day after an up market: +1.9 bps; after a down market: -16.9 (validate). Tuesday was best in train (+11, t 1.9); weekday was not used.

| Configuration | Train walk-forward 2017-20* | Validate |
|---|---|---|
| Buy the whole universe daily | -0.8 / -6.5 (2014-20) | -1.1 / -3.7 |
| Closing strength (close near high), 10 names, up-market days | 2.0 / -1.2 (2014-20) | 1.0 / -0.7 |
| 4-factor rank (closing strength, quiet volume, narrow range, weak past overnight), 10 names, up days | 3.0 / 1.0 | 1.7 / 0.0 |
| Ridge, 15 features, 10 names, up days | 3.1 / 1.1 | 2.1 / 0.4 |
| LightGBM, 10 names, up days | 3.9 / 1.9 | 2.5 / 0.9 |
| LightGBM less 1 tick, 10 names, up days | 3.9 / 2.2 | 2.8 / 1.3 |
| **LightGBM less 1 tick, 5 names, up days (frozen)** | **4.1 / 2.5** | **3.4 / 2.0** |

*Rows not marked 2014-20 are scored only on years after the model's training data. The ranks have no fitted model, but their weights were chosen on all of train.
Failed: 1-, 5- and 20-day reversal (sign is wrong or nil), MAX and volatility filters alone, momentum. All 15 single features lost money at 0.5 tick in train.

**Frozen candidate** (`src/tasi/strategies/1d.py`, model fitted on train only). 5 names at 20% each, 100% invested on 60% of days, flat otherwise.

| Validate | 0 tick | 0.5 tick | 1 tick |
|---|---|---|---|
| Mean monthly (95% CI of monthly equivalent) | 3.42 (2.3, 4.9) | **1.96** (0.8, 3.2) | 0.53 (-0.7, 1.7) |
| Annual Sharpe / max drawdown (all lows at once) | 3.4 / 8.3% | 2.0 / 9.5% | 0.6 / 16.1% |
| Deflated Sharpe, 43 trials | 0.50 | **0.005** | 0.00 |

2,368 trades, break-even 26 bps per round trip (half-tick cost is 12), random-entry p = 0.0005 (any day, and same day). Largest stock 17% and month 14% of profit at 0.5 tick.
By year at 0.5 tick: 2020 3.1, 2021 1.6, 2022 2.4, 2023 0.9. 40% of months reach 2%.
The Deflated Sharpe uses the charter formula; the variance across trials is inflated by the loss-making benchmarks. With variance 1/T it is 0.92, still under 0.95.

**Checks.** Truncation passes on signals and trades. A signal one day older earns -0.1 / -1.5, so the edge lasts one session. Sizing on the previous close: 3.4 / 2.0.
Skipping trades whose open equals the previous close: 2.7 / 1.6. Without the 5 best stocks (hindsight): 2.4 / 1.1. The 40 most liquid names only: 1.2 / 0.6.

**Weaknesses, most serious first**
1. The edge depends on the opening print. Picks open 15 bps below the universe's gap, then beat it by 26 bps to the close. Filled 15 bps higher, about 13 bps is left, roughly the half-tick cost.
   A limit order placed after the open does not substitute: the 87% of trades that later traded below their open averaged 0 bps.
2. Yahoo's open is not verified as the auction price. 19% of train opens equal the previous close; some may be stale. No auction volume is available, so size is untested (SAR 200k is a median 0.7% of a pick's daily value, and far more of its auction).
3. Chosen as the best of 14 configurations seen on validate, so 2.0% is biased upward; the trend is down. Survivorship also flatters it.
4. Train closes from about spring 2015 to mid-2016 are off the tick grid (an average price, not a trade), and train costs before June 2017 are 2-3 times later ones. Over all of train the 0.5-tick drawdown is 30.5%.

Trials: 43 configurations (112 rows) in `reports/trials_1d.csv`. A two-sided quintile screen of the 15 features on train preceded them.
