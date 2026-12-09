"""Plain-language wording. Pure functions, so every sentence is unit-testable."""

from __future__ import annotations

import calendar

from agripulse import supply
from agripulse.analytics import Snapshot, Swing, Trend, classify_trend, percent_change
from agripulse.filters import ALL, Selection
from agripulse.places import Gap
from agripulse.ui.units import Unit, group_indian, long_date, percent, rupees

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
    if selection.district != ALL:
        return f"in {selection.district} district"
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


def join_names(names: list[str]) -> str:
    """'a', 'a and b', 'a, b and c'."""
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def gap_message(gap: Gap) -> tuple[str, str]:
    """Headline and advice for a place that has no prices for the chosen crop."""
    headline = f"{gap.place} has not reported {gap.crop} in our data."
    advice = []
    if gap.reports_instead:
        advice.append(f"It does report {join_names(gap.reports_instead)}.")
    if gap.nearby:
        advice.append(f"{gap.crop} is reported in {join_names(gap.nearby)}.")
    if gap.days_of_data < 60:
        days = "1 day" if gap.days_of_data == 1 else f"{gap.days_of_data} days"
        advice.append(
            f"We have only {days} of data so far. A mandi appears only on the days it trades a crop, "
            "so this may change as more days are added."
        )
    else:
        advice.append("A mandi appears only on the days it trades a crop.")
    return headline, " ".join(advice)


# ------------------------------------------------------------ area and production
def amount(value: float, measure: supply.Measure, crop: str, *, with_unit: bool = True) -> str:
    """'1,501.8 lakh tonnes' or '2,929 kg per hectare', with Indian digit grouping."""
    decimals = 0 if measure is supply.Measure.YIELD else (2 if abs(value) < 10 else 1)
    text = group_indian(value, decimals)
    return f"{text} {supply.unit_label(measure, crop)}" if with_unit else text


def million_tonnes(lakh_tonnes: float) -> str:
    """1,501.8 lakh tonnes -> '150.2 million tonnes', for readers used to that unit."""
    return f"{lakh_tonnes / 10:,.1f} million tonnes"


def season_phrase(season: str, year: str) -> str:
    """'in 2024-25' or 'in the Rabi season of 2024-25'."""
    if season == supply.ALL_SEASONS:
        return f"in {year}"
    return f"in the {season} season of {year}"


def supply_headline(h: supply.Headline) -> str:
    """The one sentence the Where it grows tab opens with."""
    when = season_phrase(h.season, h.year)
    if h.india is None:
        return f"No official figures for {h.crop} {when}."
    amt = amount(h.india, h.measure, h.crop)
    if h.measure is supply.Measure.PRODUCTION:
        return f"India grew {amt} of {h.crop} {when}."
    if h.measure is supply.Measure.AREA:
        return f"{h.crop} was grown on {amt} {when}."
    return f"Fields in India gave {amt} of {h.crop} on average {when}."


def supply_insights(
    h: supply.Headline, change: float | None = None, asked_state: str | None = None
) -> list[str]:
    """Short facts under the headline: who leads, how concentrated it is, how the chosen state does."""
    lines: list[str] = []
    if h.top_state is None or h.top_value is None:
        return lines
    top_amt = amount(h.top_value, h.measure, h.crop)
    if h.measure.is_share and h.top_share is not None:
        lines.append(f"{h.top_state} leads with {top_amt}, {h.top_share:.0f}% of India's total.")
        if h.top_three_share is not None and h.growers >= 5:
            lines.append(f"The top three states together grow {h.top_three_share:.0f}% of it.")
    else:
        lines.append(f"{h.top_state} has the highest yield, {top_amt}.")
    if asked_state and not h.state:
        lines.append(f"{asked_state} has no recorded {h.crop} {season_phrase(h.season, h.year)}.")
    if h.state:
        assert h.state_rank is not None and h.state_value is not None
        place = f"{h.state} ranks {h.state_rank} of {h.growers} states"
        if h.measure.is_share and h.state_share is not None:
            lines.append(f"{place}, with {h.state_share:.1f}% of India's {h.crop}.")
        else:
            lines.append(f"{place}, at {amount(h.state_value, h.measure, h.crop)}.")
    if change is not None and abs(change) >= 0.5:
        word = "up" if change > 0 else "down"
        lines.append(f"Compared with five years earlier, the all-India figure is {word} {abs(change):.0f}%.")
    return lines


def not_covered_message(commodity: str) -> tuple[str, str]:
    """For fruit, vegetables and other produce that the official crop statistics leave out."""
    return (
        f"Area and production figures for {commodity} are not in this dataset.",
        "The official crop statistics used here cover grains, pulses, oilseeds and the main cash crops. "
        "Fruit, vegetables and spices are counted separately, so choose a crop such as Wheat, Rice or "
        "Cotton to explore this tab.",
    )


def crop_link_note(commodity: str, crop: str) -> str | None:
    """Explain when the mandi item and the official crop have different names."""
    if commodity == crop:
        return None
    return f"{commodity} is traded at mandis. The figures below are for the crop behind it: {crop}."
