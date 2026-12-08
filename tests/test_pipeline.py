from datetime import date

from agripulse import schema
from agripulse.pipeline import DailySync, import_csv


class FakeSource:
    def __init__(self, records):
        self._records = records

    def fetch(self):
        yield from self._records


def test_daily_sync_stores_clean_rows_and_reports(store, make_record):
    source = FakeSource([make_record(), make_record(market="Ludhiana"), make_record(modal_price="")])
    report = DailySync(source, store).run()
    assert (report.received, report.kept, report.dropped_bad_price) == (3, 2, 1)
    assert report.rows_added == 2
    assert report.latest_date == date(2026, 12, 8)
    assert "new_rows=2" in report.summary()


def test_daily_sync_twice_is_idempotent(store, make_record):
    source = FakeSource([make_record()])
    DailySync(source, store).run()
    second = DailySync(source, store).run()
    assert second.rows_added == 0
    assert len(store.read()) == 1


def test_empty_feed_leaves_the_archive_alone(store):
    report = DailySync(FakeSource([]), store).run()
    assert report.kept == 0
    assert store.is_empty()


def _write_history(path):
    path.write_text(
        "date,state_name,district_name,market_name,commodity_name,variety,grade,min_price,max_price,modal_price\n"
        "2020-01-01,Punjab,Ludhiana,Khanna,Wheat,Dara,FAQ,1800,2000,1900\n"
        "2021-06-15,Punjab,Ludhiana,Khanna,Wheat,Dara,FAQ,1900,2100,2000\n"
        "2021-06-15,Bihar,Patna,Patna,Rice,Common,FAQ,2800,3000,2900\n"
        "2021-06-16,Bihar,Patna,Patna,Rice,Common,FAQ,2800,3000,2950\n",
        encoding="utf-8",
    )


def test_import_csv_loads_history_in_ceda_layout(store, tmp_path):
    csv = tmp_path / "history.csv"
    _write_history(csv)
    report = import_csv(csv, store)
    assert report.kept == 4
    assert len(store.available_dates()) == 3
    assert store.read()[schema.MODAL_PRICE].sum() == 1900 + 2000 + 2900 + 2950


def test_import_filters_by_date_and_crop(store, tmp_path):
    csv = tmp_path / "history.csv"
    _write_history(csv)
    report = import_csv(csv, store, since=date(2021, 1, 1), commodities=["rice"])
    assert report.kept == 2
    assert set(store.read()[schema.COMMODITY].astype(str)) == {"Rice"}


def test_import_streams_in_chunks_and_matches_single_pass(store, tmp_path):
    csv = tmp_path / "history.csv"
    _write_history(csv)
    import_csv(csv, store, chunk_rows=1)
    assert len(store.read()) == 4
