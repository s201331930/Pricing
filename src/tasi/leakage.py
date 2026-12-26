"""Truncation-invariance check: deleting the future must not change any past output."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence

import numpy as np
import pandas as pd


class LeakageError(AssertionError):
    """An output changed when bars after it were removed."""


def session_ends(bars: pd.DataFrame) -> list[pd.Timestamp]:
    """Last bar of every session except the final one: the right cutoffs for checking trades."""
    return list(bars.groupby(bars["ts"].dt.normalize())["ts"].max().iloc[:-1])


def default_cutoffs(bars: pd.DataFrame, n: int = 20, seed: int = 0) -> list[pd.Timestamp]:
    """Random bar times (mostly mid-session) plus a few session ends, all before the last bar."""
    times = pd.DatetimeIndex(bars["ts"].unique()).sort_values()[:-1]
    if len(times) == 0:
        raise ValueError("need at least two distinct bar times")
    rng = np.random.default_rng(seed)
    pick = list(times[rng.choice(len(times), min(n, len(times)), replace=False)])
    ends = session_ends(bars)
    return sorted(set(pick) | set(ends[:: max(1, len(ends) // 5)]))


def check_truncation(fn: Callable[[pd.DataFrame], pd.DataFrame | pd.Series], bars: pd.DataFrame,
                     cutoffs: Iterable[pd.Timestamp] | None = None, *, key: Sequence[str] = ("symbol", "ts"),
                     time_col: str = "ts", rtol: float = 1e-9, atol: float = 1e-12) -> int:
    """Raise LeakageError unless fn(bars up to c) equals fn(bars) for all rows with time <= c.

    `fn` returns a frame containing `key` columns, or a Series on the index of the bars it was given.
    Rows that appear or vanish count as leaks. Returns the number of rows compared, so callers can see
    that the check had something to look at; raises ValueError if that would be zero.
    For trades use cutoffs=session_ends(bars), time_col="entry_ts", key=("symbol", "entry_ts").
    """
    key = list(key)

    def compute(data: pd.DataFrame) -> pd.DataFrame:
        out = fn(data.copy())
        if isinstance(out, pd.Series):
            out = data[["symbol", "ts"]].assign(value=out)
        if out.duplicated(key).any():
            raise ValueError(f"output is not unique on {key}")
        return out.set_index(key, drop=False).sort_index()

    full, compared = compute(bars), 0
    for cutoff in default_cutoffs(bars) if cutoffs is None else cutoffs:
        want = full[full[time_col] <= cutoff]
        got = compute(bars[bars["ts"] <= cutoff])
        got = got[got[time_col] <= cutoff]
        odd = want.index.symmetric_difference(got.index)
        if len(odd):
            raise LeakageError(f"cutoff {cutoff}: {len(odd)} rows appear or vanish, e.g. {odd[0]}")
        if set(want.columns) != set(got.columns):
            raise LeakageError(f"cutoff {cutoff}: output columns depend on the future")
        for name in want.columns:
            a, b = want[name], got[name]
            if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
                same = np.isclose(a.to_numpy(float), b.to_numpy(float), rtol=rtol, atol=atol, equal_nan=True)
            else:
                same = ((a == b) | (a.isna() & b.isna())).to_numpy(bool)
            if not same.all():
                i = int(np.argmin(same))
                raise LeakageError(f"cutoff {cutoff}: {name!r} at {want.index[i]} is {a.iloc[i]} with the future "
                                   f"and {b.iloc[i]} without it ({(~same).sum()} rows differ)")
        compared += len(want)
    if compared == 0:
        raise ValueError("nothing was compared: fn produced no rows before any cutoff")
    return compared
