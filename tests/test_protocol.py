"""Splits, leakage checker and trial registry."""
import math

import numpy as np
import pandas as pd
import pytest
from helpers import TZ, at, random_walk

from tasi import trials
from tasi.engine import run
from tasi.leakage import LeakageError, check_truncation, session_ends
from tasi.splits import TestLockedError, chronological_split

BARS = random_walk(n_days=8, n_symbols=3, bars_per_day=20, seed=2)


# --- splits -----------------------------------------------------------------------------------------

def test_split_is_chronological_with_embargo(tmp_path):
    ts = pd.Series(pd.date_range("2025-01-01 10:00", periods=20, tz=TZ))
    s = chronological_split(ts.sample(frac=1, random_state=0), log_path=tmp_path / "log")
    test = s.sessions("test", unlock_test=True, who="Mr. T", reason="unit test")
    assert [d.day for d in s.train] == list(range(1, 11))
    assert [d.day for d in s.validate] == [12, 13, 14, 15]       # 11 embargoed
    assert [d.day for d in test] == [17, 18, 19, 20]             # 16 embargoed
    with pytest.raises(ValueError):
        chronological_split(ts, embargo=0)
    with pytest.raises(ValueError):
        chronological_split(ts[:3])


def test_test_set_is_locked_and_access_is_logged(tmp_path):
    log = tmp_path / "reports" / "test_access.log"
    s = chronological_split(BARS.ts, log_path=log)
    for kw in [{}, {"unlock_test": True}, {"unlock_test": "yes", "who": "x", "reason": "y"}]:
        with pytest.raises(TestLockedError):
            s.select(BARS, "test", **kw)
    assert not log.exists() and "_test=" not in repr(s)
    assert len(s.select(BARS, "test", unlock_test=True, who="Mr. T", reason="final\nrun"))
    with pytest.warns(UserWarning, match="already opened 1"):
        s.select(BARS, "test", unlock_test=True, who="Mr. T", reason="again")
    lines = log.read_text().splitlines()
    assert len(lines) == 2 and "access=1\twho=Mr. T\treason=final run" in lines[0]


def test_select_purges_labels_that_cross_the_boundary():
    s = chronological_split(BARS.ts)
    df = BARS.assign(end=BARS.ts + pd.Timedelta("1D"))
    last = s.train[-1]
    assert s.select(df, "train").ts.max().normalize() == last
    assert s.select(df, "train", end_col="end").ts.max().normalize() < last


# --- leakage ----------------------------------------------------------------------------------------

def by_day(b):
    return b.groupby(["symbol", b.ts.dt.normalize()])


CLEAN = {
    "rolling": lambda b: b.groupby("symbol")["close"].transform(lambda x: x.rolling(5).mean()),
    "session_vwap": lambda b: (b.close * b.volume).groupby([b.symbol, b.ts.dt.normalize()]).cumsum()
    / by_day(b)["volume"].cumsum(),
    "cross_section_rank": lambda b: b.groupby("ts")["close"].rank(),
}
LEAKY = {
    "next_close": lambda b: b.groupby("symbol")["close"].shift(-1),
    "full_sample_zscore": lambda b: (b.close - b.close.mean()) / b.close.std(),
    "whole_day_high": lambda b: by_day(b)["high"].transform("max"),
    "centred_mean": lambda b: b.groupby("symbol")["close"].transform(lambda x: x.rolling(5, center=True).mean()),
    "is_last_bar": lambda b: b.ts == by_day(b)["ts"].transform("max"),
}


@pytest.mark.parametrize("name", CLEAN)
def test_causal_features_pass(name):
    assert check_truncation(CLEAN[name], BARS) > 1_000


@pytest.mark.parametrize("name", LEAKY)
def test_leaking_features_are_caught(name):
    with pytest.raises(LeakageError):
        check_truncation(LEAKY[name], BARS)


def test_leaking_signal_rows_are_caught():
    def signals(b):
        return b[b.groupby("symbol")["close"].shift(-1) > b.close][["symbol", "ts"]]
    with pytest.raises(LeakageError, match="appear or vanish"):
        check_truncation(signals, BARS)


def test_checker_refuses_to_pass_vacuously():
    with pytest.raises(ValueError, match="nothing was compared"):
        check_truncation(lambda b: b.iloc[:0][["symbol", "ts"]], BARS)


def trades_of(signal_mask):
    def pipeline(b):
        s = b[signal_mask(b)][["symbol", "ts", "close"]]
        return run(b, s.assign(stop=s.close - 0.05, target=s.close + 0.05).drop(columns="close")).trades
    return pipeline


def test_engine_trades_do_not_depend_on_later_sessions():
    kw = dict(cutoffs=session_ends(BARS), key=("symbol", "entry_ts"), time_col="entry_ts")
    assert check_truncation(trades_of(lambda b: b.close > b.open), BARS, **kw) > 50
    with pytest.raises(LeakageError):
        check_truncation(trades_of(lambda b: b.close > b.close.mean()), BARS, **kw)


# --- trial registry ---------------------------------------------------------------------------------

def test_registry_appends_and_counts_distinct_configurations(tmp_path):
    p = tmp_path / "trials.csv"
    a = trials.log_trial("orb", {"n": 3, "k": 1}, "train", {"sharpe_daily": 0.9}, path=p)
    first = p.read_text()
    assert a == trials.log_trial("orb", {"k": 1, "n": 3}, "validate", {"sharpe_daily": 0.1}, cost_ticks=0.5, path=p)
    trials.log_trial("orb", {"n": 4, "k": 1}, "validate", {"sharpe_daily": 0.3}, cost_ticks=0.5, path=p)
    trials.log_trial("orb", {"n": 5, "k": 1}, "train", status="failed", notes="no trades, comma", path=p)
    assert p.read_text().startswith(first)
    t = trials.load_trials(p)
    assert len(t) == 4 and t.notes.iloc[-1] == "no trades, comma" and np.isnan(t.sharpe_daily.iloc[-1])
    n, var = trials.trial_stats(p)
    assert n == 3 and var == pytest.approx(0.02)
    assert math.isnan(trials.trial_stats(p, split="train", cost_ticks=0.5)[1])
