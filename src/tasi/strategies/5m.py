"""5-minute tier: seven simple long-only rule families on one causal feature set (exploratory evidence only).

Load with importlib.import_module("tasi.strategies.5m"). `signals(bars)` runs the frozen PARAMS.
Everything is computed on a (session, slot, symbol) cube; slot 0 is the 10:00 bar, whose volume is never used.
Session-level statistics (universe, volatility, normal volume) use sessions strictly before the traded one.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from tasi.engine import Config, Result, run
from tasi.market import tick

BAR, SLOTS = "5min", 60
LOOK, MIN_SESSIONS = 20, 5     # 60 listed sessions, as the brief asks, do not exist in this tier
PARAMS = dict(family="reversion", top=30, z=2.0, hold=12, exit_vwap=False)   # frozen; see reports/5m_report.md: no edge
PORTFOLIO = dict(max_positions=5, initial_equity=100_000.0, target_through_ticks=1.0)


def _trail(x: np.ndarray, how: str) -> np.ndarray:
    """Trailing statistic over up to LOOK earlier sessions (axis 0), excluding the current one."""
    flat = pd.DataFrame(x.reshape(len(x), -1)).rolling(LOOK, min_periods=MIN_SESSIONS)
    return np.array(getattr(flat, how)().shift(1)).reshape(x.shape)


def features(bars: pd.DataFrame) -> dict:
    sess = pd.DatetimeIndex(np.sort(bars["session"].unique()))
    syms = np.sort(bars["symbol"].unique())
    i, k = sess.get_indexer(bars["session"]), np.searchsorted(syms, bars["symbol"])
    j = ((bars["ts"] - bars["session"]) / pd.Timedelta(BAR)).to_numpy().astype(int) - 120

    def cube(name):
        a = np.full((len(sess), SLOTS, len(syms)), np.nan)
        a[i, j, k] = bars[name].to_numpy(float)
        return a

    O, H, L, C, V, ca = (cube(n) for n in ["open", "high", "low", "close", "volume", "days_since_ca"])
    V[:, 0] = np.nan
    r1 = np.full_like(C, np.nan)
    r1[:, 1:] = C[:, 1:] / C[:, :-1] - 1
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        value = np.nansum(C * V, axis=1)
        liquid = _trail(np.where(np.isfinite(C).any(axis=1), value, np.nan), "median")
        ca_prev = np.vstack([np.full((1, len(syms)), np.nan), np.nanmax(ca, axis=1)[:-1]])
        liquid[~(ca_prev >= LOOK)] = np.nan
        rank = pd.DataFrame(liquid).rank(axis=1, ascending=False).to_numpy()
        sigma = np.sqrt(_trail(np.nanmean(r1[:, 6:] ** 2, axis=1), "mean"))
        # normal volume = the stock's usual session volume x the market's usual share of volume in that slot
        total = np.nansum(V, axis=1)
        share = np.nanmean(np.nan_to_num(V) / np.where(total > 0, total, np.nan)[:, None, :], axis=2)
        normal = _trail(np.where(total > 0, total, np.nan), "median")[:, None, :] * _trail(share, "mean")[:, :, None]
        relv = V / np.where(normal > 0, normal, np.nan)
        v0 = np.nan_to_num(V)
        vwap = np.cumsum(np.nan_to_num((H + L + C) / 3) * v0, axis=1) / np.cumsum(v0, axis=1)
    lastc = pd.DataFrame(C.reshape(-1, len(syms))).groupby(np.repeat(np.arange(len(sess)), SLOTS)).ffill()
    lastc = lastc.to_numpy().reshape(C.shape)
    prev_close = np.vstack([np.full((1, len(syms)), np.nan), lastc[:-1, -1]])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        max_ret = _trail(lastc[:, -1] / prev_close - 1, "max")
    return dict(max_ret=max_ret, sess=sess, syms=syms, O=O, H=H, L=L, C=C, V=V, r1=r1, rank=rank, sigma=sigma[:, None, :], relv=relv,
                vwap=vwap, prev_close=prev_close)


def _lag(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full_like(x, np.nan)
    out[:, n:] = x[:, :-n]
    return out


def _market(x: np.ndarray, member: np.ndarray) -> np.ndarray:
    """Equal-weight mean across the day's universe at each time."""
    ok = member & np.isfinite(x)
    n = ok.sum(axis=2, keepdims=True)
    return np.where(n > 0, np.where(ok, x, 0).sum(axis=2, keepdims=True) / np.maximum(n, 1), np.nan)


def rule(bars: pd.DataFrame, family: str, top: int = 30, hold: int | None = 12, delay: int = 0,
         first: int = 6, last: int = 53, stop_sigma: float = 6.0, take: float | None = None, lottery: float = 1.0,
         f: dict | None = None, **p) -> pd.DataFrame:
    """Signals of one family. Window [first, last] is in slots; `delay` postpones the order by whole bars.
    `take`: profit target in 5-minute sigmas. `lottery` < 1: drop names above that quantile of trailing MAX return."""
    f = f or features(bars)
    O, H, L, C, r1, sig, relv, vwap = (f[n] for n in ["O", "H", "L", "C", "r1", "sigma", "relv", "vwap"])
    member = np.broadcast_to((f["rank"] <= top)[:, None, :], C.shape)
    slot = np.arange(SLOTS)[None, :, None]
    if lottery < 1:
        mx = np.where(member[:, 0], f["max_ret"], np.nan)
        member = member & (pd.DataFrame(mx).rank(axis=1, pct=True).to_numpy() <= lottery)[:, None, :]
    stop, target, once = C * (1 - stop_sigma * sig), C * (1 + (take if take else np.nan) * sig), False
    with np.errstate(all="ignore"):
        if family == "orb":                       # first close above the opening range, on volume
            n = p.get("rng", 6)
            hi, lo = H[:, :n].max(axis=1, keepdims=True), L[:, :n].min(axis=1, keepdims=True)
            on, score, once = (C > hi) & (relv > p.get("relv", 1.5)) & (slot >= n), relv, True
            stop = np.broadcast_to((hi + lo) / 2, C.shape)
        elif family == "pullback":                # was stretched above VWAP, dips to it and closes up
            z = (C / vwap - 1) / sig
            was = np.fmax.reduce([_lag(z, m) for m in range(1, 7)])
            on = (was > 2) & (L <= vwap * (1 + .25 * sig)) & (C > vwap) & (C > O)
            score = was
            if p.get("market_up"):
                on &= _market(C / O[:, :1] - 1, member) > 0
        elif family == "reversion":               # stretched below VWAP, target VWAP
            dev = C / vwap - 1
            if p.get("relative"):
                dev = dev - _market(dev, member)
            z = dev / (sig * np.sqrt(np.maximum(slot, 1)))
            on, score = (z < -p.get("z", 1.5)) & (C < vwap), -z
            target = vwap if p.get("exit_vwap", True) else target
        elif family == "upvol":                   # abnormal buying volume continues
            on, score = (r1 > p.get("z", 2.0) * sig) & (relv > p.get("relv", 3.0)), relv
        elif family == "fade":                    # abnormal high-volume 15-minute sell-off reverts
            r3 = C / _lag(C, 3) - 1
            if p.get("relative"):
                r3 = r3 - _market(r3, member)
            z, rv = r3 / (sig * np.sqrt(3)), (relv + _lag(relv, 1) + _lag(relv, 2)) / 3
            on, score = (z < -p.get("z", 2.0)) & (rv > p.get("relv", 2.0)), -z
        elif family == "relmom":                  # strongest names versus the market since the open
            x = C / O[:, :1] - 1
            score = p.get("sign", 1) * (x - _market(x, member)) / sig   # sign=-1 buys the weakest names
            on = (slot == p.get("at", 11)) & (score > 0)
        elif family == "last":                    # morning return predicts the last half hour
            base = f["prev_close"][:, None, :]
            am = C[:, 5:6] / base - 1 if p.get("use", "am") == "am" else C / O[:, :1] - 1
            score = np.broadcast_to(p.get("sign", 1) * am / sig, C.shape)
            on = (slot == p.get("at", 53)) & (score > 0)
            if p.get("market_up"):
                on &= _market(np.broadcast_to(am, C.shape), member) > 0
            if p.get("relv"):
                v = np.nancumsum(relv, axis=1) / np.maximum(slot, 1)
                on &= v > p["relv"]
        else:
            raise ValueError(family)
        on = on & member & (slot >= first) & (slot <= last) & np.isfinite(score) & np.isfinite(sig) & np.isfinite(C)
        on &= np.nan_to_num(f["V"]) > 0
        if once:
            on &= np.cumsum(on, axis=1) == 1
        on &= ~(stop >= C)
    s, j, k = np.nonzero(on)
    out = pd.DataFrame({"symbol": f["syms"][k], "session": s, "slot": j + delay, "score": score[s, j, k],
                        "stop": stop[s, j, k], "target": target[s, j, k],
                        "max_bars": float(hold) if hold else np.nan})
    out = out[out["slot"] < SLOTS - 1]
    alive = np.isfinite(C[out["session"], out["slot"], np.searchsorted(f["syms"], out["symbol"])])
    out = out[alive].reset_index(drop=True)
    out.insert(1, "ts", f["sess"][out["session"]] + pd.to_timedelta(600 + 5 * out["slot"], unit="min"))
    return out.drop(columns=["session", "slot"])


def signals(bars: pd.DataFrame) -> pd.DataFrame:
    return rule(bars, **PARAMS)


def simulate(bars: pd.DataFrame, sig: pd.DataFrame, cost_ticks: float, **kw) -> Result:
    # the most complete symbol is always kept, so that days without a trade still count as zero return
    keep = bars["symbol"].isin([*sig["symbol"].unique(), bars["symbol"].value_counts().index[0]])
    return run(bars[keep], sig, Config(bar=BAR, tick_fn=tick, cost_ticks=cost_ticks, **{**PORTFOLIO, **kw}))


def backtest(bars: pd.DataFrame, cost_ticks: float = 0.5, start=None) -> Result:
    """Signals use all of `bars`; trading starts at `start` (default: first session with a universe)."""
    start = pd.Timestamp(start) if start is not None else np.sort(bars["session"].unique())[MIN_SESSIONS]
    sig = signals(bars)
    return simulate(bars[bars["session"] >= start], sig[sig["ts"] >= start], cost_ticks)
