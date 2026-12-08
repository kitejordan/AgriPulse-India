"""The dashboard's tabs. Each `render_*` function draws one tab from a `ViewContext`."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from agripulse import schema
from agripulse.analytics import (
    Snapshot,
    build_snapshot,
    compare_crops,
    daily_summary,
    percent_change,
    regional_ranking,
    seasonal_pattern,
)
from agripulse.filters import Selection, apply_place_and_period
from agripulse.ui import charts, components, copy, export, palette
from agripulse.ui.units import Unit, percent, rupees, scale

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
        st.markdown(
            components.empty_state(
                "Not enough days to draw a line yet.",
                "Prices are added every day. Pick a longer period above, or check back tomorrow.",
            ),
            unsafe_allow_html=True,
        )
        return

    by_reports = ctx.view[schema.MARKET].value_counts()
    options = [str(m) for m in by_reports.index[by_reports > 0]]
    chosen = st.multiselect(
        "Add mandis to compare (up to 5)",
        options,
        max_selections=5,
        key="history_mandis",
        placeholder="Optional: pick one or more mandis",
    )
    slots = _slots("slots_mandi", chosen)
    # Slot 0 is the national line; mandis use the next colours.
    mandi_slots = {name: slot + 1 for name, slot in slots.items()}
    lines = {
        name: ctx.view[ctx.view[schema.MARKET] == name]
        .groupby(schema.DATE, observed=True)[schema.MODAL_PRICE]
        .median()
        for name in chosen
    }
    st.plotly_chart(
        charts.trend_chart(summary, ctx.unit, lines, mandi_slots),
        width="stretch",
        config={"displayModeBar": False},
    )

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
                f"We have {have} days so far. This chart fills in automatically as the archive grows.",
            ),
            unsafe_allow_html=True,
        )
        return
    st.caption(copy.seasonal_sentence(list(pattern.itertuples(index=False, name=None)), ctx.selection.crop))
    st.plotly_chart(charts.seasonal_chart(pattern), width="stretch", config={"displayModeBar": False})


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
            price_label: st.column_config.NumberColumn(format=price_format),
            "Change this week": st.column_config.NumberColumn(format="%+.1f%%"),
            "Last 30 days": st.column_config.LineChartColumn(width="medium"),
            "Mandis": st.column_config.NumberColumn(
                help="How many mandis reported this crop on its latest day"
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
        left.segmented_control("Compare by", ["State", "Mandi"], default="State", key="places_level")
        or "State"
    )
    end = (
        right.segmented_control("Show", ["Costliest", "Cheapest"], default="Costliest", key="places_end")
        or "Costliest"
    )

    by = schema.STATE if level == "State" else schema.MARKET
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
    name = (
        (lambda row: row[by])
        if by == schema.STATE
        else (lambda row: f"{row[schema.MARKET]}, {row[schema.STATE]}")
    )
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
