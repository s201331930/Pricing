"""Chronological train / validate / test split by session, with embargo and a logged lock on test."""
from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPORTS = Path(__file__).resolve().parents[2] / "reports"
TEST_LOG = REPORTS / "test_access.log"


class TestLockedError(PermissionError):
    """Raised when test data is requested without an explicit unlock."""

    __test__ = False  # not a pytest class


@dataclass(frozen=True)
class SessionSplit:
    train: pd.DatetimeIndex
    validate: pd.DatetimeIndex
    _test: pd.DatetimeIndex = field(repr=False)
    log_path: Path = TEST_LOG

    def sessions(self, part: str, *, unlock_test: bool = False, who: str = "", reason: str = "") -> pd.DatetimeIndex:
        if part in ("train", "validate"):
            return getattr(self, part)
        if part != "test":
            raise ValueError(f"unknown part {part!r}")
        if unlock_test is not True or not who.strip() or not reason.strip():
            raise TestLockedError("test is locked: pass unlock_test=True, who=... and reason=...")
        path = Path(self.log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        previous = len(path.read_text().splitlines()) if path.exists() else 0
        clean = [" ".join(s.split()) for s in (who, reason)]
        with path.open("a") as f:
            f.write(f"{datetime.now(timezone.utc).isoformat()}\taccess={previous + 1}\twho={clean[0]}\t"
                    f"reason={clean[1]}\tsessions={self._test[0].date()}..{self._test[-1].date()}\n")
        if previous:
            warnings.warn(f"test set already opened {previous} time(s); the charter allows one", stacklevel=2)
        return self._test

    def select(self, df: pd.DataFrame, part: str, *, ts_col: str = "ts", end_col: str | None = None,
               **unlock) -> pd.DataFrame:
        """Rows of `df` in `part`. With `end_col`, also purge rows whose label ends outside the part."""
        keep = self.sessions(part, **unlock)
        mask = df[ts_col].dt.normalize().isin(keep)
        if end_col:
            mask &= df[end_col].dt.normalize().isin(keep)
        return df[mask]


def chronological_split(ts: pd.Series | pd.DatetimeIndex, train: float = 0.50, validate: float = 0.25,
                        embargo: int = 1, log_path: Path | str = TEST_LOG) -> SessionSplit:
    """Split unique sessions in `ts`; the first `embargo` sessions of validate and of test are discarded."""
    if embargo < 1:
        raise ValueError("charter requires an embargo of at least one session")
    if not (0 < train and 0 < validate and train + validate < 1):
        raise ValueError("fractions must be positive and leave room for test")
    s = pd.DatetimeIndex(pd.Series(ts).dt.normalize().unique()).sort_values()
    a, b = round(len(s) * train), round(len(s) * (train + validate))
    parts = s[:a], s[a + embargo:b], s[b + embargo:]
    if min(map(len, parts)) == 0:
        raise ValueError(f"not enough sessions ({len(s)}) to split")
    return SessionSplit(*parts, log_path=Path(log_path))
