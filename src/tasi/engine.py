"""Event-ordered, long-only, intraday portfolio simulator.

Time model. A bar is stamped with its START. A signal stamped `ts` is known at that bar's close,
i.e. at `ts + bar`, and can only fill at the open of the bar starting exactly then, in the same
session. If the symbol prints no such bar the order is cancelled.

Order of events at each grid time t (this is what makes cash reuse causal):
  1. entries at the open of t, using cash and slots left by exits in bars BEFORE t;
  2. exits inside bar t (their cash is first usable at the next bar);
  3. mark to the close of t. After the session's last grid bar everything is flattened.
"""
from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

TZ = "Asia/Riyadh"
BAR_COLS = ["symbol", "ts", "open", "high", "low", "close", "volume"]
TRADE_COLS = ["symbol", "session", "signal_ts", "entry_ts", "exit_ts", "shares", "entry_px", "exit_px",
              "entry_eff", "exit_eff", "gross_pnl", "cost", "pnl", "gross_ret", "net_ret", "reason",
              "bars_held", "score"]
TickFn = Callable[[float, pd.Timestamp], float]


def make_tick_fn(table: Sequence[tuple[str, Sequence[tuple[float, float]]]]) -> TickFn:
    """Date-aware tick size. `table` = [(effective_date, [(upper_price, tick), ...]), ...].

    A band covers prices strictly below `upper_price`; the last band must end at infinity.
    """
    regimes = sorted((pd.Timestamp(d).normalize(), sorted(bands)) for d, bands in table)
    if not regimes or any(bands[-1][0] != math.inf for _, bands in regimes):
        raise ValueError("each regime needs bands ending at float('inf')")
    starts = [d for d, _ in regimes]

    def tick(price: float, when: pd.Timestamp) -> float:
        i = bisect_right(starts, pd.Timestamp(when).tz_localize(None).normalize()) - 1
        if i < 0:
            raise ValueError(f"no tick table in force on {when}")
        return next(size for upper, size in regimes[i][1] if price < upper)

    return tick


@dataclass(frozen=True)
class Config:
    bar: str = "5min"
    initial_equity: float = 1_000_000.0
    max_positions: int = 5
    size_fraction: float | None = None   # of current equity per position; None = 1 / max_positions
    cost_ticks: float = 0.0              # adverse ticks paid on EACH side
    cost_bps: float = 0.0                # bps of notional paid on EACH side
    tick_fn: TickFn | None = None        # also rounds stops down and targets up to the tick grid
    participation: float | None = None   # max share of volume, on both the signal bar and the fill bar
    lot: int = 1
    target_through_ticks: float = 0.0    # >0: price must trade this far THROUGH a target to fill it

    def __post_init__(self):
        if self.size_fraction is not None and not 0 < self.size_fraction <= 1:
            raise ValueError("size_fraction must be in (0, 1]")
        if self.max_positions < 1 or self.lot < 1 or self.initial_equity <= 0:
            raise ValueError("max_positions, lot and initial_equity must be positive")
        if min(self.cost_ticks, self.cost_bps, self.target_through_ticks) < 0:
            raise ValueError("costs must be >= 0")
        if self.participation is not None and not 0 < self.participation <= 1:
            raise ValueError("participation must be in (0, 1]")
        if (self.cost_ticks or self.target_through_ticks) and self.tick_fn is None:
            raise ValueError("tick-based settings need tick_fn")


@dataclass
class Result:
    trades: pd.DataFrame  # one row per round trip
    daily: pd.DataFrame   # by session: equity, ret, min_equity (bar closes), max_gross_frac, n_trades
    orders: pd.DataFrame  # every signal and what became of it


@dataclass
class _Position:
    order: dict
    entry_ts: pd.Timestamp
    shares: int
    entry_px: float
    entry_eff: float
    fee: float
    stop: float
    target: float
    deadline: pd.Timestamp | None
    mark: float


def validate_bars(bars: pd.DataFrame, bar: str) -> pd.DataFrame:
    """Return bars sorted with a `session` column; raise on anything the engine cannot trust."""
    missing = set(BAR_COLS) - set(bars.columns)
    if missing:
        raise ValueError(f"bars missing columns {sorted(missing)}")
    if str(getattr(bars["ts"].dtype, "tz", None)) != TZ:
        raise ValueError(f"bars.ts must be tz-aware {TZ}")
    b = bars.sort_values(["ts", "symbol"], ignore_index=True)
    if b.duplicated(["symbol", "ts"]).any():
        raise ValueError("duplicate (symbol, ts) bars")
    px = b[["open", "high", "low", "close"]].to_numpy(float)
    if not (np.isfinite(px).all() and (px > 0).all()):
        raise ValueError("non-finite or non-positive prices")
    if (px[:, 1] < px.max(axis=1)).any() or (px[:, 2] > px.min(axis=1)).any():
        raise ValueError("high/low inconsistent with open/close")
    b["session"] = b["ts"].dt.normalize()
    if ((b["ts"] - b["session"]) % pd.Timedelta(bar)).nunique() > 1:
        raise ValueError(f"bars are not on a common {bar} grid; clean irregular stamps first")
    return b


def _prepare_signals(signals: pd.DataFrame, bars: pd.DataFrame) -> pd.DataFrame:
    s = signals.reindex(columns=["symbol", "ts", "score", "stop", "target", "max_bars"]).copy()
    if s.empty:
        return s
    if s.duplicated(["symbol", "ts"]).any():
        raise ValueError("duplicate (symbol, ts) signals")
    for col in ["score", "stop", "target", "max_bars"]:
        s[col] = s[col].astype(float)
    if (s["stop"] >= s["target"]).any():
        raise ValueError("stop must be below target")
    if ((s["max_bars"] < 1) | (s["max_bars"] % 1 > 0)).any():
        raise ValueError("max_bars must be a whole number >= 1")
    s["score"] = s["score"].fillna(-math.inf if s["score"].notna().any() else 0.0)
    s = s.merge(bars[["symbol", "ts", "volume"]], on=["symbol", "ts"], how="left", indicator=True)
    if (s["_merge"] != "both").any():
        raise ValueError("signal on a bar that does not exist")
    return s.drop(columns="_merge").sort_values(["ts", "score", "symbol"], ascending=[True, False, True])


def _exit(pos: _Position, ts, o, h, l, c, through: float) -> tuple[float, str] | None:
    """Exit rule for one bar; stop is always assumed to come before target."""
    if pos.deadline is not None and ts > pos.deadline:   # deadline bar never printed
        return o, "time"
    if l <= pos.stop:
        return min(o, pos.stop), "stop"
    if ts == pos.entry_ts and o >= pos.target:           # already marketable when placed
        return o, "target"
    if h >= pos.target + through:                        # resting limit: never better than its price
        return pos.target, "target"
    if ts == pos.deadline:
        return c, "time"
    return None


def run(bars: pd.DataFrame, signals: pd.DataFrame, cfg: Config = Config()) -> Result:
    """Simulate. `bars` may carry `px_scale` (raw price = price * px_scale) so that tick sizes are
    looked up on the price actually quoted that day when `bars` are corporate-action adjusted."""
    b = validate_bars(bars, cfg.bar)
    sig = _prepare_signals(signals, b)
    step = pd.Timedelta(cfg.bar)
    fraction = cfg.size_fraction or 1 / cfg.max_positions
    fee_rate = cfg.cost_bps / 1e4
    due: dict[pd.Timestamp, list[dict]] = {}
    for row in sig.to_dict("records"):
        due.setdefault(row["ts"] + step, []).append(row)

    cash = cfg.initial_equity
    book: dict[str, _Position] = {}
    trades, orders, daily = [], [], []

    def tick(price: float, scale: float, ts) -> float:
        return cfg.tick_fn(price * scale, ts) / scale if cfg.tick_fn else 0.0

    def close_position(sym: str, ts, px: float, reason: str, scale: float) -> None:
        nonlocal cash
        p = book.pop(sym)
        eff = px - cfg.cost_ticks * tick(px, scale, ts)
        fee = eff * p.shares * fee_rate
        cash += eff * p.shares - fee
        gross = (px - p.entry_px) * p.shares
        pnl = (eff - p.entry_eff) * p.shares - fee - p.fee
        notional = p.entry_px * p.shares
        trades.append((sym, ts.normalize(), p.order["ts"], p.entry_ts, ts, p.shares, p.entry_px, px,
                       p.entry_eff, eff, gross, gross - pnl, pnl, gross / notional, pnl / notional, reason,
                       int((ts - p.entry_ts) / step) + 1, p.order["score"]))

    for session, day in b.groupby("session", sort=True):
        times, ti = np.unique(day["ts"].dt.tz_localize(None).to_numpy(), return_inverse=True)
        grid = pd.DatetimeIndex(times).tz_localize(TZ)
        codes, symbols = pd.factorize(day["symbol"])
        col = {s: j for j, s in enumerate(symbols)}

        def dense(name):
            out = np.full((len(times), len(symbols)), np.nan)
            out[ti, codes] = day[name].to_numpy(float)
            return out

        O, H, L, C, V = (dense(n) for n in ["open", "high", "low", "close", "volume"])
        scales = dense("px_scale") if "px_scale" in day else np.ones_like(O)
        last_scale: dict[str, float] = {}
        n_before, max_gross, min_equity = len(trades), 0.0, math.inf

        for i, ts in enumerate(grid):
            # 1. entries, ranked and sized on information available at the previous close
            equity = cash + sum(p.shares * p.mark for p in book.values())
            budget, slots, held = cash, cfg.max_positions - len(book), set(book)
            for od in due.pop(ts, []):
                sym = od["symbol"]
                if sym in held or slots == 0:
                    orders.append((sym, od["ts"], od["score"], "held" if sym in held else "no_slot"))
                    continue
                # An order that fails to fill still uses its slot and budget: that is unknown when sent.
                slots -= 1
                alloc = min(fraction * equity, budget)
                budget -= alloc
                j = col.get(sym)
                if j is None or np.isnan(O[i, j]):
                    orders.append((sym, od["ts"], od["score"], "no_next_bar"))
                    continue
                px, scale = O[i, j], scales[i, j]
                eff = px + cfg.cost_ticks * tick(px, scale, ts)
                shares = alloc / (eff * (1 + fee_rate))
                status = "no_cash"
                if cfg.participation is not None:
                    cap = cfg.participation * np.nan_to_num(min(od["volume"], V[i, j]))
                    if cap < shares:
                        shares, status = cap, "no_volume"
                shares = int(shares // cfg.lot) * cfg.lot
                if shares <= 0:
                    orders.append((sym, od["ts"], od["score"], status))
                    continue
                stop = -math.inf if math.isnan(od["stop"]) else od["stop"]
                target = math.inf if math.isnan(od["target"]) else od["target"]
                if cfg.tick_fn:
                    if math.isfinite(stop) and stop > 0:
                        t = tick(stop, scale, ts)
                        stop = math.floor(stop / t + 1e-6) * t
                    if math.isfinite(target):
                        t = tick(target, scale, ts)
                        target = math.ceil(target / t - 1e-6) * t
                deadline = None if math.isnan(od["max_bars"]) else ts + (int(od["max_bars"]) - 1) * step
                fee = eff * shares * fee_rate
                cash -= eff * shares + fee
                book[sym] = _Position(od, ts, shares, px, eff, fee, stop, target, deadline, px)
                orders.append((sym, od["ts"], od["score"], "filled"))
            gross = sum(p.shares * p.mark for p in book.values())
            max_gross = max(max_gross, gross / (cash + gross))

            # 2. exits inside this bar, 3. mark to its close
            for sym in sorted(book):
                j, p = col[sym], book[sym]
                if np.isnan(O[i, j]):
                    continue
                last_scale[sym] = scales[i, j]
                through = cfg.target_through_ticks * tick(p.target, scales[i, j], ts) \
                    if cfg.target_through_ticks and math.isfinite(p.target) else 0.0
                out = _exit(p, ts, O[i, j], H[i, j], L[i, j], C[i, j], through)
                if out:
                    close_position(sym, ts, *out, scales[i, j])
                else:
                    p.mark = C[i, j]
            gross = sum(p.shares * p.mark for p in book.values())
            max_gross = max(max_gross, gross / (cash + gross))
            min_equity = min(min_equity, cash + gross)

        # Flat by the close. A symbol that stopped printing early is closed at its last price, but its
        # cash stays locked until here because nobody could have known that print was the last one.
        for sym in sorted(book):
            stale = np.isnan(O[-1, col[sym]])
            close_position(sym, grid[-1], book[sym].mark, "eod_stale" if stale else "eod", last_scale[sym])
        prev = daily[-1][1] if daily else cfg.initial_equity
        daily.append((session, cash, cash / prev - 1, min(min_equity, cash), max_gross, len(trades) - n_before))

    for leftovers in due.values():   # next grid time never traded: session end or market-wide gap
        orders += [(od["symbol"], od["ts"], od["score"], "no_next_bar") for od in leftovers]
    return Result(
        pd.DataFrame(trades, columns=TRADE_COLS),
        pd.DataFrame(daily, columns=["session", "equity", "ret", "min_equity", "max_gross_frac", "n_trades"])
        .set_index("session"),
        pd.DataFrame(orders, columns=["symbol", "ts", "score", "status"])
        .sort_values(["ts", "symbol"], ignore_index=True),
    )
