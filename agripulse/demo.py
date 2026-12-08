"""Synthetic mandi prices for previewing the dashboard.

This is NOT real data. It is shaped like the real feed (same columns, plausible
price levels, seasons, state differences and shocks) so the dashboard can be
explored before the first real sync. The app labels it clearly whenever it is
shown.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

from agripulse import schema

# state -> district -> markets
GEOGRAPHY: dict[str, dict[str, list[str]]] = {
    "Punjab": {"Ludhiana": ["Khanna", "Ludhiana"], "Amritsar": ["Amritsar"], "Patiala": ["Rajpura"]},
    "Haryana": {"Karnal": ["Karnal"], "Hisar": ["Hisar"], "Sonipat": ["Ganaur"]},
    "Uttar Pradesh": {
        "Lucknow": ["Lucknow"],
        "Agra": ["Agra"],
        "Kanpur Nagar": ["Kanpur"],
        "Varanasi": ["Varanasi"],
    },
    "Madhya Pradesh": {"Indore": ["Indore"], "Bhopal": ["Bhopal"], "Ujjain": ["Ujjain"]},
    "Rajasthan": {"Jaipur": ["Jaipur"], "Kota": ["Kota"], "Jodhpur": ["Jodhpur"]},
    "Gujarat": {"Rajkot": ["Rajkot"], "Ahmedabad": ["Ahmedabad"], "Junagadh": ["Junagadh"]},
    "Maharashtra": {
        "Pune": ["Pune"],
        "Nashik": ["Lasalgaon"],
        "Nagpur": ["Nagpur"],
        "Kolhapur": ["Kolhapur"],
    },
    "Karnataka": {"Bangalore": ["Bengaluru"], "Dharwad": ["Hubli"], "Belgaum": ["Belagavi"]},
    "Andhra Pradesh": {"Guntur": ["Guntur"], "Kurnool": ["Kurnool"]},
    "Telangana": {"Hyderabad": ["Bowenpally"], "Warangal": ["Warangal"]},
    "Tamil Nadu": {"Chennai": ["Koyambedu"], "Coimbatore": ["Coimbatore"], "Erode": ["Erode"]},
    "Kerala": {"Ernakulam": ["Ernakulam"], "Thrissur": ["Thrissur"]},
    "West Bengal": {"Kolkata": ["Kolkata"], "Burdwan": ["Burdwan"]},
    "Bihar": {"Patna": ["Patna"], "Gaya": ["Gaya"]},
    "Odisha": {"Cuttack": ["Cuttack"], "Bargarh": ["Bargarh"]},
    "Assam": {"Kamrup": ["Guwahati"]},
    "Chhattisgarh": {"Raipur": ["Raipur"]},
    "Jharkhand": {"Ranchi": ["Ranchi"]},
}


@dataclass(frozen=True)
class _Crop:
    name: str
    varieties: tuple[str, ...]
    base: float  # Rs per quintal
    season_amp: float  # +/- fraction of base over the year
    peak_month: int  # month when the seasonal swing peaks
    volatility: float  # day-to-day noise of the national trend
    shock_chance: float  # chance per day of a sudden jump


_CROPS: tuple[_Crop, ...] = (
    _Crop("Wheat", ("Dara", "Lokwan"), 2450, 0.05, 8, 0.004, 0.001),
    _Crop("Rice", ("Common", "Sona Masoori"), 3300, 0.04, 7, 0.003, 0.001),
    _Crop("Maize", ("Hybrid", "Local"), 2150, 0.08, 7, 0.005, 0.002),
    _Crop("Onion", ("Red", "Pusa Red"), 1900, 0.32, 10, 0.012, 0.006),
    _Crop("Potato", ("Jyoti", "Other"), 1700, 0.20, 8, 0.008, 0.003),
    _Crop("Tomato", ("Hybrid", "Local"), 2300, 0.42, 7, 0.02, 0.008),
    _Crop("Soyabean", ("Yellow", "Black"), 4700, 0.08, 9, 0.006, 0.002),
    _Crop("Groundnut", ("Bold", "Java"), 6200, 0.07, 6, 0.005, 0.002),
    _Crop("Mustard", ("Black", "Yellow"), 5600, 0.06, 9, 0.005, 0.002),
    _Crop("Cotton", ("Medium Staple", "Long Staple"), 7200, 0.06, 8, 0.005, 0.002),
    _Crop("Turmeric", ("Finger", "Bulb"), 14000, 0.10, 7, 0.007, 0.003),
    _Crop("Dry Chillies", ("Teja", "Guntur"), 15500, 0.12, 11, 0.008, 0.003),
    _Crop("Bengal Gram(Gram)(Whole)", ("Desi", "Kabuli"), 5900, 0.06, 8, 0.005, 0.002),
    _Crop("Arhar (Tur/Red Gram)(Whole)", ("Local", "Maharashtra"), 7500, 0.09, 9, 0.006, 0.002),
)

GRADE = "FAQ"


def generate_demo_prices(days: int = 540, end: date | None = None, seed: int = 7) -> pd.DataFrame:
    """Build `days` days of synthetic prices ending on `end` (default: today)."""
    if days < 1:
        raise ValueError("days must be at least 1")
    rng = np.random.default_rng(seed)
    end = end or datetime.now(timezone(timedelta(hours=5, minutes=30))).date()  # India time
    dates = pd.date_range(end=pd.Timestamp(end), periods=days, freq="D")

    markets = [
        (state, district, market)
        for state, districts in GEOGRAPHY.items()
        for district, names in districts.items()
        for market in names
    ]
    state_names = list(GEOGRAPHY)

    pair_rows: list[tuple[int, int, int]] = []  # (crop, market, variety)
    pair_factor: list[float] = []
    for c_idx, crop in enumerate(_CROPS):
        state_factor = dict(zip(state_names, rng.lognormal(0, 0.08, len(state_names)), strict=True))
        chosen = rng.random(len(markets)) < 0.55
        chosen[rng.choice(len(markets), size=8, replace=False)] = True  # every crop is widely traded
        for m_idx in np.flatnonzero(chosen):
            market_factor = rng.lognormal(0, 0.04)
            for v_idx in range(len(crop.varieties)):
                variety_factor = 1.0 + 0.07 * v_idx
                pair_rows.append((c_idx, int(m_idx), v_idx))
                pair_factor.append(state_factor[markets[m_idx][0]] * market_factor * variety_factor)
    pairs = np.array(pair_rows)
    factors = np.array(pair_factor)

    trend = np.vstack([_national_trend(crop, dates, rng) for crop in _CROPS])  # crops x days

    n_pairs, n_days = len(pairs), len(dates)
    pair_idx = np.repeat(np.arange(n_pairs), n_days)
    day_idx = np.tile(np.arange(n_days), n_pairs)

    sunday = dates.dayofweek.to_numpy() == 6
    report_chance = np.where(sunday, 0.3, 0.9)[day_idx]
    keep = rng.random(len(pair_idx)) < report_chance
    pair_idx, day_idx = pair_idx[keep], day_idx[keep]

    crop_idx = pairs[pair_idx, 0]
    noise = rng.lognormal(0, 0.015, len(pair_idx))
    modal = trend[crop_idx, day_idx] * factors[pair_idx] * noise
    modal = np.maximum(10.0, np.round(modal / 10) * 10)
    low = np.round(modal * rng.uniform(0.88, 0.97, len(modal)) / 10) * 10
    high = np.round(modal * rng.uniform(1.03, 1.12, len(modal)) / 10) * 10

    market_idx = pairs[pair_idx, 1]
    variety_idx = pairs[pair_idx, 2]
    market_arr = np.array(markets, dtype=object)
    frame = pd.DataFrame(
        {
            schema.STATE: market_arr[market_idx, 0],
            schema.DISTRICT: market_arr[market_idx, 1],
            schema.MARKET: market_arr[market_idx, 2],
            schema.COMMODITY: np.array([c.name for c in _CROPS], dtype=object)[crop_idx],
            schema.VARIETY: [_CROPS[c].varieties[v] for c, v in zip(crop_idx, variety_idx, strict=True)],
            schema.GRADE: GRADE,
            schema.DATE: dates[day_idx],
            schema.MIN_PRICE: low,
            schema.MAX_PRICE: high,
            schema.MODAL_PRICE: modal,
        }
    )
    for column in schema.TEXT_COLUMNS:
        frame[column] = frame[column].astype("category")
    return frame.sort_values([schema.DATE, schema.STATE, schema.COMMODITY]).reset_index(drop=True)


def _national_trend(crop: _Crop, dates: pd.DatetimeIndex, rng: np.random.Generator) -> np.ndarray:
    """Seasonal swing x slow inflation x mean-reverting noise x occasional shocks."""
    n = len(dates)
    day_of_year = dates.dayofyear.to_numpy()
    peak_day = (crop.peak_month - 1) * 30.4 + 15
    seasonal = 1 + crop.season_amp * np.cos(2 * np.pi * (day_of_year - peak_day) / 365.25)
    inflation = 1.05 ** (np.arange(n) / 365.25)

    state = np.zeros(n)
    shocks = rng.random(n) < crop.shock_chance
    jumps = rng.choice([-1, 1], size=n) * rng.uniform(0.10, 0.25, size=n)
    shocks_impact = np.where(shocks, jumps, 0.0)
    kicks = rng.normal(0, crop.volatility, n)
    for t in range(1, n):
        state[t] = 0.97 * state[t - 1] + kicks[t] + shocks_impact[t]
    return crop.base * seasonal * inflation * np.exp(state)


def write_demo_archive(root, days: int = 540, end: date | None = None, seed: int = 7) -> int:
    """Write demo data into a store directory for inspection. Returns rows written."""
    from agripulse.store import (
        PartitionedCsvStore,  # local import: keeps demo importable without disk use
    )

    frame = generate_demo_prices(days=days, end=end, seed=seed)
    for column in schema.TEXT_COLUMNS:
        frame[column] = frame[column].astype("object")
    PartitionedCsvStore(root).write(frame)
    return len(frame)
