import math

import numpy as np
import pandas as pd
import pytest
from helpers import at, flat, make_bars, make_signals, random_walk

from tasi.engine import Config, make_tick_fn, run

TICK = make_tick_fn([("2000-01-01", [(math.inf, 0.10)])])   # illustrative, not the Tadawul table
ONE = Config(initial_equity=10_000, max_positions=1)
T = ["10:00", "10:05", "10:10", "10:15"]


def one_trade(bars, signal, cfg=ONE):
    trades = run(bars, make_signals(signal), cfg).trades
    assert len(trades) == 1
    return trades.iloc[0]


# --- entry timing -----------------------------------------------------------------------------------

def test_fills_at_next_open_and_flattens_at_last_close():
    bars = make_bars([(T[0], 99, 99, 99, 99), (T[1], 100, 103, 98, 101), (T[2], 101, 106, 101, 105)])
    res = run(bars, make_signals(("A", at(T[0]))), ONE)
    t = res.trades.iloc[0]
    assert (t.entry_ts, t.entry_px, t.shares) == (at(T[1]), 100, 100)
    assert (t.exit_ts, t.exit_px, t.reason, t.bars_held) == (at(T[2]), 105, "eod", 2)
    assert t.pnl == t.gross_pnl == 500 and t.net_ret == pytest.approx(0.05)
    assert res.daily.equity.iloc[-1] == 10_500 and res.daily.ret.iloc[0] == pytest.approx(0.05)


def test_signal_on_last_bar_never_fills_next_session():
    bars = pd.concat([flat(T), flat(T, day="2025-01-06")])
    res = run(bars, make_signals(("A", at(T[3]))), ONE)
    assert res.trades.empty and list(res.orders.status) == ["no_next_bar"]
    assert list(res.daily.ret) == [0, 0]


def test_missing_next_bar_cancels_and_its_slot_is_not_handed_on():
    bars = pd.concat([flat([T[0], T[2], T[3]], symbol="A"), flat(T, symbol="B")])
    res = run(bars, make_signals(("A", at(T[0]), {"score": 2}), ("B", at(T[0]), {"score": 1})), ONE)
    assert dict(zip(res.orders.symbol, res.orders.status)) == {"A": "no_next_bar", "B": "no_slot"}


def test_market_wide_gap_cancels():
    res = run(flat([T[0], T[2]]), make_signals(("A", at(T[0]))), ONE)
    assert list(res.orders.status) == ["no_next_bar"]


# --- stops, targets, time exits ---------------------------------------------------------------------

@pytest.mark.parametrize("bar2, expected", [
    ((T[2], 100, 104, 97, 101), (98, "stop")),       # stop and target both touched: stop first
    ((T[2], 96, 99, 95, 97), (96, "stop")),          # gap through the stop: open, not stop
    ((T[2], 100, 103, 99, 100), (103, "target")),    # exact touch fills
    ((T[2], 105, 106, 104, 105), (103, "target")),   # gap above a resting limit: no price improvement
    ((T[2], 105, 106, 97, 105), (98, "stop")),       # ambiguous even though the open was above target
])
def test_stop_target_rules(bar2, expected):
    bars = make_bars([(T[0], 100, 100, 100, 100), (T[1], 100, 101, 99, 100), bar2, (T[3], 100, 100, 100, 100)])
    t = one_trade(bars, ("A", at(T[0]), {"stop": 98, "target": 103}))
    assert (t.exit_px, t.reason, t.exit_ts) == (*expected, at(T[2]))


@pytest.mark.parametrize("bar1, expected", [
    ((T[1], 100, 104, 97, 101), (98, "stop")),       # exits are live on the entry bar itself
    ((T[1], 97, 99, 96, 98), (97, "stop")),          # opened below the stop: bought and sold at the open
    ((T[1], 104, 105, 104, 104), (104, "target")),   # opened above the target: likewise
])
def test_entry_bar_exits(bar1, expected):
    bars = make_bars([(T[0], 100, 100, 100, 100), bar1, (T[2], 100, 100, 100, 100)])
    t = one_trade(bars, ("A", at(T[0]), {"stop": 98, "target": 103}))
    assert (t.exit_px, t.reason, t.exit_ts, t.bars_held) == (*expected, at(T[1]), 1)


def test_target_through_requires_trading_beyond_the_limit():
    cfg = Config(initial_equity=10_000, max_positions=1, tick_fn=TICK, target_through_ticks=1)
    bars = make_bars([(T[0], 100, 100, 100, 100), (T[1], 100, 103, 100, 100), (T[2], 100, 103.1, 100, 100)])
    t = one_trade(bars, ("A", at(T[0]), {"target": 103}), cfg)
    assert t.exit_ts == at(T[2]) and t.exit_px == pytest.approx(103)


def test_levels_round_against_the_trader():
    bars = make_bars([(T[0], 100, 100, 100, 100), (T[1], 100, 100, 98.06, 99), (T[2], 99, 99, 98, 98)])
    cfg = Config(initial_equity=10_000, max_positions=1, tick_fn=TICK)
    t = one_trade(bars, ("A", at(T[0]), {"stop": 98.07}), cfg)
    assert t.exit_px == pytest.approx(98.0) and t.exit_ts == at(T[2])


def test_max_bars_counts_the_entry_bar():
    bars = make_bars([(t, 100 + i, 100 + i, 100 + i, 100 + i) for i, t in enumerate(T)])
    t = one_trade(bars, ("A", at(T[0]), {"max_bars": 1}))
    assert (t.exit_ts, t.reason) == (at(T[1]), "time")
    t = one_trade(bars, ("A", at(T[0]), {"max_bars": 2}))
    assert (t.exit_ts, t.exit_px, t.reason) == (at(T[2]), 102, "time")


def test_time_exit_on_missing_bar_uses_next_printed_open():
    bars = pd.concat([make_bars([(T[0], 100, 100, 100, 100), (T[1], 100, 100, 100, 100), (T[3], 97, 99, 96, 98)]),
                      flat(T, symbol="B")])
    t = one_trade(bars, ("A", at(T[0]), {"max_bars": 2}))
    assert (t.exit_ts, t.exit_px, t.reason) == (at(T[3]), 97, "time")


# --- sessions ---------------------------------------------------------------------------------------

def test_symbol_that_stops_printing_keeps_its_cash_locked_until_session_end():
    bars = pd.concat([flat(T[:2], symbol="A"), flat(T, symbol="B")])
    res = run(bars, make_signals(("A", at(T[0])), ("B", at(T[1])), ("B", at(T[2]))), ONE)
    assert list(res.trades.symbol) == ["A"] and res.trades.reason[0] == "eod_stale"
    assert res.trades.exit_ts[0] == at(T[3])
    assert list(res.orders.status) == ["filled", "no_slot", "no_slot"]


def test_short_and_uneven_sessions():
    bars = pd.concat([flat(T[:2]), flat(T, day="2025-01-06"), flat(T[:1], day="2025-01-07")])
    res = run(bars, make_signals(("A", at(T[0])), ("A", at(T[0], "2025-01-06")), ("A", at(T[0], "2025-01-07"))), ONE)
    assert list(res.trades.exit_ts) == [at(T[1]), at(T[3], "2025-01-06")]
    assert len(res.daily) == 3


# --- portfolio --------------------------------------------------------------------------------------

def test_tie_break_is_score_then_symbol_and_input_order_is_irrelevant():
    bars = pd.concat([flat(T, symbol=s) for s in "DCBA"])
    sig = make_signals(*[(s, at(T[0]), {"score": 1.0 if s != "C" else 2.0}) for s in "DBCA"])
    cfg = Config(initial_equity=10_000, max_positions=2)
    a, b = run(bars, sig, cfg), run(bars.sample(frac=1, random_state=1), sig.iloc[::-1], cfg)
    assert set(a.trades.symbol) == {"A", "C"}
    pd.testing.assert_frame_equal(a.trades, b.trades)


def test_cash_from_an_exit_is_only_usable_at_the_next_bar():
    # A is stopped out during 10:10. B wants the 10:10 open (too early) and then the 10:15 open (fine).
    a = make_bars([(T[0], 100, 100, 100, 100), (T[1], 100, 100, 100, 100), (T[2], 95, 95, 95, 95), (T[3], 95, 95, 95, 95)])
    bars = pd.concat([a, flat(T, symbol="B", px=50.0)])
    res = run(bars, make_signals(("A", at(T[0]), {"stop": 98}), ("B", at(T[1])), ("B", at(T[2]))), ONE)
    assert list(res.orders.status) == ["filled", "no_slot", "filled"]
    assert list(res.trades.shares) == [100, 190]   # B is sized on the 9,500 left after A's loss


def test_size_is_fraction_of_current_equity_and_limited_by_cash():
    bars = pd.concat([flat(T, symbol=s) for s in "AB"])
    cfg = Config(initial_equity=10_000, max_positions=2, size_fraction=0.7)
    res = run(bars, make_signals(("A", at(T[0])), ("B", at(T[0]))), cfg)
    assert list(res.trades.sort_values("symbol").shares) == [70, 30]
    assert res.daily.max_gross_frac.iloc[0] == pytest.approx(1.0)


def test_no_pyramiding():
    res = run(flat(T), make_signals(("A", at(T[0])), ("A", at(T[1]))), Config(initial_equity=10_000, max_positions=2))
    assert list(res.orders.status) == ["filled", "held"]


def test_participation_uses_the_smaller_of_signal_and_fill_bar_volume():
    cfg = Config(initial_equity=10_000, max_positions=1, participation=0.1)
    for v0, v1, shares in [(500, 300, 30), (200, 900, 20)]:
        bars = make_bars([(T[0], 100, 100, 100, 100, v0), (T[1], 100, 100, 100, 100, v1), (T[2], 100, 100, 100, 100)])
        assert one_trade(bars, ("A", at(T[0])), cfg).shares == shares
    bars = make_bars([(T[0], 100, 100, 100, 100, 0), (T[1], 100, 100, 100, 100, 500)])
    assert list(run(bars, make_signals(("A", at(T[0]))), cfg).orders.status) == ["no_volume"]


@pytest.mark.parametrize("seed", range(5))
def test_fuzz_never_leveraged_never_overnight(seed):
    bars = random_walk(n_days=8, seed=seed)
    rng = np.random.default_rng(seed)
    bars = bars[rng.random(len(bars)) > 0.15]        # irregular: 15% of bars missing
    sig = bars.loc[rng.random(len(bars)) < 0.3, ["symbol", "ts", "close"]]
    sig = sig.assign(score=rng.normal(size=len(sig)), stop=sig.close - 0.05, target=sig.close + 0.08,
                     max_bars=rng.integers(1, 10, len(sig))).drop(columns="close")
    cfg = Config(initial_equity=50_000, max_positions=3, size_fraction=0.6, cost_ticks=0.5, cost_bps=2,
                 tick_fn=make_tick_fn([("2000-01-01", [(math.inf, 0.01)])]))
    res = run(bars, sig, cfg)
    t = res.trades
    assert len(t) > 100 and len(res.orders) == len(sig)
    assert (t.entry_ts.dt.normalize() == t.exit_ts.dt.normalize()).all()
    assert (t.entry_ts - t.signal_ts == pd.Timedelta("5min")).all()
    assert (res.daily.max_gross_frac <= 1).all()
    # Rebuild cash and position count from the trade list alone: entries precede exits within a bar.
    fee = cfg.cost_bps / 1e4
    flows = [(r.entry_ts, 0, -r.shares * r.entry_eff * (1 + fee), 1) for r in t.itertuples()]
    flows += [(r.exit_ts, 1, r.shares * r.exit_eff * (1 - fee), -1) for r in t.itertuples()]
    cash, n_open = cfg.initial_equity, 0
    for _, _, flow, dn in sorted(flows, key=lambda f: f[:2]):
        cash, n_open = cash + flow, n_open + dn
        assert cash >= -1e-6 and 0 <= n_open <= cfg.max_positions
    assert cash == pytest.approx(res.daily.equity.iloc[-1])
    assert t.pnl.sum() == pytest.approx(cash - cfg.initial_equity)


# --- costs ------------------------------------------------------------------------------------------

def test_cost_arithmetic():
    bars = make_bars([(T[0], 100, 100, 100, 100), (T[1], 100, 100, 100, 100), (T[2], 102, 102, 102, 102)])
    cfg = Config(initial_equity=10_000, max_positions=1, tick_fn=TICK, cost_ticks=0.5, cost_bps=10)
    t = one_trade(bars, ("A", at(T[0])), cfg)
    # buy 100.05, sell 101.95, 10 bps each way; 10,000 / (100.05 * 1.001) = 99.85 -> 99 shares
    assert (t.shares, t.entry_eff, t.exit_eff) == (99, pytest.approx(100.05), pytest.approx(101.95))
    fees = 99 * (100.05 + 101.95) * 0.001
    assert t.gross_pnl == pytest.approx(198)
    assert t.cost == pytest.approx(99 * 0.10 + fees)
    assert t.pnl == pytest.approx(198 - 99 * 0.10 - fees)


def test_tick_table_is_date_and_price_aware():
    f = make_tick_fn([("2025-01-06", [(10, 0.02), (math.inf, 0.05)]), ("2020-01-01", [(math.inf, 0.5)])])
    assert f(9.99, at("10:00", "2025-01-05")) == 0.5
    assert (f(9.99, at("10:00", "2025-01-06")), f(10.0, at("10:00", "2025-01-06"))) == (0.02, 0.05)
    with pytest.raises(ValueError):
        f(5, at("10:00", "2019-12-31"))


def test_px_scale_looks_up_tick_on_the_raw_price():
    tick = make_tick_fn([("2000-01-01", [(100, 0.05), (math.inf, 0.20)])])
    bars = flat(T, px=60.0).assign(px_scale=2.0)      # traded at 120 raw, later split 2:1
    t = one_trade(bars, ("A", at(T[0])), Config(initial_equity=10_000, max_positions=1, tick_fn=tick, cost_ticks=1))
    assert t.entry_eff == pytest.approx(60.10)


# --- input validation -------------------------------------------------------------------------------

def test_bad_inputs_are_rejected():
    good, sig = flat(T), make_signals(("A", at(T[0])))
    bad = [good.assign(ts=good.ts.dt.tz_localize(None)), good.assign(ts=good.ts.dt.tz_convert("UTC")),
           pd.concat([good, good]), good.assign(high=99.0), good.assign(open=np.nan),
           pd.concat([good, flat(["10:17"])])]
    for bars in bad:
        with pytest.raises(ValueError):
            run(bars, sig, ONE)
    for s in [make_signals(("A", at("11:00"))), pd.concat([sig, sig]), sig.assign(stop=5.0, target=4.0),
              sig.assign(max_bars=0)]:
        with pytest.raises(ValueError):
            run(good, s, ONE)
    with pytest.raises(ValueError):
        Config(cost_ticks=1)


def test_no_signals():
    res = run(flat(T), make_signals(("A", at(T[0]))).iloc[:0], ONE)
    assert res.trades.empty and res.daily.equity.iloc[0] == 10_000


# --- no spurious edge -------------------------------------------------------------------------------

def test_random_walk_has_no_edge_at_zero_cost_but_an_oracle_does():
    tick = make_tick_fn([("2000-01-01", [(math.inf, 0.01)])])
    cfg = Config(max_positions=6, tick_fn=tick)
    rets, oracle = [], []
    for seed in range(8):
        bars = random_walk(n_days=30, seed=seed)
        prev = bars.groupby(["symbol", bars.ts.dt.normalize()])["close"].shift(1)
        sig = bars[bars.close > prev][["symbol", "ts", "close"]]        # momentum
        sig = sig.assign(stop=sig.close - 0.10, target=sig.close + 0.15, max_bars=8)
        rets.append(run(bars, sig, cfg).trades)
        following = bars.groupby("symbol")["close"].shift(-1)
        peek = bars[following > bars.close + 0.02][["symbol", "ts"]].assign(max_bars=1)
        oracle.append(run(bars, peek, cfg).trades)
    r, o = pd.concat(rets).gross_ret, pd.concat(oracle).gross_ret
    assert len(r) > 5_000
    assert abs(r.mean() / r.std() * math.sqrt(len(r))) < 3
    assert o.mean() / o.std() * math.sqrt(len(o)) > 20
