"""Train per-life rate models for Tawuniya and MedGulf.

For each competitor we fit two candidates on log(rate) and keep whichever
wins on cross-validated MAE:
  - a segment-median baseline (Lives Range x Region x Type)
  - Ridge regression on one-hot features (interpretable)
  - HistGradientBoostingRegressor on one-hot features (captures interactions)

Usage:
    python -m src.pricing.train [path_to_xlsx]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.model_selection import RepeatedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.pricing.data_prep import (
    CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
    build_dataset,
    training_frame,
)

MODELS_DIR = Path(__file__).resolve().parents[2] / "models"
REPORTS_DIR = Path(__file__).resolve().parents[2] / "reports"


def make_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
            ("num", "passthrough", NUMERIC_FEATURES),
        ]
    )


def make_gbm_pipeline() -> Pipeline:
    return Pipeline(
        steps=[
            ("prep", make_preprocessor()),
            (
                "model",
                HistGradientBoostingRegressor(
                    max_depth=4,
                    max_iter=300,
                    learning_rate=0.05,
                    l2_regularization=1.0,
                    random_state=0,
                ),
            ),
        ]
    )


def make_ridge_pipeline() -> Pipeline:
    return Pipeline(
        steps=[
            ("prep", make_preprocessor()),
            ("model", Ridge(alpha=5.0)),
        ]
    )


def segment_median_baseline_predict(X: pd.DataFrame, y: pd.Series, train_idx, test_idx) -> np.ndarray:
    seg_cols = ["lives_range", "region", "type"]
    train = X.iloc[train_idx].copy()
    train["y"] = y.iloc[train_idx].values
    global_med = train["y"].median()
    seg_med = train.groupby(seg_cols)["y"].median()

    preds = []
    for _, row in X.iloc[test_idx].iterrows():
        key = tuple(row[c] for c in seg_cols)
        preds.append(seg_med.get(key, global_med))
    return np.array(preds)


def evaluate_cv(X: pd.DataFrame, y: pd.Series, n_splits=5, n_repeats=5, seed=42) -> dict:
    rkf = RepeatedKFold(n_splits=n_splits, n_repeats=n_repeats, random_state=seed)

    results = {"baseline": [], "ridge": [], "gbm": []}
    for train_idx, test_idx in rkf.split(X):
        y_test_true = np.exp(y.iloc[test_idx].values)

        base_pred = np.exp(segment_median_baseline_predict(X, y, train_idx, test_idx))
        results["baseline"].append(_metrics(y_test_true, base_pred))

        for name, pipe in (("ridge", make_ridge_pipeline()), ("gbm", make_gbm_pipeline())):
            pipe.fit(X.iloc[train_idx], y.iloc[train_idx])
            pred = np.exp(pipe.predict(X.iloc[test_idx]))
            results[name].append(_metrics(y_test_true, pred))

    summary = {}
    for name, folds in results.items():
        arr = pd.DataFrame(folds)
        summary[name] = arr.mean().to_dict()
    return summary


def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    err = y_pred - y_true
    return {
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err**2))),
        "mape": float(np.mean(np.abs(err) / y_true) * 100),
        "r2": float(1 - np.sum(err**2) / np.sum((y_true - y_true.mean()) ** 2)),
    }


def cv_residual_std(X: pd.DataFrame, y: pd.Series, n_splits=5, n_repeats=5, seed=42) -> float:
    """Std dev of out-of-fold residuals in log space, for the GBM model -
    used later to build prediction intervals / win-probability estimates."""
    rkf = RepeatedKFold(n_splits=n_splits, n_repeats=n_repeats, random_state=seed)
    resids = []
    for train_idx, test_idx in rkf.split(X):
        pipe = make_gbm_pipeline()
        pipe.fit(X.iloc[train_idx], y.iloc[train_idx])
        pred = pipe.predict(X.iloc[test_idx])
        resids.append(pred - y.iloc[test_idx].values)
    return float(np.std(np.concatenate(resids)))


def train_competitor(df: pd.DataFrame, competitor: str) -> dict:
    frame = training_frame(df, competitor)
    X = frame[CATEGORICAL_FEATURES + NUMERIC_FEATURES]
    y = frame["log_rate"]

    cv_summary = evaluate_cv(X, y)
    resid_std = cv_residual_std(X, y)

    best_name = min(("ridge", "gbm"), key=lambda n: cv_summary[n]["mae"])
    final_pipe = make_gbm_pipeline() if best_name == "gbm" else make_ridge_pipeline()
    final_pipe.fit(X, y)

    MODELS_DIR.mkdir(exist_ok=True)
    model_path = MODELS_DIR / f"{competitor}_rate_model.joblib"
    joblib.dump(
        {
            "pipeline": final_pipe,
            "model_type": best_name,
            "categorical_features": CATEGORICAL_FEATURES,
            "numeric_features": NUMERIC_FEATURES,
            "log_residual_std": resid_std,
            "n_train_rows": len(X),
        },
        model_path,
    )

    perm = permutation_importance(
        final_pipe, X, y, n_repeats=20, random_state=0, scoring="neg_mean_absolute_error"
    )
    importance = (
        pd.Series(perm.importances_mean, index=X.columns)
        .sort_values(ascending=False)
        .to_dict()
    )

    return {
        "competitor": competitor,
        "n_rows": len(X),
        "chosen_model": best_name,
        "cv_metrics": cv_summary,
        "log_residual_std": resid_std,
        "feature_importance_mae_drop": importance,
    }


def main(path: str) -> None:
    df = build_dataset(path)
    report = {}
    for competitor in ("tawuniya", "medgulf"):
        print(f"Training {competitor} model on {df[f'{competitor}_participated'].sum()} bids...")
        report[competitor] = train_competitor(df, competitor)
        print(json.dumps(report[competitor]["cv_metrics"], indent=2))

    REPORTS_DIR.mkdir(exist_ok=True)
    with open(REPORTS_DIR / "training_metrics.json", "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nSaved models to {MODELS_DIR} and metrics to {REPORTS_DIR / 'training_metrics.json'}")


if __name__ == "__main__":
    p = sys.argv[1] if len(sys.argv) > 1 else "data/raw/2026_Expro_Extract_v1.xlsx"
    main(p)
