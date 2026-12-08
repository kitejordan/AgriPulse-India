"""Shared test fixtures."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from agripulse import schema
from agripulse.store import PartitionedCsvStore
from agripulse.transform import clean_records


def raw_record(**overrides) -> dict:
    """One record shaped like the live API's JSON."""
    record = {
        "state": "Punjab",
        "district": "Ludhiana",
        "market": "Khanna",
        "commodity": "Wheat",
        "variety": "Dara",
        "grade": "FAQ",
        "arrival_date": "08/12/2026",
        "min_price": "2300",
        "max_price": "2600",
        "modal_price": "2450",
    }
    record.update(overrides)
    return record


@pytest.fixture
def make_record():
    return raw_record


@pytest.fixture
def store(tmp_path) -> PartitionedCsvStore:
    return PartitionedCsvStore(tmp_path / "prices")


@pytest.fixture
def clean_frame() -> pd.DataFrame:
    """Two markets, two days, clean and canonical."""
    records = [
        raw_record(),
        raw_record(market="Ludhiana", modal_price="2500"),
        raw_record(arrival_date="09/12/2026", modal_price="2480"),
        raw_record(arrival_date="09/12/2026", market="Ludhiana", modal_price="2520"),
    ]
    return clean_records(records).frame


def price_frame(rows: list[tuple]) -> pd.DataFrame:
    """Build a canonical frame from (date, crop, state, market, modal) tuples."""
    frame = pd.DataFrame(
        [
            {
                schema.STATE: state,
                schema.DISTRICT: "D",
                schema.MARKET: market,
                schema.COMMODITY: crop,
                schema.VARIETY: "V",
                schema.GRADE: "FAQ",
                schema.DATE: pd.Timestamp(day),
                schema.MIN_PRICE: modal * 0.9,
                schema.MAX_PRICE: modal * 1.1,
                schema.MODAL_PRICE: float(modal),
            }
            for day, crop, state, market, modal in rows
        ]
    )
    return frame


@pytest.fixture
def make_prices():
    return price_frame


@pytest.fixture
def wheat_series() -> pd.DataFrame:
    """40 days of Wheat in 6 markets with a steady +10 rupee/day climb."""
    days = pd.date_range(end=date(2026, 12, 8), periods=40)
    markets = [
        ("Punjab", "Khanna"),
        ("Punjab", "Amritsar"),
        ("Haryana", "Karnal"),
        ("Bihar", "Gaya"),
        ("Gujarat", "Rajkot"),
        ("Kerala", "Thrissur"),
    ]
    rows = []
    for i, day in enumerate(days):
        for j, (state, market) in enumerate(markets):
            rows.append((day, "Wheat", state, market, 2000 + 10 * i + 20 * j))
    return price_frame(rows)
