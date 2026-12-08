"""Place labelling, comparison and gap explanations."""

import pandas as pd
import pytest

from agripulse import places, schema
from agripulse.filters import Selection
from agripulse.ui import charts, copy
from agripulse.ui.units import Unit


def frame(rows):
    """rows: (date, crop, state, district, market, modal)."""
    return pd.DataFrame(
        [
            {
                schema.STATE: state,
                schema.DISTRICT: district,
                schema.MARKET: market,
                schema.COMMODITY: crop,
                schema.VARIETY: "V",
                schema.GRADE: "FAQ",
                schema.DATE: pd.Timestamp(day),
                schema.MIN_PRICE: modal,
                schema.MAX_PRICE: modal,
                schema.MODAL_PRICE: float(modal),
            }
            for day, crop, state, district, market, modal in rows
        ]
    )


@pytest.fixture
def mp():
    rows = []
    for i in range(10):
        day = pd.Timestamp("2026-12-01") + pd.Timedelta(days=i)
        rows += [
            (day, "Garlic", "Madhya Pradesh", "Indore", "Indore APMC", 10000 + 100 * i),
            (day, "Garlic", "Madhya Pradesh", "Ujjain", "Ujjain APMC", 9000 + 50 * i),
            (day, "Garlic", "Rajasthan", "Kota", "Kota APMC", 12000),
        ]
    rows += [
        (pd.Timestamp("2026-12-10"), "Wheat", "Madhya Pradesh", "Rewa", "Rewa APMC", 2500),
        (pd.Timestamp("2026-12-10"), "Wheat", "Madhya Pradesh", "Rewa", "Chaakghat", 2400),
        (pd.Timestamp("2026-12-10"), "Mustard", "Madhya Pradesh", "Rewa", "Rewa APMC", 5000),
    ]
    return frame(rows)


def test_labels_read_naturally_at_each_level(mp):
    row = mp[mp[schema.MARKET] == "Indore APMC"].head(1)
    assert places.place_labels(row, "State").iloc[0] == "Madhya Pradesh"
    assert places.place_labels(row, "District").iloc[0] == "Indore, Madhya Pradesh"
    assert places.place_labels(row, "Mandi").iloc[0] == "Indore APMC, Indore"


def test_places_are_ordered_by_how_often_they_report(mp):
    garlic = mp[mp[schema.COMMODITY] == "Garlic"]
    assert places.places_by_reports(garlic, "State") == ["Madhya Pradesh", "Rajasthan"]
    assert places.places_by_reports(garlic.iloc[0:0], "State") == []


def test_pool_follows_the_persons_own_state_and_district(mp):
    garlic = mp[mp[schema.COMMODITY] == "Garlic"]
    in_mp = places.narrow_pool(garlic, Selection("Garlic", state="Madhya Pradesh"), "District")
    assert set(in_mp[schema.STATE]) == {"Madhya Pradesh"}
    states = places.narrow_pool(garlic, Selection("Garlic", state="Madhya Pradesh"), "State")
    assert len(states) == len(garlic)
    one = places.narrow_pool(garlic, Selection("Garlic", state="Madhya Pradesh", district="Indore"), "Mandi")
    assert set(one[schema.MARKET]) == {"Indore APMC"}


def test_own_place_label_matches_the_label_format(mp):
    sel = Selection("Garlic", state="Madhya Pradesh", district="Indore")
    assert places.own_place_label(sel, "State") == "Madhya Pradesh"
    assert places.own_place_label(sel, "District") == "Indore, Madhya Pradesh"
    assert places.own_place_label(Selection("Garlic"), "State") is None


def test_daily_by_place_is_one_column_per_chosen_place(mp):
    garlic = mp[mp[schema.COMMODITY] == "Garlic"]
    chosen = ["Rajasthan", "Madhya Pradesh"]
    daily = places.daily_by_place(garlic, "State", chosen)
    assert list(daily.columns) == chosen  # order follows the request
    assert len(daily) == 10
    assert daily["Rajasthan"].iloc[0] == 12000
    assert daily["Madhya Pradesh"].iloc[-1] == pytest.approx((10900 + 9450) / 2)
    assert places.daily_by_place(garlic, "State", ["Nowhere"]).empty
    assert places.daily_by_place(garlic, "State", []).empty


def test_comparison_table_gives_price_gap_and_changes(mp):
    garlic = mp[mp[schema.COMMODITY] == "Garlic"]
    daily = places.daily_by_place(garlic, "District", ["Indore, Madhya Pradesh", "Kota, Rajasthan"])
    table = places.comparison_table(daily, places.national_daily(garlic))
    indore = table[table["Place"] == "Indore, Madhya Pradesh"].iloc[0]
    assert indore["price"] == 10900
    assert indore["vs_india"] == pytest.approx((10900 - 10900) / 10900 * 100)  # Indore is the middle value
    assert indore["change_7d"] == pytest.approx((10900 - 10200) / 10200 * 100)
    assert indore["change_30d"] is None or pd.isna(indore["change_30d"])
    assert indore["last_report"] == pd.Timestamp("2026-12-10").date()


def test_comparison_table_handles_a_place_with_one_day(mp):
    one = mp[mp[schema.DATE] == "2026-12-10"]
    garlic = one[one[schema.COMMODITY] == "Garlic"]
    daily = places.daily_by_place(garlic, "State", ["Rajasthan"])
    table = places.comparison_table(daily, places.national_daily(garlic))
    assert table.iloc[0]["change_7d"] is None or pd.isna(table.iloc[0]["change_7d"])


def test_gap_explains_a_district_that_does_not_report_the_crop(mp):
    sel = Selection("Garlic", state="Madhya Pradesh", district="Rewa")
    gap = places.explain_gap(mp, sel)
    assert gap.place == "Rewa district"
    assert gap.reports_instead[0] == "Wheat" and "Mustard" in gap.reports_instead
    assert set(gap.nearby) == {"Indore", "Ujjain"}
    assert gap.days_of_data == 10


def test_gap_for_a_mandi_points_to_the_districts_neighbours_or_the_state(mp):
    sel = Selection("Garlic", state="Madhya Pradesh", district="Rewa", market="Rewa APMC")
    gap = places.explain_gap(mp, sel)
    assert gap.place == "Rewa APMC mandi"
    assert gap.nearby  # the district has no garlic, so it widens to the state


def test_no_gap_when_the_place_has_the_crop(mp):
    assert places.explain_gap(mp, Selection("Garlic", state="Rajasthan")) is None


def test_gap_message_is_plain_and_mentions_how_little_data_we_have(mp):
    gap = places.explain_gap(mp, Selection("Garlic", state="Madhya Pradesh", district="Rewa"))
    headline, advice = copy.gap_message(gap)
    assert headline == "Rewa district has not reported Garlic in our data."
    assert "It does report Wheat" in advice and "Mustard" in advice
    assert "only 10 days of data" in advice


def test_gap_message_for_a_mature_archive_drops_the_not_yet_hint():
    gap = places.Gap("Rewa district", "Garlic", [], [], days_of_data=200)
    _, advice = copy.gap_message(gap)
    assert "so far" not in advice and "trades a crop" in advice


def test_join_names():
    assert copy.join_names([]) == ""
    assert copy.join_names(["a"]) == "a"
    assert copy.join_names(["a", "b"]) == "a and b"
    assert copy.join_names(["a", "b", "c"]) == "a, b and c"


def test_last_report(mp):
    assert places.last_report(mp.iloc[0:0]) is None
    assert places.last_report(mp) == pd.Timestamp("2026-12-10").date()


def test_comparison_table_numbers_are_floats_so_gaps_show_blank(mp):
    one = mp[(mp[schema.DATE] == "2026-12-10") & (mp[schema.COMMODITY] == "Garlic")]
    daily = places.daily_by_place(one, "State", ["Rajasthan"])
    table = places.comparison_table(daily, places.national_daily(one))
    assert table["change_7d"].dtype == float and table["change_7d"].isna().all()


def test_place_charts_draw_one_trace_per_place_plus_the_india_reference(mp):
    garlic = mp[mp[schema.COMMODITY] == "Garlic"]
    chosen = ["Madhya Pradesh", "Rajasthan"]
    daily = places.daily_by_place(garlic, "State", chosen)
    national = places.national_daily(garlic)
    slots = {"Madhya Pradesh": 0, "Rajasthan": 1}
    fig = charts.places_chart(daily, national, Unit.QUINTAL, slots)
    assert [t.name for t in fig.data] == ["All India", *chosen]

    table = places.comparison_table(daily, national)
    bars = charts.places_bars(table, float(national.iloc[-1]), Unit.QUINTAL, slots)
    assert next(iter(bars.data[0].y)) == "All India"  # grey reference bar leads
    assert len(bars.data[0].y) == 3
    no_baseline = charts.places_bars(table, None, Unit.QUINTAL, slots)
    assert "All India" not in list(no_baseline.data[0].y)


def test_unknown_changes_show_a_dash_not_none():
    from agripulse.ui.tabs import _signed_percent

    assert _signed_percent(None) == "–"
    assert _signed_percent(float("nan")) == "–"
    assert _signed_percent(2.34) == "+2.3%"
    assert _signed_percent(-1.0) == "-1.0%"
