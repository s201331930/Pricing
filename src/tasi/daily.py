"""Vectorised daily simulator: buy the opening auction, sell the same day's close.

Time model. A signal stamped `ts` uses bars up to and including the session of `ts` and is known after that close. It can
only trade the NEXT market session: in at that session's open, out at its close. A symbol that does not print then is an
unfilled order and its slot stays in cash. There are no stops or targets: their order inside a daily bar is unknowable.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from tasi.market import TICK_TABLE

# In force before the table in tasi.market. Read off the raw-price grid of the TRAIN bars (see reports/1d_report.md).
PRE_2017 = [(25, .05), (50, .10), (float("inf"), .25)]
_REGIMES = [("1900-01-01", PRE_2017)] + sorted(TICK_TABLE)
FIELDS = ["open", "high", "low", "close", "volume", "px_scale", "days_since_ca", "sessions_listed"]


def tick_array(raw_price, sessions) -> np.ndarray:
    """Tick size for arrays of RAW (unadjusted) prices and their dates."""
    p = np.asarray(raw_price, float)
    days = pd.DatetimeIndex(sessions).tz_localize(None).normalize()
    regime = np.searchsorted([pd.Timestamp(d) for d, _ in _REGIMES], days.to_numpy(), side="right") - 1
    out = np.full(len(p), np.nan)
    for i, (_, bands) in enumerate(_REGIMES):
        upper, size = map(np.array, zip(*bands))
        m = regime == i
        out[m] = size[np.minimum(np.searchsorted(upper, p[m], side="right"), len(size) - 1)]
    return out


def panel(bars: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Wide frames (ts x symbol), one per field; NaN where a symbol did not trade."""
    wide = bars.pivot(index="ts", columns="symbol", values=FIELDS)
    return {f: wide[f].astype(float) for f in FIELDS}


def universe(p: dict[str, pd.DataFrame], top_n: int, window: int = 20, min_listed: int = 60,
             min_since_ca: int = 20) -> pd.DataFrame:
    """Boolean frame known at the close of each row: the names that may be bought at the NEXT open."""
    value = (p["close"] * p["volume"]).fillna(0.0)
    adv = value.rolling(window, min_periods=window).median()
    ok = (p["sessions_listed"] >= min_listed) & (p["days_since_ca"] >= min_since_ca) & (adv > 0)
    return adv.where(ok).rank(axis=1, ascending=False, method="first") <= top_n


def to_signals(weights: pd.DataFrame, score: pd.DataFrame | None = None) -> pd.DataFrame:
    """Long frame (symbol, ts, weight, score) of the positive entries of a wide weight frame."""
    r, c = np.nonzero(weights.fillna(0.0).to_numpy() > 0)
    s = weights if score is None else score
    return pd.DataFrame({"symbol": weights.columns[c], "ts": weights.index[r], "weight": weights.to_numpy()[r, c],
                         "score": s.to_numpy()[r, c]})


def top_k(score: pd.DataFrame, eligible: pd.DataFrame, k: int) -> pd.DataFrame:
    """Weight 1/k on the k highest scores among eligible names. Fewer than k names leaves cash, never leverage."""
    s = score.where(eligible)
    return (s.rank(axis=1, ascending=False, method="first") <= k) / k


@dataclass(frozen=True)
class DailyResult:
    trades: pd.DataFrame
    daily: pd.DataFrame
    unfilled: int


def run(bars: pd.DataFrame, signals: pd.DataFrame, cost_ticks: float = 0.0, sessions=None,
        initial_equity: float = 1e6, size_on: str = "fill") -> DailyResult:
    """Simulate. `weight` is the fraction of equity given to each order and may sum to at most 1 per day.

    sessions: evaluate only these sessions; a trade needs BOTH its signal and its entry inside them (purging).
    size_on: "fill" spends weight * equity at the opening price. "prev_close" fixes the share count from the signal
        day's close, as a real pre-open order must, and scales the day back if gaps would push it above 100%.
    """
    if signals.duplicated(["symbol", "ts"]).any():
        raise ValueError("duplicate signals")
    if (signals.weight <= 0).any() or (signals.groupby("ts").weight.sum() > 1 + 1e-9).any():
        raise ValueError("weights must be positive and sum to at most 1 per day")
    grid = pd.DatetimeIndex(np.sort(bars.ts.unique()))
    nxt = pd.Series(grid[1:], index=grid[:-1])
    s = signals.assign(signal_ts=signals.ts, ts=signals.ts.map(nxt)).dropna(subset=["ts"])
    days = grid if sessions is None else grid[grid.normalize().isin(pd.DatetimeIndex(sessions).normalize())]
    s = s[s.ts.isin(days) & s.signal_ts.isin(days)]
    t = s.merge(bars[["symbol", "ts", "open", "low", "close", "px_scale"]], on=["symbol", "ts"], how="inner")
    unfilled = len(s) - len(t)
    t = t.sort_values(["ts", "symbol"], ignore_index=True)
    to, tc = (tick_array(t[c] * t.px_scale, t.ts) / t.px_scale.to_numpy() for c in ("open", "close"))
    t["entry_eff"], t["exit_eff"] = t.open + cost_ticks * to, t.close - cost_ticks * tc
    t["gross_ret"], t["net_ret"] = t.close / t.open - 1, t.exit_eff / t.entry_eff - 1
    if size_on == "prev_close":
        ref = bars[["symbol", "ts", "close"]].rename(columns={"ts": "signal_ts", "close": "ref"})
        t = t.merge(ref, on=["symbol", "signal_ts"], how="left")
        t["weight"] *= t.entry_eff / t.ref
        t["weight"] /= t.groupby("ts").weight.transform("sum").clip(lower=1.0)
    elif size_on != "fill":
        raise ValueError(f"unknown size_on {size_on!r}")
    low = t.weight * (t.low / t.entry_eff - 1).clip(upper=0)
    by = t.assign(r=t.weight * t.net_ret, low=low).groupby("ts")
    d = pd.DataFrame({"ret": by.r.sum(), "low": by.low.sum(), "max_gross_frac": by.weight.sum(),
                      "n_trades": by.size()}).reindex(days, fill_value=0)
    d["equity"] = initial_equity * (1 + d.ret).cumprod()
    before = d.equity / (1 + d.ret)
    d["min_equity"] = np.minimum(before * (1 + d.low), d.equity)   # pessimistic: every low at the same moment
    t["shares"] = t.weight * t.ts.map(before) / t.entry_eff
    t["gross_pnl"] = t.shares * (t.close - t.open)
    t["pnl"] = t.shares * (t.exit_eff - t.entry_eff)
    t["cost"] = t.gross_pnl - t.pnl
    t = t.assign(session=t.ts.dt.normalize(), entry_ts=t.ts, exit_ts=t.ts, entry_px=t.open, exit_px=t.close,
                 reason="eod", bars_held=1)
    cols = ["symbol", "session", "signal_ts", "entry_ts", "exit_ts", "weight", "shares", "entry_px", "exit_px",
            "entry_eff", "exit_eff", "gross_pnl", "cost", "pnl", "gross_ret", "net_ret", "reason", "bars_held", "score"]
    d.index = d.index.normalize().rename("session")
    return DailyResult(t[[c for c in cols if c in t]], d[["equity", "ret", "min_equity", "max_gross_frac", "n_trades"]],
                       unfilled)


def random_entry_test(trades: pd.DataFrame, bars: pd.DataFrame, eligible: pd.DataFrame, match: str = "none",
                      n_sims: int = 2000, seed: int = 0) -> dict:
    """Mean gross return per trade against random open-to-close entries in the strategy's own universe.

    match "none": any stock-day whose signal day lies between the first and last trade. "session": same days, same count
    per day, random names. `eligible` is `universe(...)`, stamped at the signal session.
    """
    p = bars.pivot(index="ts", columns="symbol", values=["open", "close"])
    oc = (p["close"] / p["open"] - 1).shift(-1).where(eligible)
    rng, observed = np.random.default_rng(seed), float(trades.gross_ret.mean())
    if match == "none":
        pool = oc.loc[trades.signal_ts.min():trades.signal_ts.max()].to_numpy().ravel()
        pool = pool[np.isfinite(pool)]
        null = np.array([rng.choice(pool, len(trades)).mean() for _ in range(n_sims)])
    elif match == "session":
        total = np.zeros(n_sims)
        for ts, n in trades.groupby("signal_ts").size().items():
            r = oc.loc[ts].dropna().to_numpy()
            pick = np.argsort(rng.random((n_sims, len(r))), axis=1)[:, :n]
            total += r[pick].sum(axis=1)
        null = total / len(trades)
    else:
        raise ValueError(f"unknown match {match!r}")
    return {"p_value": float((1 + (null >= observed - 1e-12).sum()) / (n_sims + 1)), "observed": observed,
            "null_mean": float(null.mean())}
