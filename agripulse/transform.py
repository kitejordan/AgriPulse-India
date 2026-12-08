"""Turn raw API records into clean, canonical price rows."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import pandas as pd

from agripulse import schema


class SchemaError(ValueError):
    """The feed no longer looks like the mandi price feed we expect."""


@dataclass(frozen=True)
class CleanResult:
    """Cleaned rows plus an account of what was thrown away and why."""

    frame: pd.DataFrame
    received: int
    dropped_bad_date: int = 0
    dropped_bad_price: int = 0
    dropped_duplicates: int = 0
    conflicting_duplicates: int = 0  # duplicate keys whose copies disagree on price

    @property
    def kept(self) -> int:
        return len(self.frame)


def clean_records(records: Iterable[Mapping[str, Any]]) -> CleanResult:
    """Normalize raw records. Raises `SchemaError` if required fields are absent."""
    raw = pd.DataFrame(list(records))
    return clean_frame(raw)


def clean_frame(raw: pd.DataFrame) -> CleanResult:
    """Normalize a raw frame (column names as the API sends them)."""
    received = len(raw)
    if received == 0:
        return CleanResult(frame=empty_frame(), received=0)

    df = _canonicalize_columns(raw)
    missing = [c for c in schema.REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise SchemaError(
            f"Feed is missing expected fields {missing}; got {sorted(raw.columns)}. "
            "The API layout may have changed."
        )

    for column in (schema.DISTRICT, schema.VARIETY, schema.GRADE):
        if column not in df.columns:
            df[column] = schema.UNKNOWN
    for column in (schema.MIN_PRICE, schema.MAX_PRICE):
        if column not in df.columns:
            df[column] = float("nan")

    df = df.loc[:, list(schema.COLUMNS)].copy()
    for column in schema.TEXT_COLUMNS:
        df[column] = _clean_text(df[column])

    df[schema.DATE] = parse_dates(df[schema.DATE])
    for column in schema.PRICE_COLUMNS:
        df[column] = pd.to_numeric(df[column], errors="coerce").astype("float64")
        # A price of zero or less means "not reported", not "free".
        df[column] = df[column].where(df[column] > 0)

    good_date = df[schema.DATE].notna()
    good_price = df[schema.MODAL_PRICE].notna()
    df = df.loc[good_date & good_price]

    conflicting = _count_conflicting_duplicates(df)
    before = len(df)
    df = df.drop_duplicates(subset=list(schema.KEY_COLUMNS), keep="last")
    df = df.sort_values([schema.DATE, schema.STATE, schema.COMMODITY, schema.MARKET]).reset_index(drop=True)

    return CleanResult(
        frame=df,
        received=received,
        dropped_bad_date=int((~good_date).sum()),
        dropped_bad_price=int((good_date & ~good_price).sum()),
        dropped_duplicates=before - len(df),
        conflicting_duplicates=conflicting,
    )


def _count_conflicting_duplicates(df: pd.DataFrame) -> int:
    """How many repeated keys carry different modal prices (information lost by keeping one)."""
    repeated = df.duplicated(subset=list(schema.KEY_COLUMNS), keep=False)
    if not repeated.any():
        return 0
    distinct = df.loc[repeated].groupby(list(schema.KEY_COLUMNS))[schema.MODAL_PRICE].nunique()
    return int((distinct > 1).sum())


def empty_frame() -> pd.DataFrame:
    """A zero-row frame with the canonical columns."""
    frame = pd.DataFrame({column: [] for column in schema.COLUMNS})
    frame[schema.DATE] = pd.to_datetime(frame[schema.DATE])
    for column in schema.PRICE_COLUMNS:
        frame[column] = frame[column].astype("float64")
    return frame


def parse_dates(values: pd.Series) -> pd.Series:
    """Parse the feed's DD/MM/YYYY dates, also accepting ISO YYYY-MM-DD.

    Formats are tried explicitly: guessing with `dayfirst` silently swaps day
    and month on ISO strings.
    """
    text = values.astype("string").str.strip()
    parsed = pd.to_datetime(text, format="%d/%m/%Y", errors="coerce")
    leftover = parsed.isna() & text.notna()
    if leftover.any():
        parsed = parsed.where(~leftover, pd.to_datetime(text, format="%Y-%m-%d", errors="coerce"))
    return parsed.dt.normalize()


def _canonicalize_columns(raw: pd.DataFrame) -> pd.DataFrame:
    renamed = {}
    for column in raw.columns:
        target = schema.FIELD_ALIASES.get(str(column).strip().lower())
        if target is not None and target not in renamed.values():
            renamed[column] = target
    return raw.rename(columns=renamed)


def _clean_text(values: pd.Series) -> pd.Series:
    text = values.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    text = text.mask(text.isna() | (text == ""), schema.UNKNOWN)
    return text.astype("object")
