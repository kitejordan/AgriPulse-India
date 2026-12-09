"""Area, production and yield: the data module, its wording and its charts."""

from __future__ import annotations

import gzip

import pandas as pd
import pytest

from agripulse import supply
from agripulse.supply import ALL_SEASONS, INDIA, Measure
from agripulse.ui import charts, copy


def row(state, year, season, crop, area, production, yld, estimate="F"):
    return {
        "state": state,
        "year": year,
        "season": season,
        "crop": crop,
        "area": area,
        "production": production,
        "yield": yld,
        "estimate": estimate,
    }


@pytest.fixture
def frame(tmp_path) -> pd.DataFrame:
    rows = []
    for year, scale in (("2019-20", 0.9), ("2023-24", 1.0), ("2024-25", 1.1)):
        for state, area, prod in (
            (INDIA, 100.0, 300.0),
            ("Punjab", 30.0, 150.0),
            ("Haryana", 20.0, 90.0),
            ("Bihar", 10.0, 24.0),
            ("Goa", 0.1, 1.0),
        ):
            rows.append(row(state, year, "Rabi", "Wheat", area, prod * scale, prod * scale / area * 100, "F"))
            rows.append(row(state, year, ALL_SEASONS, "Wheat", area, prod * scale, prod * scale / area * 100))
    for state, kharif, rabi in ((INDIA, 80.0, 20.0), ("Punjab", 30.0, 0.0)):
        rows.append(row(state, "2024-25", "Kharif", "Rice", 10.0, kharif, 3000.0))
        rows.append(row(state, "2024-25", "Rabi", "Rice", 2.0, rabi, 3500.0))
        rows.append(row(state, "2024-25", ALL_SEASONS, "Rice", 12.0, kharif + rabi, 3100.0))
    rows.append(row(INDIA, "2025-26", "Kharif", "Rice", 11.0, 90.0, 3000.0))
    rows.append(row(INDIA, "2025-26", ALL_SEASONS, "Rice", 13.0, 110.0, 3100.0))
    rows.append(row(INDIA, "2026-27", "Kharif", "Rice", 10.0, 81.0, 3000.0, "A"))
    path = tmp_path / "apy.csv.gz"
    pd.DataFrame(rows).to_csv(path, index=False, compression="gzip")
    return supply.load_supply(path)


# ---------------------------------------------------------------- loading
def test_a_missing_file_gives_an_empty_frame_not_an_error(tmp_path):
    frame = supply.load_supply(tmp_path / "nope.csv.gz")
    assert frame.empty and list(frame.columns[:3]) == ["state", "year", "season"]
    assert supply.fingerprint(tmp_path / "nope.csv.gz") == (0, 0)


def test_loading_adds_the_start_year_and_tidies_state_names(tmp_path):
    path = tmp_path / "a.csv.gz"
    pd.DataFrame([row("Jammu And Kashmir", "2024-25", "Rabi", "Wheat", 1.0, 2.0, 2000.0)]).to_csv(
        path, index=False, compression="gzip"
    )
    frame = supply.load_supply(path)
    assert frame["state"].iloc[0] == "Jammu and Kashmir"
    assert frame["start"].iloc[0] == 2024


def test_a_file_missing_columns_is_rejected_with_the_names(tmp_path):
    path = tmp_path / "bad.csv.gz"
    with gzip.open(path, "wt") as handle:
        handle.write("state,year\nPunjab,2024-25\n")
    with pytest.raises(ValueError, match="missing columns"):
        supply.load_supply(path)


def test_the_extract_drops_group_totals_and_repeats():
    raw = pd.DataFrame(
        [
            {**row("Punjab", "2024-25", "Rabi", "Wheat", 1, 2, 3), "kind": "crop"},
            {**row("Punjab", "2024-25", "Rabi", "Wheat", 1, 2, 3), "kind": "crop"},
            {**row("Punjab", "2024-25", ALL_SEASONS, "Wheat", 1, 2, 3), "kind": "season_total"},
            {**row("Punjab", "2024-25", ALL_SEASONS, "Total Cereals", 9, 9, 9), "kind": "group_total"},
        ]
    )
    out = supply.build_extract(raw)
    assert list(out["crop"]) == ["Wheat", "Wheat"]
    assert "kind" not in out.columns


# ----------------------------------------------------------------- mapping
def test_mandi_names_map_to_the_crop_behind_them():
    assert supply.crop_for("Paddy(Common)") == "Rice"
    assert supply.crop_for("Bengal Gram Dal(Chana Dal)") == "Gram"
    assert supply.crop_for("Onion") is None  # horticulture is not in this dataset
    assert supply.state_for("Keralam") == "Kerala"
    assert supply.state_for("Punjab") == "Punjab"
    assert copy.crop_link_note("Wheat", "Wheat") is None
    assert "Rice" in copy.crop_link_note("Paddy(Common)", "Rice")


def test_every_mapped_crop_exists_in_the_shipped_data():
    shipped = supply.load_supply()
    if shipped.empty:
        pytest.skip("reference file not present")
    missing = set(supply.CROP_FOR.values()) - set(supply.covered_crops(shipped))
    assert not missing


# ---------------------------------------------------------------- rankings
def test_ranking_orders_states_and_gives_shares_of_india(frame):
    table = supply.ranking(frame, "Wheat", "2024-25", ALL_SEASONS, Measure.PRODUCTION)
    assert list(table["state"]) == ["Punjab", "Haryana", "Bihar", "Goa"]
    assert table["rank"].tolist() == [1, 2, 3, 4]
    assert table["share"].iloc[0] == pytest.approx(150 * 1.1 / (300 * 1.1) * 100)
    assert INDIA not in set(table["state"])


def test_a_tiny_state_cannot_top_the_yield_list(frame):
    table = supply.ranking(frame, "Wheat", "2024-25", ALL_SEASONS, Measure.YIELD)
    assert "Goa" not in set(table["state"])  # 0.1 of 100 lakh ha is under the floor
    assert table["share"].isna().all()  # yields do not add up to a share


def test_headline_facts_for_a_chosen_state(frame):
    h = supply.headline(frame, "Wheat", "2024-25", ALL_SEASONS, Measure.PRODUCTION, "Haryana")
    assert (h.top_state, h.state_rank, h.growers) == ("Punjab", 2, 4)
    assert h.top_three_share == pytest.approx((150 + 90 + 24) / 300 * 100)
    absent = supply.headline(frame, "Wheat", "2024-25", ALL_SEASONS, Measure.PRODUCTION, "Kerala")
    assert absent.state is None and absent.state_rank is None


def test_a_crop_year_without_data_gives_an_empty_ranking(frame):
    assert supply.ranking(frame, "Wheat", "1999-00", ALL_SEASONS, Measure.PRODUCTION).empty


# ------------------------------------------------------------- time and season
def test_latest_final_year_ignores_advance_estimates(frame):
    assert supply.final_years(frame, "Rice") == ["2024-25", "2025-26"]
    assert supply.latest_final_year(frame, "Rice") == "2025-26"
    assert supply.latest_final_year(frame, "Nothing") is None


def test_change_since_is_a_percentage_against_five_years_back(frame):
    value = supply.change_since(frame, "Wheat", INDIA, ALL_SEASONS, Measure.PRODUCTION, "2024-25", 5)
    assert value == pytest.approx((1.1 - 0.9) / 0.9 * 100)
    assert supply.change_since(frame, "Wheat", INDIA, ALL_SEASONS, Measure.PRODUCTION, "2023-24") is None


def test_trend_has_one_column_per_state_up_to_the_chosen_year(frame):
    wide = supply.trend(frame, "Wheat", ALL_SEASONS, Measure.PRODUCTION, ["Punjab", "Bihar"], "2023-24")
    assert list(wide.columns) == ["Punjab", "Bihar"]
    assert list(wide.index) == [2019, 2023]


def test_seasons_are_listed_in_calendar_order_and_split_into_shares(frame):
    assert supply.seasons_for(frame, "Rice", "2024-25") == ["Kharif", "Rabi"]
    assert supply.seasons_for(frame, "Wheat", "2024-25") == ["Rabi"]
    split = supply.season_split(frame, "Rice", INDIA, "2024-25")
    assert list(split["season"]) == ["Kharif", "Rabi"]
    assert split["share"].tolist() == pytest.approx([80.0, 20.0])
    punjab = supply.season_split(frame, "Rice", "Punjab", "2024-25")
    assert list(punjab["season"]) == ["Kharif"]  # a season with no production is left out


def test_early_estimate_sits_beside_last_years_final_figure(frame):
    early = supply.early_estimate(frame, "Rice")
    assert early is not None
    assert (early.year, early.season, early.previous_year) == ("2026-27", "Kharif", "2025-26")
    assert early.change == pytest.approx((81 - 90) / 90 * 100)
    assert supply.early_estimate(frame, "Wheat") is None


# ------------------------------------------------------------------ wording
def test_amounts_use_indian_grouping_and_the_right_unit():
    assert copy.amount(1501.84, Measure.PRODUCTION, "Rice") == "1,501.8 lakh tonnes"
    assert copy.amount(2929, Measure.YIELD, "Rice") == "2,929 kg per hectare"
    assert copy.amount(325.2, Measure.PRODUCTION, "Cotton") == "325.2 lakh bales"
    assert copy.amount(4.93, Measure.PRODUCTION, "Rice", with_unit=False) == "4.93"
    assert copy.million_tonnes(1501.84) == "150.2 million tonnes"


def test_the_headline_and_insights_read_naturally(frame):
    h = supply.headline(frame, "Wheat", "2024-25", ALL_SEASONS, Measure.PRODUCTION, "Haryana")
    assert copy.supply_headline(h) == "India grew 330.0 lakh tonnes of Wheat in 2024-25."
    lines = copy.supply_insights(h, change=22.0, asked_state="Haryana")
    assert lines[0].startswith("Punjab leads with 165.0 lakh tonnes, 50% of India's total.")
    assert any("Haryana ranks 2 of 4 states, with 30.0% of India's Wheat." in line for line in lines)
    assert any("up 22%" in line for line in lines)
    absent = supply.headline(frame, "Wheat", "2024-25", ALL_SEASONS, Measure.PRODUCTION, "Kerala")
    assert "Kerala has no recorded Wheat in 2024-25." in copy.supply_insights(absent, None, "Kerala")


def test_wording_follows_the_measure_and_season(frame):
    area = supply.headline(frame, "Rice", "2024-25", "Rabi", Measure.AREA, None)
    assert copy.supply_headline(area) == "Rice was grown on 2.00 lakh hectares in the Rabi season of 2024-25."
    yld = supply.headline(frame, "Wheat", "2024-25", ALL_SEASONS, Measure.YIELD, None)
    assert "gave" in copy.supply_headline(yld) and "highest yield" in copy.supply_insights(yld)[0]


def test_produce_not_in_the_dataset_gets_a_plain_explanation():
    headline, advice = copy.not_covered_message("Onion")
    assert "Onion" in headline and "Wheat" in advice


# ------------------------------------------------------------------- charts
def test_ranked_bars_colour_the_chosen_place_orange_and_list_biggest_first():
    fig = charts.ranked_bars(["A", "B"], [3.0, 2.0], ["3", "2"], highlight="B")
    bar = fig.data[0]
    assert list(bar.y) == ["A", "B"] and fig.layout.yaxis.autorange == "reversed"
    assert bar.marker.color[1] != bar.marker.color[0]


def test_years_chart_labels_ticks_as_crop_years_and_draws_a_reference_for_yield(frame):
    wide = supply.trend(frame, "Wheat", ALL_SEASONS, Measure.YIELD, ["Punjab", "Haryana"])
    india = supply.trend(frame, "Wheat", ALL_SEASONS, Measure.YIELD, [INDIA])[INDIA]
    fig = charts.years_chart(wide, "kg per hectare", {"Punjab": 0, "Haryana": 2}, india)
    assert [t.name for t in fig.data] == ["All India", "Punjab", "Haryana"]
    assert fig.layout.xaxis.ticktext[0].count("-") == 1
    assert charts._year_label(1999) == "1999-00"


# ----------------------------------------------------------- the shipped file
def test_shipped_figures_match_the_official_export():
    shipped = supply.load_supply()
    if shipped.empty:
        pytest.skip("reference file not present")
    assert shipped["state"].nunique() == 38  # 37 states and union territories plus All India
    wheat = supply.value_for(shipped, "Wheat", "Punjab", "2024-25", "Rabi", Measure.PRODUCTION)
    rice = supply.value_for(shipped, "Rice", INDIA, "2024-25", ALL_SEASONS, Measure.PRODUCTION)
    assert wheat == pytest.approx(179.93) and rice == pytest.approx(1501.84)
    assert supply.latest_final_year(shipped, "Wheat") == "2025-26"
    assert shipped.groupby(["state", "year", "season", "crop"]).size().max() == 1
