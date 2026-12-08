"""Use cases that move data into the archive: the daily sync and bulk CSV import."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from agripulse import schema
from agripulse.client import RecordSource
from agripulse.store import PartitionedCsvStore
from agripulse.transform import CleanResult, clean_frame, clean_records

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SyncReport:
    """Outcome of one pipeline run, suitable for logging."""

    received: int
    kept: int
    dropped_bad_date: int
    dropped_bad_price: int
    dropped_duplicates: int
    conflicting_duplicates: int
    partitions_touched: int
    rows_added: int
    latest_date: date | None

    def summary(self) -> str:
        return (
            f"received={self.received} kept={self.kept} "
            f"dropped(date={self.dropped_bad_date}, price={self.dropped_bad_price}, "
            f"duplicate={self.dropped_duplicates}, conflicting={self.conflicting_duplicates}) "
            f"files_updated={self.partitions_touched} new_rows={self.rows_added} "
            f"latest={self.latest_date}"
        )


class DailySync:
    """Fetch the live feed and merge it into the archive."""

    def __init__(self, source: RecordSource, store: PartitionedCsvStore) -> None:
        self._source = source
        self._store = store

    def run(self) -> SyncReport:
        cleaned = clean_records(self._source.fetch())
        if cleaned.kept == 0:
            log.warning("The feed returned no usable rows; archive left untouched.")
        write = self._store.write(cleaned.frame)
        return _report(cleaned, write.partitions_touched, write.rows_added, self._store.latest_date())


def import_csv(
    path: Path,
    store: PartitionedCsvStore,
    *,
    since: date | None = None,
    commodities: Iterable[str] | None = None,
    chunk_rows: int = 200_000,
) -> SyncReport:
    """Load a historical CSV (e.g. a CEDA Agmarknet download) into the archive.

    The file is streamed in chunks so very large downloads do not exhaust memory.
    `since` and `commodities` keep the archive to a size git can carry.
    """
    wanted = {c.strip().lower() for c in commodities} if commodities else None
    totals = {
        "received": 0,
        "kept": 0,
        "bad_date": 0,
        "bad_price": 0,
        "dupes": 0,
        "conflicts": 0,
        "files": 0,
        "added": 0,
    }

    for chunk in pd.read_csv(path, chunksize=chunk_rows, dtype=str):
        cleaned = clean_frame(chunk)
        frame = cleaned.frame
        if since is not None:
            frame = frame[frame[schema.DATE] >= pd.Timestamp(since)]
        if wanted is not None:
            frame = frame[frame[schema.COMMODITY].str.lower().isin(wanted)]
        write = store.write(frame)

        totals["received"] += cleaned.received
        totals["kept"] += len(frame)
        totals["bad_date"] += cleaned.dropped_bad_date
        totals["bad_price"] += cleaned.dropped_bad_price
        totals["dupes"] += cleaned.dropped_duplicates
        totals["conflicts"] += cleaned.conflicting_duplicates
        totals["files"] += write.partitions_touched
        totals["added"] += write.rows_added
        log.info("imported %d rows so far", totals["kept"])

    return SyncReport(
        received=totals["received"],
        kept=totals["kept"],
        dropped_bad_date=totals["bad_date"],
        dropped_bad_price=totals["bad_price"],
        dropped_duplicates=totals["dupes"],
        conflicting_duplicates=totals["conflicts"],
        partitions_touched=totals["files"],
        rows_added=totals["added"],
        latest_date=store.latest_date(),
    )


def _report(cleaned: CleanResult, files: int, added: int, latest: date | None) -> SyncReport:
    return SyncReport(
        received=cleaned.received,
        kept=cleaned.kept,
        dropped_bad_date=cleaned.dropped_bad_date,
        dropped_bad_price=cleaned.dropped_bad_price,
        dropped_duplicates=cleaned.dropped_duplicates,
        conflicting_duplicates=cleaned.conflicting_duplicates,
        partitions_touched=files,
        rows_added=added,
        latest_date=latest,
    )
