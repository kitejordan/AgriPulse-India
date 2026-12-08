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
    assert len(demo_app.tabs) == 5


def test_changing_crop_and_unit_updates_the_headline(demo_app):
    demo_app.selectbox(key="crop").select("Onion").run()
    demo_app.segmented_control(key="unit").set_value("Per kg").run()
    assert not demo_app.exception
    html = " ".join(m.value for m in demo_app.markdown)
    assert "Onion sells for ₹" in html and "per kg" in html


def test_changing_crop_resets_a_place_that_crop_lacks(demo_app):
    demo_app.selectbox(key="state").select("Punjab").run()
    demo_app.selectbox(key="crop").select("Tomato").run()
    assert not demo_app.exception
    assert demo_app.selectbox(key="state").value in demo_app.selectbox(key="state").options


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
