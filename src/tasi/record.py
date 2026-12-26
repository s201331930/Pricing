"""Archive Yahoo's expiring 1-minute bars, one immutable file per completed session.

Yahoo serves about 29 days of 1-minute history, so a weekly run captures every session with several retries in reserve.
An existing file is never rewritten. Sessions that come back incomplete are left out and retried on the next run.
    python -m tasi.record            # fetch and write missing sessions
    python -m tasi.record status     # coverage only, prints no prices
"""
from __future__ import annotations
import sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
from tasi.ingest import CODES, TZ, fetch, parse

OUT = Path("data/recorder/1m")
MIN_SYMBOLS = 200        # of about 230 served
MIN_LAST = "14:50"       # the session must run to its end
DAY = 86400


def queries(now: int) -> list[str]:
    """Five windows covering 29 days; Yahoo allows at most 7 days per 1-minute request."""
    edges = [now - d * DAY for d in (0, 6, 12, 18, 24, 29)]
    return [f"interval=1m&period1={a}&period2={b}" for b, a in zip(edges, edges[1:])]


def complete_sessions(bars: pd.DataFrame, today: str, have: set[str]) -> dict[str, pd.DataFrame]:
    """Sessions before today, not archived yet, with enough symbols and trading up to the close."""
    out = {}
    for d, g in bars.groupby(bars.ts.dt.strftime("%Y-%m-%d")):
        stocks = g[g.symbol != "^TASI.SR"]
        if d < today and d not in have and stocks.symbol.nunique() >= MIN_SYMBOLS and stocks.ts.max().strftime("%H:%M") >= MIN_LAST:
            out[d] = g.sort_values(["symbol", "ts"]).reset_index(drop=True)
    return out


def status() -> list[str]:
    files = sorted(p.stem for p in OUT.glob("*.parquet"))
    print(f"archive: {len(files)} sessions" + (f", {files[0]} -> {files[-1]}" if files else ""))
    return files


def main() -> int:
    now = int(time.time())
    have = {p.stem for p in OUT.glob("*.parquet")}
    jobs = [(s, q) for s in [c + ".SR" for c in CODES] + ["^TASI.SR"] for q in queries(now)]

    def one(job):
        try:
            return parse(fetch(*job), job[0])[0], None
        except Exception as e:
            return None, (job[0], f"{type(e).__name__}: {e}")
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(one, jobs))
    got = [b for b, _ in res if b is not None and len(b)]
    if not got:
        print("FAILED: nothing downloaded;", res[0][1]); return 1
    bars = pd.concat(got, ignore_index=True).drop_duplicates(["symbol", "ts"])
    today = pd.Timestamp(now, unit="s", tz="UTC").tz_convert(TZ).strftime("%Y-%m-%d")
    new = complete_sessions(bars, today, have)
    OUT.mkdir(parents=True, exist_ok=True)
    for d, g in new.items():
        g = g.astype({k: "float32" for k in ("open", "high", "low", "close")}).astype({"volume": "int64", "symbol": "category"})
        tmp = OUT / f".{d}.tmp"
        g.to_parquet(tmp, compression="zstd", index=False); tmp.rename(OUT / f"{d}.parquet")
    served = {d for d in bars.ts.dt.strftime("%Y-%m-%d").unique() if d < today}
    print(f"new sessions {len(new)}: {sorted(new)}")
    print(f"incomplete, will retry: {sorted(served - have - set(new))} | failed requests {sum(e is not None for _, e in res)}/{len(jobs)}")
    status()
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["status"]:
        status()
    else:
        raise SystemExit(main())
