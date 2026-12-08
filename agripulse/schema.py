"""Canonical column names and the rules that map raw API fields onto them.

Every other module imports names from here, so a column is only ever spelled
in one place.
"""

from __future__ import annotations

from typing import Final

STATE: Final = "State"
DISTRICT: Final = "District"
MARKET: Final = "Market"
COMMODITY: Final = "Commodity"
VARIETY: Final = "Variety"
GRADE: Final = "Grade"
DATE: Final = "Arrival_Date"
MIN_PRICE: Final = "Min_Price"
MAX_PRICE: Final = "Max_Price"
MODAL_PRICE: Final = "Modal_Price"

#: Column order of every stored CSV.
COLUMNS: Final[tuple[str, ...]] = (
    STATE,
    DISTRICT,
    MARKET,
    COMMODITY,
    VARIETY,
    GRADE,
    DATE,
    MIN_PRICE,
    MAX_PRICE,
    MODAL_PRICE,
)

#: Text columns (stored as pandas categoricals in memory to save RAM).
TEXT_COLUMNS: Final[tuple[str, ...]] = (STATE, DISTRICT, MARKET, COMMODITY, VARIETY, GRADE)

PRICE_COLUMNS: Final[tuple[str, ...]] = (MIN_PRICE, MAX_PRICE, MODAL_PRICE)

#: One mandi reports at most one row per key per day; used to drop repeats.
KEY_COLUMNS: Final[tuple[str, ...]] = (STATE, DISTRICT, MARKET, COMMODITY, VARIETY, GRADE, DATE)

#: Columns without which a row is useless and the whole batch is rejected.
REQUIRED_COLUMNS: Final[tuple[str, ...]] = (STATE, MARKET, COMMODITY, DATE, MODAL_PRICE)

#: Placeholder for a text value the source left blank.
UNKNOWN: Final = "Unknown"

#: Raw API field name (lower-cased) -> canonical column. The government feed
#: has used several spellings over the years, so we accept all we know about.
FIELD_ALIASES: Final[dict[str, str]] = {
    "state": STATE,
    "state_name": STATE,
    "district": DISTRICT,
    "district_name": DISTRICT,
    "market": MARKET,
    "market_name": MARKET,
    "market_center": MARKET,
    "commodity": COMMODITY,
    "commodity_name": COMMODITY,
    "variety": VARIETY,
    "grade": GRADE,
    "arrival_date": DATE,
    "report_date": DATE,
    "date": DATE,
    "min_price": MIN_PRICE,
    "min_x0020_price": MIN_PRICE,
    "max_price": MAX_PRICE,
    "max_x0020_price": MAX_PRICE,
    "modal_price": MODAL_PRICE,
    "modal_x0020_price": MODAL_PRICE,
}

#: Prices are quoted in rupees per quintal; 1 quintal = 100 kg.
KG_PER_QUINTAL: Final = 100
