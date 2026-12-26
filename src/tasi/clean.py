"""Clean raw bars and physically separate development data (train+validate) from the sealed test period.

data/clean/<tier>.parquet   has column `part` in {train, validate}
data/sealed/<tier>.parquet  test period only; opened once, by Mr. T
Each bar carries px_scale (raw price = price * px_scale) for tick lookup, and days_since_ca: sessions since the last
overnight move beyond the 10% limit (unadjusted corporate action or bad print), known only from that session's open.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from tasi.splits import chronological_split

RAW, CLEAN, SEALED = Path("data/raw"), Path("data/clean"), Path("data/sealed")
START = {"1d": "2014-01-01", "1h": "2024-01-01", "5m": "2026-01-01"}
MIN_SYMBOLS = 100  # sessions with fewer symbols are vendor outages


def px_scale(bars: pd.DataFrame, splits: pd.DataFrame) -> np.ndarray:
    """Product of split ratios dated strictly after each bar's session (undoes the vendor's back-adjustment)."""
    out = np.ones(len(bars))
    day = bars.ts.dt.normalize()
    for s in splits.itertuples():
        out[((bars.symbol == s.symbol) & (day < s.ts.normalize())).to_numpy()] *= s.value
    return out


def clean(kind: str):
    b = pd.read_parquet(RAW / f"bars_{kind}.parquet")
    n = {"raw": len(b)}
    index = b[b.symbol == "^TASI.SR"]
    b = b[(b.symbol != "^TASI.SR") & (b.ts >= pd.Timestamp(START[kind], tz="Asia/Riyadh"))]
    if kind == "1d":
        b = b.assign(ts=b.ts.dt.normalize() + pd.Timedelta(hours=10))
        b = b[b.volume > 0]                      # no trading: the row is a carried price
    else:
        b = b[b.ts.dt.hour < 15]                 # 15:00+ stamps are closing-auction snapshots
        step = {"1h": 60, "5m": 5}[kind]
        b = b[(b.ts.dt.minute % step == 0) & (b.ts.dt.second == 0)]
    b = b.drop_duplicates(["symbol", "ts"], keep="last")
    day = b.ts.dt.normalize()
    cover = b.groupby(day).symbol.transform("nunique")
    b = b[cover >= MIN_SYMBOLS].sort_values(["symbol", "ts"]).reset_index(drop=True)
    ev = pd.read_csv(RAW / "events_1d.csv")
    ev = ev[ev.kind == "splits"].assign(ts=lambda e: pd.to_datetime(e.ts, utc=True).dt.tz_convert("Asia/Riyadh"))
    b["px_scale"] = px_scale(b, ev)
    b["session"] = b.ts.dt.normalize()
    s = b.groupby(["symbol", "session"]).agg(o=("open", "first"), c=("close", "last")).reset_index()
    gap = s.o / s.groupby("symbol").c.shift() - 1
    s["ca"] = gap.abs() > 0.105
    s["i"] = s.groupby("symbol").cumcount()
    last = s.i.where(s.ca).groupby(s.symbol).ffill()
    s["days_since_ca"] = (s.i - last).fillna(9999).astype(int)
    s["sessions_listed"] = s.i                    # sessions of history available so far (IPO / short history filter)
    b = b.merge(s[["symbol", "session", "days_since_ca", "sessions_listed"]], on=["symbol", "session"])
    n.update(clean=len(b), symbols=b.symbol.nunique(), sessions=b.session.nunique(), ca_flags=int(s.ca.sum()))
    return b, n, index


def build(kind: str):
    b, n, index = clean(kind)
    sp = chronological_split(b.ts)
    CLEAN.mkdir(parents=True, exist_ok=True); SEALED.mkdir(parents=True, exist_ok=True)
    tr, va = (sp.select(b, p) for p in ("train", "validate"))
    te = sp.select(b, "test", unlock_test=True, who="clean.py", reason=f"{kind}: write sealed file, contents not inspected")
    pd.concat([tr.assign(part="train"), va.assign(part="validate")]).to_parquet(CLEAN / f"{kind}.parquet")
    te.assign(part="test").to_parquet(SEALED / f"{kind}.parquet")
    cut = va.ts.max()
    index[index.ts <= cut].to_parquet(CLEAN / f"index_{kind}.parquet")
    index[index.ts > cut].to_parquet(SEALED / f"index_{kind}.parquet")
    print(kind, n)
    for name, x in (("train", tr), ("validate", va), ("test", te)):
        print(f"  {name:9s}{x.session.min().date()} -> {x.session.max().date()}  {x.session.nunique()} sessions")


if __name__ == "__main__":
    import sys
    build(sys.argv[1])
