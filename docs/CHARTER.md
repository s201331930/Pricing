# TASI Scalping Research Charter
Owner: Mr. T (plans, reviews, approves). Frozen BEFORE any price data was seen; changes go in the log at the bottom.

## Question
Can a long-only, unleveraged, intraday strategy on Saudi Main Market stocks earn >= 2% per month at zero commission?
"No" is an acceptable answer. The target is a hypothesis to test, not a number to tune toward.

## Hard constraints
- Long only. Gross exposure <= 100% of equity at all times, whole portfolio. Flat by the close (no overnight).
- Commission = 0 (sponsor's assumption). Spread and slippage are NOT commission: every result is reported at
  0, 1/2 and 1 tick per side, plus break-even cost in bps per round trip.

## Leakage rules
1. Signal uses only bars fully closed at decision time; fill no earlier than the NEXT bar's open.
2. Same-bar stop and target both touched => stop assumed first. Gaps through a stop fill at the open, not the stop.
3. Full-sample statistics are banned (scalers, universe selection, volatility, quantiles): trailing windows only.
4. Universe chosen point-in-time from trailing traded value. Survivorship bias of public data is disclosed.
5. Splits are chronological with an embargo of >= 1 trading day; labels crossing a boundary are purged.
6. Adjusted prices: corporate-action adjustment must not leak into price-level or tick-size features.
7. Automated check: truncating the future must not change any past feature, signal or trade.

## Splits (by date, on whatever usable history exists)
Train first 50% -> fit. Validate next 25% -> select. Test last 25% -> opened ONCE, by Mr. T, for frozen candidates only.

## Selection
- Every configuration tried is logged in reports/trials.csv, including failures.
- Choose on validation only; at most 3 frozen candidates go to test.
- Report Deflated Sharpe Ratio with the true trial count, and block-bootstrap CI of monthly return.
- Benchmarks: TASI buy-and-hold, equal-weight universe intraday (open->close), random entries with matched count and holding time.

## Approval gate (test period, 1/2 tick per side)
APPROVE only if: mean monthly >= 2%; bootstrap 95% lower bound > 0; DSR >= 0.95; max drawdown <= 10%; >= 200 trades;
beats random entry at p < 0.05; no single stock or month gives > 35% of profit.
Positive but failing any => PAPER-TRADE ONLY. Otherwise REJECT.

## Change log
- v1: initial.
- v2 (still before any price data was seen):
  - Tick size by date and RAW price; table changed 2025-06-29 (src/tasi/market.py).
  - Random-entry gate uses match="none" (count and holding time, as written above); match="session" is also reported.
  - Targets: gate results require price to trade 1 tick THROUGH a target (queue position is unknown).
  - Evidence tiers: 1h bars (~2y) carry the train/validate/test verdict. 5m bars (~60d) are exploratory only and can earn
    at most PAPER-TRADE, whatever they show.
  - Pre-registered hypotheses: H1 abnormal up-volume continuation; H2 fade of high-volume sell-offs in the most liquid
    names; H3 first-half-hour return predicts the last half hour; H4 lottery-stock filter; H5 opening range breakout.
  - First diagnostic: overnight versus intraday return split. If the premium is earned overnight, say so.
- v3 (after data-quality checks, before any strategy return was computed):
  - Yahoo gave more than expected. Tiers: DAILY 2014+ (enter at the opening auction, exit at the close, signal from the
    previous close), HOURLY 730 sessions, 5-MIN 60 sessions (exploratory only). Each has its own 50/25/25 split.
  - Test periods are written to data/sealed/. Modellers never read that folder or data/raw/.
  - The daily test period overlaps hourly train/validate, so the daily and hourly teams work in isolation.
  - Bar volume at 10:00 is unreliable (25-36% reported as zero): banned as a feature and as a liquidity input.
  - Known bias: Yahoo lists current companies only (survivorship), which flatters long-only results.
- v4 (after train/validate and the audit, BEFORE the test period was opened; only volumes of the sealed file were checked):
  - 5m and 1h tiers REJECTED on validation. Their test periods are not used to judge them.
  - Only the daily candidate goes to test: src/tasi/strategies/1d.py, model file and parameters unchanged, one run of
    scripts/final_test.py.
  - GATE execution: entry at the open plus max(0.5 tick, 6 bps), exit at the close less the same; orders sized on the previous
    close; equity SAR 250k; each order <= 10% of an auction assumed to be 2% of median daily value; no print = cash.
  - Also reported: 0, 0.5, 1 tick; gate with entry 10 and 15 bps worse.
  - DSR: N = 153 (all configurations of all tiers), variance 1/T. The v1 formula is reported too: its variance included
    loss-making benchmarks, which made it nearly unpassable.
  - Volume-fault rule: a session with median relative volume < 0.2 is faulty. None exists in the test period.
  - Maximum verdict is PAPER-TRADE, whatever the result, until live auction fills are compared with Yahoo's open.
- v5 (2026-12-26, after the verdict): 1-minute bars are archived weekly by src/tasi/record.py for a future scalping study.
  Sessions after 2026-12-24 are sealed: only coverage may be looked at until at least 120 of them exist and new hypotheses
  and rules are committed. Vendor data is never committed while this repository is public.
