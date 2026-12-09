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


_LOGO = (
    '<svg class="logo" width="36" height="36" viewBox="0 0 36 36" aria-hidden="true">'
    '<rect width="36" height="36" rx="10" fill="#1B2B57"/>'
    '<path d="M18 28V14" stroke="#F2A600" stroke-width="2.2" stroke-linecap="round"/>'
    '<path d="M18 18.5c-4.3 0-6.5-2.4-6.5-6 3.9 0 6.5 2 6.5 6z" fill="#F2A600"/>'
    '<path d="M18 15c0-3.7 2.6-6 6.5-6 0 3.7-2.6 6-6.5 6z" fill="#F2A600"/></svg>'
)


def brand_bar(last_updated: str, crops: int, markets: int) -> str:
    return compact(
        f"""
        <div class="brandbar">
          <div class="brandname">{_LOGO}
            <div class="brand">AgriPulse India<small>Daily mandi crop prices</small></div></div>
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


def sparkline(values: list[float], unit: Unit, width: int = 320, height: int = 92) -> str:
    """A small inline price chart with its lowest and highest values, or '' for under two points."""
    if len(values) < 2:
        return ""
    low, high = min(values), max(values)
    span = (high - low) or 1.0
    pad_x, pad_y = 6, 10
    step = (width - 2 * pad_x) / (len(values) - 1)
    points = [
        (pad_x + i * step, pad_y + (high - v) / span * (height - 2 * pad_y)) for i, v in enumerate(values)
    ]
    line = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f} {y:.1f}" for i, (x, y) in enumerate(points))
    area = f"{line} L{points[-1][0]:.1f} {height} L{points[0][0]:.1f} {height} Z"
    end_x, end_y = points[-1]
    first, now = rupees(values[0], unit), rupees(values[-1], unit)
    label = f"Price over the last {len(values)} days, from {first} to {now}"
    return compact(
        f"""
        <figure class="spark">
          <div class="spark-plot">
          <svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}"
            preserveAspectRatio="none">
            <path d="{area}" fill="rgba(37,125,224,0.12)"/>
            <path d="{line}" fill="none" stroke="#257de0" stroke-width="2.25" stroke-linejoin="round"
              stroke-linecap="round" vector-effect="non-scaling-stroke"/>
          </svg>
          <span class="spark-dot"
            style="left:{end_x / width * 100:.2f}%;top:{end_y / height * 100:.2f}%"></span>
          </div>
          <figcaption><span>Lowest <b>{escape(rupees(low, unit))}</b></span>
            <span>Highest <b>{escape(rupees(high, unit))}</b></span></figcaption>
        </figure>
        """
    )


def range_bar(snapshot: Snapshot, unit: Unit) -> str:
    """Cheapest, typical and costliest price on one track, for when there is no history yet."""
    low, high = snapshot.cheapest, snapshot.costliest
    if low is None or high is None or high.price <= low.price:
        return ""
    where = (snapshot.price - low.price) / (high.price - low.price) * 100
    where = min(max(where, 0.0), 100.0)
    label_at = min(max(where, 16.0), 84.0)  # keep the label inside the card
    typical = rupees(snapshot.price, unit)
    return compact(
        f"""
        <div class="rangebar">
          <span class="rb-label" style="left:{label_at:.1f}%">Typical <b>{escape(typical)}</b></span>
          <div class="rb-track"><span class="rb-mark" style="left:{where:.1f}%"></span></div>
          <div class="rb-caps"><span>Cheapest <b>{escape(rupees(low.price, unit))}</b></span>
            <span>Costliest <b>{escape(rupees(high.price, unit))}</b></span></div>
        </div>
        """
    )


def hero(
    snapshot: Snapshot,
    selection: Selection,
    unit: Unit,
    takeaways: list[str],
    history: list[float] | None = None,
) -> str:
    items = "".join(f"<li>{escape(line)}</li>" for line in takeaways)
    chart = sparkline(history or [], unit)
    days = len(history or [])
    if chart:
        side = f'<div class="hero-side"><div class="spark-title">Last {days} days</div>{chart}</div>'
    elif bar := range_bar(snapshot, unit):
        title = "Across mandis on the latest day"
        side = f'<div class="hero-side"><div class="spark-title">{title}</div>{bar}</div>'
    else:
        side = ""
    return compact(
        f"""
        <section class="hero-card{" has-spark" if side else ""}">
          <div class="hero-main">
            <h2 class="hero-line">{escape(copy.headline(snapshot, selection, unit))}</h2>
            <div class="hero-meta">{change_chip(snapshot.change_7d, "last week")}
              <span>{escape(copy.freshness(snapshot))}</span></div>
            <ul class="takeaways">{items}</ul>
          </div>
          {side}
        </section>
        """
    )


def footer(last_updated: str, is_demo: bool) -> str:
    source = (
        "These are sample prices made up to show the layout."
        if is_demo
        else "Prices come from the Government of India's Agmarknet system, published on data.gov.in."
    )
    return compact(
        f"""
        <div class="sitefoot">
          <div>{escape(source)} Mandis report their own prices and these can change during the day,
            so check locally before you buy or sell. Area and production figures come from the
            Department of Agriculture and Farmers Welfare (UPAg).</div>
          <div>Latest prices: <b>{escape(last_updated)}</b></div>
        </div>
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


def fact_strip(cells: list[tuple[str, str, str]]) -> str:
    """A ruled strip of (label, value, note) cells; three cells share the width evenly."""
    body = "".join(
        f'<div class="cell"><div class="label">{escape(label)}</div>'
        f'<div class="value">{escape(value)}</div><div class="note">{escape(note)}</div></div>'
        for label, value, note in cells
    )
    extra = " cols-3" if len(cells) == 3 else ""
    return f'<div class="ledger{extra}">{body}</div>'


def lede(text: str) -> str:
    """A bold sentence that states the answer before the detail."""
    return f'<div class="lede">{escape(text)}</div>'


def bullets(lines: list[str]) -> str:
    """The same turmeric-dot list the price summary uses."""
    items = "".join(f"<li>{escape(line)}</li>" for line in lines)
    return f'<ul class="takeaways">{items}</ul>' if items else ""


def signal(text: str) -> str:
    """A highlighted one-line observation, for example an early estimate."""
    return f'<div class="signal">{text}</div>'


def source_note(text: str) -> str:
    return f'<p class="source-note">{escape(text)}</p>'


def section(title: str, note: str = "") -> str:
    note_html = f'<p class="section-note">{escape(note)}</p>' if note else ""
    return f'<div class="section-title">{escape(title)}</div>{note_html}'


def empty_state(headline: str, advice: str) -> str:
    return f'<div class="empty"><b>{escape(headline)}</b><br>{escape(advice)}</div>'
