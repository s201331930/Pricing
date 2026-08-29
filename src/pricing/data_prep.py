"""Load and clean the Expro bid-results extract into a tidy modeling frame.

Data-dictionary note on the source file: the workbook's "Tawuniya" / "Bupa" /
"MedGulf" columns hold each insurer's *total bid premium* for the contract,
while "Total Tawuniya" / "Total Bupa" / "Total MedGulf" actually hold the
*per-life rate* (total premium / lives). That's confusing, so everything
downstream of this module uses clear names instead:

    tawuniya_total_premium, bupa_total_premium, medgulf_total_premium
    tawuniya_rate, bupa_rate, medgulf_rate   (SAR per life, per year)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

RAW_RENAME = {
    "Bid Status": "bid_status",
    "Region": "region",
    "Type": "type",
    "Direct - Broker": "direct_or_broker",
    "Client Status": "client_status",
    "Current Insurer": "current_insurer",
    "Winner": "winner",
    "Lives": "lives",
    "Lives Range": "lives_range",
    "Tawuniya": "tawuniya_total_premium",
    "Bupa": "bupa_total_premium",
    "MedGulf": "medgulf_total_premium",
    "Total Tawuniya": "tawuniya_rate",
    "Total Bupa": "bupa_rate",
    "Total MedGulf": "medgulf_rate",
    "Days Of Coverage": "days_of_coverage",
    "Broker Name": "broker_name",
    "Inception": "inception",
    "Tender Name": "tender_name",
}

COMPETITORS = ("tawuniya", "medgulf")
ALL_INSURERS = ("tawuniya", "bupa", "medgulf")

TOP_BROKERS_N = 8


def _dedupe_columns(columns: list[str]) -> list[str]:
    """The raw sheet has two columns literally named 'Inception' after
    stripping whitespace: one is the real inception date, the other is a
    free-text status column. Keep the first as-is and rename the second.
    """
    seen: dict[str, int] = {}
    out = []
    for col in columns:
        if col not in seen:
            seen[col] = 0
            out.append(col)
        else:
            seen[col] += 1
            out.append(f"{col}_text" if col == "Inception" else f"{col}_{seen[col]}")
    return out


def load_raw(path: str) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name="EXPRO")
    df.columns = _dedupe_columns([c.strip() for c in df.columns])

    for col in df.columns:
        if df[col].dtype == object or "str" in str(df[col].dtype):
            df[col] = df[col].astype(str).str.strip()
            df.loc[df[col].isin(["nan", "None", "<NA>", ""]), col] = pd.NA

    return df


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns=RAW_RENAME).copy()

    # Sign-error fix: a couple of rows have negative Lives (typos - their
    # Lives Range bucket confirms the magnitude is right, only the sign is off).
    df["lives"] = df["lives"].abs()

    df["region"] = df["region"].str.strip().str.title()
    df["region"] = df["region"].replace({"Southern": "Southern"})  # normalizes case dupes

    df["direct_or_broker"] = df["direct_or_broker"].fillna("Unknown")
    df["broker_name"] = df["broker_name"].fillna("Unknown")
    df.loc[df["direct_or_broker"] == "Direct", "broker_name"] = "Direct"

    top_brokers = (
        df.loc[df["broker_name"] != "Direct", "broker_name"]
        .value_counts()
        .head(TOP_BROKERS_N)
        .index
    )
    df["broker_group"] = np.where(
        df["broker_name"].isin(list(top_brokers) + ["Direct", "Unknown"]),
        df["broker_name"],
        "Other Broker",
    )

    df["inception"] = pd.to_datetime(df["inception"], errors="coerce")
    df["inception_year"] = df["inception"].dt.year
    df["inception_month"] = df["inception"].dt.month
    df["inception_quarter"] = df["inception"].dt.quarter

    for insurer in ALL_INSURERS:
        rate_col = f"{insurer}_rate"
        df[rate_col] = pd.to_numeric(df[rate_col], errors="coerce").fillna(0.0)
        df[f"{insurer}_participated"] = df[rate_col] > 0

    df["log_lives"] = np.log1p(df["lives"])

    return df


FEATURE_COLUMNS = [
    "lives",
    "log_lives",
    "lives_range",
    "region",
    "type",
    "direct_or_broker",
    "client_status",
    "current_insurer",
    "broker_group",
    "inception_year",
    "inception_month",
    "inception_quarter",
    "days_of_coverage",
]

CATEGORICAL_FEATURES = [
    "lives_range",
    "region",
    "type",
    "direct_or_broker",
    "client_status",
    "current_insurer",
    "broker_group",
]
NUMERIC_FEATURES = [c for c in FEATURE_COLUMNS if c not in CATEGORICAL_FEATURES]


def build_dataset(path: str) -> pd.DataFrame:
    """Return the cleaned, completed-bids-only modeling frame."""
    df = clean(load_raw(path))
    df = df[df["bid_status"] == "Completed"].reset_index(drop=True)
    return df


def training_frame(df: pd.DataFrame, competitor: str) -> pd.DataFrame:
    """Rows where `competitor` (tawuniya|medgulf) actually submitted a bid,
    with features + log-rate target."""
    assert competitor in COMPETITORS
    mask = df[f"{competitor}_participated"]
    sub = df.loc[mask, FEATURE_COLUMNS + [f"{competitor}_rate"]].copy()
    sub["log_rate"] = np.log(sub[f"{competitor}_rate"])
    return sub.reset_index(drop=True)


if __name__ == "__main__":
    import sys

    path = sys.argv[1] if len(sys.argv) > 1 else "data/raw/2026_Expro_Extract_v1.xlsx"
    d = build_dataset(path)
    print(d.shape)
    print(d[["tawuniya_participated", "medgulf_participated", "bupa_participated"]].mean())
