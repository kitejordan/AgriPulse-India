from datetime import date

import pandas as pd

from agripulse import schema
from agripulse.store import PartitionedCsvStore, _compact_numeric
from agripulse.transform import clean_records


def test_write_creates_one_file_per_day(store, clean_frame):
    report = store.write(clean_frame)
    assert report.partitions_touched == 2
    assert report.rows_added == 4
    assert store.path_for(date(2026, 12, 8)).is_file()
    assert store.available_dates() == [date(2026, 12, 8), date(2026, 12, 9)]


def test_roundtrip_preserves_values(store, clean_frame):
    store.write(clean_frame)
    back = store.read()
    assert len(back) == 4
    assert set(back[schema.MARKET].astype(str)) == {"Khanna", "Ludhiana"}
    assert back[schema.MODAL_PRICE].sum() == clean_frame[schema.MODAL_PRICE].sum()
    assert isinstance(back[schema.MARKET].dtype, pd.CategoricalDtype)


def test_rerunning_the_same_data_changes_nothing(store, clean_frame):
    store.write(clean_frame)
    before = store.fingerprint()
    report = store.write(clean_frame)
    assert report.partitions_touched == 0
    assert report.rows_added == 0
    assert store.fingerprint() == before


def test_new_rows_merge_into_an_existing_day(store, clean_frame, make_record):
    store.write(clean_frame)
    extra = clean_records([make_record(market="Rajpura", modal_price="2400")]).frame
    report = store.write(extra)
    assert report.rows_added == 1
    assert len(store.read(start=date(2026, 12, 8), end=date(2026, 12, 8))) == 3


def test_a_changed_price_replaces_the_old_one(store, make_record):
    store.write(clean_records([make_record(modal_price="2000")]).frame)
    store.write(clean_records([make_record(modal_price="2100")]).frame)
    back = store.read()
    assert len(back) == 1
    assert back[schema.MODAL_PRICE].iloc[0] == 2100


def test_read_filters_by_date_and_commodity(store, make_record):
    frame = clean_records(
        [
            make_record(),
            make_record(commodity="Rice", modal_price="3200"),
            make_record(arrival_date="09/12/2026"),
        ]
    ).frame
    store.write(frame)
    assert len(store.read(start=date(2026, 12, 9))) == 1
    assert set(store.read(commodities=["Rice"])[schema.COMMODITY].astype(str)) == {"Rice"}
    assert store.read(commodities=["Nothing"]).empty


def test_csv_is_plain_and_human_readable(store, clean_frame):
    store.write(clean_frame)
    text = store.path_for(date(2026, 12, 8)).read_text(encoding="utf-8")
    header, first = text.splitlines()[:2]
    assert header == ",".join(schema.COLUMNS)
    assert "2026-12-08" in first
    assert "2450" in first and "2450.0" not in first


def test_no_temp_files_are_left_behind(store, clean_frame):
    store.write(clean_frame)
    leftovers = [p for p in store.root.rglob("*") if p.is_file() and p.suffix != ".csv"]
    assert leftovers == []


def test_empty_store_behaviour(tmp_path):
    empty = PartitionedCsvStore(tmp_path / "nothing")
    assert empty.is_empty()
    assert empty.latest_date() is None
    assert empty.read().empty
    assert empty.fingerprint() == (0, 0)


def test_compact_numeric_keeps_decimals_when_needed():
    whole = _compact_numeric(pd.Series([1.0, 2.0, None]))
    assert str(whole.dtype) == "Int64"
    assert whole.isna().tolist() == [False, False, True]
    assert _compact_numeric(pd.Series([1.5, 2.0])).tolist() == [1.5, 2.0]
