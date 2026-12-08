import io
from datetime import date

import pandas as pd
from openpyxl import load_workbook

from agripulse import schema
from agripulse.demo import generate_demo_prices, write_demo_archive
from agripulse.ui import export

END = date(2026, 12, 8)


def test_demo_data_is_deterministic_and_well_formed():
    a = generate_demo_prices(days=60, end=END, seed=1)
    b = generate_demo_prices(days=60, end=END, seed=1)
    assert a.equals(b)
    assert list(a.columns) == list(schema.COLUMNS)
    assert a[schema.DATE].min() == pd.Timestamp("2026-10-10") and a[schema.DATE].max() == pd.Timestamp(END)
    assert not a.duplicated(subset=list(schema.KEY_COLUMNS)).any()
    assert (a[schema.MIN_PRICE] <= a[schema.MODAL_PRICE]).all()
    assert (a[schema.MODAL_PRICE] <= a[schema.MAX_PRICE]).all()
    assert a[schema.MODAL_PRICE].between(500, 60000).all()


def test_different_seeds_differ():
    assert not generate_demo_prices(30, END, seed=1).equals(generate_demo_prices(30, END, seed=2))


def test_demo_archive_round_trips_through_the_store(tmp_path):
    rows = write_demo_archive(tmp_path / "demo", days=10, end=END)
    from agripulse.store import PartitionedCsvStore

    assert len(PartitionedCsvStore(tmp_path / "demo").read()) == rows


def test_excel_export_has_both_sheets_and_a_styled_header():
    frame = generate_demo_prices(days=20, end=END)
    wheat = frame[frame[schema.COMMODITY] == "Wheat"]
    workbook = load_workbook(io.BytesIO(export.to_excel_bytes(wheat, "Wheat")))
    assert workbook.sheetnames == ["Prices", "Daily summary"]
    prices = workbook["Prices"]
    assert prices.max_row == len(wheat) + 1
    assert prices["A1"].value == schema.STATE
    assert prices.freeze_panes == "A2"
    assert prices.auto_filter.ref is not None
    assert prices["A2"].value in set(wheat[schema.STATE].astype(str))


def test_csv_export_opens_in_excel_and_is_newest_first():
    frame = generate_demo_prices(days=5, end=END)
    data = export.to_csv_bytes(frame)
    assert data.startswith(b"\xef\xbb\xbf")
    back = pd.read_csv(io.BytesIO(data))
    assert back[schema.DATE].iloc[0] == "2026-12-08"
    assert len(back) == len(frame)
