"""Hourly-tier frozen candidate: volume-shock continuation (H1). Import with importlib.import_module("tasi.strategies.1h").

At the close of the 11:00 or 12:00 bar, buy (next bar's open) a stock whose hourly volume is > rv times its own
20-session average for that hour, whose bar return is > z trailing hourly sigmas, and that closed near its high.
Hold to the 14:00 bar's close. NOT profitable on train at 1/2 tick; see reports/1h_report.md.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from tasi.engine import Config, Result, run
from tasi.market import tick

PARAMS = {"top_n": 100, "hours": (11, 12), "rv_min": 4.0, "z_min": 1.0, "clv_min": 0.8, "max_tick_bps": 15.0,
          "lookback": 20, "min_obs": 15, "min_listed": 60, "min_since_ca": 20, "max_gap": 0.10, "max_positions": 5}


def universe(bars: pd.DataFrame) -> pd.DataFrame:
    """One row per (symbol, session): point-in-time liquidity rank, eligibility and trailing daily volatility.

    Everything comes from earlier sessions, except the opening gap, which is known before any signal.
    The 10:00 volume is never used.
    """
    p = PARAMS
    b = bars.sort_values(["symbol", "ts"])
    b = b.assign(value=(b["close"] * b["volume"]).where(b["ts"].dt.hour > 10),
                 open10=b["open"].where(b["ts"].dt.hour == 10), raw=b["close"] * b["px_scale"])
    d = b.groupby(["symbol", "session"]).agg(open10=("open10", "first"), close=("close", "last"), raw=("raw", "last"),
                                             value=("value", "sum"), ca=("days_since_ca", "last"),
                                             listed=("sessions_listed", "last"))
    g = d.groupby(level="symbol")
    d["prev_close"] = g["close"].shift()
    d["ret"] = d["close"] / d["prev_close"] - 1

    def trailing(col, how):
        return g_[col].transform(lambda s: getattr(s.rolling(p["lookback"], min_periods=p["min_obs"]), how)().shift())
    g_ = d.groupby(level="symbol")
    d["liq"], d["dvol"] = trailing("value", "median"), trailing("ret", "std")
    prev = g_[["ca", "listed", "raw"]].shift()
    ok = (prev["listed"] >= p["min_listed"]) & (prev["ca"] >= p["min_since_ca"])
    d["rank"] = d["liq"].where(ok).groupby(level="session").rank(ascending=False)
    d["rank"] = d["rank"].where((d["open10"] / d["prev_close"] - 1).abs() < p["max_gap"])
    d["prev_raw"] = prev["raw"]
    return d[d["rank"] <= p["top_n"]].reset_index()[["symbol", "session", "rank", "dvol", "prev_raw"]]


def signals(bars: pd.DataFrame) -> pd.DataFrame:
    """Columns symbol, ts (signal bar's start), score. Pass earlier sessions too so that lookbacks warm up."""
    p = PARAMS
    b = bars[["symbol", "session", "ts", "open", "high", "low", "close", "volume"]].sort_values(["symbol", "ts"])
    b = b[b["ts"].dt.hour.isin(p["hours"])]
    avg = b.groupby(["symbol", b["ts"].dt.hour])["volume"].transform(
        lambda v: v.rolling(p["lookback"], min_periods=p["min_obs"]).mean().shift())
    b = b.assign(score=b["volume"] / avg).merge(universe(bars), on=["symbol", "session"])
    z = (b["close"] / b["open"] - 1) / (b["dvol"] / 5**0.5)
    clv = (b["close"] - b["low"]) / (b["high"] - b["low"]).where(b["high"] > b["low"])
    b = b[(b["score"] > p["rv_min"]) & np.isfinite(b["score"]) & (z > p["z_min"]) & (clv > p["clv_min"])]
    bps = np.array([tick(x, t) / x * 1e4 for x, t in zip(b["prev_raw"], b["ts"])], dtype=float)
    return b.loc[bps <= p["max_tick_bps"], ["symbol", "ts", "score"]].sort_values(["ts", "symbol"], ignore_index=True)


def backtest(bars: pd.DataFrame, cost_ticks: float = 0.5, sessions=None) -> Result:
    """Signals use all of `bars`; trading and the daily series are restricted to `sessions` if given."""
    sig = signals(bars)
    if sessions is not None:
        keep = pd.DatetimeIndex(sessions)
        bars, sig = bars[bars["session"].isin(keep)], sig[sig["ts"].dt.normalize().isin(keep)]
    cfg = Config(bar="1h", max_positions=PARAMS["max_positions"], cost_ticks=cost_ticks, tick_fn=tick,
                 target_through_ticks=1.0)
    return run(bars, sig, cfg)
