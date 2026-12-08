"""HTML building blocks and the new polish-pass pieces."""

import re
from datetime import date

import pandas as pd

from agripulse import analytics as A
from agripulse.filters import Selection
from agripulse.ui import charts, components
from agripulse.ui.units import Unit


def _snapshot():
    return A.Snapshot(
        as_of=date(2026, 12, 8),
        price=2500.0,
        markets=12,
        change_1d=None,
        change_7d=2.0,
        change_30d=None,
        cheapest=A.Extreme("Gaya", "Bihar", 2300.0),
        costliest=A.Extreme("Rajkot", "Gujarat", 2700.0),
    )


def test_sparkline_needs_two_points():
    assert components.sparkline([], Unit.QUINTAL) == ""
    assert components.sparkline([2500.0], Unit.QUINTAL) == ""


def test_sparkline_shows_range_and_a_dot_inside_its_own_box():
    html = components.sparkline([2400.0, 2600.0, 2500.0], Unit.QUINTAL)
    assert "Lowest <b>₹2,400</b>" in html and "Highest <b>₹2,600</b>" in html
    assert 'role="img"' in html and "from ₹2,400 to ₹2,500" in html
    assert html.count("<div") == html.count("</div>") == 1  # the dot lives in the plot box, not the caption
    left, top = (float(v) for v in re.search(r"left:([\d.]+)%;top:([\d.]+)%", html).groups())
    assert 95 < left < 100 and 0 <= top <= 100  # the last point sits at the right edge


def test_flat_history_does_not_divide_by_zero():
    assert "<svg" in components.sparkline([2500.0, 2500.0, 2500.0], Unit.QUINTAL)


def test_hero_has_a_side_chart_only_when_there_is_history():
    sel = Selection("Wheat")
    lone = components.hero(_snapshot(), sel, Unit.QUINTAL, ["a"], [2500.0])
    assert "Last " not in lone  # one day is not a trend; the range bar takes its place
    bare = A.Snapshot(
        as_of=date(2026, 12, 8),
        price=2500.0,
        markets=1,
        change_1d=None,
        change_7d=None,
        change_30d=None,
        cheapest=None,
        costliest=None,
    )
    assert "has-spark" not in components.hero(bare, sel, Unit.QUINTAL, ["a"], [2500.0])
    rich = components.hero(_snapshot(), sel, Unit.QUINTAL, ["a"], [2400.0, 2500.0, 2600.0])
    assert "has-spark" in rich and "Last 3 days" in rich


def test_hero_escapes_what_it_shows():
    html = components.hero(_snapshot(), Selection("<b>Wheat</b>"), Unit.QUINTAL, ["<script>"], None)
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_footer_is_honest_about_sample_data():
    assert "sample prices" in components.footer("8 Dec 2026", True)
    real = components.footer("8 Dec 2026", False)
    assert "Agmarknet" in real and "8 Dec 2026" in real and "sample" not in real


def test_mandi_prices_on_gives_one_value_per_mandi(make_prices):
    frame = make_prices(
        [
            ("2026-12-08", "Wheat", "Punjab", "Khanna", 2000),
            ("2026-12-08", "Wheat", "Punjab", "Khanna", 2200),  # a second variety at the same mandi
            ("2026-12-08", "Wheat", "Bihar", "Gaya", 2400),
            ("2026-12-07", "Wheat", "Bihar", "Gaya", 9999),
        ]
    )
    prices = A.mandi_prices_on(frame, pd.Timestamp("2026-12-08"))
    assert sorted(prices) == [2100.0, 2400.0]
    assert A.mandi_prices_on(frame, pd.Timestamp("2030-01-01")).empty


def test_spread_chart_marks_the_typical_price():
    prices = pd.Series([2000.0, 2100.0, 2200.0, 2300.0, 2400.0, 2500.0])
    fig = charts.spread_chart(prices, Unit.QUINTAL)
    assert len(fig.data) == 1 and fig.data[0].type == "histogram"
    assert "Typical ₹2,250" in fig.layout.annotations[0].text


def test_date_axis_never_repeats_a_month_label():
    frame = pd.date_range("2026-09-01", periods=100)
    summary = pd.DataFrame({"median": range(100), "q1": range(100), "q3": range(100)}, index=frame)
    fig = charts.trend_chart(summary, Unit.QUINTAL)
    assert fig.layout.xaxis.dtick == "M1"
    short = charts.trend_chart(summary.head(30), Unit.QUINTAL)
    assert short.layout.xaxis.tickformat == "%d %b"
    long = charts.trend_chart(
        pd.DataFrame({"median": 1.0, "q1": 1.0, "q3": 1.0}, index=pd.date_range("2025-01-01", periods=540)),
        Unit.QUINTAL,
    )
    assert long.layout.xaxis.dtick == "M4"


def test_range_bar_stands_in_for_the_chart_on_day_one():
    sel = Selection("Wheat")
    html = components.hero(_snapshot(), sel, Unit.QUINTAL, ["a"], [2500.0])
    assert "rangebar" in html and "Across mandis on the latest day" in html and "has-spark" in html
    assert 'class="rb-mark" style="left:50.0%"' in html  # typical sits midway between 2,300 and 2,700
    assert "Cheapest <b>₹2,300</b>" in html and "Costliest <b>₹2,700</b>" in html


def test_range_bar_is_skipped_when_every_mandi_has_the_same_price():
    flat = A.Snapshot(
        as_of=date(2026, 12, 8),
        price=2500.0,
        markets=2,
        change_1d=None,
        change_7d=None,
        change_30d=None,
        cheapest=A.Extreme("A", "S", 2500.0),
        costliest=A.Extreme("B", "S", 2500.0),
    )
    assert components.range_bar(flat, Unit.QUINTAL) == ""


def test_spread_chart_trims_a_lone_outlier_and_says_so():
    prices = pd.Series([2500.0 + i for i in range(60)] + [50000.0])
    fig = charts.spread_chart(prices, Unit.QUINTAL)
    assert fig.layout.xaxis.range[1] < 3000
    assert charts.spread_hidden(prices) == 1
    small = pd.Series([2000.0, 2100.0, 9000.0])  # too few mandis to call anything an outlier
    assert charts.spread_hidden(small) == 0
    assert charts.spread_hidden(pd.Series([2500.0] * 30)) == 0  # everyone agrees: nothing to trim


def test_footer_is_not_a_footer_element():
    """Streamlit's own footer is hidden with a `footer` selector; ours must not match it."""
    assert "<footer" not in components.footer("8 Dec 2026", False)
