"""The dashboard's tabs. Each `render_*` function draws one tab from a `ViewContext`."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

import pandas as pd
import streamlit as st

from agripulse import places, schema, supply
from agripulse.analytics import (
    Snapshot,
    build_snapshot,
    compare_crops,
    daily_summary,
    mandi_prices_on,
    percent_change,
    regional_ranking,
    seasonal_pattern,
)
from agripulse.filters import ALL, Selection, apply_place_and_period
from agripulse.ui import charts, components, copy, export, palette
from agripulse.ui.units import Unit, long_date, percent, rupees, scale

FRIENDLY_COLUMNS = {
    schema.DATE: "Date",
    schema.MIN_PRICE: "Lowest price",
    schema.MAX_PRICE: "Highest price",
    schema.MODAL_PRICE: "Usual price",
}


@dataclass(frozen=True)
class ViewContext:
    """Everything a tab needs, computed once per run."""

    all_data: pd.DataFrame  # every loaded row, every crop
    scope: pd.DataFrame  # chosen crop + place, whole history
    view: pd.DataFrame  # scope restricted to the chosen period
    selection: Selection
    unit: Unit
    snapshot: Snapshot
    crops: list[str]
    first_date: pd.Timestamp
    last_date: pd.Timestamp
    is_demo: bool


def _slots(state_key: str, names: list[str]) -> dict[str, int]:
    """Palette slots that stay with each name while the picker changes."""
    slots = palette.assign_slots(names, st.session_state.get(state_key, {}))
    st.session_state[state_key] = slots
    return slots


# --------------------------------------------------------------------- history
def render_history(ctx: ViewContext) -> None:
    st.markdown(
        components.section(
            f"How the {ctx.selection.crop} price has moved",
            "The blue line is the typical price on each day. "
            "The shaded band shows where half of all mandis traded.",
        ),
        unsafe_allow_html=True,
    )
    summary = daily_summary(ctx.view)
    if len(summary) < 2:
        days = len(summary)
        have = "only one day of prices" if days == 1 else f"{days} days of prices"
        st.markdown(
            components.empty_state(
                "The price line needs at least two days.",
                f"We have {have} so far, and the line appears from the second day. "
                "Pick a longer period above if you chose a short one.",
            ),
            unsafe_allow_html=True,
        )
    else:
        st.plotly_chart(
            charts.trend_chart(summary, ctx.unit), width="stretch", config={"displayModeBar": False}
        )
        st.caption("To compare districts or mandis, open the Compare places tab.")

    _render_spread(ctx)

    st.markdown(
        components.section(
            "Which months are usually dearest?", "Based on all the history we have for this crop."
        ),
        unsafe_allow_html=True,
    )
    pattern = seasonal_pattern(ctx.scope)
    if pattern is None:
        have = (ctx.last_date - ctx.first_date).days + 1
        st.markdown(
            components.empty_state(
                "Seasonal patterns need about a year of prices.",
                f"We have {have} {'day' if have == 1 else 'days'} so far. "
                "This chart fills in automatically as the archive grows.",
            ),
            unsafe_allow_html=True,
        )
        return
    st.caption(copy.seasonal_sentence(list(pattern.itertuples(index=False, name=None)), ctx.selection.crop))
    st.plotly_chart(charts.seasonal_chart(pattern), width="stretch", config={"displayModeBar": False})


# --------------------------------------------------------------- compare places
def _level_note(sel: Selection, level: str) -> str:
    if level == places.DISTRICT_LEVEL and sel.state != ALL:
        return f"Showing districts in {sel.state}. Set State to All above to see the whole country."
    if level == places.MANDI_LEVEL and sel.district != ALL:
        return f"Showing mandis in {sel.district} district. Set District to All above to widen the list."
    if level == places.MANDI_LEVEL and sel.state != ALL:
        return f"Showing mandis in {sel.state}. Set State to All above to see the whole country."
    return ""


def _signed_percent(value: float | None) -> str:
    """'+2.3%', '-1.0%', or a dash when the change cannot be worked out yet."""
    return "–" if value is None or pd.isna(value) else f"{value:+.1f}%"


def render_compare_places(ctx: ViewContext) -> None:
    sel = ctx.selection
    st.markdown(
        components.section(
            f"Compare {sel.crop} prices between places",
            "Pick up to 5 states, districts or mandis. Grey shows the typical price across India.",
        ),
        unsafe_allow_html=True,
    )
    level = (
        st.segmented_control("Compare", list(places.LEVELS), default=places.STATE_LEVEL, key="compare_level")
        or places.STATE_LEVEL
    )

    crop_rows = ctx.all_data[ctx.all_data[schema.COMMODITY] == sel.crop]
    if sel.variety != ALL:
        crop_rows = crop_rows[crop_rows[schema.VARIETY] == sel.variety]
    pool = places.narrow_pool(crop_rows, sel, level)
    window = pool
    if sel.start is not None:
        window = window[window[schema.DATE] >= pd.Timestamp(sel.start)]
    if sel.end is not None:
        window = window[window[schema.DATE] <= pd.Timestamp(sel.end)]

    choices = places.places_by_reports(window, level)
    if note := _level_note(sel, level):
        st.caption(note)
    if not choices:
        st.markdown(
            components.empty_state(
                f"No {level.lower()} has reported {sel.crop} in this period.",
                "Pick a longer period above, or widen the place.",
            ),
            unsafe_allow_html=True,
        )
        return

    key = f"compare_places_{level}"
    stored = [p for p in st.session_state.get(key, []) if p in choices]
    if key not in st.session_state or (st.session_state[key] and not stored):
        own = places.own_place_label(sel, level)
        stored = [own] if own in choices else []
        stored += [p for p in choices if p not in stored][: 3 - len(stored)]
    st.session_state[key] = stored
    chosen = st.multiselect(
        f"{level}s to compare (up to 5)",
        choices,
        max_selections=5,
        key=key,
        placeholder=f"Choose one or more {level.lower()}s",
        help=f"Only places that reported {sel.crop} in the chosen period are listed.",
    )
    if not chosen:
        st.markdown(
            components.empty_state("Pick at least one place.", "Use the box above to add places."),
            unsafe_allow_html=True,
        )
        return

    daily_all = places.daily_by_place(pool, level, chosen)
    national_all = places.national_daily(crop_rows)
    reports = places.place_labels(window, level).value_counts()
    table = places.comparison_table(daily_all, national_all, reports)
    if table.empty:
        return
    slots = _slots("slots_places", list(table["Place"]))

    first = pd.Timestamp(sel.start) if sel.start is not None else None
    last = pd.Timestamp(sel.end) if sel.end is not None else None
    daily = daily_all.loc[first:last]
    baseline = national_all.loc[first:last]
    if daily.index.nunique() >= 2:
        st.plotly_chart(
            charts.places_chart(daily, baseline, ctx.unit, slots),
            width="stretch",
            config={"displayModeBar": False},
        )
    else:
        st.info(
            "We have one day of prices so far, so here is that day's comparison. "
            "Lines appear from the second day.",
            icon=":material/info:",
        )
        latest_national = float(baseline.iloc[-1]) if not baseline.empty else None
        st.plotly_chart(
            charts.places_bars(table, latest_national, ctx.unit, slots),
            width="stretch",
            config={"displayModeBar": False},
        )

    price_label = f"Price (₹ {ctx.unit.suffix})"
    shown = pd.DataFrame(
        {
            level: table["Place"],
            price_label: table["price"].map(
                lambda v: round(scale(v, ctx.unit)) if ctx.unit is Unit.QUINTAL else scale(v, ctx.unit)
            ),
            "Against all India": table["vs_india"].map(_signed_percent),
            "This week": table["change_7d"].map(_signed_percent),
            "This month": table["change_30d"].map(_signed_percent),
            "Last report": table["last_report"].map(lambda d: f"{d:%d %b %Y}"),
            "Reports": table["reports"],
        }
    )
    price_format = "localized" if ctx.unit is Unit.QUINTAL else "%.2f"
    st.dataframe(
        shown,
        hide_index=True,
        width="stretch",
        column_config={
            price_label: st.column_config.NumberColumn(format=price_format),
            "Against all India": st.column_config.TextColumn(
                help="How far above (+) or below (-) the all-India price on the same day"
            ),
            "Reports": st.column_config.NumberColumn(help="Price reports in the chosen period"),
        },
    )
    stale = table[table["last_report"].map(lambda d: (ctx.last_date.date() - d).days > 7)]
    for row in stale.itertuples():
        st.caption(f"{row.Place} last reported {sel.crop} on {row.last_report:%d %b %Y}.")


def _render_spread(ctx: ViewContext) -> None:
    """Today's prices side by side: how far apart mandis are."""
    day = ctx.snapshot.as_of
    prices = mandi_prices_on(ctx.scope, pd.Timestamp(day))
    if len(prices) < 5:
        return
    st.markdown(
        components.section(
            f"How prices differ between mandis on {long_date(day)}",
            "Each bar counts the mandis whose price falls in that range. "
            "The dotted line marks the typical price.",
        ),
        unsafe_allow_html=True,
    )
    st.plotly_chart(charts.spread_chart(prices, ctx.unit), width="stretch", config={"displayModeBar": False})
    if hidden := charts.spread_hidden(prices):
        st.caption(
            f"{hidden} mandis with far higher or lower prices are not drawn, to keep the chart readable."
        )


# ----------------------------------------------------------------------- board
def render_board(ctx: ViewContext, movers: pd.DataFrame) -> str | None:
    """Every crop at a glance. Returns a crop name if the person tapped a row."""
    st.markdown(
        components.section(
            "All crops today",
            "All-India prices for every crop. Tap a row to open that crop. Tap a column title to sort.",
        ),
        unsafe_allow_html=True,
    )
    if movers.empty:
        st.markdown(
            components.empty_state("No crops to show yet.", "Check back after the next daily update."),
            unsafe_allow_html=True,
        )
        return None

    order = (
        st.segmented_control(
            "Order the list by",
            ["Crop name", "Biggest rise this week", "Biggest fall this week"],
            default="Crop name",
            key="board_order",
        )
        or "Crop name"
    )
    board = movers.copy()
    if order == "Biggest rise this week":
        board = board.sort_values("change", ascending=False, na_position="last")
    elif order == "Biggest fall this week":
        board = board.sort_values("change", ascending=True, na_position="last")
    else:
        board = board.sort_values("Commodity")
    board = board.reset_index(drop=True)

    price_label = f"Price (₹ {ctx.unit.suffix})"
    shown = pd.DataFrame(
        {
            "Crop": board["Commodity"],
            price_label: board["price"].map(lambda v: scale(v, ctx.unit)),
            "Change this week": board["change"],
            "Last 30 days": board["history"],
            "Mandis": board["markets"],
        }
    )
    price_format = "localized" if ctx.unit is Unit.QUINTAL else "%.2f"
    event = st.dataframe(
        shown,
        hide_index=True,
        width="stretch",
        height=min(35 * (len(shown) + 1) + 3, 620),
        on_select="rerun",
        selection_mode="single-row",
        key=f"board_{st.session_state.get('board_epoch', 0)}",
        column_config={
            "Crop": st.column_config.TextColumn(width=150),
            price_label: st.column_config.NumberColumn(format=price_format, width="small"),
            "Change this week": st.column_config.NumberColumn(format="%+.1f%%", width="small"),
            "Last 30 days": st.column_config.LineChartColumn(width="medium"),
            "Mandis": st.column_config.NumberColumn(
                width="small", help="How many mandis reported this crop on its latest day"
            ),
        },
    )
    rows = event.selection.rows
    if rows:
        return str(board.iloc[rows[0]]["Commodity"])
    return None


# ---------------------------------------------------------------------- places
def render_places(ctx: ViewContext) -> None:
    st.markdown(
        components.section(
            f"Where {ctx.selection.crop} is cheapest and costliest",
            "Typical price over the last 7 days of the chosen period. "
            "Useful for deciding where to buy or sell.",
        ),
        unsafe_allow_html=True,
    )
    left, right = st.columns(2)
    level = (
        left.segmented_control(
            "Compare by", ["State", "District", "Mandi"], default="State", key="places_level"
        )
        or "State"
    )
    end = (
        right.segmented_control("Show", ["Costliest", "Cheapest"], default="Costliest", key="places_end")
        or "Costliest"
    )

    by = {"State": schema.STATE, "District": schema.DISTRICT, "Mandi": schema.MARKET}[level]
    ranking = regional_ranking(ctx.view, by)
    if ranking.empty:
        st.markdown(
            components.empty_state(
                "Not enough reports to compare places.", "Try a longer period or set State to All."
            ),
            unsafe_allow_html=True,
        )
        return

    cheapest, costliest = ranking.iloc[0], ranking.iloc[-1]
    gap = percent_change(costliest["price"], cheapest["price"])
    name = (lambda row: row[by]) if by == schema.STATE else (lambda row: f"{row[by]}, {row[schema.STATE]}")
    st.info(
        f"{name(costliest)} is the costliest at {rupees(costliest['price'], ctx.unit)}. "
        f"{name(cheapest)} is the cheapest at {rupees(cheapest['price'], ctx.unit)}, "
        f"which is {percent(gap, signed=False)} lower.",
        icon=":material/lightbulb:",
    )
    st.plotly_chart(
        charts.ranking_chart(ranking, by, ctx.unit, top=10, costliest=end == "Costliest"),
        width="stretch",
        config={"displayModeBar": False},
    )
    with st.expander("See every place as a table"):
        table = ranking.rename(columns={"price": f"Typical price ({ctx.unit.suffix})", "reports": "Reports"})
        table[f"Typical price ({ctx.unit.suffix})"] = table[f"Typical price ({ctx.unit.suffix})"].map(
            lambda v: scale(v, ctx.unit)
        )
        st.dataframe(table.iloc[::-1], hide_index=True, width="stretch")


# --------------------------------------------------------------------- compare
def render_compare(ctx: ViewContext) -> None:
    st.markdown(
        components.section(
            "Compare crops",
            "Each crop starts at 100 at the beginning of the chosen period, "
            "so you can see which rose or fell more, "
            "whatever its usual price.",
        ),
        unsafe_allow_html=True,
    )
    default = [ctx.selection.crop, *[c for c in ctx.crops if c != ctx.selection.crop][:2]]
    chosen = st.multiselect(
        "Crops to compare (2 to 6)", ctx.crops, default=default, max_selections=6, key="compare_crops"
    )
    if len(chosen) < 2:
        st.markdown(
            components.empty_state("Pick at least two crops.", "Use the box above to add more."),
            unsafe_allow_html=True,
        )
        return

    place_rows = apply_place_and_period(ctx.all_data, ctx.selection)
    indexed = compare_crops(place_rows, chosen)
    if indexed.empty or len(indexed) < 2:
        st.markdown(
            components.empty_state(
                "No prices for these crops in this period.", "Try a longer period or a wider place."
            ),
            unsafe_allow_html=True,
        )
        return
    slots = _slots("slots_crops", [c for c in chosen if c in indexed.columns])
    st.plotly_chart(charts.compare_chart(indexed, slots), width="stretch", config={"displayModeBar": False})

    price_label = f"Price (₹ {ctx.unit.suffix})"
    rows = []
    for crop in chosen:
        snap = build_snapshot(place_rows[place_rows[schema.COMMODITY] == crop])
        if snap:
            rows.append(
                {
                    "Crop": crop,
                    price_label: scale(snap.price, ctx.unit),
                    "This week": snap.change_7d,
                    "This month": snap.change_30d,
                }
            )
    if rows:
        price_format = "localized" if ctx.unit is Unit.QUINTAL else "%.2f"
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            width="stretch",
            column_config={
                price_label: st.column_config.NumberColumn(format=price_format),
                "This week": st.column_config.NumberColumn(format="%+.1f%%"),
                "This month": st.column_config.NumberColumn(format="%+.1f%%"),
            },
        )


# ------------------------------------------------------------ where it grows
SUPPLY_SOURCE = (
    "Source: Department of Agriculture and Farmers Welfare, published on UPAg (upag.gov.in). "
    "A crop year runs from June to May, so 2024-25 means June 2024 to May 2025. "
    "One lakh is 1,00,000. Recent years can be revised later."
)
ALL_SEASONS_LABEL = "All seasons"


def _supply_slots(names: list[str], chosen: str | None) -> dict[str, int]:
    """Palette slots for the lines: the chosen state is orange (as on the bars), the rest follow in order."""
    free = [i for i in range(len(palette.SERIES)) if i != 1]
    slots: dict[str, int] = {}
    for name in names:
        if name == chosen:
            slots[name] = 1
        else:
            slots[name] = free.pop(0) if free else 1
    return slots


def _supply_controls(data: pd.DataFrame, crop: str) -> tuple[str, str, supply.Measure]:
    """Year, season and measure pickers. Returns (year, season key, measure)."""
    years = list(reversed(supply.final_years(data, crop)))
    if st.session_state.get("supply_year") not in years:
        st.session_state["supply_year"] = years[0]
    year_col, measure_col = st.columns([1, 3])
    year = year_col.selectbox(
        "Crop year",
        years,
        key="supply_year",
        help="A crop year runs from June to May. 2024-25 means June 2024 to May 2025.",
    )
    measure_name = measure_col.segmented_control(
        "Show",
        [m.value for m in supply.Measure],
        default=supply.Measure.PRODUCTION.value,
        key="supply_measure",
    )
    measure = supply.Measure(measure_name or supply.Measure.PRODUCTION.value)

    seasons = supply.seasons_for(data, crop, year)
    season = supply.ALL_SEASONS
    if len(seasons) > 1:
        labels = [ALL_SEASONS_LABEL, *seasons]
        if st.session_state.get("supply_season") not in labels:
            st.session_state["supply_season"] = ALL_SEASONS_LABEL
        picked = st.segmented_control(
            "Season",
            labels,
            key="supply_season",
            help="Kharif crops are sown with the monsoon; Rabi crops are sown in winter; "
            "Summer crops are grown in the hot, dry months.",
        )
        season = supply.ALL_SEASONS if picked in (None, ALL_SEASONS_LABEL) else picked
    elif seasons:
        st.caption(f"{crop} is grown in the {seasons[0]} season.")
    return year, season, measure


def _early_signal(data: pd.DataFrame, crop: str) -> str | None:
    early = supply.early_estimate(data, crop)
    if early is None:
        return None
    word = "above" if early.change >= 0 else "below"
    amt = copy.amount(early.value, supply.Measure.PRODUCTION, crop)
    last = copy.amount(early.previous_value, supply.Measure.PRODUCTION, crop)
    return (
        f"<b>Early estimate:</b> the first advance estimate for the {escape(early.season)} season of "
        f"{escape(early.year)} puts {escape(crop)} at {escape(amt)}, "
        f"{abs(early.change):.1f}% {word} the {escape(last)} counted for {escape(early.previous_year)}. "
        "Advance estimates cover only the major states and are revised later."
    )


def _supply_figures(data: pd.DataFrame, crop: str, year: str, season: str) -> str:
    cells = []
    for measure, label in (
        (supply.Measure.PRODUCTION, "Grown in India"),
        (supply.Measure.AREA, "Land used"),
        (supply.Measure.YIELD, "Yield per hectare"),
    ):
        value = supply.value_for(data, crop, supply.INDIA, year, season, measure)
        if value is None:
            cells.append((label, "No data", ""))
            continue
        note = ""
        if measure is supply.Measure.PRODUCTION and crop not in supply.BALE_CROPS:
            note = copy.million_tonnes(value)
        change = supply.change_since(data, crop, supply.INDIA, season, measure, year)
        if change is not None and abs(change) >= 0.05:
            trend = f"{'up' if change > 0 else 'down'} {abs(change):.0f}% in 5 years"
            note = f"{note}, {trend}" if note else trend.capitalize()
        cells.append((label, copy.amount(value, measure, crop), note))
    return components.fact_strip(cells)


def render_supply(ctx: ViewContext, data: pd.DataFrame) -> None:
    sel = ctx.selection
    st.markdown(
        components.section(
            f"Where {supply.crop_for(sel.crop) or sel.crop} is grown",
            "Official yearly figures from the Government of India: how much of this crop is grown, "
            "on how much land, and in which states. They change once a year, not daily.",
        ),
        unsafe_allow_html=True,
    )
    crop = supply.crop_for(sel.crop)
    if data.empty:
        st.markdown(
            components.empty_state(
                "Area and production figures are not available right now.",
                "The reference file is missing from this copy of the project. See the README.",
            ),
            unsafe_allow_html=True,
        )
        return
    if crop is None or crop not in set(supply.covered_crops(data)):
        headline, advice = copy.not_covered_message(sel.crop)
        st.markdown(components.empty_state(headline, advice), unsafe_allow_html=True)
        return
    if note := copy.crop_link_note(sel.crop, crop):
        st.caption(note)

    year, season, measure = _supply_controls(data, crop)
    asked = supply.state_for(sel.state) if sel.state != ALL else None
    table = supply.ranking(data, crop, year, season, measure)
    if table.empty:
        st.markdown(
            components.empty_state(
                f"No {crop} figures for {copy.season_phrase(season, year)}.",
                "Try another crop year or season above.",
            ),
            unsafe_allow_html=True,
        )
        return

    head = supply.headline(data, crop, year, season, measure, asked)
    change = supply.change_since(data, crop, supply.INDIA, season, measure, year)
    facts = copy.supply_insights(head, change, asked)
    intro = components.lede(copy.supply_headline(head)) + components.bullets(facts)
    st.markdown(intro, unsafe_allow_html=True)
    st.markdown(_supply_figures(data, crop, year, season), unsafe_allow_html=True)
    if signal := _early_signal(data, crop):
        st.markdown(components.signal(signal), unsafe_allow_html=True)

    _render_supply_ranking(table, crop, measure, asked, season, year)
    _render_supply_trend(data, table, crop, season, measure, year, asked)
    _render_supply_seasons(data, crop, year, head.state or supply.INDIA)
    st.markdown(components.source_note(SUPPLY_SOURCE), unsafe_allow_html=True)


def _bar_label(row: pd.Series, measure: supply.Measure, crop: str) -> str:
    text = copy.amount(float(row["value"]), measure, crop, with_unit=False)
    if measure.is_share and pd.notna(row["share"]):
        return f"{text}  ·  {row['share']:.1f}%"
    return text


def _render_supply_ranking(
    table: pd.DataFrame, crop: str, measure: supply.Measure, asked: str | None, season: str, year: str
) -> None:
    top = 10
    shown = table.head(top)
    if asked and asked in set(table[supply.STATE]) and asked not in set(shown[supply.STATE]):
        shown = pd.concat([shown, table[table[supply.STATE] == asked]])
    unit = supply.unit_label(measure, crop)
    verb = "grow the most" if measure is supply.Measure.PRODUCTION else "use the most land"
    title = (
        f"Which states {verb} {crop}?" if measure.is_share else f"Where does {crop} give the highest yield?"
    )
    share_note = " The percentage is each state's share of India's total." if measure.is_share else ""
    st.markdown(
        components.section(title, f"{copy.season_phrase(season, year).capitalize()}, in {unit}.{share_note}"),
        unsafe_allow_html=True,
    )
    labels = [_bar_label(row, measure, crop) for _, row in shown.iterrows()]
    fig = charts.ranked_bars(
        list(shown[supply.STATE]), [float(v) for v in shown["value"]], labels, highlight=asked
    )
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    if len(table) > top:
        st.caption(
            f"Top {top} of {len(table)} states shown." + (" Your state is in orange." if asked else "")
        )


def _render_supply_trend(
    data: pd.DataFrame,
    table: pd.DataFrame,
    crop: str,
    season: str,
    measure: supply.Measure,
    year: str,
    asked: str | None,
) -> None:
    names = list(table[supply.STATE].head(5))
    if asked and asked in set(table[supply.STATE]) and asked not in names:
        names.append(asked)
    wide = supply.trend(data, crop, season, measure, names, last_year=year)
    first = int(wide.index.min()) if not wide.empty else None
    when = f"since {first}" if first else "over the years"
    st.markdown(
        components.section(
            f"How has it changed {when}?",
            "The five biggest growers"
            + (" and your state" if asked and asked in names[5:] else "")
            + ", one line each. Hover to read a year.",
        ),
        unsafe_allow_html=True,
    )
    if wide.empty or len(wide) < 2:
        st.markdown(
            components.empty_state("Not enough years to draw a line.", "Pick a later crop year above."),
            unsafe_allow_html=True,
        )
        return
    baseline = None
    if measure is supply.Measure.YIELD:  # same scale as the states, so an all-India reference is fair
        india = supply.trend(data, crop, season, measure, [supply.INDIA], last_year=year)
        baseline = india[supply.INDIA] if supply.INDIA in india.columns else None
    fig = charts.years_chart(
        wide, supply.unit_label(measure, crop), _supply_slots(list(wide.columns), asked), baseline
    )
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def _render_supply_seasons(data: pd.DataFrame, crop: str, year: str, where: str) -> None:
    split = supply.season_split(data, crop, where, year)
    if len(split) < 2:
        return
    place = "India" if where == supply.INDIA else where
    st.markdown(
        components.section(
            f"When is {crop} grown in {place}?",
            "Share of the crop harvested in each season, so you can tell when new supply reaches the mandis.",
        ),
        unsafe_allow_html=True,
    )
    unit = supply.unit_label(supply.Measure.PRODUCTION, crop)
    production = supply.Measure.PRODUCTION
    labels = [
        f"{copy.amount(float(r.production), production, crop, with_unit=False)}  ·  {r.share:.0f}%"
        for r in split.itertuples()
    ]
    fig = charts.ranked_bars(list(split[supply.SEASON]), [float(v) for v in split[supply.PRODUCTION]], labels)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.caption(f"Production in {unit}, crop year {year}.")


# ------------------------------------------------------------------------ data
@st.cache_data(show_spinner=False, max_entries=8)
def _export_bytes(key: tuple, _frame: pd.DataFrame, crop: str) -> tuple[bytes, bytes]:
    """Excel and CSV payloads, cached per selection so reruns stay fast."""
    return export.to_excel_bytes(_frame, crop), export.to_csv_bytes(_frame)


def render_data(ctx: ViewContext) -> None:
    sel = ctx.selection
    st.markdown(
        components.section(
            "Table and download",
            f"{len(ctx.view):,} price records for {sel.crop} "
            f"{copy.location_phrase(sel)} in the chosen period.",
        ),
        unsafe_allow_html=True,
    )
    key = (
        sel.crop,
        sel.state,
        sel.district,
        sel.market,
        sel.variety,
        str(sel.start),
        str(sel.end),
        len(ctx.view),
        str(ctx.last_date),
    )
    excel, csv = _export_bytes(key, ctx.view, sel.crop)
    stem = "".join(ch if ch.isalnum() else "_" for ch in sel.crop).strip("_").lower() or "prices"
    left, right, _ = st.columns([1, 1, 4])
    left.download_button(
        "Download Excel",
        excel,
        file_name=f"{stem}_prices.xlsx",
        type="primary",
        icon=":material/download:",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    right.download_button(
        "Download CSV", csv, file_name=f"{stem}_prices.csv", mime="text/csv", icon=":material/download:"
    )

    table = export.display_frame(ctx.view)
    friendly = table.head(5000).rename(columns=FRIENDLY_COLUMNS)
    st.dataframe(friendly, hide_index=True, width="stretch", height=380)
    if len(table) > 5000:
        st.caption("Showing the newest 5,000 rows. The downloads contain every row.")

    with st.expander("What do these words mean?"):
        for term, meaning in copy.GLOSSARY:
            st.markdown(f"**{term}.** {meaning}")
    with st.expander("About this data"):
        source = (
            "Sample data generated by the app for preview. It is not real."
            if ctx.is_demo
            else "Wholesale mandi prices reported to the government's Agmarknet system, "
            "published on data.gov.in."
        )
        st.markdown(
            f"{source}\n\nThe archive covers **{ctx.first_date:%d %b %Y}** to **{ctx.last_date:%d %b %Y}**. "
            "Prices are in rupees per quintal as reported; the 'Per kg' switch only divides by 100."
        )
