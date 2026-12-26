# 5-minute tier: no edge found. Do not open the test period for it.
Train 2026-10-04 to 11-12 (30 sessions, first 5 are warm-up). Validate 14 sessions. Exploratory tier. 54 configurations logged.

**Diagnostics (train).** Median 5-minute range is 3 ticks (18 bps top 10, 24 bps ranks 11-30); one tick is 6-7 bps, so crossing at
1/2 tick per side costs 7-10 bps a round trip. Buying at random and picking the best price of the next 5 minutes yields a median 8 bps:
so a 5-minute scalp is worth about one tick at best and costs consume it (median, 30 minutes: 20 bps; 60 minutes: 29 bps). Lag-1 autocorrelation (market removed) is
-0.09 / -0.13 / -0.14 / -0.18 / -0.27 for ranks 1-10 / 11-30 / 31-60 / 61-100 / >100, and about -0.02 at lag 2: bounce, not alpha.
First half hour has 16% of value and 2-3x the midday range. Top-60 stocks lost 28 bps a day open to close (sd 148) and gained 21 overnight.

**Hurdle.** 2% a month is 9.4 bps of equity a day. With 20% positions: 5 trades a day must net 9.4 bps each (about 17 gross), 20 trades
2.4 (about 10 gross). With symmetric payoffs that is a hit rate of roughly 60-65%.

| Family, best train configuration | Train gross/trade | Train month 0 / 0.5 tick | Validate gross/trade | Validate month 0 / 0.5 tick |
|---|---|---|---|---|
| H5 opening range breakout, 60 min hold | 3.2 bps | +0.9% / -1.3% | -4.9 | -1.7% / -4.4% |
| VWAP pullback, market up | 11.7 | +2.1% / +0.7% | -10.8 | -2.4% / -4.3% |
| **VWAP reversion, z 2, 60 min (frozen)** | 11.7 | +1.2% / +0.4% | 10.4 (4 trades) | +0.1% / +0.0% |
| H1 abnormal up-volume (>5x) | 1.3 | +0.3% / -1.8% | -8.5 | -1.4% / -3.0% |
| H2 sell-off fade, top 30, versus market | 10.1 | +3.4% / +0.7% | -13.9 | -1.4% / -2.2% |
| Momentum versus market from 11:00 | -1.9 | -0.4% / -1.9% | -9.5 | -2.0% / -3.7% |
| H3 morning return, last half hour | -0.3 | -0.1% / -1.4% | -1.6 | -0.3% / -2.0% |

H2 as registered (top 10) lost on both parts. H4 lottery filter: hurt two rules, helped reversion on 44 trades; not supported.
**Entry delay of one bar (train, gross bps per trade):** H2 fade 10.1 -> 1.0, so it is bounce. Reversion 11.7 -> 7.1, net -0.5 at 1/2 tick.

**Frozen candidate** (`tasi.strategies.5m`): top 30 by trailing value; buy when the close is below session VWAP by more than 2 x 5-minute
sigma x sqrt(bars since open), 10:30-14:25; hold 12 bars; stop 6 sigma; at most 5 positions of 20%.

| | Trades | Month 0 / 0.5 / 1 tick | 95% CI at 0.5 | Sharpe at 0.5 | DSR | Max DD | Break-even | Random p | Avg exposure |
|---|---|---|---|---|---|---|---|---|---|
| Train | 61 | +1.2 / +0.4 / -0.4% | -1.3 to +2.7% | 0.7 | 0.001 | 2.1% | 11.5 bps | 0.03 | 7.6% |
| Validate | 4 | +0.12 / +0.03 / -0.06% | -0.15 to +0.17% | 1.2 | 0.016 | 0.3% | 10.4 bps | 0.27 | 1.0% |

It won on validate only because it hardly traded. It is indistinguishable from holding cash. Neighbours (train, 0.5 tick):
z 1.75 -1.3%, z 2.25 +0.4%, 30 min -0.7%, 120 min +0.3%. On validate these four gave 0.0 to +0.3% on 2-5 trades each (run after freezing, not selectable).

**What 44 sessions can prove.** Only 39 are tradable. Minimum detectable effect (5% one-sided, 80% power): 2.9% a month for the candidate,
4.5% for an opening-range book, 9.9% for a fully invested basket. Detecting a true 2% needs about 90, 205 and 970 sessions. So this tier
cannot prove 2%, and cannot fully exclude it for every rule; it only shows no rule here earned it on both periods.

**Weaknesses and deviations.** (1) `sessions_listed >= 60` is impossible here; I used 5 to 20 trailing sessions. (2) 23 of 61 train
trades fall on one sell-off day (25 Oct) and lost 23 bps each. Random p ignores that clustering. (3) Round 2 (19 configurations) was chosen
after seeing round-1 train results; an unlogged event study viewed the same signals at 5 horizons. (4) SAR 100,000 book; at SAR 1m with 5%
of bar volume the median fill is SAR 43,000 instead of 200,000. (5) Exits near 15:00 assume the last printed price. (6) One
falling-intraday regime, survivorship bias. Truncation checks passed on signals, trades and seven rule variants.
