"""Small HTML building blocks. Everything dynamic is escaped before it reaches the page."""

from __future__ import annotations

from html import escape

from agripulse.analytics import Snapshot, Trend, classify_trend, percent_change
from agripulse.filters import Selection
from agripulse.ui import copy
from agripulse.ui.units import Unit, percent, rupees

_ARROWS = {Trend.RISING: ("up", "▲"), Trend.FALLING: ("down", "▼"), Trend.FLAT: ("flat", "▬")}


def compact(markup: str) -> str:
    """Strip indentation so Markdown never mistakes HTML for a code block."""
    return " ".join(line.strip() for line in markup.strip().splitlines())


def brand_bar(last_updated: str, crops: int, markets: int) -> str:
    return compact(
        f"""
        <div class="brandbar">
          <div class="brand">AgriPulse India<small>Daily mandi crop prices</small></div>
          <div class="brandmeta">
            <span>Updated <b>{escape(last_updated)}</b></span>
            <span><b>{crops}</b> crops</span>
            <span><b>{markets}</b> mandis</span>
          </div>
        </div>
        """
    )


def demo_notice() -> str:
    return compact(
        """
        <div class="notice"><b>You are looking at sample data, not real prices.</b>
        It shows how the dashboard will look. Real prices appear here automatically
        once the first daily update has run (see the README).</div>
        """
    )


def change_chip(change: float | None, reference: str) -> str:
    """'▲ 2.5% from last week' as a coloured pill, or '' when there is nothing to say."""
    trend = classify_trend(change)
    if trend is None:
        return ""
    css, arrow = _ARROWS[trend]
    text = (
        f"about the same as {reference}"
        if trend is Trend.FLAT
        else f"{percent(change, signed=False)} from {reference}"
    )
    return f'<span class="chip {css}">{arrow} {escape(text)}</span>'


def hero(snapshot: Snapshot, selection: Selection, unit: Unit, takeaways: list[str]) -> str:
    items = "".join(f"<li>{escape(line)}</li>" for line in takeaways)
    return compact(
        f"""
        <section class="hero">
          <h2 class="hero-line">{escape(copy.headline(snapshot, selection, unit))}</h2>
          <div class="hero-meta">{change_chip(snapshot.change_7d, "last week")}
            <span>{escape(copy.freshness(snapshot))}</span></div>
          <ul class="takeaways">{items}</ul>
        </section>
        """
    )


def ledger(snapshot: Snapshot, unit: Unit) -> str:
    """Four facts about today's price spread, as a ruled strip."""
    low, high = snapshot.cheapest, snapshot.costliest
    cells = []
    if low and high:
        gap = high.price - low.price
        cells = [
            ("Cheapest mandi", f"{low.market}", f"{low.state}, {rupees(low.price, unit)}"),
            ("Costliest mandi", f"{high.market}", f"{high.state}, {rupees(high.price, unit)}"),
            (
                "Gap between them",
                rupees(gap, unit),
                f"{percent(percent_change(high.price, low.price), signed=False)} higher at the top",
            ),
        ]
    cells.append(("Mandis reporting", str(snapshot.markets), "on the latest day"))
    body = "".join(
        f'<div class="cell"><div class="label">{escape(label)}</div>'
        f'<div class="value">{escape(value)}</div><div class="note">{escape(note)}</div></div>'
        for label, value, note in cells
    )
    return f'<div class="ledger">{body}</div>'


def section(title: str, note: str = "") -> str:
    note_html = f'<p class="section-note">{escape(note)}</p>' if note else ""
    return f'<div class="section-title">{escape(title)}</div>{note_html}'


def empty_state(headline: str, advice: str) -> str:
    return f'<div class="empty"><b>{escape(headline)}</b><br>{escape(advice)}</div>'
