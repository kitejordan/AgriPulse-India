"""Where the dashboard gets its data: the real archive, or labelled demo data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from agripulse import schema
from agripulse.config import Settings
from agripulse.demo import generate_demo_prices
from agripulse.store import PartitionedCsvStore


@dataclass(frozen=True)
class PriceData:
    """A loaded slice of prices and where it came from."""

    frame: pd.DataFrame
    is_demo: bool

    @property
    def is_empty(self) -> bool:
        return self.frame.empty

    @property
    def first_date(self) -> date | None:
        return None if self.is_empty else self.frame[schema.DATE].min().date()

    @property
    def last_date(self) -> date | None:
        return None if self.is_empty else self.frame[schema.DATE].max().date()


class PriceRepository:
    """Loads the last `window_days` of prices from the archive.

    With no real data yet, serves synthetic demo prices (flagged `is_demo`)
    so a freshly deployed dashboard is never blank.
    """

    def __init__(self, settings: Settings, store: PartitionedCsvStore | None = None) -> None:
        self._settings = settings
        self.store = store or PartitionedCsvStore(settings.data_dir)

    def fingerprint(self) -> tuple[int, int]:
        """Cache key that changes when the archive changes."""
        return self.store.fingerprint()

    def load(self, window_days: int = 400) -> PriceData:
        if not self._settings.force_demo and not self.store.is_empty():
            latest = self.store.latest_date()
            assert latest is not None
            frame = self.store.read(start=latest - timedelta(days=window_days))
            return PriceData(frame=frame, is_demo=False)
        return PriceData(frame=generate_demo_prices(days=min(window_days, 540)), is_demo=True)
