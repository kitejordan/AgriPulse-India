"""Excel and CSV downloads."""

from __future__ import annotations

import io

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from agripulse import schema
from agripulse.analytics import daily_summary

_HEADER_FILL = PatternFill("solid", fgColor="1B2B57")
_HEADER_FONT = Font(bold=True, color="FFFFFF")


def display_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Rows as people read them: newest first, plain text, ISO dates."""
    out = frame.copy()
    for column in schema.TEXT_COLUMNS:
        out[column] = out[column].astype(str)
    out = out.sort_values([schema.DATE, schema.STATE, schema.MARKET], ascending=[False, True, True])
    out[schema.DATE] = out[schema.DATE].dt.strftime("%Y-%m-%d")
    return out.reset_index(drop=True)


def to_csv_bytes(frame: pd.DataFrame) -> bytes:
    return display_frame(frame).to_csv(index=False).encode("utf-8-sig")  # BOM: opens cleanly in Excel


def to_excel_bytes(frame: pd.DataFrame, crop: str) -> bytes:
    """A workbook with the filtered prices and a one-row-per-day summary sheet."""
    prices = display_frame(frame)
    summary = daily_summary(frame).reset_index()
    summary = summary.rename(
        columns={
            "date": "Date",
            "median": "Typical price (Rs/quintal)",
            "q1": "Lower quarter (Rs/quintal)",
            "q3": "Upper quarter (Rs/quintal)",
            "markets": "Mandis reporting",
        }
    )
    summary["Date"] = pd.to_datetime(summary["Date"]).dt.strftime("%Y-%m-%d")
    summary = summary.sort_values("Date", ascending=False)

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        prices.to_excel(writer, index=False, sheet_name="Prices")
        summary.to_excel(writer, index=False, sheet_name="Daily summary")
        for sheet in writer.book.worksheets:
            _style_sheet(sheet)
        writer.book.properties.title = f"{crop} mandi prices"
    return buffer.getvalue()


def _style_sheet(sheet) -> None:
    for cell in sheet[1]:
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(vertical="center")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for index, column in enumerate(sheet.columns, start=1):
        longest = max((len(str(c.value)) for c in column[:200] if c.value is not None), default=8)
        sheet.column_dimensions[get_column_letter(index)].width = min(max(longest + 2, 10), 42)
