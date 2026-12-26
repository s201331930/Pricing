import math

import numpy as np
import pandas as pd
import pytest
from helpers import TZ, at, make_bars, random_walk
from scipy import stats

from tasi import metrics as m
from tasi.engine import Config, run


def daily(values, start="2025-01-30"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), tz=TZ))


def trades(**cols):
    return pd.DataFrame(cols)


def test_monthly_returns_compound_by_calendar_month():
    r = m.monthly_returns(daily([0.10, 0.10, -0.50]))       # 30 Jan, 31 Jan, 1 Feb
    assert list(r.index.astype(str)) == ["2025-01", "2025-02"]
    assert r.to_numpy() == pytest.approx([0.21, -0.50])
    assert m.monthly_equivalent([0.01] * 5) == pytest.approx(1.01**21 - 1)


def test_sharpe_and_drawdown():
    assert m.sharpe([0.01, 0.03], None) == pytest.approx(0.02 / (0.02 / math.sqrt(2)))
    assert m.sharpe([0.01, 0.03]) == pytest.approx(math.sqrt(2 * 250))
    assert math.isnan(m.sharpe([0.01, 0.01, 0.01]))
    assert m.max_drawdown([110, 88, 120], 100) == pytest.approx(0.2)
    assert m.max_drawdown([90, 100], 100) == pytest.approx(0.1)           # initial equity is a peak
    assert m.max_drawdown([110, 105], 100, low=[99, 55]) == pytest.approx(0.5)
    assert m.max_drawdown([101, 102], 100) == 0


def test_trade_statistics():
    t = trades(symbol=["A", "A", "B", "C"], pnl=[60.0, -20.0, 30.0, 30.0], gross_pnl=[70.0, -10.0, 20.0, 20.0],
               entry_px=[10.0] * 4, shares=[1000] * 4,
               entry_ts=[at("10:00", d) for d in ["2025-01-05", "2025-01-06", "2025-02-03", "2025-02-04"]])
    assert m.hit_rate(t) == 0.75
    assert m.profit_factor(t) == pytest.approx(6.0)
    assert m.break_even_bps(t) == pytest.approx(1e4 * 100 / 40_000)
    assert m.concentration(t) == pytest.approx({"stock": 0.4, "month": 0.6})
    assert math.isnan(m.concentration(t.assign(pnl=-1.0))["stock"])
    assert m.profit_factor(t.assign(pnl=1.0)) == math.inf


def test_break_even_cost_really_breaks_even():
    bars = make_bars([("10:00", 100, 100, 100, 100), ("10:05", 100, 100, 100, 100), ("10:10", 101, 101, 101, 101)])
    sig = pd.DataFrame({"symbol": ["A"], "ts": [at("10:00")]})
    bps = m.break_even_bps(run(bars, sig, Config(max_positions=1)).trades)
    assert bps == pytest.approx(100)
    net = run(bars, sig, Config(max_positions=1, cost_bps=bps / 2)).trades.net_ret[0]
    assert abs(net) < 1e-4     # second order: the exit leg is charged on a slightly larger notional


def test_dsr_reproduces_bailey_lopez_de_prado_example():
    # Paper's numerical example: annual SR 2.5, 1250 days, skew -3, kurtosis 10, annual trial variance 1/2.
    sr0 = m.expected_max_sharpe(100, 0.5 / 250)
    assert sr0 == pytest.approx(0.1132, abs=1e-4)
    assert m.psr_from_moments(2.5 / math.sqrt(250), 1250, -3, 10, sr0) == pytest.approx(0.9004, abs=1e-4)
    assert m.expected_max_sharpe(1, 0.1) == 0


def test_psr_normal_case_and_kurtosis_convention():
    assert m.psr_from_moments(0.1, 101, 0, 3) == pytest.approx(stats.norm.cdf(1 / math.sqrt(1.005)))
    r = np.random.default_rng(0).normal(0.001, 0.01, 50_000)
    assert m.probabilistic_sharpe(r, m.sharpe(r, None)) == pytest.approx(0.5)
    assert m.deflated_sharpe(r[:200], 50, 0.01) < m.probabilistic_sharpe(r[:200])


def test_bootstrap_ci():
    assert m.bootstrap_monthly_ci([0.001] * 30) == pytest.approx([1.001**21 - 1] * 2)
    r = np.random.default_rng(1).normal(0.001, 0.01, 500)
    lo, hi = m.bootstrap_monthly_ci(r, seed=3)
    assert lo < m.monthly_equivalent(r) < hi
    assert (hi - lo) == pytest.approx(2 * 1.96 * 21 * 0.01 / math.sqrt(500), rel=0.2)
    assert (lo, hi) == m.bootstrap_monthly_ci(r, seed=3)
    # Positively autocorrelated days need a wider interval; blocks must show that.
    ar = np.repeat(r[:100], 5)
    width = lambda b: np.subtract(*m.bootstrap_monthly_ci(ar, block=b)[::-1])
    assert width(10) > 1.5 * width(1)


def test_random_entry_null_is_hand_checkable():
    # One stock, four bars, one-bar holds. The first bar is not eligible, leaving returns 0%, 1%, 2%.
    bars = make_bars([("10:00", 100, 150, 100, 150), ("10:05", 100, 100, 100, 100), ("10:10", 100, 101, 100, 101),
                      ("10:15", 100, 102, 100, 102)])
    t = trades(symbol=["A"], session=[at("00:00")], entry_ts=[at("10:15")], bars_held=[1], gross_ret=[0.02])
    for match in ["none", "session", "symbol"]:
        out = m.random_entry_test(t, bars, match=match, n_sims=20_000)
        assert set(np.round(out["null"], 6)) == {0.0, 0.01, 0.02}
        assert out["p_value"] == pytest.approx(1 / 3, abs=0.02)


def test_random_entry_p_value_is_calibrated_and_has_power():
    bars = random_walk(n_days=10, seed=5)
    rng, ps = np.random.default_rng(0), []
    for _ in range(60):
        sig = bars.iloc[rng.choice(len(bars), 150, replace=False)][["symbol", "ts"]].assign(max_bars=3)
        ps.append(m.random_entry_test(run(bars, sig).trades, bars, n_sims=300)["p_value"])
    assert 0.35 < np.mean(ps) < 0.65
    peek = bars.groupby("symbol")["close"].shift(-1) > bars.close + 0.03
    t = run(bars, bars[peek][["symbol", "ts"]].assign(max_bars=1)).trades
    assert m.random_entry_test(t, bars, n_sims=500)["p_value"] < 0.01


def test_summary_runs_on_engine_output():
    bars = random_walk(n_days=30)
    res = run(bars, bars.iloc[::7][["symbol", "ts"]].assign(max_bars=2))
    s = m.summary(res.trades, res.daily, n_trials=10, var_sr=0.01)
    assert s["n_trades"] == len(res.trades) and s["n_sessions"] == 30
    assert s["monthly_equivalent"] == pytest.approx((res.daily.equity.iloc[-1] / 1e6) ** (21 / 30) - 1)
    assert 0 <= s["dsr"] <= s["psr"] <= 1
