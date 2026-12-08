"""Plain-language wording. Pure functions, so every sentence is unit-testable."""

from __future__ import annotations

import calendar

from agripulse.analytics import Snapshot, Swing, Trend, classify_trend, percent_change
from agripulse.filters import ALL, Selection
from agripulse.ui.units import Unit, long_date, percent, rupees

GLOSSARY: tuple[tuple[str, str], ...] = (
    ("Mandi", "A wholesale market where farmers sell their produce to traders."),
    (
        "Quintal",
        "100 kilograms. Mandi prices are quoted per quintal. "
        "Switch to 'Per kg' at the top if that is easier to read.",
    ),
    (
        "Modal price",
        "The price at which most of the crop was actually traded that day. "
        "This dashboard uses it as 'the price'.",
    ),
    ("Min and max price", "The lowest and highest prices recorded at a mandi that day."),
    (
        "Typical price (all India)",
        "The middle value across all mandis reporting that day, so one unusual mandi cannot distort it.",
    ),
    ("Middle half band", "The shaded area in the history chart. Half of all mandis traded inside it."),
)


def location_phrase(selection: Selection) -> str:
    """'across India', 'in Punjab' or 'at Khanna mandi'."""
    if selection.market != ALL:
        return f"at {selection.market} mandi"
    if selection.state != ALL:
        return f"in {selection.state}"
    return "across India"


def headline(snapshot: Snapshot, selection: Selection, unit: Unit) -> str:
    """The one sentence the page opens with."""
    price = rupees(snapshot.price, unit, with_suffix=True)
    return f"{selection.crop} sells for {price} {location_phrase(selection)}."


def freshness(snapshot: Snapshot) -> str:
    mandis = "1 mandi" if snapshot.markets == 1 else f"{snapshot.markets} mandis"
    return f"Latest prices are from {long_date(snapshot.as_of)}, reported by {mandis}."


def direction_word(trend: Trend | None) -> str:
    return {Trend.RISING: "up", Trend.FALLING: "down", Trend.FLAT: "about the same"}.get(trend, "unknown")


def trend_sentence(snapshot: Snapshot) -> str | None:
    """How the price moved over the last week and month."""
    parts = []
    for label, change in (("last week", snapshot.change_7d), ("last month", snapshot.change_30d)):
        trend = classify_trend(change)
        if trend is None:
            continue
        if trend is Trend.FLAT:
            parts.append(f"about the same as {label}")
        else:
            parts.append(f"{direction_word(trend)} {percent(change, signed=False)} from {label}")
    if not parts:
        return None
    return "The price is " + ", and ".join(parts) + "."


def swing_sentence(swing: tuple[Swing, float] | None) -> str | None:
    if swing is None:
        return None
    kind, _ = swing
    return {
        Swing.STEADY: "Prices have been steady from day to day.",
        Swing.MODERATE: "Prices move a little from day to day.",
        Swing.WILD: "Prices swing a lot from day to day, so check again close to the day you buy or sell.",
    }[kind]


def places_sentence(snapshot: Snapshot, unit: Unit) -> str | None:
    """Cheapest and costliest mandi, and how far apart they are."""
    low, high = snapshot.cheapest, snapshot.costliest
    if low is None or high is None or (low.market, low.state) == (high.market, high.state):
        return None
    gap = percent_change(high.price, low.price)
    gap_text = f" ({percent(gap, signed=False)} more)" if gap is not None else ""
    return (
        f"Cheapest: {low.market}, {low.state} at {rupees(low.price, unit)}. "
        f"Costliest: {high.market}, {high.state} at {rupees(high.price, unit)}{gap_text}."
    )


def insight_lines(snapshot: Snapshot, summary_swing: tuple[Swing, float] | None, unit: Unit) -> list[str]:
    """The short list of takeaways under the headline."""
    lines = [
        trend_sentence(snapshot),
        swing_sentence(summary_swing),
        places_sentence(snapshot, unit),
    ]
    return [line for line in lines if line]


def seasonal_sentence(pattern_rows: list[tuple[int, float]], crop: str) -> str:
    """Name the usually-dearest and usually-cheapest months."""
    ranked = sorted(pattern_rows, key=lambda row: row[1])
    cheap = calendar.month_name[ranked[0][0]]
    dear = calendar.month_name[ranked[-1][0]]
    return f"{crop} is usually dearest in {dear} and cheapest in {cheap}."
