import pandas as pd
import pytest

from agripulse import schema
from agripulse.transform import SchemaError, clean_records, parse_dates


def test_maps_api_fields_to_canonical_columns(make_record):
    result = clean_records([make_record()])
    assert list(result.frame.columns) == list(schema.COLUMNS)
    row = result.frame.iloc[0]
    assert row[schema.MODAL_PRICE] == 2450
    assert row[schema.DATE] == pd.Timestamp("2026-12-08")


def test_accepts_alternative_field_spellings():
    old_style = {
        "State": "Bihar",
        "market_name": "Gaya",
        "commodity_name": "Rice",
        "arrival_date": "01/02/2026",
        "Modal_x0020_Price": "3000",
    }
    frame = clean_records([old_style]).frame
    assert frame.iloc[0][schema.MARKET] == "Gaya"
    assert frame.iloc[0][schema.MODAL_PRICE] == 3000
    assert frame.iloc[0][schema.VARIETY] == schema.UNKNOWN


def test_day_first_dates_are_not_swapped():
    parsed = parse_dates(pd.Series(["01/02/2026", "2026-02-01", "13/02/2026"]))
    assert parsed.tolist() == [pd.Timestamp("2026-02-01")] * 2 + [pd.Timestamp("2026-02-13")]


def test_unparseable_dates_and_missing_prices_are_dropped_and_counted(make_record):
    result = clean_records(
        [
            make_record(),
            make_record(market="A", arrival_date="not a date"),
            make_record(market="B", modal_price=""),
            make_record(market="C", modal_price="0"),
        ]
    )
    assert result.kept == 1
    assert result.received == 4
    assert result.dropped_bad_date == 1
    assert result.dropped_bad_price == 2


def test_zero_min_or_max_becomes_missing_not_zero(make_record):
    frame = clean_records([make_record(min_price="0", max_price="NA")]).frame
    assert frame[schema.MIN_PRICE].isna().all()
    assert frame[schema.MAX_PRICE].isna().all()
    assert frame[schema.MODAL_PRICE].notna().all()


def test_duplicates_collapse_keeping_the_last(make_record):
    result = clean_records([make_record(modal_price="2000"), make_record(modal_price="2100")])
    assert result.kept == 1
    assert result.dropped_duplicates == 1
    assert result.frame.iloc[0][schema.MODAL_PRICE] == 2100


def test_conflicting_duplicates_are_counted_separately_from_identical_ones(make_record):
    identical = clean_records([make_record(), make_record()])
    assert (identical.dropped_duplicates, identical.conflicting_duplicates) == (1, 0)
    conflicting = clean_records([make_record(modal_price="2000"), make_record(modal_price="2100")])
    assert (conflicting.dropped_duplicates, conflicting.conflicting_duplicates) == (1, 1)


def test_whitespace_is_normalised(make_record):
    frame = clean_records([make_record(market="  Khanna   Mandi ", grade="")]).frame
    assert frame.iloc[0][schema.MARKET] == "Khanna Mandi"
    assert frame.iloc[0][schema.GRADE] == schema.UNKNOWN


def test_missing_required_fields_raise_a_clear_error():
    with pytest.raises(SchemaError, match="missing expected fields"):
        clean_records([{"foo": "bar"}])


def test_empty_input_gives_empty_canonical_frame():
    result = clean_records([])
    assert result.kept == 0
    assert list(result.frame.columns) == list(schema.COLUMNS)
