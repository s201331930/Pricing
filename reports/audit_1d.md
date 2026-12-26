# Red-team audit: daily tier (`1d`)
Monthly means in %, "a / b" = 0 / 0.5 tick per side, validate unless stated. Only `data/clean/1d.parquet` was read.

**Verdict.** No look-ahead leak found, and the numbers reproduce exactly. The edge depends on filling at Yahoo's opening print, which this data cannot verify.
**Open the test set? YES, but only after the six items below are frozen in the charter log.** The best verdict it can support is PAPER-TRADE.

**Reconciled with own code:** 3.42 / 1.96 (0.53 at 1 tick), daily correlation 1.000000, same 2,368 trades. Train walk-forward 4.08 / 2.49.

| # | Severity | Finding |
|---|---|---|
| 1 | **Major** | **Fill.** Filled 5 / 10 / 15 bps above the open: 1.4 / 0.8 / 0.2 at 0.5 tick. At open + 25% / 50% of (high - open): -1.2 / -5.5 at 0 tick. About 4-5% of opens look stale (estimate). |
| 2 | **Major** | **Capacity.** If the auction is 2-5% of daily value (assumption), taking 10% of it on the median pick allows total equity of SAR 0.3-0.7m. At SAR 1m, 65-88% of orders exceed 10%. |
| 3 | **Major** | **Tick change inside the test.** One tick averages 11.9 bps on these picks, 5.9 under the June 2025 table, so "0.5 tick" halves the cost for the last 18 months. |
| 4 | **Major** | **DSR gate.** The trial variance includes loss-making benchmarks, so passing on about 790 days needs an annual Sharpe near 4.3. DSR is 0.005; with variance 1/T it is 0.92 (43 trials), 0.86 (100) or 0.97 (only the 14 seen on validate). |
| 5 | **Major** | **Undisclosed volume fault.** On 60 sessions, 1 Mar to 18 Jun 2023, volume is about 1/250 of normal, unevenly by stock, which corrupts the universe and `abvol`. Not the source of the result: monthly equivalent 3.35 / 1.83 without it, 3.58 / 2.03 with it. The test may share the fault. |
| 6 | Minor | 71 Sunday-Thursday dates are absent; some are holidays, but nine in March 2023 look like vendor gaps. |
| 7 | Minor | 14% of universe closes are off the tick grid, so their tick cost is approximate. Clean names only: 3.2 / 1.7. |
| 8 | Minor | The 5-name version was added after nine validate results were seen. A train screen of 10 market-state variables is not in the report. |

**Leakage: passed.** Refitting on train rows gives identical trees. Labels are next-session and purged. Universe, up-day filter and `days_since_ca` use the signal close or earlier. Traded value is continuous across 205 split dates. Ranking without `px_scale` gives 2.06 at 0.5 tick. Requiring volume on the trade day drops 2 of 2,370 orders, left in cash.

**Placebos.** Shuffled target (4 refits): at best 0.6 / -0.6. Scores permuted within the day (100): mean 0.2 / -1.4. Random names, same up days (300): mean 0.3 / -1.3, best 1.6 / -0.1. One day late: -0.1 / -1.5. Selection earns about 3.1 of the 3.4; the day filter mostly saves cost (4.2 / 1.8 without it).

**Source of P&L.** Trades with open = low are 13% of trades and 99% of gross P&L, but that is hindsight: the universe shows the same pattern (10%). Open = previous close: 26% of trades, 21% of P&L. Picks open 15 bps below the universe's gap, then beat it by 27; only 12 is a close-to-close gain. Ordinary gap reversal explains about 3, and gap-matched controls leave 23 (s.e. 4). So closing-price bounce is not the source; a low opening print is about half.

**Stability, 0.5 tick.** 2020-2023: 3.1, 1.6, 2.4, 0.9; last 12 months 0.6 (trend t -1.1). 8 of 40 months lose. Without the top 10 days 1.2. Five new seeds 1.8-2.1. Names 3 / 5 / 8 / 10: 1.8, 2.0, 1.6, 1.3. Universe 50 / 100 / 150: 1.2, 2.0, 2.0. Net bps by liquidity third, most liquid first: 16, 11, 22. All price bands positive, weakest under SAR 10 (3.5 bps, 75 trades).

**Statistics.** 95% CI at 0.5 tick 0.8 to 3.3 for any block length. The logged count of 43 is honest. Even if validate were the truth, a 40-month mean reaches 2% only about 47% of the time.

**Freeze before opening**
1. Entry at Yahoo's open plus the larger of 0.5 tick and 6 bps; exit at the close less the same. This is the gate; also report +10 and +15 bps.
2. Orders sent before the auction, sized on the previous close; no print means cash, with no replacement.
3. Equity SAR 250k; each order at most 10% of an auction assumed to be 2% of median daily value; the excess stays in cash.
4. One DSR formula and trial count.
5. A volume-fault rule, checked on volume only, before any return is seen.
6. Model and parameters unchanged, one run, maximum verdict PAPER-TRADE until live auction fills are compared with Yahoo's open.
