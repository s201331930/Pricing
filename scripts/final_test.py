"""One-shot evaluation of the frozen daily candidate under the pre-registered rules (docs/CHARTER.md v4).
Usage: final_test.py validate   (rehearsal)   |   final_test.py test   (opens the sealed period; logged)
"""
import importlib, sys
import numpy as np, pandas as pd
from tasi import daily, metrics as M
from tasi.splits import chronological_split

PART = sys.argv[1]
N_TRIALS = 153                      # every configuration tried in the project: 43 + 56 + 54
EQ0, AUCTION, SHARE = 250_000.0, .02, .10
strat = importlib.import_module("tasi.strategies.1d")

bars = pd.read_parquet("data/clean/1d.parquet")
if PART == "test":
    bars = pd.concat([bars, pd.read_parquet("data/sealed/1d.parquet")], ignore_index=True)
    sess = chronological_split(bars.ts).sessions("test", unlock_test=True, who="Mr. T", reason="final one-shot evaluation")
else:
    sess = bars[bars.part == PART].session.unique()
sess = pd.DatetimeIndex(sess).sort_values()
bars = bars.sort_values(["symbol", "ts"]).reset_index(drop=True)
p = daily.panel(bars)
O, C, S = p["open"], p["close"], p["px_scale"]
days = O.index
in_part = days.normalize().isin(sess.normalize())
sig = strat.signals(bars)
nxt = pd.Series(days[1:], days[:-1])
t = sig.assign(entry=sig.ts.map(nxt)).dropna(subset=["entry"])
ok = pd.Series(in_part, days)
t = t[t.ts.map(ok) & t.entry.map(ok)].copy()
look = lambda f, d: f.stack(future_stack=True).reindex(pd.MultiIndex.from_arrays([d, t.symbol])).to_numpy()
t["pc"], t["o"], t["c"] = look(C, t.ts), look(O, t.entry), look(C, t.entry)
t["adv"] = look((C * p["volume"]).fillna(0).rolling(20).median(), t.ts)
sc = look(S, t.entry)
t["tick_o"] = daily.tick_array(t.o * sc, t.entry) / (t.o * sc)
t["tick_c"] = daily.tick_array(t.c * sc, t.entry) / (t.c * sc)
orders = len(t); t = t.dropna(subset=["o", "c"])          # no opening print: stays in cash


def simulate(t, ticks=0., floor=0., slip=0., cap=False, entry=None):
    """Orders sized on the previous close; floor and slip are fractions (slip: extra on entry only)."""
    e = (t.o if entry is None else entry) * (1 + np.maximum(ticks * t.tick_o, floor) + slip)
    x = t.c * (1 - np.maximum(ticks * t.tick_c, floor))
    net = x / e - 1
    eq, out, wts = EQ0, {}, {}
    for d, g in t.assign(e=e, net=net).groupby("entry"):
        notional = g.weight * eq
        if cap:
            notional = np.minimum(notional, SHARE * AUCTION * g.adv)
        spent = notional * g.e / g.pc
        spent *= min(1., eq / spent.sum())
        pnl = (spent * g.net).sum()
        out[d], wts[d] = pnl / eq, spent.sum() / eq
        eq += pnl
    idx = days[in_part]
    r = pd.Series(out).reindex(idx, fill_value=0.)
    return r, net, pd.Series(wts).reindex(idx, fill_value=0.).mean()


def row(name, r, net=None, expo=np.nan):
    m = M.monthly_returns(r); lo, hi = np.ravel(M.bootstrap_monthly_ci(r))[-2:] if not isinstance(M.bootstrap_monthly_ci(r), dict) else (np.nan, np.nan)
    eq = (1 + r).cumprod()
    return dict(case=name, monthly=100 * m.mean(), ci_lo=100 * lo, ci_hi=100 * hi, sharpe=M.sharpe(r),
                maxdd=100 * (1 - eq / eq.cummax().clip(lower=1)).max(), total=100 * (eq.iloc[-1] - 1), months_ge2=100 * (m >= .02).mean(),
                bps=np.nan if net is None else 1e4 * net.mean(), hit=np.nan if net is None else 100 * (net > 0).mean(), expo=100 * expo)


GATE = dict(ticks=.5, floor=6e-4, cap=True)
cases = {"zero cost": {}, "half tick": dict(ticks=.5), "one tick": dict(ticks=1.), "GATE": GATE,
         "GATE +10bps entry": GATE | dict(slip=1e-3), "GATE +15bps entry": GATE | dict(slip=1.5e-3)}
res, series = [], {}
for k, kw in cases.items():
    r, net, ex = simulate(t, **kw); series[k] = r; res.append(row(k, r, net, ex))
uni = daily.universe(p, 100).shift().fillna(False).astype(bool)
res.append(row("universe open->close", (C / O - 1).where(uni).mean(axis=1)[in_part].fillna(0)))
res.append(row("universe buy&hold (close->close)", (C / C.ffill().shift() - 1).where(lambda x: x.abs() < .105).where(uni).mean(axis=1)[in_part].fillna(0)))
print(pd.DataFrame(res).round(2).to_string(index=False))

g, net, _ = simulate(t, **GATE)
print(f"\norders {orders} trades {len(t)} sessions {in_part.sum()} traded days {t.entry.nunique()}")
dsr1 = M.deflated_sharpe(g, N_TRIALS, 1 / len(g))
n, v = __import__("tasi.trials", fromlist=["x"]).trial_stats("reports/trials_1d.csv")
print(f"DSR gate (N={N_TRIALS}, var 1/T): {dsr1:.3f} | charter v1 formula (N={n}): {M.deflated_sharpe(g, n, v):.3f}")
# random names, same days, same count: does stock selection add value?
oc = (C / O - 1); rng = np.random.default_rng(0); own = (t.c / t.o - 1).mean()
pool = {d: oc.loc[d].where(uni.loc[d]).dropna().to_numpy() for d in t.entry.unique()}
cnt = t.groupby("entry").size()
sims = np.array([np.concatenate([rng.choice(pool[d], min(k, len(pool[d])), replace=False) for d, k in cnt.items()]).mean() for _ in range(500)])
allpool = np.concatenate([oc.loc[d].where(uni.loc[d]).dropna().to_numpy() for d in days[in_part]])
sims2 = np.array([rng.choice(allpool, len(t)).mean() for _ in range(2000)])
print(f"gross bps/trade {1e4*own:.1f} | random same days {1e4*sims.mean():.1f} p={(1+(sims>=own).sum())/501:.4f} | random any day {1e4*sims2.mean():.1f} p={(1+(sims2>=own).sum())/2001:.4f}")
pnl = net * t.weight
print(f"concentration of net profit: top stock {pnl.groupby(t.symbol).sum().max()/pnl.sum():.2f}, top month {pnl.groupby(t.entry.dt.strftime('%Y-%m')).sum().max()/pnl.sum():.2f}")
yr = pd.DataFrame({k: M.monthly_returns(s).pipe(lambda m: m.groupby(m.index.year).mean()) * 100 for k, s in series.items()})
print("\nmean monthly % by year\n", yr.round(2).to_string())
if PART == "test":     # non-gating: what an intraday trader who misses the auction would have got (hourly data, 2024+)
    h = pd.concat([pd.read_parquet(f"data/{x}/1h.parquet") for x in ("clean", "sealed")])
    h["d"] = h.session.dt.tz_localize(None).dt.normalize(); h = h.set_index(["symbol", "d"])
    key = pd.MultiIndex.from_arrays([t.symbol, t.entry.dt.tz_localize(None).dt.normalize()])
    b10, b11 = h[h.ts.dt.hour == 10], h[h.ts.dt.hour == 11]
    f = pd.DataFrame({"o": b10.open.reindex(key).to_numpy(), "mid": ((b10.high + b10.low) / 2).reindex(key).to_numpy(),
                      "o11": b11.open.reindex(key).to_numpy(), "c": h[h.ts.dt.hour == 14].close.reindex(key).to_numpy()}, index=t.index).dropna()
    print("\nhourly-data cross-check, gross bps/trade to the 15:00 price, n =", len(f))
    print({k: round(1e4 * (f.c / f[k] - 1).mean(), 1) for k in ("o", "mid", "o11")})
pd.DataFrame(series).to_csv(f"reports/final_{PART}_daily_returns.csv")
