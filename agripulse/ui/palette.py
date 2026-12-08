"""Colours. Chart hues come from the validated reference palette (CVD-checked
for adjacent pairs); interface colours are the dashboard's own."""

from __future__ import annotations

# Interface
INK = "#1B2B57"
TEXT = "#222B3A"
MUTED = "#5B6577"
LINE = "#DCE3E0"
PAPER = "#F3F6F4"
CARD = "#FFFFFF"
TURMERIC = "#F2A600"

# Charts: categorical slots in fixed order. Never cycle past the end.
SERIES = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#6a4ce2")
RISE = SERIES[0]  # blue: higher
FALL = SERIES[1]  # orange: lower
NEUTRAL_BAR = "#B9C3D3"
GRID = "#E6EBE8"


def assign_slots(names: list[str], memory: dict[str, int]) -> dict[str, int]:
    """Give each name a fixed palette slot that survives other names coming and going.

    `memory` is the previous assignment. Names that stay keep their slot; new
    names take the lowest free one. Raises if more names than slots are given.
    """
    if len(names) > len(SERIES):
        raise ValueError(f"At most {len(SERIES)} series can be coloured distinctly.")
    kept = {name: memory[name] for name in names if name in memory}
    taken = set(kept.values())
    for name in names:
        if name not in kept:
            slot = next(i for i in range(len(SERIES)) if i not in taken)
            kept[name] = slot
            taken.add(slot)
    return kept
