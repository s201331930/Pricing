# Modeller brief (binding, with docs/CHARTER.md)
Python: /tmp/claude-0/s/537110492152/scratchpad/venv/bin/python with PYTHONPATH=src. 4 cores are shared by 3 teams: use <= 1-2
threads, vectorise, and keep each command near a minute. Run independent checks in parallel, never skip them.

- Read ONLY your own tier's data/clean/<tier>.parquet (and index_<tier>.parquet). NEVER read data/sealed, data/raw, another
  tier's data, or another team's reports. Never call unlock_test.
- Explore and fit on part == "train". Validate is for choosing among configurations already fitted on train. Model
  hyper-parameters come from purged walk-forward inside train.
- Budget: 60 logged configurations in total. Log EVERY one, on train and on validate if evaluated there, with
  tasi.trials.log_trial(..., path="reports/trials_<tier>.csv"). Report at 0 and 0.5 tick per side (tick_fn=tasi.market.tick).
- Universe: point-in-time top N by trailing 20-session median traded value (close*volume), shifted one session. Require
  sessions_listed >= 60 and days_since_ca >= 20 AS KNOWN AT THE PREVIOUS SESSION.
- Prices are split-adjusted with FUTURE splits, so the price level leaks. Use returns and ratios only; if a price level or tick
  size is needed use close*px_scale. px_scale itself is never a feature.
- Intraday tiers: bar volume at 10:00 is unreliable. Do not use it.
- Long only, gross <= 100%, flat by close. State your capital use: average exposure and number of positions.
- Run tasi.leakage.check_truncation on the final signal function.
- Beware a result that is too good: look for the bug first. Prefer simple, economically motivated, robust plateaus to a best cell.
- Submit exactly ONE frozen candidate, the best on validate at 0.5 tick, even if it fails the target. If nothing has an edge, say so.

Deliver:
- src/tasi/strategies/<tier>.py with `PARAMS` and `signals(bars) -> DataFrame` (deterministic, callable on dev + test bars so that
  lookbacks warm up), plus `backtest(bars, cost_ticks) -> Result-like (trades, daily)`. Trades need net and gross return.
- reports/<tier>_report.md: at most one page. Hypothesis table (train, validate, 0 and 0.5 tick), candidate, monthly mean and CI,
  Sharpe, DSR, max drawdown, trades, break-even bps, random-entry p-value, cost sensitivity, weaknesses.
- Do not commit, do not edit shared modules or docs, do not spawn agents. Report suspected bugs in shared code instead.
