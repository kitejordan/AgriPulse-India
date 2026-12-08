"""Pure price analytics. No Streamlit, no disk: frames in, numbers out.

Conventions
  * Input frames use the canonical columns from `agripulse.schema`.
  * "Price" always means the modal price (the most common trade price) in
    rupees per quintal. A national figure is the *median* across mandis, which
    one mis-keyed price cannot drag around the way an average can.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum

import numpy as np
import pandas as pd

from agripulse import schema


class Trend(str, Enum):
    RISING = "rising"
    FALLING = "falling"
    FLAT = "flat"


class Swing(str, Enum):
    STEADY = "steady"
    MODERATE = "moderate"
    WILD = "wild"


@dataclass(frozen=True)
class Extreme:
    """The mandi at one end of today's price range."""

    market: str
    state: str
    price: float


@dataclass(frozen=True)
class Snapshot:
    """Where one crop's price stands on its most recent reporting day."""

    as_of: date
    price: float
    markets: int
    change_1d: float | None
    change_7d: float | None
    change_30d: float | None
    cheapest: Extreme | None
    costliest: Extreme | None


# --------------------------------------------------------------------- series
def daily_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Per-day national picture: median, middle-half band (q1..q3), mandi count."""
    columns = ["median", "q1", "q3", "markets"]
    if df.empty:
        return pd.DataFrame(columns=columns, index=pd.DatetimeIndex([], name="date"))
    grouped = df.groupby(schema.DATE, observed=True)
    out = pd.DataFrame(
        {
            "median": grouped[schema.MODAL_PRICE].median(),
            "q1": grouped[schema.MODAL_PRICE].quantile(0.25),
            "q3": grouped[schema.MODAL_PRICE].quantile(0.75),
            "markets": grouped[schema.MARKET].nunique(),
        }
    )
    out.index.name = "date"
    return out.sort_index()


def mandi_prices_on(df: pd.DataFrame, day: pd.Timestamp) -> pd.Series:
    """Each mandi's typical price on `day` (one value per mandi)."""
    rows = df[df[schema.DATE] == pd.Timestamp(day)]
    if rows.empty:
        return pd.Series(dtype=float)
    keys = [schema.STATE, schema.DISTRICT, schema.MARKET]
    return rows.groupby(keys, observed=True)[schema.MODAL_PRICE].median().dropna()


def percent_change(new: float | None, old: float | None) -> float | None:
    """Percent move from `old` to `new`; None when it cannot be computed."""
    if new is None or old is None or pd.isna(new) or pd.isna(old) or old == 0:
        return None
    return float((new - old) / old * 100)


def value_near(series: pd.Series, day: pd.Timestamp, max_gap_days: int) -> float | None:
    """Latest value on or before `day`, unless it is more than `max_gap_days` older."""
    earlier = series.loc[:day].dropna()
    if earlier.empty or (day - earlier.index[-1]).days > max_gap_days:
        return None
    return float(earlier.iloc[-1])


# ------------------------------------------------------------------- snapshot
def build_snapshot(df: pd.DataFrame) -> Snapshot | None:
    """Headline numbers for the crop in `df`, as of its most recent day."""
    if df.empty:
        return None
    summary = daily_summary(df)
    as_of = summary.index[-1]
    price = float(summary["median"].iloc[-1])
    median = summary["median"]

    previous = median.iloc[:-1]
    change_1d = percent_change(price, float(previous.iloc[-1])) if len(previous) else None

    today = df[df[schema.DATE] == as_of]
    by_market = (
        today.groupby([schema.MARKET, schema.STATE], observed=True)[schema.MODAL_PRICE].median().dropna()
    )
    cheapest = costliest = None
    if not by_market.empty:
        low, high = by_market.idxmin(), by_market.idxmax()
        cheapest = Extreme(str(low[0]), str(low[1]), float(by_market.loc[low]))
        costliest = Extreme(str(high[0]), str(high[1]), float(by_market.loc[high]))

    return Snapshot(
        as_of=as_of.date(),
        price=price,
        markets=int(summary["markets"].iloc[-1]),
        change_1d=change_1d,
        change_7d=percent_change(price, value_near(median, as_of - pd.Timedelta(days=7), 4)),
        change_30d=percent_change(price, value_near(median, as_of - pd.Timedelta(days=30), 7)),
        cheapest=cheapest,
        costliest=costliest,
    )


def classify_trend(change_pct: float | None, flat_below: float = 1.0) -> Trend | None:
    """Rising, falling or flat. `flat_below` is the percent move treated as noise."""
    if change_pct is None:
        return None
    if abs(change_pct) < flat_below:
        return Trend.FLAT
    return Trend.RISING if change_pct > 0 else Trend.FALLING


def classify_swing(summary: pd.DataFrame, lookback: int = 30) -> tuple[Swing, float] | None:
    """How jumpy daily prices have been, from the std-dev of daily % moves."""
    median = summary["median"].dropna().tail(lookback + 1)
    if len(median) < 8:
        return None
    moves = median.pct_change().dropna() * 100
    spread = float(moves.std())
    if spread < 1.5:
        return Swing.STEADY, spread
    if spread < 3.5:
        return Swing.MODERATE, spread
    return Swing.WILD, spread


# ------------------------------------------------------------------- regional
def regional_ranking(df: pd.DataFrame, by: str, window_days: int = 7, min_reports: int = 2) -> pd.DataFrame:
    """Typical recent price per State, District or Market, cheapest first.

    Uses the last `window_days` so a mandi that skipped today is still ranked.
    """
    columns = [by, "price", "reports"]
    if df.empty:
        return pd.DataFrame(columns=columns)
    end = df[schema.DATE].max()
    recent = df[df[schema.DATE] > end - pd.Timedelta(days=window_days)]
    keys = [by] if by == schema.STATE else [by, schema.STATE]
    grouped = recent.groupby(keys, observed=True)[schema.MODAL_PRICE]
    out = pd.DataFrame({"price": grouped.median(), "reports": grouped.count()}).reset_index()
    out = out[out["reports"] >= min_reports].sort_values("price").reset_index(drop=True)
    for column in keys:
        out[column] = out[column].astype(str)
    return out


# --------------------------------------------------------------------- movers
def price_movers(
    df: pd.DataFrame, window_days: int = 7, min_markets: int = 5, spark_days: int = 30
) -> pd.DataFrame:
    """Every crop's latest price, % change over `window_days`, and a small history.

    Crops reported by fewer than `min_markets` mandis on their latest day are
    left out: one mandi's price is not a market signal.
    """
    columns = ["Commodity", "price", "change", "markets", "history"]
    if df.empty:
        return pd.DataFrame(columns=columns)

    grouped = df.groupby([schema.COMMODITY, schema.DATE], observed=True)
    daily = pd.DataFrame(
        {
            "median": grouped[schema.MODAL_PRICE].median(),
            "markets": grouped[schema.MARKET].nunique(),
        }
    ).reset_index()
    wide = daily.pivot(index=schema.DATE, columns=schema.COMMODITY, values="median").sort_index()
    breadth = daily.pivot(index=schema.DATE, columns=schema.COMMODITY, values="markets").sort_index()

    as_of = wide.index.max()
    rows = []
    for crop in wide.columns:
        series = wide[crop].dropna()
        if series.empty or (as_of - series.index[-1]).days > 3:
            continue  # not reported recently
        markets = int(breadth[crop].loc[series.index[-1]])
        if markets < min_markets:
            continue
        latest = float(series.iloc[-1])
        before = value_near(series, series.index[-1] - pd.Timedelta(days=window_days), 4)
        history = series.loc[series.index[-1] - pd.Timedelta(days=spark_days) :]
        rows.append(
            {
                "Commodity": str(crop),
                "price": latest,
                "change": percent_change(latest, before),
                "markets": markets,
                "history": [float(v) for v in history.to_numpy()],
            }
        )
    return pd.DataFrame(rows, columns=columns)


# ------------------------------------------------------------------- seasonal
def seasonal_pattern(df: pd.DataFrame, min_span_days: int = 330) -> pd.DataFrame | None:
    """Typical price by calendar month, as an index where 100 = the crop's usual price.

    Needs close to a full year of history, otherwise a "season" is just a trend.
    """
    summary = daily_summary(df)
    if len(summary) < 60 or (summary.index[-1] - summary.index[0]).days < min_span_days:
        return None
    median = summary["median"]
    monthly = median.groupby(median.index.month).median()
    if len(monthly) < 12:
        return None
    out = (monthly / median.median() * 100).rename("index").reset_index()
    out.columns = ["month", "index"]
    return out


# -------------------------------------------------------------------- compare
def compare_crops(df: pd.DataFrame, crops: list[str]) -> pd.DataFrame:
    """Daily national price per crop, rebased so each starts at 100."""
    subset = df[df[schema.COMMODITY].isin(crops)]
    if subset.empty:
        return pd.DataFrame()
    wide = (
        subset.groupby([schema.DATE, schema.COMMODITY], observed=True)[schema.MODAL_PRICE]
        .median()
        .unstack(schema.COMMODITY)
        .sort_index()
    )
    wide.columns = [str(c) for c in wide.columns]
    wide = wide.ffill(limit=3)
    first = wide.apply(lambda s: s.dropna().iloc[0] if s.notna().any() else np.nan)
    return wide.divide(first) * 100
