from datetime import date

import pandas as pd
import pytest

from agripulse import filters as F
from agripulse import schema
from agripulse.analytics import Extreme, Snapshot, Swing
from agripulse.ui import copy, palette
from agripulse.ui.units import Unit, group_indian, long_date, percent, rupees


def test_selection_filters_crop_place_and_dates(make_prices):
    frame = make_prices(
        [
            ("2026-12-01", "Wheat", "Punjab", "Khanna", 2000),
            ("2026-12-05", "Wheat", "Punjab", "Khanna", 2100),
            ("2026-12-05", "Wheat", "Bihar", "Gaya", 2200),
            ("2026-12-05", "Rice", "Punjab", "Khanna", 3000),
        ]
    )
    assert len(F.apply_selection(frame, F.Selection("Wheat"))) == 3
    assert len(F.apply_selection(frame, F.Selection("Wheat", state="Punjab"))) == 2
    assert len(F.apply_selection(frame, F.Selection("Wheat", market="Gaya"))) == 1
    assert len(F.apply_selection(frame, F.Selection("Wheat", start=date(2026, 12, 3)))) == 2
    assert len(F.apply_selection(frame, F.Selection("Wheat", end=date(2026, 12, 2)))) == 1
    assert len(F.apply_selection(frame, F.Selection("Wheat", variety="Nope"))) == 0
    assert F.crops_by_popularity(frame)[0] == "Wheat"
    assert F.options(frame, "State") == ["Bihar", "Punjab"]
    assert F.trailing_start(date(2026, 12, 8), 7) == date(2026, 12, 2)


def test_district_filter_narrows_to_one_district():
    frame = pd.DataFrame(
        {
            schema.STATE: ["MP", "MP", "Bihar"],
            schema.DISTRICT: ["Rewa", "Satna", "Rewa"],
            schema.MARKET: ["A", "B", "C"],
            schema.COMMODITY: ["Wheat"] * 3,
            schema.VARIETY: ["V"] * 3,
            schema.DATE: pd.Timestamp("2026-12-08"),
            schema.MODAL_PRICE: [1.0, 2.0, 3.0],
        }
    )
    assert len(F.apply_selection(frame, F.Selection("Wheat", district="Rewa"))) == 2
    assert len(F.apply_selection(frame, F.Selection("Wheat", state="MP", district="Rewa"))) == 1


def test_place_and_period_leaves_crops_alone(make_prices):
    frame = make_prices([("2026-12-05", "Wheat", "Punjab", "K", 1), ("2026-12-05", "Rice", "Punjab", "K", 1)])
    assert len(F.apply_place_and_period(frame, F.Selection("Wheat", state="Punjab"))) == 2


@pytest.mark.parametrize(
    "number,expected",
    [
        (0, "0"),
        (999, "999"),
        (1000, "1,000"),
        (12345, "12,345"),
        (123456, "1,23,456"),
        (12345678, "1,23,45,678"),
        (-2450, "-2,450"),
    ],
)
def test_indian_grouping(number, expected):
    assert group_indian(number) == expected


def test_money_and_percent_formatting():
    assert rupees(2450, Unit.QUINTAL) == "₹2,450"
    assert rupees(2450, Unit.KG) == "₹24.50"
    assert rupees(2450, Unit.QUINTAL, with_suffix=True) == "₹2,450 per quintal"
    assert percent(2.46) == "+2.5%" and percent(-1, signed=False) == "1.0%" and percent(None) == "n/a"
    assert long_date(date(2026, 12, 8)) == "8 Dec 2026"


def _snapshot(**kw):
    base = {
        "as_of": date(2026, 12, 8),
        "price": 2500.0,
        "markets": 12,
        "change_1d": 0.2,
        "change_7d": 3.0,
        "change_30d": -0.2,
        "cheapest": Extreme("Gaya", "Bihar", 2200.0),
        "costliest": Extreme("Thrissur", "Kerala", 2800.0),
    }
    base.update(kw)
    return Snapshot(**base)


def test_headline_and_location_wording():
    snap = _snapshot()
    assert (
        copy.headline(snap, F.Selection("Wheat"), Unit.QUINTAL)
        == "Wheat sells for ₹2,500 per quintal across India."
    )
    assert "in Punjab" in copy.headline(snap, F.Selection("Wheat", state="Punjab"), Unit.QUINTAL)
    assert "at Khanna mandi" in copy.headline(snap, F.Selection("Wheat", market="Khanna"), Unit.KG)
    assert "in Rewa district" in copy.headline(
        snap, F.Selection("Garlic", state="Madhya Pradesh", district="Rewa"), Unit.QUINTAL
    )


def test_takeaways_read_naturally():
    snap = _snapshot()
    lines = copy.insight_lines(snap, (Swing.WILD, 5.0), Unit.QUINTAL)
    assert lines[0] == "The price is up 3.0% from last week, and about the same as last month."
    assert "swing a lot" in lines[1]
    assert "Gaya, Bihar" in lines[2] and "27.3% more" in lines[2]


def test_takeaways_skip_what_is_unknown():
    snap = _snapshot(change_7d=None, change_30d=None, cheapest=None, costliest=None)
    assert copy.insight_lines(snap, None, Unit.QUINTAL) == []
    assert copy.freshness(_snapshot(markets=1)).endswith("reported by 1 mandi.")


def test_color_slots_stay_with_their_names():
    first = palette.assign_slots(["Wheat", "Rice", "Onion"], {})
    assert first == {"Wheat": 0, "Rice": 1, "Onion": 2}
    after_removal = palette.assign_slots(["Wheat", "Onion"], first)
    assert after_removal == {"Wheat": 0, "Onion": 2}  # survivors keep their colour
    assert palette.assign_slots(["Wheat", "Onion", "Maize"], after_removal)["Maize"] == 1  # lowest free slot
    with pytest.raises(ValueError):
        palette.assign_slots([str(i) for i in range(len(palette.SERIES) + 1)], {})


def test_seasonal_sentence_names_the_extremes():
    rows = [(m, 100.0) for m in range(1, 13)]
    rows[2] = (3, 120.0)
    rows[10] = (11, 80.0)
    assert (
        copy.seasonal_sentence(rows, "Onion") == "Onion is usually dearest in March and cheapest in November."
    )
