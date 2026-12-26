"""Download Saudi Main Market bars from Yahoo's public chart endpoint (one host only).

Prices are stored exactly as served. The raw JSON is not adjusted here: Yahoo intraday bars are
split-adjusted but not dividend-adjusted; splits and dividends are saved separately for the QA stage.
"""
from __future__ import annotations
import argparse, json, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd

HOST = "https://query2.finance.yahoo.com/v8/finance/chart/"
TZ = "Asia/Riyadh"
# Candidate codes. Codes Yahoo does not serve are recorded as failures, never silently dropped.
CODES = """1010 1020 1030 1050 1060 1080 1111 1120 1140 1150 1180 1182 1183 1201 1202 1210 1211 1212 1213 1214
1301 1302 1303 1304 1320 1321 1322 1323 1810 1820 1830 1831 1832 1833 1834 1835 2001 2010 2020 2030 2040 2050 2060
2070 2080 2081 2082 2083 2084 2090 2100 2110 2120 2130 2140 2150 2160 2170 2180 2190 2200 2210 2220 2222 2223 2230
2240 2250 2270 2280 2281 2282 2283 2284 2285 2286 2287 2290 2300 2310 2320 2330 2340 2350 2360 2370 2380 2381 2382
3002 3003 3004 3005 3007 3008 3010 3020 3030 3040 3050 3060 3080 3090 3091 3092 4001 4002 4003 4004 4005 4006 4007
4008 4009 4010 4011 4012 4013 4014 4015 4016 4017 4020 4030 4031 4040 4050 4051 4061 4070 4071 4072 4080 4081 4082
4083 4090 4100 4110 4130 4140 4141 4142 4143 4144 4145 4150 4160 4161 4162 4163 4164 4165 4170 4180 4190 4191 4192
4200 4210 4220 4230 4240 4250 4260 4261 4262 4263 4264 4270 4280 4290 4291 4292 4300 4310 4320 4321 4322 4323 5110
6001 6002 6004 6010 6012 6013 6014 6015 6016 6020 6040 6050 6060 6070 6090 7010 7020 7030 7040 7200 7201 7202 7203
7204 7211 8010 8012 8020 8030 8040 8050 8060 8070 8100 8120 8150 8160 8170 8180 8190 8200 8210 8230 8240 8250 8260
8270 8280 8300 8310 8311 8313""".split()
QUERY = {"1h": "interval=1h&range=730d", "5m": "interval=5m&range=60d", # range=max silently returns MONTHLY bars, so daily needs explicit dates (2010-01-01 onward)
         "1d": f"interval=1d&period1=1262304000&period2={int(time.time())}"}
# 1-minute bars: at most 7 days per request, about 29 days back
_NOW = int(time.time())
CHUNKS_1M = [f"interval=1m&period1={_NOW - (k + 1) * 6 * 86400}&period2={_NOW - k * 6 * 86400}" for k in range(4)]


def parse(payload: dict, symbol: str):
    """Return (bars, events). Bars keep nulls out but never fill or repair anything."""
    r = payload["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    ts = r.get("timestamp") or []
    df = pd.DataFrame({k: q.get(k, []) for k in ("open", "high", "low", "close", "volume")})
    df.insert(0, "ts", pd.to_datetime(ts, unit="s", utc=True).tz_convert(TZ))
    df.insert(0, "symbol", symbol)
    ev = [{"symbol": symbol, "kind": kind, "ts": pd.Timestamp(e["date"], unit="s", tz="UTC").tz_convert(TZ),
           "value": e["amount"] if kind == "dividends" else e["numerator"] / e["denominator"]}
          for kind in ("dividends", "splits") for e in (r.get("events", {}).get(kind) or {}).values()]
    return df.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True), ev


def fetch(symbol: str, query: str, tries: int = 4) -> dict:
    url = f"{HOST}{symbol}?{query}&events=div%2Csplits&includePrePost=false"
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            return json.load(urllib.request.urlopen(req, timeout=30))
        except urllib.error.HTTPError as e:
            if e.code in (400, 404, 422) or i == tries - 1:
                raise
        except OSError:
            if i == tries - 1:
                raise
        time.sleep(2 ** (i + 1))


def run(kind: str, out: Path, workers: int = 4):
    def one(sym):
        try:
            parts = [parse(fetch(sym, q), sym) for q in (CHUNKS_1M if kind == "1m" else [QUERY[kind]])]
            bars = pd.concat([p[0] for p in parts]).drop_duplicates(["symbol", "ts"]).sort_values("ts")
            return sym, bars, [e for p in parts for e in p[1]], None
        except Exception as e:  # recorded in the failures file
            return sym, None, [], f"{type(e).__name__}: {e}"
    with ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(one, [c + ".SR" for c in CODES] + ["^TASI.SR"]))
    out.mkdir(parents=True, exist_ok=True)
    ok = [r[1] for r in res if r[1] is not None and len(r[1])]
    if not ok:
        raise SystemExit(f"{kind}: nothing downloaded; first error: {res[0][3]}")
    bars = pd.concat(ok, ignore_index=True)
    bars.to_parquet(out / f"bars_{kind}.parquet")
    pd.DataFrame([e for r in res for e in r[2]]).to_csv(out / f"events_{kind}.csv", index=False)
    pd.DataFrame([(r[0], r[3] or "empty") for r in res if r[1] is None or not len(r[1])],
                 columns=["symbol", "error"]).to_csv(out / f"failures_{kind}.csv", index=False)
    print(kind, len(ok), "symbols", len(bars), "bars", bars.ts.min(), "->", bars.ts.max(), "| failed", len(res) - len(ok))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("kind", choices=[*QUERY, "1m"])
    a.add_argument("--out", type=Path, default=Path("data/raw"))
    x = a.parse_args()
    run(x.kind, x.out)
