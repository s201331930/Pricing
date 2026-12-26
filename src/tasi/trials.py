"""Append-only registry of every configuration tried, failures included."""
from __future__ import annotations

import csv
import fcntl
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .splits import REPORTS

TRIALS = REPORTS / "trials.csv"
FIELDS = ["utc", "strategy", "params", "params_hash", "split", "cost_ticks", "status", "sharpe_daily",
          "mean_monthly", "n_trades", "metrics", "notes"]


def log_trial(strategy: str, params: dict, split: str, metrics: dict | None = None, *, cost_ticks: float = 0.0,
              status: str = "ok", notes: str = "", path: Path | str = TRIALS) -> str:
    """Append one row and return the configuration hash. `metrics` is normally metrics.summary(...).

    Keep cost out of `params`: re-pricing the same configuration is not a new trial.
    """
    text = json.dumps(params, sort_keys=True, default=str)
    digest = hashlib.sha256(f"{strategy}|{text}".encode()).hexdigest()[:12]
    m = metrics or {}
    row = {"utc": datetime.now(timezone.utc).isoformat(), "strategy": strategy, "params": text,
           "params_hash": digest, "split": split, "cost_ticks": cost_ticks, "status": status,
           "sharpe_daily": m.get("sharpe_daily"), "mean_monthly": m.get("mean_monthly"),
           "n_trades": m.get("n_trades"), "metrics": json.dumps(m, sort_keys=True, default=float), "notes": notes}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="") as f:
        fcntl.flock(f, fcntl.LOCK_EX)   # parallel workers may log at once
        writer = csv.DictWriter(f, FIELDS)
        if f.tell() == 0:
            writer.writeheader()
        writer.writerow(row)
    return digest


def load_trials(path: Path | str = TRIALS) -> pd.DataFrame:
    return pd.read_csv(path, dtype={"params_hash": str})


def trial_stats(path: Path | str = TRIALS, split: str = "validate", cost_ticks: float = 0.5) -> tuple[int, float]:
    """(n_trials, var_sr) for the Deflated Sharpe Ratio.

    n_trials counts distinct configurations on ANY split, failures included. var_sr uses the latest
    per-day Sharpe of each configuration on `split` at `cost_ticks`; nan if fewer than two are available.
    """
    t = load_trials(path)
    sr = t[(t["split"] == split) & (t["cost_ticks"] == cost_ticks)].groupby("params_hash")["sharpe_daily"].last()
    sr = sr.dropna()
    return t["params_hash"].nunique(), float(sr.var(ddof=1)) if len(sr) > 1 else math.nan
