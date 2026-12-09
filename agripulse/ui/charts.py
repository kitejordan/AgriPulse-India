"""Plotly figure builders. Each takes plain data and returns a figure; no Streamlit here.

Style rules (from the data-viz guidance): thin marks, hairline recessive grid,
one axis per chart, direct labels on line ends and key bars, categorical hues
assigned in a fixed order, and a legend whenever two or more series appear.
"""

from __future__ import annotations

import calendar
import math

import pandas as pd
import plotly.graph_objects as go

from agripulse import schema
from agripulse.ui import palette
from agripulse.ui.units import Unit, rupees, scale

FONT = "Public Sans, system-ui, -apple-system, 'Segoe UI', sans-serif"


def _base_layout(fig: go.Figure, height: int, unit: Unit | None = None) -> go.Figure:
    fig.update_layout(
        height=height,
        margin={"l": 16, "r": 16, "t": 18, "b": 12},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": FONT, "color": palette.TEXT, "size": 13},
        hoverlabel={
            "bgcolor": "white",
            "bordercolor": palette.LINE,
            "font": {"family": FONT, "color": palette.TEXT},
        },
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
            "title": {"text": ""},
        },
    )
    fig.update_xaxes(
        showgrid=False, linecolor=palette.LINE, tickfont={"color": palette.MUTED}, zeroline=False
    )
    fig.update_yaxes(
        gridcolor=palette.GRID,
        gridwidth=1,
        zeroline=False,
        tickfont={"color": palette.MUTED},
        tickprefix="₹" if unit else "",
        tickformat=unit.axis_format if unit else None,
    )
    return fig


def _date_axis(fig: go.Figure, first: pd.Timestamp, last: pd.Timestamp) -> None:
    """Level, non-repeating date labels, and a range that ends at the data with air for the end label."""
    span = max((last - first).days, 1)
    fig.update_xaxes(range=[first, last + pd.Timedelta(days=max(span // 40, 1))], tickangle=0)
    fig.update_layout(margin={"b": 46})  # room for two-line month and year labels
    if span <= 75:
        fig.update_xaxes(tickformat="%d %b", nticks=6)
    else:
        step = max(1, math.ceil(span / 30.4 / 5))  # about five labels, one per N months
        fig.update_xaxes(dtick=f"M{step}", tickformat="%b<br>%Y")


def _hover(values: pd.Series, unit: Unit) -> list[str]:
    return [rupees(float(v), unit) for v in values]


def _end_label(fig: go.Figure, x, y, text: str) -> None:
    fig.add_annotation(
        x=x,
        y=y,
        text=text,
        showarrow=False,
        xanchor="left",
        xshift=8,
        font={"color": palette.TEXT, "size": 12},
    )


def trend_chart(
    summary: pd.DataFrame,
    unit: Unit,
    mandi_lines: dict[str, pd.Series] | None = None,
    slots: dict[str, int] | None = None,
    national_label: str = "Typical price (all India)",
) -> go.Figure:
    """The crop's price over time: a line, a 'middle half of mandis' band, optional mandi lines."""
    fig = go.Figure()
    x = summary.index
    low, mid, high = (summary[c].map(lambda v: scale(v, unit)) for c in ("q1", "median", "q3"))

    fig.add_trace(
        go.Scatter(x=x, y=high, mode="lines", line={"width": 0}, hoverinfo="skip", showlegend=False)
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=low,
            mode="lines",
            line={"width": 0},
            fill="tonexty",
            fillcolor="rgba(37,125,224,0.14)",
            name="Middle half of mandis",
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=mid,
            mode="lines",
            name=national_label,
            line={"width": 2.5, "color": palette.SERIES[0]},
            customdata=_hover(summary["median"], unit),
            hovertemplate="%{x|%d %b %Y}<br>" + national_label + ": <b>%{customdata}</b><extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[x[-1]],
            y=[mid.iloc[-1]],
            mode="markers",
            showlegend=False,
            hoverinfo="skip",
            marker={"size": 9, "color": palette.SERIES[0], "line": {"width": 2, "color": "white"}},
        )
    )
    _end_label(fig, x[-1], mid.iloc[-1], rupees(summary["median"].iloc[-1], unit))

    for name, series in (mandi_lines or {}).items():
        color = palette.SERIES[(slots or {}).get(name, 1)]
        values = series.dropna()
        if values.empty:
            continue
        fig.add_trace(
            go.Scatter(
                x=values.index,
                y=values.map(lambda v: scale(v, unit)),
                mode="lines",
                name=name,
                line={"width": 2, "color": color},
                customdata=_hover(values, unit),
                hovertemplate="%{x|%d %b %Y}<br>" + name + ": <b>%{customdata}</b><extra></extra>",
            )
        )
    _base_layout(fig, 400, unit)
    fig.update_layout(hovermode="x unified")
    fig.update_layout(margin={"r": 70})
    _date_axis(fig, x[0], x[-1])
    return fig


def ranking_chart(table: pd.DataFrame, label_column: str, unit: Unit, top: int, costliest: bool) -> go.Figure:
    """Ranked horizontal bars of typical price by place. One hue; values printed on the bars."""
    shown = table.tail(top) if costliest else table.head(top)
    shown = shown.sort_values("price", ascending=True)
    labels = shown[label_column].astype(str)
    if label_column in (schema.MARKET, schema.DISTRICT):
        labels = labels + ", " + shown[schema.STATE].astype(str)
    fig = go.Figure(
        go.Bar(
            x=shown["price"].map(lambda v: scale(v, unit)),
            y=labels,
            orientation="h",
            marker={"color": palette.SERIES[0], "cornerradius": 4},
            width=0.62,
            text=[rupees(float(v), unit) for v in shown["price"]],
            textposition="outside",
            textfont={"color": palette.TEXT, "size": 12},
            cliponaxis=False,
            customdata=[f"{int(n)} reports in the last week" for n in shown["reports"]],
            hovertemplate="<b>%{y}</b><br>Typical price: %{text}<br>%{customdata}<extra></extra>",
        )
    )
    _base_layout(fig, max(70 + 34 * len(shown), 220))
    fig.update_xaxes(showgrid=False, showticklabels=False, linecolor="rgba(0,0,0,0)")
    fig.update_yaxes(showgrid=False, tickfont={"color": palette.TEXT, "size": 13})
    return fig


def compare_chart(indexed: pd.DataFrame, slots: dict[str, int]) -> go.Figure:
    """Several crops on one axis, each rebased to 100 at the start of the period."""
    fig = go.Figure()
    for crop in indexed.columns:
        series = indexed[crop].dropna()
        if series.empty:
            continue
        fig.add_trace(
            go.Scatter(
                x=series.index,
                y=series,
                mode="lines",
                name=crop,
                line={"width": 2.25, "color": palette.SERIES[slots[crop]]},
                hovertemplate="%{x|%d %b %Y}<br>" + crop + ": <b>%{y:.0f}</b><extra></extra>",
            )
        )
        _end_label(fig, series.index[-1], series.iloc[-1], crop)
    fig.add_hline(y=100, line={"color": palette.LINE, "width": 1})
    _base_layout(fig, 420)
    fig.update_layout(hovermode="x unified")
    fig.update_layout(margin={"r": 110})
    _date_axis(fig, indexed.index[0], indexed.index[-1])
    fig.update_yaxes(
        title={"text": "Price (start of period = 100)", "font": {"size": 12, "color": palette.MUTED}}
    )
    return fig


def places_chart(daily: pd.DataFrame, baseline: pd.Series, unit: Unit, slots: dict[str, int]) -> go.Figure:
    """Typical price per day for several places, with the all-India price as a grey reference."""
    fig = go.Figure()
    if not baseline.empty:
        fig.add_trace(
            go.Scatter(
                x=baseline.index,
                y=baseline.map(lambda v: scale(v, unit)),
                mode="lines",
                name="All India",
                line={"width": 1.75, "color": palette.MUTED, "dash": "dot"},
                customdata=_hover(baseline, unit),
                hovertemplate="%{x|%d %b %Y}<br>All India: <b>%{customdata}</b><extra></extra>",
            )
        )
    for place in daily.columns:
        values = daily[place].dropna()
        if values.empty:
            continue
        fig.add_trace(
            go.Scatter(
                x=values.index,
                y=values.map(lambda v: scale(v, unit)),
                mode="lines" if len(values) > 1 else "markers",
                name=place,
                connectgaps=True,
                line={"width": 2.25, "color": palette.SERIES[slots[place]]},
                marker={"size": 9, "color": palette.SERIES[slots[place]]},
                customdata=_hover(values, unit),
                hovertemplate="%{x|%d %b %Y}<br>" + place + ": <b>%{customdata}</b><extra></extra>",
            )
        )
    _base_layout(fig, 420, unit)
    fig.update_layout(hovermode="x unified")
    longest = max((daily[c].dropna().index for c in daily.columns), key=len, default=baseline.index)
    if len(longest) > 1:
        _date_axis(fig, longest[0], longest[-1])
    return fig


def places_bars(
    table: pd.DataFrame, baseline_price: float | None, unit: Unit, slots: dict[str, int]
) -> go.Figure:
    """Latest price per place as bars, for when there is only one day of history to draw.

    The all-India price is a grey bar of its own, so values never collide with a reference line.
    """
    shown = table.sort_values("price", ascending=True)
    names = list(shown["Place"])
    prices = [float(v) for v in shown["price"]]
    colors = [palette.SERIES[slots[p]] for p in names]
    if baseline_price is not None:
        names.insert(0, "All India")
        prices.insert(0, float(baseline_price))
        colors.insert(0, palette.NEUTRAL_BAR)
    fig = go.Figure(
        go.Bar(
            x=[scale(v, unit) for v in prices],
            y=names,
            orientation="h",
            marker={"color": colors, "cornerradius": 4},
            width=0.62,
            text=[rupees(v, unit) for v in prices],
            textposition="outside",
            textfont={"color": palette.TEXT, "size": 12},
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>%{text}<extra></extra>",
        )
    )
    _base_layout(fig, max(70 + 40 * len(names), 220))
    fig.update_xaxes(showgrid=False, showticklabels=False, linecolor="rgba(0,0,0,0)")
    fig.update_yaxes(showgrid=False, tickfont={"color": palette.TEXT, "size": 13})
    return fig


def _spread_range(values: pd.Series) -> tuple[float, float, int]:
    """Axis range for the spread chart and how many prices fall outside it.

    With plenty of mandis, prices far beyond the middle half are left off the axis, so one
    mis-keyed price cannot squash everyone else into a single bar.
    """
    low, high = float(values.min()), float(values.max())
    if len(values) < 20:
        return low, high, 0
    q1, q3 = (float(v) for v in values.quantile([0.25, 0.75]))
    reach = 3 * (q3 - q1)
    if reach <= 0:
        return low, high, 0
    kept = values[(values >= q1 - reach) & (values <= q3 + reach)]
    outside = len(values) - len(kept)
    if not outside:
        return low, high, 0
    return float(kept.min()), float(kept.max()), outside


def spread_hidden(prices: pd.Series) -> int:
    """How many mandi prices `spread_chart` leaves off its axis."""
    return _spread_range(prices.dropna())[2]


def spread_chart(prices: pd.Series, unit: Unit, bins: int = 22) -> go.Figure:
    """How many mandis sit at each price level on one day, with the typical price marked."""
    quintal = prices.dropna().astype(float)
    low, high, _ = _spread_range(quintal)
    values = quintal.map(lambda v: scale(v, unit))
    low, high = scale(low, unit), scale(high, unit)
    size = (high - low) / bins or 1.0
    fig = go.Figure(
        go.Histogram(
            x=values,
            xbins={"start": low, "end": high + size * 1e-6, "size": size},
            marker={"color": palette.SERIES[0], "line": {"width": 1.5, "color": "white"}},
            hovertemplate="%{x}<br><b>%{y} mandis</b><extra></extra>",
        )
    )
    fig.add_vline(
        x=float(values.median()),
        line={"color": palette.INK, "width": 1.5, "dash": "dot"},
        annotation={"text": f"Typical {rupees(float(quintal.median()), unit)}", "font": {"size": 12}},
        annotation_position="top",
    )
    _base_layout(fig, 300, unit)
    fig.update_layout(bargap=0.04, margin={"t": 34, "b": 30})
    fig.update_xaxes(tickprefix="₹", tickformat=unit.axis_format, range=[low - size, high + size])
    fig.update_yaxes(
        tickprefix="", tickformat="d", automargin=True, title={"text": "Mandis", "font": {"size": 12}}
    )
    return fig


def seasonal_chart(pattern: pd.DataFrame) -> go.Figure:
    """Usual price by month relative to the crop's year-round level (above = dearer)."""
    gap = pattern["index"] - 100
    names = [calendar.month_abbr[m] for m in pattern["month"]]
    fig = go.Figure(
        go.Bar(
            x=names,
            y=gap,
            marker={"color": [palette.RISE if g >= 0 else palette.FALL for g in gap], "cornerradius": 3},
            width=0.6,
            customdata=[f"{g:+.1f}% vs the usual price" for g in gap],
            hovertemplate="<b>%{x}</b><br>%{customdata}<extra></extra>",
        )
    )
    _base_layout(fig, 300)
    fig.update_yaxes(ticksuffix="%", tickformat="+.0f", zeroline=True, zerolinecolor=palette.LINE)
    fig.update_xaxes(tickfont={"color": palette.TEXT})
    return fig


# ------------------------------------------------------------ area and production
def ranked_bars(
    names: list[str],
    values: list[float],
    labels: list[str],
    highlight: str | None = None,
) -> go.Figure:
    """Horizontal bars, biggest first, with a printed label on each. The chosen place is orange."""
    colors = [palette.SERIES[1] if name == highlight else palette.SERIES[0] for name in names]
    fig = go.Figure(
        go.Bar(
            x=values,
            y=names,
            orientation="h",
            marker={"color": colors, "cornerradius": 4},
            width=0.62,
            text=labels,
            textposition="outside",
            textfont={"color": palette.TEXT, "size": 12},
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>%{text}<extra></extra>",
        )
    )
    _base_layout(fig, max(70 + 40 * len(names), 150))
    fig.update_layout(margin={"r": 130})  # room for the printed value beyond the longest bar
    fig.update_xaxes(showgrid=False, showticklabels=False, linecolor="rgba(0,0,0,0)")
    fig.update_yaxes(showgrid=False, tickfont={"color": palette.TEXT, "size": 13}, autorange="reversed")
    return fig


def _year_label(start: int) -> str:
    return f"{start}-{(start + 1) % 100:02d}"


def years_chart(
    wide: pd.DataFrame,
    unit_text: str,
    slots: dict[str, int],
    baseline: pd.Series | None = None,
    baseline_name: str = "All India",
) -> go.Figure:
    """One line per state across crop years. `wide` is indexed by first calendar year.

    `baseline` is drawn as a grey dotted reference; use it only when it is on the same scale
    as the states (yield, not production).
    """
    fig = go.Figure()
    if baseline is not None and not baseline.dropna().empty:
        base = baseline.dropna()
        fig.add_trace(
            go.Scatter(
                x=base.index,
                y=base.values,
                mode="lines",
                name=baseline_name,
                line={"width": 1.75, "color": palette.MUTED, "dash": "dot"},
                customdata=[_year_label(int(y)) for y in base.index],
                hovertemplate="%{customdata}<br>" + baseline_name + ": <b>%{y:,.0f}</b><extra></extra>",
            )
        )
    for name in wide.columns:
        values = wide[name].dropna()
        if values.empty:
            continue
        color = palette.SERIES[slots[name]]
        fig.add_trace(
            go.Scatter(
                x=values.index,
                y=values.values,
                mode="lines",
                name=name,
                line={"width": 2.25, "color": color},
                customdata=[_year_label(int(y)) for y in values.index],
                hovertemplate="%{customdata}<br>"
                + name
                + ": <b>%{y:,.1f}</b> "
                + unit_text
                + "<extra></extra>",
            )
        )
    _base_layout(fig, 400)
    fig.update_layout(hovermode="x unified", margin={"b": 30})
    first, last = int(wide.index.min()), int(wide.index.max())
    ticks = list(range(-(-first // 10) * 10, last + 1, 10))
    fig.update_xaxes(
        tickvals=ticks,
        ticktext=[_year_label(t) for t in ticks],
        range=[first - 1, last + 1],
        tickangle=0,
    )
    fig.update_yaxes(
        tickformat=",.0f", title={"text": unit_text, "font": {"color": palette.MUTED, "size": 12}}
    )
    return fig
