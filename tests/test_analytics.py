import pandas as pd
import pytest

from agripulse import analytics as A
from agripulse import schema


def test_percent_change_handles_missing_and_zero():
    assert A.percent_change(110, 100) == pytest.approx(10)
    assert A.percent_change(90, 100) == pytest.approx(-10)
    assert A.percent_change(None, 100) is None
    assert A.percent_change(100, 0) is None
    assert A.percent_change(100, float("nan")) is None


def test_snapshot_headline_numbers(wheat_series):
    snap = A.build_snapshot(wheat_series)
    # last day i=39: prices are 2390 + 20*j for j=0..5 -> median of 2390..2490 step 20
    assert snap.price == pytest.approx(2440)
    assert snap.markets == 6
    assert snap.cheapest.market == "Khanna" and snap.cheapest.price == 2390
    assert snap.costliest.market == "Thrissur" and snap.costliest.price == 2490
    # median rises 10/day: 7 days earlier it was 2370
    assert snap.change_7d == pytest.approx((2440 - 2370) / 2370 * 100)
    assert snap.change_30d == pytest.approx((2440 - 2140) / 2140 * 100)
    assert snap.change_1d == pytest.approx(10 / 2430 * 100)


def test_snapshot_of_nothing_is_none():
    assert A.build_snapshot(pd.DataFrame(columns=list(schema.COLUMNS))) is None


def test_snapshot_skips_comparison_when_history_is_too_short(make_prices):
    frame = make_prices([("2026-12-08", "Wheat", "Punjab", "Khanna", 2400)])
    snap = A.build_snapshot(frame)
    assert snap.change_1d is None and snap.change_7d is None and snap.change_30d is None
    assert snap.markets == 1
    assert snap.cheapest.price == snap.costliest.price == 2400


def test_stale_comparison_points_are_not_used(make_prices):
    frame = make_prices(
        [("2026-11-01", "Wheat", "Punjab", "Khanna", 2000), ("2026-12-08", "Wheat", "Punjab", "Khanna", 2400)]
    )
    assert A.build_snapshot(frame).change_7d is None  # nothing within 4 days of 7d ago


def test_trend_and_swing_classification(wheat_series):
    assert A.classify_trend(5.0) is A.Trend.RISING
    assert A.classify_trend(-5.0) is A.Trend.FALLING
    assert A.classify_trend(0.4) is A.Trend.FLAT
    assert A.classify_trend(None) is None
    kind, spread = A.classify_swing(A.daily_summary(wheat_series))
    assert kind is A.Swing.STEADY and spread < 1.5


def test_wild_swings_are_flagged(make_prices):
    prices = [1000, 1300, 900, 1400, 800, 1500, 700, 1600, 1000, 1400]
    frame = make_prices([(f"2026-12-{d:02d}", "Tomato", "S", "M", p) for d, p in enumerate(prices, 1)])
    kind, _ = A.classify_swing(A.daily_summary(frame))
    assert kind is A.Swing.WILD


def test_swing_needs_enough_days(make_prices):
    frame = make_prices([("2026-12-01", "Wheat", "S", "M", 100), ("2026-12-02", "Wheat", "S", "M", 101)])
    assert A.classify_swing(A.daily_summary(frame)) is None


def test_regional_ranking_orders_cheapest_first_and_drops_thin_places(wheat_series):
    ranking = A.regional_ranking(wheat_series, schema.STATE)
    assert ranking["State"].tolist()[0] == "Punjab"  # cheapest markets
    assert ranking["price"].is_monotonic_increasing
    assert ranking["State"].tolist()[-1] == "Kerala"
    by_market = A.regional_ranking(wheat_series, schema.MARKET)
    assert {"Market", "State", "price", "reports"} <= set(by_market.columns)
    assert A.regional_ranking(wheat_series, schema.STATE, min_reports=999).empty


def test_price_movers_ignores_thinly_reported_and_stale_crops(wheat_series, make_prices):
    thin = make_prices([("2026-12-08", "Saffron", "J&K", "Pampore", 100000)])
    old = make_prices(
        [(d, "Barley", "S", f"M{i}", 2000) for i in range(6) for d in ("2026-11-01", "2026-11-02")]
    )
    movers = A.price_movers(pd.concat([wheat_series, thin, old], ignore_index=True))
    assert movers["Commodity"].tolist() == ["Wheat"]
    row = movers.iloc[0]
    assert row["change"] == pytest.approx((2440 - 2370) / 2370 * 100)
    assert len(row["history"]) > 20


def test_seasonal_pattern_needs_a_year(wheat_series):
    assert A.seasonal_pattern(wheat_series) is None


def test_seasonal_pattern_finds_the_peak_month(make_prices):
    days = pd.date_range("2025-01-01", "2026-03-01")
    rows = [(d, "Onion", "S", "M", 2000 + (500 if d.month == 10 else 0)) for d in days]
    pattern = A.seasonal_pattern(make_prices(rows))
    assert len(pattern) == 12
    assert pattern.loc[pattern["index"].idxmax(), "month"] == 10


def test_compare_crops_rebases_to_100(make_prices):
    rows = []
    for i, d in enumerate(pd.date_range("2026-12-01", periods=5)):
        rows += [(d, "Wheat", "S", "M", 2000 + 100 * i), (d, "Rice", "S", "M", 4000)]
    indexed = A.compare_crops(make_prices(rows), ["Wheat", "Rice"])
    assert indexed.iloc[0].tolist() == [100, 100]
    assert indexed["Wheat"].iloc[-1] == pytest.approx(120)
    assert indexed["Rice"].iloc[-1] == pytest.approx(100)
    assert A.compare_crops(make_prices(rows), ["Nothing"]).empty
