"""Predict Tawuniya's and MedGulf's per-life rate for a new tender, and
estimate Bupa's win probability at a candidate rate.

Example
-------
    from src.pricing.predict import predict_rate, win_probability

    tender = dict(
        lives=4500,
        region="Central",
        type="Corporate",
        direct_or_broker="Broker",
        client_status="Renewal",
        current_insurer="Tawuniya",
        broker_group="Aon Saudi LLC",
        inception_year=2026,
        inception_month=3,
        days_of_coverage=365,
    )
    predict_rate(tender, "tawuniya")
    win_probability(tender, bupa_rate=9500)
"""
from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.pricing.data_prep import CATEGORICAL_FEATURES, NUMERIC_FEATURES, COMPETITORS

MODELS_DIR = Path(__file__).resolve().parents[2] / "models"

REQUIRED_FIELDS = [
    "lives",
    "region",
    "type",
    "direct_or_broker",
    "client_status",
    "current_insurer",
    "broker_group",
    "inception_year",
    "inception_month",
    "days_of_coverage",
]

_MODEL_CACHE: dict[str, dict] = {}


def lives_to_range(lives: float) -> str:
    if lives < 500:
        return "<500"
    if lives < 1000:
        return "500-1000"
    if lives < 3000:
        return "1000-3000"
    if lives < 6000:
        return "3000-6000"
    if lives < 10000:
        return "6000-10000"
    return "10000<Above"


def _load_model(competitor: str) -> dict:
    if competitor not in _MODEL_CACHE:
        path = MODELS_DIR / f"{competitor}_rate_model.joblib"
        if not path.exists():
            raise FileNotFoundError(
                f"No trained model at {path}. Run `python -m src.pricing.train` first."
            )
        _MODEL_CACHE[competitor] = joblib.load(path)
    return _MODEL_CACHE[competitor]


def _build_row(tender: dict) -> pd.DataFrame:
    missing = [f for f in REQUIRED_FIELDS if f not in tender]
    if missing:
        raise ValueError(f"Missing required tender fields: {missing}")

    row = dict(tender)
    row.setdefault("lives_range", lives_to_range(row["lives"]))
    row.setdefault("inception_quarter", (int(row["inception_month"]) - 1) // 3 + 1)
    row["log_lives"] = np.log1p(row["lives"])

    df = pd.DataFrame([row])
    return df[CATEGORICAL_FEATURES + NUMERIC_FEATURES]


def predict_rate(tender: dict, competitor: str, z: float = 1.2816) -> dict:
    """Point estimate + a (default 80%) prediction interval for one
    competitor's per-life rate, in SAR/life/year. z=1.2816 -> 80% interval
    (p10-p90); use z=1.645 for 90%, z=1.96 for 95%.
    """
    assert competitor in COMPETITORS, f"competitor must be one of {COMPETITORS}"
    bundle = _load_model(competitor)
    X = _build_row(tender)

    log_pred = bundle["pipeline"].predict(X)[0]
    std = bundle["log_residual_std"]

    return {
        "competitor": competitor,
        "predicted_rate": float(np.exp(log_pred)),
        "low": float(np.exp(log_pred - z * std)),
        "high": float(np.exp(log_pred + z * std)),
        "model_type": bundle["model_type"],
        "n_train_rows": bundle["n_train_rows"],
    }


def win_probability(tender: dict, bupa_rate: float) -> dict:
    """P(bupa_rate is lower than each competitor's rate), i.e. Bupa beats
    that competitor on price, plus a combined "beats both" probability.

    Caveat: the combined figure assumes Tawuniya's and MedGulf's pricing
    errors are independent given the tender features. In reality both are
    reacting to the same market/medical-trend conditions, so their rates
    are probably positively correlated - treat "beats both" as an
    optimistic upper bound, not a precise number.
    """
    per_competitor = {}
    for competitor in COMPETITORS:
        bundle = _load_model(competitor)
        X = _build_row(tender)
        log_pred = bundle["pipeline"].predict(X)[0]
        std = bundle["log_residual_std"]
        z = (np.log(bupa_rate) - log_pred) / std
        beat_prob = float(1 - norm.cdf(z))
        per_competitor[competitor] = {
            "predicted_rate": float(np.exp(log_pred)),
            "p_bupa_beats": beat_prob,
        }

    combined = per_competitor["tawuniya"]["p_bupa_beats"] * per_competitor["medgulf"]["p_bupa_beats"]
    return {
        "bupa_rate": bupa_rate,
        "per_competitor": per_competitor,
        "p_win_both_independent_assumption": combined,
    }
