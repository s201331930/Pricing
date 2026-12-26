"""Tiny synthetic fixtures. Used only to unit-test code; they say nothing about any market."""
import numpy as np
import pandas as pd

TZ = "Asia/Riyadh"


def at(hhmm: str, day: str = "2025-01-05") -> pd.Timestamp:
    return pd.Timestamp(f"{day} {hhmm}", tz=TZ)


def make_bars(rows, symbol="A", day="2025-01-05"):
    """rows: (hhmm, open, high, low, close[, volume])."""
    return pd.DataFrame([dict(symbol=symbol, ts=at(r[0], day), open=float(r[1]), high=float(r[2]), low=float(r[3]),
                              close=float(r[4]), volume=float(r[5]) if len(r) > 5 else 1e9) for r in rows])


def flat(times, px=100.0, **kw):
    return make_bars([(t, px, px, px, px) for t in times], **kw)


def make_signals(*rows):
    return pd.DataFrame([dict(symbol=r[0], ts=r[1], **(r[2] if len(r) > 2 else {})) for r in rows])


def random_walk(n_days=20, n_symbols=6, bars_per_day=40, substeps=12, seed=0, start=20_000):
    """Driftless +/-1 tick walk (tick 0.01): fills at any on-grid level are exact, with no overshoot."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2025-01-06", periods=n_days, tz=TZ)
    ts = np.concatenate([pd.date_range(d + pd.Timedelta("10h"), periods=bars_per_day, freq="5min") for d in days])
    frames = []
    for k in range(n_symbols):
        path = start + rng.choice([-1, 1], size=(len(ts), substeps)).cumsum().reshape(len(ts), substeps)
        path = path / 100
        frames.append(pd.DataFrame(dict(symbol=f"S{k}", ts=ts, open=path[:, 0], high=path.max(1), low=path.min(1),
                                        close=path[:, -1], volume=rng.integers(1_000, 50_000, len(ts)).astype(float))))
    return pd.concat(frames, ignore_index=True)
