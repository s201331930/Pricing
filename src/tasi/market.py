"""Confirmed Saudi Main Market constants (sources: docs/MARKET_STRUCTURE.md)."""
from tasi.engine import make_tick_fn

_INF = float("inf")
TICK_TABLE = [
    ("2017-06-04", [(10, .01), (25, .02), (50, .05), (100, .10), (_INF, .20)]),
    ("2025-06-29", [(25, .01), (50, .02), (100, .05), (250, .10), (500, .20), (_INF, .50)]),
]
tick = make_tick_fn(TICK_TABLE)
