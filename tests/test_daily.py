"""Daily open-to-close simulator, on hand-computable bars."""
import numpy as np
import pandas as pd
import pytest

from tasi import daily, metrics
from tasi.market import tick

TZ = "Asia/Riyadh"


def bars(rows):
    """rows: (symbol, day, open, high, low, close[, px_scale])."""
    b = pd.DataFrame([dict(symbol=r[0], ts=pd.Timestamp(f"{r[1]} 10:00", tz=TZ), open=r[2], high=r[3], low=r[4], close=r[5],
                           volume=1e6, px_scale=r[6] if len(r) > 6 else 1.0) for r in rows]).astype({"open": float})
    b["sessions_listed"], b["days_since_ca"] = b.groupby("symbol").cumcount(), 9999
    return b.assign(session=b.ts.dt.normalize())


def sig(*rows):
    return pd.DataFrame([dict(symbol=s, ts=pd.Timestamp(f"{d} 10:00", tz=TZ), weight=w, score=1.0) for s, d, w in rows])


B = bars([("A", "2020-01-05", 100, 100, 100, 100), ("A", "2020-01-06", 110, 121, 99, 121),
          ("A", "2020-01-07", 121, 121, 121, 121), ("B", "2020-01-05", 20, 20, 20, 20), ("B", "2020-01-07", 20, 20, 18, 18)])


def test_buys_next_open_and_sells_same_close():
    r = daily.run(B, sig(("A", "2020-01-05", .5)))
    assert len(r.trades) == 1 and r.trades.entry_px[0] == 110 and r.trades.exit_px[0] == 121
    assert r.daily.ret.tolist() == pytest.approx([0, .05, 0])          # half the capital, +10%; idle days are zeros
    assert r.trades.shares[0] * 110 == pytest.approx(500_000)
    assert r.trades.pnl.sum() == pytest.approx(r.daily.equity.iloc[-1] - 1e6)
    assert r.daily.min_equity.iloc[1] == pytest.approx(1e6 * .95)      # low of 99 on half the capital


def test_halted_symbol_is_unfilled_and_last_signal_cannot_trade():
    r = daily.run(B, sig(("B", "2020-01-05", 1.0), ("A", "2020-01-07", 1.0)))
    assert len(r.trades) == 0 and r.unfilled == 1 and (r.daily.ret == 0).all()


def test_cost_is_ticks_of_the_raw_price_on_each_side():
    b = bars([("A", "2020-01-05", 10, 10, 10, 10, 4), ("A", "2020-01-06", 10, 11, 10, 11, 4)])   # raw 40 -> 44, tick 0.05
    r = daily.run(b, sig(("A", "2020-01-05", 1.0)), cost_ticks=1)
    assert r.trades.net_ret[0] == pytest.approx((44 - .05) / (40 + .05) - 1)
    assert metrics.break_even_bps(r.trades) == pytest.approx(1e4 * .1)


def test_tick_array_agrees_with_shared_table_and_covers_the_older_regime():
    p = np.array([5, 9.99, 10, 24.98, 25, 49.95, 50, 100, 300, 700.0])
    for day in ("2017-06-04", "2025-06-28", "2025-06-29", "2026-01-01"):
        assert daily.tick_array(p, [pd.Timestamp(day)] * len(p)).tolist() == [tick(x, pd.Timestamp(day)) for x in p]
    assert daily.tick_array([10, 25, 50], [pd.Timestamp("2016-01-01")] * 3).tolist() == [.05, .10, .25]


def test_no_leverage_and_purging():
    with pytest.raises(ValueError):
        daily.run(B, sig(("A", "2020-01-05", .6), ("B", "2020-01-05", .6)))
    later = pd.DatetimeIndex(["2020-01-06", "2020-01-07"], tz=TZ)
    r = daily.run(B, sig(("A", "2020-01-05", 1.0), ("A", "2020-01-06", 1.0)), sessions=later)
    assert r.trades.entry_ts.dt.day.tolist() == [7]                    # the signal of the 5th belongs to another part


def test_sizing_on_previous_close_never_exceeds_equity():
    r = daily.run(B, sig(("A", "2020-01-05", 1.0)), size_on="prev_close")
    assert r.daily.max_gross_frac.max() == pytest.approx(1.0)          # +10% gap would have cost 110%
    r = daily.run(B, sig(("A", "2020-01-05", .5)), size_on="prev_close")
    assert r.daily.max_gross_frac.max() == pytest.approx(.55)


def test_universe_and_top_k():
    days = pd.bdate_range("2020-01-01", periods=80)
    b = pd.concat([bars([(s, d.date(), 10, 10, 10, 10) for d in days]).assign(volume=v)
                   for s, v in (("A", 1e6), ("B", 2e6), ("C", 3e6))])
    b.loc[(b.symbol == "C"), "days_since_ca"] = 5
    p = daily.panel(b)
    u = daily.universe(p, top_n=1)
    assert not u.iloc[:60].any().any() and u.iloc[60:]["B"].all() and u.iloc[60:].sum(axis=1).eq(1).all()
    w = daily.top_k(p["volume"], daily.universe(p, top_n=3), k=5)
    assert w.iloc[-1].tolist() == [.2, .2, 0]
    assert set(daily.to_signals(w).symbol) == {"A", "B"}


def test_random_entry_test_separates_skill_from_luck():
    rng = np.random.default_rng(0)
    days = pd.bdate_range("2020-01-01", periods=200)
    b = pd.concat([bars([(f"S{i}", d.date(), 100, 110, 90, 100 * (1 + x)) for d, x in zip(days, rng.normal(0, .01, 200))])
                   for i in range(15)], ignore_index=True)
    p = daily.panel(b)
    u = daily.universe(p, 15)
    ahead = (p["close"] / p["open"]).shift(-1)
    for score, low, high in ((ahead, 0, .01), (p["close"], .02, 1)):
        t = daily.run(b, daily.to_signals(daily.top_k(score.fillna(0), u, 3))).trades
        for match in ("none", "session"):
            assert low <= daily.random_entry_test(t, b, u, match, n_sims=300)["p_value"] <= high
