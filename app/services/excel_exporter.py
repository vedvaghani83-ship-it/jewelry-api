"""
Excel Exporter Service
======================
Converts extracted JewelryRecord objects to a styled Excel workbook.
"""
from pathlib import Path
from typing import List

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

from app.parsers.base_parser import JewelryRecord

HEADER_FILL  = PatternFill("solid", start_color="1F4E79")
HEADER_FONT  = Font(name="Arial", bold=True, color="FFFFFF", size=11)
EVEN_FILL    = PatternFill("solid", start_color="D6E4F0")
ODD_FILL     = PatternFill("solid", start_color="FFFFFF")
THIN_BORDER  = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)

COLUMNS = [
    "SKU",
    "Metal Purity",
    "Gold Weight (g)",
    "Diamond Shape",
    "Diamond Weight (ct)",
]

COL_WIDTHS = {
    "SKU": 18,
    "Metal Purity": 14,
    "Gold Weight (g)": 16,
    "Diamond Shape": 16,
    "Diamond Weight (ct)": 20,
}


def export_to_excel(records: List[JewelryRecord], output_path: str | Path) -> Path:
    output_path = Path(output_path)

    # Build flat rows
    rows = []
    for rec in records:
        rows.extend(rec.to_flat_rows())

    df = pd.DataFrame(rows, columns=COLUMNS)

    # Write via pandas first
    df.to_excel(str(output_path), index=False, engine="openpyxl")

    # Apply styling with openpyxl
    wb = load_workbook(str(output_path))
    ws = wb.active
    ws.title = "Jewelry Data"

    # Style header row
    for col_idx, col_name in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font      = HEADER_FONT
        cell.fill      = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border    = THIN_BORDER

    # Style data rows
    for row_idx in range(2, ws.max_row + 1):
        fill = EVEN_FILL if row_idx % 2 == 0 else ODD_FILL
        for col_idx in range(1, len(COLUMNS) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.fill      = fill
            cell.border    = THIN_BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.font      = Font(name="Arial", size=10)

    # Column widths
    for col_idx, col_name in enumerate(COLUMNS, start=1):
        ws.column_dimensions[_col_letter(col_idx)].width = COL_WIDTHS.get(col_name, 15)

    # Freeze header row
    ws.freeze_panes = "A2"

    wb.save(str(output_path))
    return output_path


def _col_letter(n: int) -> str:
    """Convert 1-based column index to Excel letter (A, B, …, Z, AA …)."""
    result = ""
    while n:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result
