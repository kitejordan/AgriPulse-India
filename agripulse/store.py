"""A database-free archive: one CSV file per market day.

    data/prices/2026/2026-12-08.csv

Why one file per day instead of a single growing CSV:
  * the feed adds on the order of a megabyte or more per day, so a single file
    would hit GitHub's 100 MB limit within months;
  * the daily job only ever creates or replaces one small file, so git history
    stays small and concurrent runs cannot conflict;
  * the dashboard can read just the date range it needs.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
from pandas.api.types import union_categoricals

from agripulse import schema
from agripulse.transform import empty_frame

log = logging.getLogger(__name__)

_FILE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})\.csv$")


@dataclass(frozen=True)
class WriteReport:
    """What a `write` call changed on disk."""

    partitions_touched: int
    rows_added: int


class PartitionedCsvStore:
    """Read and write the daily CSV archive under `root`."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    # ------------------------------------------------------------------ paths
    def path_for(self, day: date) -> Path:
        return self.root / f"{day.year:04d}" / f"{day.isoformat()}.csv"

    def available_dates(self) -> list[date]:
        """Every date that has a file, oldest first."""
        if not self.root.is_dir():
            return []
        days = []
        for path in self.root.glob("*/*.csv"):
            match = _FILE_RE.match(path.name)
            if match:
                days.append(date(*map(int, match.groups())))
        return sorted(days)

    def latest_date(self) -> date | None:
        days = self.available_dates()
        return days[-1] if days else None

    def fingerprint(self) -> tuple[int, int]:
        """Changes whenever a file is added or rewritten; used as a cache key."""
        files = list(self.root.glob("*/*.csv")) if self.root.is_dir() else []
        newest = max((f.stat().st_mtime_ns for f in files), default=0)
        return len(files), newest

    def is_empty(self) -> bool:
        return not self.available_dates()

    # ------------------------------------------------------------------ write
    def write(self, frame: pd.DataFrame) -> WriteReport:
        """Merge `frame` into the archive. Re-running with the same data is a no-op."""
        if frame.empty:
            return WriteReport(0, 0)

        touched = added = 0
        for day, chunk in frame.groupby(schema.DATE, sort=True):
            path = self.path_for(pd.Timestamp(day).date())
            existing = self._read_file(path) if path.exists() else empty_frame()
            merged = pd.concat([existing, chunk], ignore_index=True)
            merged = merged.drop_duplicates(subset=list(schema.KEY_COLUMNS), keep="last")
            merged = merged.sort_values([schema.STATE, schema.COMMODITY, schema.MARKET, schema.VARIETY])

            if path.exists() and _same_content(existing, merged):
                continue
            self._atomic_write(path, merged)
            touched += 1
            added += len(merged) - len(existing)
        return WriteReport(touched, added)

    # ------------------------------------------------------------------- read
    def read(
        self,
        start: date | None = None,
        end: date | None = None,
        commodities: Iterable[str] | None = None,
    ) -> pd.DataFrame:
        """Load rows between `start` and `end` (inclusive), optionally for some crops only."""
        wanted = set(commodities) if commodities is not None else None
        frames = []
        for day in self.available_dates():
            if (start and day < start) or (end and day > end):
                continue
            frame = self._read_file(self.path_for(day))
            if wanted is not None:
                frame = frame[frame[schema.COMMODITY].isin(wanted)]
            if not frame.empty:
                frames.append(frame)
        return _concat_categorical(frames)

    # --------------------------------------------------------------- internals
    @staticmethod
    def _read_file(path: Path) -> pd.DataFrame:
        frame = pd.read_csv(
            path, usecols=list(schema.COLUMNS), dtype=dict.fromkeys(schema.TEXT_COLUMNS, "string")
        )
        frame[schema.DATE] = pd.to_datetime(frame[schema.DATE], format="%Y-%m-%d", errors="coerce")
        for column in schema.PRICE_COLUMNS:
            frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("float64")
        for column in schema.TEXT_COLUMNS:
            frame[column] = frame[column].astype("object")
        return frame.loc[:, list(schema.COLUMNS)]

    @staticmethod
    def _atomic_write(path: Path, frame: pd.DataFrame) -> None:
        """Write via a temp file so a crash never leaves a half-written CSV."""
        path.parent.mkdir(parents=True, exist_ok=True)
        out = frame.copy()
        out[schema.DATE] = out[schema.DATE].dt.strftime("%Y-%m-%d")
        for column in schema.PRICE_COLUMNS:
            out[column] = _compact_numeric(out[column])
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                out.to_csv(handle, index=False, lineterminator="\n")
            os.replace(tmp_name, path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise


def _compact_numeric(values: pd.Series) -> pd.Series:
    """Store whole-rupee prices as integers ("2450", not "2450.0")."""
    rounded = values.round(2)
    if (rounded.dropna() % 1 == 0).all():
        return rounded.astype("Int64")
    return rounded


def _same_content(old: pd.DataFrame, new: pd.DataFrame) -> bool:
    if len(old) != len(new):
        return False
    cols = list(schema.COLUMNS)
    a = old[cols].sort_values(list(schema.KEY_COLUMNS)).reset_index(drop=True)
    b = new[cols].sort_values(list(schema.KEY_COLUMNS)).reset_index(drop=True)
    return a.equals(b)


def _concat_categorical(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Concatenate day files, keeping text columns as memory-light categoricals."""
    if not frames:
        return empty_frame()
    out = pd.concat([f.drop(columns=list(schema.TEXT_COLUMNS)) for f in frames], ignore_index=True)
    for column in schema.TEXT_COLUMNS:
        parts = [f[column].astype("category") for f in frames]
        out[column] = union_categoricals(parts)
    return out.loc[:, list(schema.COLUMNS)]
