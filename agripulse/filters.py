"""Choosing a slice of the archive: crop, place and period."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from agripulse import schema

ALL = "All"


@dataclass(frozen=True)
class Selection:
    """What the person has picked. `ALL` for a place field means "no restriction"."""

    crop: str
    state: str = ALL
    district: str = ALL
    market: str = ALL
    variety: str = ALL
    start: date | None = None
    end: date | None = None


def apply_selection(df: pd.DataFrame, selection: Selection) -> pd.DataFrame:
    """Rows for the chosen crop, place, variety and period."""
    crop_rows = df.loc[df[schema.COMMODITY] == selection.crop]
    return apply_place_and_period(crop_rows, selection, use_variety=True)


def apply_place_and_period(
    df: pd.DataFrame, selection: Selection, *, use_variety: bool = False
) -> pd.DataFrame:
    """Restrict `df` to the selection's place and dates, leaving the crop alone.

    Used directly when several crops are shown together.
    """
    mask = pd.Series(True, index=df.index)
    if selection.state != ALL:
        mask &= df[schema.STATE] == selection.state
    if selection.district != ALL:
        mask &= df[schema.DISTRICT] == selection.district
    if selection.market != ALL:
        mask &= df[schema.MARKET] == selection.market
    if use_variety and selection.variety != ALL:
        mask &= df[schema.VARIETY] == selection.variety
    if selection.start is not None:
        mask &= df[schema.DATE] >= pd.Timestamp(selection.start)
    if selection.end is not None:
        mask &= df[schema.DATE] <= pd.Timestamp(selection.end)
    return df.loc[mask]


def crops_by_popularity(df: pd.DataFrame) -> list[str]:
    """Crop names, most-reported first, so common crops lead the picker."""
    counts = df[schema.COMMODITY].value_counts()
    return [str(name) for name in counts.index[counts > 0]]


def options(df: pd.DataFrame, column: str) -> list[str]:
    """Sorted distinct values of `column` present in `df`."""
    return sorted(str(v) for v in df[column].dropna().unique())


def trailing_start(last: date, days: int) -> date:
    """First date of a window of `days` days ending on `last` (inclusive)."""
    return (pd.Timestamp(last) - pd.Timedelta(days=days - 1)).date()
