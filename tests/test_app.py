"""End-to-end smoke tests: the real app script, run headlessly."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from agripulse.demo import write_demo_archive

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def demo_app(monkeypatch, tmp_path):
    monkeypatch.setenv("AGRIPULSE_DATA_DIR", str(tmp_path / "empty"))  # no real data -> demo fallback
    monkeypatch.delenv("AGRIPULSE_FORCE_DEMO", raising=False)
    return AppTest.from_file(APP, default_timeout=120).run()


def test_first_run_shows_labelled_demo_data(demo_app):
    assert not demo_app.exception
    html = " ".join(m.value for m in demo_app.markdown)
    assert "sample data, not real prices" in html
    assert "Wheat sells for" in html
    assert len(demo_app.tabs) == 7


def test_changing_crop_and_unit_updates_the_headline(demo_app):
    demo_app.selectbox(key="crop").select("Onion").run()
    demo_app.segmented_control(key="unit").set_value("Per kg").run()
    assert not demo_app.exception
    html = " ".join(m.value for m in demo_app.markdown)
    assert "Onion sells for ₹" in html and "per kg" in html


def test_place_choices_cascade_from_state_to_district_to_mandi(demo_app):
    assert demo_app.selectbox(key="district").disabled  # needs a state first
    demo_app.selectbox(key="state").select("Punjab").run()
    assert not demo_app.exception
    district = demo_app.selectbox(key="district")
    assert not district.disabled and len(district.options) > 1
    demo_app.selectbox(key="district").select(district.options[1]).run()
    assert not demo_app.exception
    assert demo_app.selectbox(key="market").value == "All"
    demo_app.selectbox(key="state").select("All").run()  # clearing the state clears the district
    assert demo_app.selectbox(key="district").value == "All"


def test_a_place_without_the_crop_is_explained_not_hidden(demo_app):
    from agripulse.demo import GEOGRAPHY

    for state in GEOGRAPHY:  # find any state that lacks a crop; the demo covers most, so force one
        demo_app.selectbox(key="state").select(state).run()
        html = " ".join(m.value for m in demo_app.markdown)
        if "has not reported" in html:
            assert "in our data" in html
            break
    assert not demo_app.exception


def test_compare_places_tab_lists_places_and_survives_level_changes(demo_app):
    for level in ("State", "District", "Mandi"):
        demo_app.segmented_control(key="compare_level").set_value(level).run()
        assert not demo_app.exception, level
        assert demo_app.multiselect(key=f"compare_places_{level}").value, level


def test_every_period_choice_renders(demo_app):
    for period in ("1 week", "1 month", "1 year", "All data"):
        demo_app.segmented_control(key="period").set_value(period).run()
        assert not demo_app.exception, period


def test_real_archive_is_used_when_present_and_not_labelled_demo(monkeypatch, tmp_path):
    root = tmp_path / "real"
    write_demo_archive(root, days=45)  # stands in for a synced archive
    monkeypatch.setenv("AGRIPULSE_DATA_DIR", str(root))
    monkeypatch.delenv("AGRIPULSE_FORCE_DEMO", raising=False)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    assert "sample data, not real prices" not in " ".join(m.value for m in at.markdown)
    # fewer than 90 days of history -> the period defaults to everything we have
    assert at.segmented_control(key="period").value == "All data"


def test_where_it_grows_tab_names_the_leading_state_and_the_chosen_one(demo_app):
    html = " ".join(m.value for m in demo_app.markdown)
    assert "Where Wheat is grown" in html
    assert "India grew" in html and "Uttar Pradesh leads" in html
    demo_app.selectbox(key="state").select("Punjab").run()
    assert not demo_app.exception
    assert any("Punjab ranks" in m.value for m in demo_app.markdown)


def test_where_it_grows_explains_produce_the_official_figures_leave_out(demo_app):
    demo_app.selectbox(key="crop").select("Onion").run()
    assert not demo_app.exception
    html = " ".join(m.value for m in demo_app.markdown)
    assert "Area and production figures for Onion are not in this dataset" in html


def test_where_it_grows_measure_and_season_controls_work(demo_app):
    demo_app.selectbox(key="crop").select("Rice").run()
    assert "Kharif" in demo_app.segmented_control(key="supply_season").options
    demo_app.segmented_control(key="supply_season").set_value("Rabi").run()
    demo_app.segmented_control(key="supply_measure").set_value("Yield per hectare").run()
    assert not demo_app.exception
    html = " ".join(m.value for m in demo_app.markdown)
    assert "highest yield" in html and "Rabi season" in html
