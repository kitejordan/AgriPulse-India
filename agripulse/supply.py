"""Area, production and yield by state, crop and year.

Mandi prices change daily; this is the slow side of the story: how much of each
crop India grows, where, and how that has changed since the 1960s. The figures
are official (Department of Agriculture and Farmers Welfare, published on UPAg)
and are kept in one small file, `data/reference/upag_apy.csv.gz`, that is
refreshed once or twice a year. Nothing here talks to the network.

All functions are pure pandas: they take the frame from `load_supply` and return
plain frames or numbers, so they are easy to test and the UI stays thin.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Final

import pandas as pd

from agripulse.config import PROJECT_ROOT

REFERENCE_FILE: Final = PROJECT_ROOT / "data" / "reference" / "upag_apy.csv.gz"

STATE: Final = "state"
YEAR: Final = "year"
SEASON: Final = "season"
CROP: Final = "crop"
AREA: Final = "area"
PRODUCTION: Final = "production"
YIELD: Final = "yield"
ESTIMATE: Final = "estimate"
START: Final = "start"  # first calendar year of the crop year: "2024-25" -> 2024

COLUMNS: Final = (STATE, YEAR, SEASON, CROP, AREA, PRODUCTION, YIELD, ESTIMATE)

INDIA: Final = "All India"
ALL_SEASONS: Final = "Total"
SEASON_ORDER: Final = ("Kharif", "Rabi", "Summer")
FINAL: Final = "F"
ADVANCE: Final = "A"

#: Crops whose production is counted in bales (170 kg for cotton, 180 kg for jute and mesta).
BALE_CROPS: Final = frozenset({"Cotton", "Jute", "Mesta", "Jute & Mesta", "Sannhemp"})

#: Agmarknet commodity name -> the crop it comes from in the official statistics.
#: Fruit, vegetables, spices and animal products are not covered by this dataset.
CROP_FOR: Final[dict[str, str]] = {
    "Paddy(Common)": "Rice",
    "Paddy(Basmati)": "Rice",
    "Paddy(Fine/Superfine/Grade A)": "Rice",
    "Rice": "Rice",
    "Rice(Fine/Superfine/Grade A)": "Rice",
    "Broken Rice": "Rice",
    "Wheat": "Wheat",
    "Maize": "Maize",
    "Bajra(Pearl Millet/Cumbu)": "Bajra",
    "Jowar(Sorghum)": "Jowar",
    "Barley(Jau)": "Barley",
    "Ragi(Finger Millet)": "Ragi",
    "Kodo Millet(Varagu)": "Small Millets",
    "Thinai(Italian Millet)": "Small Millets",
    "Bengal Gram(Gram)(Whole)": "Gram",
    "Bengal Gram Dal(Chana Dal)": "Gram",
    "Kabuli Chana(Chickpeas-White)": "Gram",
    "Red gram/Arhar/Tur(whole)": "Tur",
    "Red gram split/Arhar dal/Tur dal": "Tur",
    "Pegeon Pea(Arhar Fali)": "Tur",
    "Black Gram(Urd Beans)(Whole)": "Urad",
    "Black Gram Dal(Urd Dal)": "Urad",
    "Green Gram(Moong)(Whole)": "Moong",
    "Green Gram Dal(Moong Dal)": "Moong",
    "Lentil(Masur)(Whole)": "Lentil",
    "Masur Dal": "Lentil",
    "Peas(Dry)": "Other Pulses",
    "Field Pea": "Other Pulses",
    "Kulthi(Horse Gram)": "Other Pulses",
    "Cowpea(Lobia/Karamani)": "Other Pulses",
    "Moath Dal": "Other Pulses",
    "Other Pulses": "Other Pulses",
    "Groundnut": "Groundnut",
    "Ground Nut Seed": "Groundnut",
    "Groundnut pods(raw)": "Groundnut",
    "Groundnut(Split)": "Groundnut",
    "Castor Seed": "Castorseed",
    "Sesamum(Sesame,Gingelly,Til)": "Sesamum",
    "Niger Seed(Ramtil)": "Nigerseed",
    "Soyabean": "Soybean",
    "Sunflower/Sunflower Seed": "Sunflower",
    "Mustard": "Rapeseed & Mustard",
    "Indian Colza(Sarson)": "Rapeseed & Mustard",
    "Linseed": "Linseed",
    "Sugarcane": "Sugarcane",
    "Cotton": "Cotton",
    "Jute": "Jute",
    "Tobacco": "Tobacco",
    "Guar": "Guarseed",
    "Guar Seed(Cluster Beans Seed)": "Guarseed",
}

#: The price feed spells some states differently from the official statistics.
STATE_ALIASES: Final[dict[str, str]] = {
    "Chattisgarh": "Chhattisgarh",
    "Keralam": "Kerala",
    "NCT of Delhi": "Delhi",
    "Pondicherry": "Puducherry",
    "Andaman and Nicobar": "Andaman and Nicobar Islands",
}


class Measure(str, Enum):
    """What the charts show. The value is the label people see."""

    PRODUCTION = "How much is grown"
    AREA = "Land used"
    YIELD = "Yield per hectare"

    @property
    def column(self) -> str:
        return {Measure.PRODUCTION: PRODUCTION, Measure.AREA: AREA, Measure.YIELD: YIELD}[self]

    @property
    def is_share(self) -> bool:
        """Production and area add up across states; yield does not."""
        return self is not Measure.YIELD


def crop_for(commodity: str) -> str | None:
    """The official crop behind a mandi commodity, or None when it is not covered."""
    return CROP_FOR.get(commodity)


def state_for(price_state: str) -> str:
    """The official spelling of a state name from the price feed."""
    return STATE_ALIASES.get(price_state, price_state)


def production_unit(crop: str) -> str:
    return "lakh bales" if crop in BALE_CROPS else "lakh tonnes"


def unit_label(measure: Measure, crop: str) -> str:
    """Plural unit as it appears next to a number."""
    return {
        Measure.PRODUCTION: production_unit(crop),
        Measure.AREA: "lakh hectares",
        Measure.YIELD: "kg per hectare",
    }[measure]


def fingerprint(path: Path | None = None) -> tuple[int, int]:
    """(modified time, size) of the reference file, or (0, 0) when it is missing. A cache key."""
    path = REFERENCE_FILE if path is None else path
    if not path.is_file():
        return (0, 0)
    info = path.stat()
    return (info.st_mtime_ns, info.st_size)


def empty_frame() -> pd.DataFrame:
    frame = pd.DataFrame({c: pd.Series(dtype="object") for c in COLUMNS})
    for column in (AREA, PRODUCTION, YIELD):
        frame[column] = frame[column].astype("float64")
    frame[START] = pd.Series(dtype="int64")
    return frame


def load_supply(path: Path | None = None) -> pd.DataFrame:
    """Read the reference file. A missing file gives an empty frame, never an error."""
    path = REFERENCE_FILE if path is None else path
    if not path.is_file():
        return empty_frame()
    frame = pd.read_csv(path, dtype={STATE: "string", YEAR: "string", SEASON: "string", CROP: "string"})
    missing = set(COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"{path.name} is missing columns: {', '.join(sorted(missing))}")
    frame = frame[list(COLUMNS)].copy()
    for column in (STATE, YEAR, SEASON, CROP, ESTIMATE):
        frame[column] = frame[column].astype(str)
    frame[STATE] = frame[STATE].str.replace(" And ", " and ", regex=False)
    frame[START] = frame[YEAR].str[:4].astype(int)
    return frame


def build_extract(raw: pd.DataFrame) -> pd.DataFrame:
    """Turn the long UPAg export into the compact file kept in the repository.

    `raw` has columns state, year, season, crop, kind, area, production, yield, estimate.
    Rows for groups such as 'Total Cereals' are dropped: they are sums of crops and
    would double count if mixed in with them.
    """
    keep = raw[raw["kind"].isin(["crop", "season_total"])]
    out = keep[list(COLUMNS)].drop_duplicates([STATE, YEAR, SEASON, CROP])
    return out.sort_values([STATE, CROP, YEAR, SEASON]).reset_index(drop=True)


# ----------------------------------------------------------------- selecting
def crop_rows(frame: pd.DataFrame, crop: str) -> pd.DataFrame:
    return frame[frame[CROP] == crop]


def covered_crops(frame: pd.DataFrame) -> list[str]:
    return sorted(frame[CROP].unique())


def final_years(frame: pd.DataFrame, crop: str) -> list[str]:
    """Crop years with final figures for India, oldest first."""
    rows = crop_rows(frame, crop)
    rows = rows[(rows[STATE] == INDIA) & (rows[SEASON] == ALL_SEASONS) & (rows[ESTIMATE] == FINAL)]
    return list(rows.sort_values(START)[YEAR].unique())


def latest_final_year(frame: pd.DataFrame, crop: str) -> str | None:
    years = final_years(frame, crop)
    return years[-1] if years else None


def seasons_for(frame: pd.DataFrame, crop: str, year: str) -> list[str]:
    """Seasons the crop was grown in, in calendar order, for India in that year."""
    rows = crop_rows(frame, crop)
    rows = rows[(rows[STATE] == INDIA) & (rows[YEAR] == year) & (rows[SEASON] != ALL_SEASONS)]
    present = set(rows.loc[rows[AREA].fillna(0) + rows[PRODUCTION].fillna(0) > 0, SEASON])
    return [s for s in SEASON_ORDER if s in present]


def value_for(
    frame: pd.DataFrame, crop: str, state: str, year: str, season: str, measure: Measure
) -> float | None:
    """One figure, or None when the state did not grow the crop that year."""
    rows = frame[
        (frame[CROP] == crop) & (frame[STATE] == state) & (frame[YEAR] == year) & (frame[SEASON] == season)
    ]
    if rows.empty:
        return None
    value = rows.iloc[0][measure.column]
    return None if pd.isna(value) else float(value)


# ------------------------------------------------------------------- rankings
#: A state must grow at least this share of India's area before it can top a yield ranking,
#: so a tiny plot with a freak yield does not lead the list.
MIN_AREA_SHARE_FOR_YIELD: Final = 0.5


def ranking(frame: pd.DataFrame, crop: str, year: str, season: str, measure: Measure) -> pd.DataFrame:
    """States ranked by `measure`. Columns: state, value, share (of India, NaN for yield), rank."""
    rows = frame[
        (frame[CROP] == crop) & (frame[YEAR] == year) & (frame[SEASON] == season) & (frame[STATE] != INDIA)
    ]
    india_area = value_for(frame, crop, INDIA, year, season, Measure.AREA)
    if measure is Measure.YIELD and india_area:
        floor = india_area * MIN_AREA_SHARE_FOR_YIELD / 100
        rows = rows[rows[AREA].fillna(0) >= floor]
    values = rows.set_index(STATE)[measure.column].dropna()
    values = values[values > 0].sort_values(ascending=False)
    table = pd.DataFrame({STATE: values.index.astype(str), "value": values.to_numpy(dtype=float)})
    india = value_for(frame, crop, INDIA, year, season, measure)
    if measure.is_share and india and india > 0:
        table["share"] = table["value"] / india * 100
    else:
        table["share"] = float("nan")
    table["rank"] = range(1, len(table) + 1)
    return table


@dataclass(frozen=True)
class Headline:
    """The facts for the sentence at the top of the tab."""

    crop: str
    year: str
    season: str
    measure: Measure
    india: float | None
    top_state: str | None
    top_value: float | None
    top_share: float | None
    top_three_share: float | None
    state: str | None  # the state the person chose, if it grows the crop
    state_value: float | None
    state_rank: int | None
    state_share: float | None
    growers: int  # how many states grew it


def headline(
    frame: pd.DataFrame, crop: str, year: str, season: str, measure: Measure, state: str | None
) -> Headline:
    table = ranking(frame, crop, year, season, measure)
    top = table.iloc[0] if not table.empty else None
    top3 = table["share"].head(3).sum() if measure.is_share and not table.empty else float("nan")
    chosen = table[table[STATE] == state] if state else table.iloc[0:0]
    one = chosen.iloc[0] if not chosen.empty else None
    return Headline(
        crop=crop,
        year=year,
        season=season,
        measure=measure,
        india=value_for(frame, crop, INDIA, year, season, measure),
        top_state=None if top is None else str(top[STATE]),
        top_value=None if top is None else float(top["value"]),
        top_share=None if top is None or pd.isna(top["share"]) else float(top["share"]),
        top_three_share=None if pd.isna(top3) else float(top3),
        state=state if one is not None else None,
        state_value=None if one is None else float(one["value"]),
        state_rank=None if one is None else int(one["rank"]),
        state_share=None if one is None or pd.isna(one["share"]) else float(one["share"]),
        growers=len(table),
    )


# --------------------------------------------------------------------- change
def change_since(
    frame: pd.DataFrame,
    crop: str,
    state: str,
    season: str,
    measure: Measure,
    year: str,
    years_back: int = 5,
) -> float | None:
    """Percent change from `years_back` crop years earlier, or None when either year is missing."""
    start = int(year[:4])
    earlier = f"{start - years_back}-{str(start - years_back + 1)[-2:]}"
    now = value_for(frame, crop, state, year, season, measure)
    then = value_for(frame, crop, state, earlier, season, measure)
    if now is None or then is None or then == 0:
        return None
    return (now - then) / then * 100


def trend(
    frame: pd.DataFrame,
    crop: str,
    season: str,
    measure: Measure,
    states: list[str],
    last_year: str | None = None,
) -> pd.DataFrame:
    """One column per state, indexed by the first calendar year of each crop year. Final figures only."""
    rows = frame[
        (frame[CROP] == crop)
        & (frame[SEASON] == season)
        & (frame[STATE].isin(states))
        & (frame[ESTIMATE] == FINAL)
    ]
    if last_year is not None:
        rows = rows[rows[START] <= int(last_year[:4])]
    wide = rows.pivot_table(index=START, columns=STATE, values=measure.column, aggfunc="first").sort_index()
    return wide[[s for s in states if s in wide.columns]]


def season_split(frame: pd.DataFrame, crop: str, state: str, year: str) -> pd.DataFrame:
    """Production and area per season for one state: columns season, production, area, share."""
    rows = frame[
        (frame[CROP] == crop)
        & (frame[STATE] == state)
        & (frame[YEAR] == year)
        & (frame[SEASON].isin(SEASON_ORDER))
    ]
    rows = rows.assign(_order=rows[SEASON].map({s: i for i, s in enumerate(SEASON_ORDER)})).sort_values(
        "_order"
    )
    out = rows[[SEASON, PRODUCTION, AREA]].copy()
    out = out[out[PRODUCTION].fillna(0) > 0]
    total = out[PRODUCTION].sum()
    out["share"] = out[PRODUCTION] / total * 100 if total > 0 else float("nan")
    return out.reset_index(drop=True)


@dataclass(frozen=True)
class EarlyEstimate:
    """The first advance estimate for a season that is still under way."""

    year: str
    season: str
    value: float
    previous_year: str
    previous_value: float

    @property
    def change(self) -> float:
        return (self.value - self.previous_value) / self.previous_value * 100


def early_estimate(
    frame: pd.DataFrame, crop: str, measure: Measure = Measure.PRODUCTION
) -> EarlyEstimate | None:
    """All-India advance figure for the running season, with last year's final figure beside it."""
    rows = crop_rows(frame, crop)
    adv = rows[(rows[STATE] == INDIA) & (rows[ESTIMATE] == ADVANCE) & (rows[SEASON] != ALL_SEASONS)]
    adv = adv[adv[measure.column].notna()]
    if adv.empty:
        return None
    row = adv.sort_values(START).iloc[-1]
    prev_start = int(row[YEAR][:4]) - 1
    prev_year = f"{prev_start}-{str(prev_start + 1)[-2:]}"
    previous = value_for(frame, crop, INDIA, prev_year, str(row[SEASON]), measure)
    if previous is None or previous == 0:
        return None
    return EarlyEstimate(str(row[YEAR]), str(row[SEASON]), float(row[measure.column]), prev_year, previous)
