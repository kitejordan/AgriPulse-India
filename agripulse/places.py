"""Places: labelling, comparing and explaining gaps. Pure pandas, no Streamlit.

A "place" is a state, a district or a mandi. Everything here works on the
canonical columns from `agripulse.schema`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Final

import pandas as pd

from agripulse import schema
from agripulse.analytics import percent_change, value_near
from agripulse.filters import ALL, Selection

STATE_LEVEL: Final = "State"
DISTRICT_LEVEL: Final = "District"
MANDI_LEVEL: Final = "Mandi"
LEVELS: Final[tuple[str, ...]] = (STATE_LEVEL, DISTRICT_LEVEL, MANDI_LEVEL)

_KEYS: Final[dict[str, list[str]]] = {
    STATE_LEVEL: [schema.STATE],
    DISTRICT_LEVEL: [schema.DISTRICT, schema.STATE],
    MANDI_LEVEL: [schema.MARKET, schema.DISTRICT],
}


# ------------------------------------------------------------------- labelling
def place_labels(df: pd.DataFrame, level: str) -> pd.Series:
    """One readable name per row: 'Punjab', 'Rewa, Madhya Pradesh' or 'Rewa APMC, Rewa'."""
    keys = _KEYS[level]
    label = df[keys[0]].astype(str)
    for column in keys[1:]:
        label = label + ", " + df[column].astype(str)
    return label


def narrow_pool(df: pd.DataFrame, selection: Selection, level: str) -> pd.DataFrame:
    """Rows a comparison at `level` should draw from, following the person's own choices.

    States always cover the country. Districts stay inside a chosen state, and
    mandis stay inside a chosen district (or else a chosen state).
    """
    if level == DISTRICT_LEVEL and selection.state != ALL:
        return df[df[schema.STATE] == selection.state]
    if level == MANDI_LEVEL:
        if selection.district != ALL:
            return df[df[schema.DISTRICT] == selection.district]
        if selection.state != ALL:
            return df[df[schema.STATE] == selection.state]
    return df


def places_by_reports(df: pd.DataFrame, level: str) -> list[str]:
    """Place names for `level`, those with the most reports first."""
    if df.empty:
        return []
    counts = place_labels(df, level).value_counts()
    return [str(name) for name in counts.index[counts > 0]]


def own_place_label(selection: Selection, level: str) -> str | None:
    """The person's chosen place written as a label for `level`, if they chose one that deep."""
    if level == STATE_LEVEL and selection.state != ALL:
        return selection.state
    if level == DISTRICT_LEVEL and selection.district != ALL and selection.state != ALL:
        return f"{selection.district}, {selection.state}"
    return None


# ------------------------------------------------------------------ comparison
def daily_by_place(df: pd.DataFrame, level: str, places: list[str]) -> pd.DataFrame:
    """Typical (median modal) price per day for each chosen place. Columns are place names."""
    if df.empty or not places:
        return pd.DataFrame()
    labels = place_labels(df, level)
    keep = labels.isin(places).to_numpy()
    if not keep.any():
        return pd.DataFrame()
    tidy = pd.DataFrame(
        {
            "date": df[schema.DATE].to_numpy()[keep],
            "place": labels.to_numpy()[keep],
            "price": df[schema.MODAL_PRICE].to_numpy()[keep],
        }
    )
    wide = tidy.groupby(["date", "place"])["price"].median().unstack("place").sort_index()
    wide.columns = [str(c) for c in wide.columns]
    return wide.reindex(columns=[p for p in places if p in wide.columns])


def national_daily(df: pd.DataFrame) -> pd.Series:
    """Typical price per day across everything in `df`."""
    return df.groupby(schema.DATE, observed=True)[schema.MODAL_PRICE].median().sort_index()


def comparison_table(
    daily: pd.DataFrame, national: pd.Series, reports: pd.Series | None = None
) -> pd.DataFrame:
    """One row per place: latest price, gap to the all-India price, weekly and monthly change."""
    columns = ["Place", "price", "vs_india", "change_7d", "change_30d", "last_report", "reports"]
    rows = []
    for place in daily.columns:
        series = daily[place].dropna()
        if series.empty:
            continue
        day = series.index[-1]
        price = float(series.iloc[-1])
        rows.append(
            {
                "Place": place,
                "price": price,
                "vs_india": percent_change(price, value_near(national, day, 3)),
                "change_7d": percent_change(price, value_near(series, day - pd.Timedelta(days=7), 4)),
                "change_30d": percent_change(price, value_near(series, day - pd.Timedelta(days=30), 7)),
                "last_report": day.date(),
                "reports": int(reports.get(place, 0)) if reports is not None else 0,
            }
        )
    table = pd.DataFrame(rows, columns=columns)
    for column in ("price", "vs_india", "change_7d", "change_30d"):
        table[column] = table[column].astype(float)  # None becomes NaN so it shows blank, not "None"
    return table


# ------------------------------------------------------------------------ gaps
@dataclass(frozen=True)
class Gap:
    """Why a crop has no prices at a place, in terms a person can act on."""

    place: str  # "Rewa district" or "Rewa mandi" or "Kerala"
    crop: str
    reports_instead: list[str]  # crops the place does report, most frequent first
    nearby: list[str]  # other places in the same area that report the crop
    days_of_data: int  # how long we have been collecting, to judge "not yet"


def _place_name(selection: Selection) -> str:
    if selection.market != ALL:
        return f"{selection.market} mandi"
    if selection.district != ALL:
        return f"{selection.district} district"
    return selection.state


def _place_rows(df: pd.DataFrame, selection: Selection) -> pd.DataFrame:
    mask = pd.Series(True, index=df.index)
    if selection.state != ALL:
        mask &= df[schema.STATE] == selection.state
    if selection.district != ALL:
        mask &= df[schema.DISTRICT] == selection.district
    if selection.market != ALL:
        mask &= df[schema.MARKET] == selection.market
    return df[mask]


def _top_names(df: pd.DataFrame, column: str) -> list[str]:
    counts = df[column].astype(str).value_counts()
    return [str(name) for name in counts.index[counts > 0]]


def _nearby_places(crop_rows: pd.DataFrame, selection: Selection) -> list[str]:
    """Names of places near the chosen one that do report the crop, most-reported first.

    Plain names, because the surrounding sentence already says which area they are in.
    """
    if selection.market != ALL:
        area = crop_rows
        if selection.district != ALL:
            area = crop_rows[crop_rows[schema.DISTRICT] == selection.district]
        if area.empty and selection.state != ALL:
            area = crop_rows[crop_rows[schema.STATE] == selection.state]
        return _top_names(area, schema.MARKET)
    if selection.district != ALL:
        area = crop_rows
        if selection.state != ALL:
            area = crop_rows[crop_rows[schema.STATE] == selection.state]
        return _top_names(area, schema.DISTRICT)
    return _top_names(crop_rows, schema.STATE)


def explain_gap(all_data: pd.DataFrame, selection: Selection, nearby_limit: int = 4) -> Gap | None:
    """Explain why `selection.crop` has no rows at the chosen place. None if it does have rows."""
    place_rows = _place_rows(all_data, selection)
    if (place_rows[schema.COMMODITY] == selection.crop).any():
        return None

    crops = place_rows[schema.COMMODITY].value_counts()
    reports_instead = [str(c) for c in crops.index[crops > 0]][:6]

    nearby = _nearby_places(all_data[all_data[schema.COMMODITY] == selection.crop], selection)

    days = 0
    if not all_data.empty:
        days = (all_data[schema.DATE].max() - all_data[schema.DATE].min()).days + 1
    return Gap(
        place=_place_name(selection),
        crop=selection.crop,
        reports_instead=reports_instead,
        nearby=nearby[:nearby_limit],
        days_of_data=days,
    )


def last_report(df: pd.DataFrame) -> date | None:
    """Date of the newest row, or None for an empty frame."""
    if df.empty:
        return None
    return df[schema.DATE].max().date()
