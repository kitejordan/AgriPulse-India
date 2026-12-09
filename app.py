"""AgriPulse India dashboard. Run with:  streamlit run app.py

This file only wires things together: load data, read the controls, hand a
`ViewContext` to the tabs. Logic lives in the `agripulse` package.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from agripulse import places, schema, supply
from agripulse.analytics import (
    build_snapshot,
    classify_swing,
    daily_summary,
    price_movers,
)
from agripulse.config import Settings, load_dotenv
from agripulse.filters import (
    ALL,
    Selection,
    apply_place_and_period,
    apply_selection,
    crops_by_popularity,
    options,
)
from agripulse.repository import PriceData, PriceRepository
from agripulse.ui import components, copy, tabs, theme
from agripulse.ui.units import Unit, long_date

PERIODS: dict[str, int | None] = {"1 week": 7, "1 month": 30, "3 months": 90, "1 year": 365, "All data": None}
CUSTOM = "Custom dates"

st.set_page_config(
    page_title="AgriPulse India | Mandi prices",
    page_icon="🌾",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ------------------------------------------------------------------- data
@st.cache_resource(ttl=3600, show_spinner="Loading prices...")
def load_prices(fingerprint: tuple[int, int], force_demo: bool) -> PriceData:
    """Load once per archive change. `fingerprint` is only the cache key."""
    del fingerprint
    load_dotenv()
    settings = Settings.from_env()
    return PriceRepository(settings).load()


@st.cache_resource(show_spinner=False)
def load_supply_data(fingerprint: tuple[int, int]) -> pd.DataFrame:
    """Area and production by state and year. Changes only when the reference file does."""
    del fingerprint
    return supply.load_supply()


@st.cache_data(ttl=3600, show_spinner=False)
def load_movers(fingerprint: tuple[int, int], force_demo: bool, _frame: pd.DataFrame) -> pd.DataFrame:
    del fingerprint, force_demo
    return price_movers(_frame)


@st.cache_data(ttl=3600, show_spinner=False)
def load_directory(fingerprint: tuple[int, int], force_demo: bool, _frame: pd.DataFrame) -> pd.DataFrame:
    """Every state, district and mandi in the archive, whatever the crop."""
    del fingerprint, force_demo
    cols = [schema.STATE, schema.DISTRICT, schema.MARKET]
    return _frame[cols].drop_duplicates().astype(str).reset_index(drop=True)


# --------------------------------------------------------------- controls
def _keep_valid(key: str, valid: list[str], fallback: str) -> None:
    """Reset a stored choice that no longer exists (for example after changing crop)."""
    if st.session_state.get(key) not in valid:
        st.session_state[key] = fallback


def read_controls(
    frame: pd.DataFrame, directory: pd.DataFrame, first: date, last: date
) -> tuple[Selection, Unit]:
    crops = crops_by_popularity(frame)
    if (pending := st.session_state.pop("pending_crop", None)) in crops:
        st.session_state["crop"] = pending
    _keep_valid("crop", crops, "Wheat" if "Wheat" in crops else crops[0])

    crop_col, state_col, district_col, market_col, variety_col = st.columns([2.0, 1.4, 1.4, 1.5, 1.3])
    crop = crop_col.selectbox("1. Choose a crop", crops, key="crop", help="Type to search the list.")

    # Every place is listed, even one with no prices for this crop, so it can be found
    # and then explained (see `places.explain_gap`) instead of silently missing.
    crop_rows = frame[frame[schema.COMMODITY] == crop]

    states = [ALL, *options(directory, schema.STATE)]
    _keep_valid("state", states, ALL)
    state = state_col.selectbox(
        "2. Choose a state",
        states,
        key="state",
        help="Leave on All for the whole country.",
    )

    in_state = directory if state == ALL else directory[directory[schema.STATE] == state]
    districts = [ALL, *options(in_state, schema.DISTRICT)] if state != ALL else [ALL]
    _keep_valid("district", districts, ALL)
    district = district_col.selectbox(
        "3. Choose a district",
        districts,
        key="district",
        disabled=state == ALL,
        help="Choose a state first. Optional.",
    )

    in_district = in_state if district == ALL else in_state[in_state[schema.DISTRICT] == district]
    markets = [ALL, *options(in_district, schema.MARKET)]
    _keep_valid("market", markets, ALL)
    market = market_col.selectbox(
        "4. Choose a mandi",
        markets,
        key="market",
        help="A mandi is a wholesale market. Optional.",
    )

    place_rows = apply_place_and_period(
        crop_rows, Selection(crop=crop, state=state, district=district, market=market)
    )
    varieties = [ALL, *options(place_rows, schema.VARIETY)]
    _keep_valid("variety", varieties, ALL)
    variety = variety_col.selectbox(
        "Variety (optional)", varieties, key="variety", help="For example Dara or Lokwan wheat."
    )

    period_col, unit_col = st.columns([3, 1.6])
    span = (last - first).days + 1
    period = (
        period_col.segmented_control(
            "5. Choose a period",
            [*PERIODS, CUSTOM],
            default="3 months" if span > 90 else "All data",
            key="period",
        )
        or "All data"
    )
    unit_name = unit_col.segmented_control(
        "Show prices", [u.value for u in Unit], default=Unit.QUINTAL.value, key="unit"
    )
    unit = Unit(unit_name or Unit.QUINTAL.value)

    start: date | None
    end: date | None = last
    if period == CUSTOM:
        picked = st.date_input(
            "From and to",
            value=(max(first, last - timedelta(days=89)), last),
            min_value=first,
            max_value=last,
            format="DD/MM/YYYY",
            key="custom_dates",
        )
        picked = tuple(picked) if isinstance(picked, (tuple, list)) else (picked,)
        start = picked[0]
        end = picked[1] if len(picked) > 1 else picked[0]
    elif PERIODS[period] is None:
        start = None
    else:
        start = (pd.Timestamp(last) - pd.Timedelta(days=PERIODS[period] - 1)).date()

    selection = Selection(
        crop=crop, state=state, district=district, market=market, variety=variety, start=start, end=end
    )
    return selection, unit


# ------------------------------------------------------------------- page
def main() -> None:
    st.markdown(theme.stylesheet(), unsafe_allow_html=True)

    load_dotenv()
    settings = Settings.from_env()
    repo = PriceRepository(settings)
    fingerprint = repo.fingerprint()
    data = load_prices(fingerprint, settings.force_demo)

    frame = data.frame
    if data.is_empty:
        st.error("No price data could be loaded. See the README to run the first update.")
        st.stop()
    first, last = data.first_date, data.last_date
    assert first is not None and last is not None

    st.markdown(
        components.brand_bar(
            long_date(last), frame[schema.COMMODITY].nunique(), frame[schema.MARKET].nunique()
        ),
        unsafe_allow_html=True,
    )
    if data.is_demo:
        st.markdown(components.demo_notice(), unsafe_allow_html=True)
    with st.expander("New here? How to use this page"):
        st.markdown(
            "1. **Choose a crop** from the first box. You can type to search.\n"
            "2. **Narrow it down** to a state, a district or a mandi, and pick how far back to look.\n"
            "3. **Read the summary** under the boxes, then open the tabs for charts, "
            "other crops and downloads."
        )

    directory = load_directory(fingerprint, settings.force_demo, frame)
    selection, unit = read_controls(frame, directory, first, last)

    scope = apply_selection(
        frame,
        Selection(
            crop=selection.crop,
            state=selection.state,
            district=selection.district,
            market=selection.market,
            variety=selection.variety,
        ),
    )
    snapshot = build_snapshot(scope)
    if snapshot is None:
        gap = places.explain_gap(frame, selection)
        headline, advice = (
            copy.gap_message(gap)
            if gap
            else (
                f"No prices for {selection.crop} {copy.location_phrase(selection)}.",
                "Set the variety back to All, or choose another crop.",
            )
        )
        st.markdown(components.empty_state(headline, advice), unsafe_allow_html=True)
        st.stop()

    summary = daily_summary(scope)
    swing = classify_swing(summary)
    history = [float(v) for v in summary["median"].dropna().tail(90)]
    st.markdown(
        components.hero(snapshot, selection, unit, copy.insight_lines(snapshot, swing, unit), history),
        unsafe_allow_html=True,
    )
    st.markdown(components.ledger(snapshot, unit), unsafe_allow_html=True)

    view = apply_selection(frame, selection)
    ctx = tabs.ViewContext(
        all_data=frame,
        scope=scope,
        view=view,
        selection=selection,
        unit=unit,
        snapshot=snapshot,
        crops=crops_by_popularity(frame),
        first_date=pd.Timestamp(first),
        last_date=pd.Timestamp(last),
        is_demo=data.is_demo,
    )
    if view.empty:
        seen = places.last_report(scope)
        when = f" It last had prices on {long_date(seen)}." if seen else ""
        st.markdown(
            components.empty_state(
                "No prices in this period.",
                f"Pick a longer period above.{when} The summary at the top uses all the history we have.",
            ),
            unsafe_allow_html=True,
        )
        st.stop()

    t_history, t_where, t_board, t_places, t_compare, t_grows, t_data = st.tabs(
        [
            ":material/show_chart: Price history",
            ":material/pin_drop: Compare places",
            ":material/grid_view: All crops today",
            ":material/storefront: Cheapest and costliest places",
            ":material/compare_arrows: Compare crops",
            ":material/agriculture: Where it grows",
            ":material/download: Table and download",
        ]
    )
    with t_history:
        tabs.render_history(ctx)
    with t_where:
        tabs.render_compare_places(ctx)
    with t_board:
        tapped = tabs.render_board(ctx, load_movers(fingerprint, settings.force_demo, frame))
    with t_places:
        tabs.render_places(ctx)
    with t_compare:
        tabs.render_compare(ctx)
    with t_grows:
        tabs.render_supply(ctx, load_supply_data(supply.fingerprint()))
    with t_data:
        tabs.render_data(ctx)

    st.markdown(components.footer(long_date(last), data.is_demo), unsafe_allow_html=True)

    if tapped and tapped != selection.crop:
        st.session_state["pending_crop"] = tapped
        st.session_state["board_epoch"] = (
            st.session_state.get("board_epoch", 0) + 1
        )  # clears the row highlight
        st.rerun()


main()
