"""Price units and Indian-style number formatting."""

from __future__ import annotations

from datetime import date
from enum import Enum

from agripulse import schema


class Unit(str, Enum):
    """The unit prices are shown in. Source data is always rupees per quintal."""

    QUINTAL = "Per quintal"
    KG = "Per kg"

    @property
    def factor(self) -> float:
        return 1.0 if self is Unit.QUINTAL else 1.0 / schema.KG_PER_QUINTAL

    @property
    def suffix(self) -> str:
        return "per quintal" if self is Unit.QUINTAL else "per kg"

    @property
    def decimals(self) -> int:
        return 0 if self is Unit.QUINTAL else 2

    @property
    def axis_format(self) -> str:
        return ",.0f" if self is Unit.QUINTAL else ",.2~f"


def scale(value: float, unit: Unit) -> float:
    """Convert a rupees-per-quintal figure into `unit`."""
    return value * unit.factor


def group_indian(number: float, decimals: int = 0) -> str:
    """Format with lakh/crore grouping: 1234567 -> '12,34,567'."""
    sign = "-" if number < 0 else ""
    text = f"{abs(number):.{decimals}f}"
    whole, _, fraction = text.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join([*parts, tail])
    return f"{sign}{whole}.{fraction}" if fraction else f"{sign}{whole}"


def rupees(quintal_price: float, unit: Unit, *, with_suffix: bool = False) -> str:
    """'₹2,710' (optionally '₹2,710 per quintal') from a per-quintal price."""
    text = f"₹{group_indian(scale(quintal_price, unit), unit.decimals)}"
    return f"{text} {unit.suffix}" if with_suffix else text


def percent(value: float | None, *, signed: bool = True) -> str:
    """'+2.5%' / '-1.1%' / 'n/a'."""
    if value is None:
        return "n/a"
    return f"{value:+.1f}%" if signed else f"{abs(value):.1f}%"


def long_date(day: date) -> str:
    """'8 Dec 2026' (no platform-specific strftime flags)."""
    return f"{day.day} {day.strftime('%b %Y')}"
