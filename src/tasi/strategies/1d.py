"""Daily tier: buy 5 stocks in the opening auction, sell them at the same day's close. Frozen candidate.

After each close, stocks in the 100 most traded names are scored by a small LightGBM fitted ONCE on the train period (closing
strength, quiet volume, narrow range, weak past overnight returns). The score is the expected next-day open-to-close
return relative to the universe, less one tick (a round trip at half a tick per side). Trade only after a day on which
the average universe stock rose. Load with importlib.import_module("tasi.strategies.1d").
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from tasi import daily

PARAMS = {"top_n": 100, "k": 5, "market_ret_above": 0.0, "cost_ticks_in_rank": 1.0}
MODEL = Path(__file__).with_name("1d_model.txt")
LGB = dict(objective="regression", num_leaves=8, learning_rate=.03, n_estimators=150, min_child_samples=1000, subsample=.7,
           subsample_freq=1, colsample_bytree=.6, reg_lambda=50, num_threads=2, verbose=-1, random_state=0,
           deterministic=True)


def features(p: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Trailing, scale-free features known at each close."""
    o, h, l, c, v = (p[k] for k in ("open", "high", "low", "close", "volume"))
    prev = c.ffill().shift()
    on, oc, cc = o / prev - 1, c / o - 1, c / prev - 1
    corporate = on.abs() > .105                    # beyond the daily limit: unadjusted corporate action
    on, cc, val = on.mask(corporate), cc.mask(corporate), c * v
    r20, r60 = dict(window=20, min_periods=15), dict(window=60, min_periods=40)
    f = {"cc1": cc, "oc1": oc, "on1": on, "cc5": cc.rolling(5, min_periods=4).sum(), "cc20": cc.rolling(**r20).sum()}
    f["mom120"] = cc.rolling(120, min_periods=80).sum() - f["cc20"]
    f |= {"oc20": oc.rolling(**r20).mean(), "on20": on.rolling(**r20).mean(),
          "oc60": oc.rolling(**r60).mean(), "on60": on.rolling(**r60).mean(),
          "clv": ((c - l) / (h - l)).where(h > l), "abvol": np.log(val / val.rolling(**r20).median().shift()),
          "vol20": cc.rolling(**r20).std(), "max20": cc.rolling(**r20).max(), "range1": h / l - 1}
    return f


def design(f: dict[str, pd.DataFrame], uni: pd.DataFrame) -> pd.DataFrame:
    """Long frame of centred cross-sectional ranks within that day's universe; missing features are neutral."""
    X = pd.DataFrame({k: (v.where(uni).rank(axis=1, pct=True) - .5).fillna(0).where(uni).stack(future_stack=True)
                      for k, v in f.items()})
    return X[X.clv.notna()]


def fit(train_bars: pd.DataFrame, path: Path = MODEL) -> None:
    """Fit on TRAIN bars only. Labels are next-session open-to-close returns, so the last train session has none."""
    p = daily.panel(train_bars)
    X = design(features(p), daily.universe(p, PARAMS["top_n"]))
    y = (p["close"] / p["open"] - 1).shift(-1).stack(future_stack=True).reindex(X.index).dropna()
    y = (y - y.groupby(level=0).transform("mean")).clip(-.05, .05)
    lgb.LGBMRegressor(**LGB).fit(X.loc[y.index], y).booster_.save_model(path)


@lru_cache(maxsize=1)
def model() -> lgb.Booster:
    return lgb.Booster(model_file=str(MODEL))


def signals(bars: pd.DataFrame, k: int = PARAMS["k"]) -> pd.DataFrame:
    """(symbol, ts, weight, score). `ts` is the session whose close completes the signal; the order is for the next open."""
    p = daily.panel(bars)
    uni, f = daily.universe(p, PARAMS["top_n"]), features(p)
    X = design(f, uni)
    pred = pd.Series(model().predict(X, num_threads=2), X.index).unstack().reindex(index=uni.index, columns=uni.columns)
    raw = p["close"] * p["px_scale"]
    tick = raw.apply(lambda s: daily.tick_array(s, s.index)) / raw
    score = pred - PARAMS["cost_ticks_in_rank"] * tick
    up_day = f["cc1"].where(uni).mean(axis=1) > PARAMS["market_ret_above"]
    return daily.to_signals(daily.top_k(score, uni, k).where(up_day, 0.0, axis=0), score)


def backtest(bars: pd.DataFrame, cost_ticks: float = 0.0, sessions=None, **kw) -> daily.DailyResult:
    """Pass ALL bars available so that lookbacks are warm, and the sessions to evaluate (see tasi.daily.run)."""
    return daily.run(bars, signals(bars), cost_ticks, sessions, **kw)


if __name__ == "__main__" and sys.argv[1:] == ["fit"]:
    b = pd.read_parquet("data/clean/1d.parquet")
    fit(b[b.part == "train"])
