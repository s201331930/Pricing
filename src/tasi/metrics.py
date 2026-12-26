"""Performance statistics. Returns are simple; Sharpe inputs to PSR/DSR are per-period, NOT annualised."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

SESSIONS_PER_YEAR = 250
SESSIONS_PER_MONTH = 21


def monthly_returns(daily_ret: pd.Series) -> pd.Series:
    """Compounded return per calendar month (first and last month may be partial)."""
    r = daily_ret.copy()
    r.index = pd.DatetimeIndex(r.index).tz_localize(None).to_period("M")
    return (1 + r).groupby(level=0).prod() - 1


def monthly_equivalent(daily_ret, sessions_per_month: int = SESSIONS_PER_MONTH) -> float:
    """Geometric mean daily growth compounded over one month; robust to partial calendar months."""
    return math.expm1(np.log1p(np.asarray(daily_ret, float)).mean() * sessions_per_month)


def bootstrap_monthly_ci(daily_ret, block: int = 5, n_boot: int = 10_000, level: float = 0.95,
                         sessions_per_month: int = SESSIONS_PER_MONTH, seed: int = 0) -> tuple[float, float]:
    """Percentile CI of `monthly_equivalent` from a circular block bootstrap over days."""
    log_r = np.log1p(np.asarray(daily_ret, float))
    n = len(log_r)
    if not 1 <= block <= n:
        raise ValueError("block must be between 1 and the number of days")
    starts = np.random.default_rng(seed).integers(0, n, size=(n_boot, math.ceil(n / block)))
    idx = ((starts[:, :, None] + np.arange(block)) % n).reshape(n_boot, -1)[:, :n]
    sims = np.expm1(log_r[idx].mean(axis=1) * sessions_per_month)
    lo, hi = np.quantile(sims, [(1 - level) / 2, (1 + level) / 2])
    return float(lo), float(hi)


def sharpe(ret, periods_per_year: float | None = SESSIONS_PER_YEAR) -> float:
    """Sharpe ratio, zero risk-free. `periods_per_year=None` gives the per-period value PSR/DSR need."""
    r = np.asarray(ret, float)
    sd = r.std(ddof=1) if len(r) > 1 else 0.0
    if sd < 1e-15:
        return math.nan
    return float(r.mean() / sd * math.sqrt(periods_per_year or 1))


def psr_from_moments(sr: float, n: int, skew: float, kurt: float, sr_benchmark: float = 0.0) -> float:
    """P(true SR > benchmark). `sr` per period; `kurt` is Pearson kurtosis (3 for a normal)."""
    var = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    return float(stats.norm.cdf((sr - sr_benchmark) * math.sqrt(n - 1) / math.sqrt(var))) if var > 0 else math.nan


def expected_max_sharpe(n_trials: int, var_sr: float) -> float:
    """Expected best per-period SR among `n_trials` skill-less trials whose SRs have variance `var_sr`."""
    if n_trials < 1 or not var_sr >= 0:
        raise ValueError("need n_trials >= 1 and var_sr >= 0")
    if n_trials == 1:
        return 0.0
    g = np.euler_gamma
    z = stats.norm.ppf
    return float(math.sqrt(var_sr) * ((1 - g) * z(1 - 1 / n_trials) + g * z(1 - 1 / (n_trials * math.e))))


def probabilistic_sharpe(ret, sr_benchmark: float = 0.0) -> float:
    r = np.asarray(ret, float)
    return psr_from_moments(sharpe(r, None), len(r), stats.skew(r), stats.kurtosis(r, fisher=False), sr_benchmark)


def deflated_sharpe(ret, n_trials: int, var_sr: float) -> float:
    """Bailey & Lopez de Prado (2014). `var_sr`: variance across trials of PER-PERIOD Sharpe ratios."""
    return probabilistic_sharpe(ret, expected_max_sharpe(n_trials, var_sr))


def max_drawdown(equity, initial: float, low=None) -> float:
    """Largest peak-to-trough loss as a positive fraction. `low`: intraday equity lows (daily.min_equity)."""
    e = np.concatenate([[initial], np.asarray(equity, float)])
    peak = np.maximum.accumulate(e)
    trough = np.minimum(e[1:], np.asarray(low, float)) if low is not None else e[1:]
    return float(max(0.0, (1 - trough / peak[:-1]).max()))


def hit_rate(trades: pd.DataFrame) -> float:
    return float((trades["pnl"] > 0).mean())


def profit_factor(trades: pd.DataFrame) -> float:
    win, loss = trades["pnl"].clip(lower=0).sum(), -trades["pnl"].clip(upper=0).sum()
    return float(win / loss) if loss > 0 else (math.inf if win > 0 else math.nan)


def break_even_bps(trades: pd.DataFrame) -> float:
    """Round-trip cost, in bps of entry notional, that would turn total GROSS profit into zero."""
    return float(1e4 * trades["gross_pnl"].sum() / (trades["entry_px"] * trades["shares"]).sum())


def concentration(trades: pd.DataFrame) -> dict[str, float]:
    """Largest single stock's and calendar month's share of total net profit (nan if no profit)."""
    total = trades["pnl"].sum()
    if not total > 0:
        return {"stock": math.nan, "month": math.nan}
    month = trades["entry_ts"].dt.strftime("%Y-%m")
    return {k: float(trades.groupby(by)["pnl"].sum().max() / total)
            for k, by in {"stock": trades["symbol"], "month": month}.items()}


def random_entry_test(trades: pd.DataFrame, bars: pd.DataFrame, bar: str = "5min", match: str = "session",
                      n_sims: int = 2000, seed: int = 0) -> dict:
    """Is the mean GROSS return per trade better than random entries of equal count and holding time?

    match: "none" = any session, "session" = same day as each trade, "symbol" = same day and stock (timing only).
    Random trades buy a bar's open and sell the close `bars_held` bars later; a session's first bar is
    excluded because the strategy cannot trade it either. `bars` must be the strategy's own universe.
    """
    if match not in ("none", "session", "symbol"):
        raise ValueError(f"unknown match {match!r}")
    step = pd.Timedelta(bar)
    b = bars.assign(session=bars["ts"].dt.normalize())
    panels = {}
    for session, day in b.groupby("session"):
        grid = pd.date_range(day["ts"].min(), day["ts"].max(), freq=step)
        wide = day.pivot(index="ts", columns="symbol", values=["open", "close"]).reindex(grid)
        panels[session] = (wide["open"].to_numpy(float), wide["close"].ffill().to_numpy(float),
                           list(wide["open"].columns))

    def pool(session, h, symbol=None):
        o, c, names = panels[session]
        r = c[h:] / o[1:len(o) - h + 1] - 1   # entry rows 1.., exit row = entry + h - 1
        r = r if symbol is None else r[:, names.index(symbol)]
        return r[np.isfinite(r)]

    keys = {"none": ["bars_held"], "session": ["bars_held", "session"],
            "symbol": ["bars_held", "session", "symbol"]}[match]
    rng, total = np.random.default_rng(seed), np.zeros(n_sims)
    for key, n in trades.groupby(keys).size().items():
        h, *rest = key if isinstance(key, tuple) else (key,)
        candidates = pool(rest[0], h, *rest[1:]) if rest else np.concatenate([pool(s, h) for s in panels])
        total += rng.choice(candidates, size=(n_sims, n)).sum(axis=1)
    null, observed = total / len(trades), float(trades["gross_ret"].mean())
    # Tolerance keeps float noise from counting exact ties as wins for the strategy.
    return {"p_value": float((1 + (null >= observed - 1e-12).sum()) / (n_sims + 1)), "observed": observed,
            "null_mean": float(null.mean()), "null": null}


def summary(trades: pd.DataFrame, daily: pd.DataFrame, n_trials: int | None = None,
            var_sr: float | None = None, block: int = 5) -> dict[str, float]:
    """Headline numbers from an engine Result; adds DSR when trial statistics are supplied."""
    r = daily["ret"]
    initial = daily["equity"].iloc[0] / (1 + r.iloc[0])
    monthly = monthly_returns(r)
    lo, hi = bootstrap_monthly_ci(r, block=min(block, len(r)))
    out = {"n_sessions": len(r), "n_trades": len(trades), "mean_monthly": float(monthly.mean()),
           "monthly_equivalent": monthly_equivalent(r), "monthly_ci_low": lo, "monthly_ci_high": hi,
           "sharpe_daily": sharpe(r, None), "sharpe_annual": sharpe(r), "psr": probabilistic_sharpe(r),
           "max_drawdown": max_drawdown(daily["equity"], initial, daily["min_equity"])}
    if len(trades):
        c = concentration(trades)
        out |= {"hit_rate": hit_rate(trades), "profit_factor": profit_factor(trades),
                "break_even_bps": break_even_bps(trades), "top_stock_share": c["stock"], "top_month_share": c["month"]}
    if n_trials is not None and var_sr is not None:
        out["dsr"] = deflated_sharpe(r, n_trials, var_sr)
    return out
