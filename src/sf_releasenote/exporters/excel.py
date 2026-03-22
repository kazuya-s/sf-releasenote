"""Excel exporter using openpyxl."""

import logging
import re
from collections import Counter
from itertools import groupby
from operator import attrgetter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from sf_releasenote import config
from sf_releasenote.exporters.base import BaseExporter
from sf_releasenote.models import ReleaseNote, ScrapingResult

logger = logging.getLogger(__name__)

# Characters that trigger formula execution in Excel/LibreOffice/Google Sheets
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell_value(value: str) -> str:
    """Prefix formula-triggering values with a single quote to neutralize them."""
    if value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


# ── Style helpers ──────────────────────────────────────────────────────────────

def _header_fill() -> PatternFill:
    return PatternFill("solid", fgColor=config.EXCEL_HEADER_FILL_COLOR)


def _alt_fill() -> PatternFill:
    return PatternFill("solid", fgColor=config.EXCEL_ALT_ROW_COLOR)


def _header_font() -> Font:
    return Font(bold=True, color=config.EXCEL_HEADER_FONT_COLOR, size=10)


def _normal_font() -> Font:
    return Font(size=10)


def _thin_border() -> Border:
    side = Side(style="thin", color="CCCCCC")
    return Border(left=side, right=side, top=side, bottom=side)


def _sanitize_sheet_name(name: str) -> str:
    """Excel sheet names must be ≤31 chars and not contain certain chars."""
    name = re.sub(r"[\\/*?:\[\]]", "_", name)
    return name[:31]


def _hyperlink_formula(url: str, display: str = "リンク") -> str:
    """Build an Excel HYPERLINK formula."""
    # Escape double quotes in URL
    safe_url = url.replace('"', '""')
    safe_display = display.replace('"', '""')
    return f'=HYPERLINK("{safe_url}","{safe_display}")'


# ── Main exporter ──────────────────────────────────────────────────────────────

class ExcelExporter(BaseExporter):
    """Exports scraping results to an .xlsx file, one sheet per category."""

    extension = "xlsx"

    def _write(self, result: ScrapingResult, path: Path) -> None:
        wb = Workbook()
        # Remove the default sheet
        if "Sheet" in wb.sheetnames:
            del wb["Sheet"]

        # Group notes by category
        sorted_notes = sorted(result.notes, key=attrgetter("category", "subcategory"))
        groups = groupby(sorted_notes, key=attrgetter("category"))

        for category, notes_iter in groups:
            notes = list(notes_iter)
            sheet_name = _sanitize_sheet_name(category)
            ws = wb.create_sheet(title=sheet_name)
            self._write_sheet(ws, notes, category)

        # Summary sheet
        self._write_summary_sheet(wb, result)

        wb.save(path)

    def _write_sheet(self, ws, notes: list[ReleaseNote], category: str) -> None:
        """Write one category's notes to a worksheet."""
        columns = config.EXCEL_COLUMNS

        # ── Header row ────────────────────────────────────────────────────────
        header_fill = _header_fill()
        header_font = _header_font()
        border = _thin_border()

        for col_idx, (header, _, _) in enumerate(columns, start=1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=False)
            cell.border = border

        ws.row_dimensions[1].height = 20

        # Enable auto-filter on header row
        last_col_letter = get_column_letter(len(columns))
        ws.auto_filter.ref = f"A1:{last_col_letter}1"

        # Freeze top row
        ws.freeze_panes = "A2"

        # ── Data rows ─────────────────────────────────────────────────────────
        alt_fill = _alt_fill()
        normal_font = _normal_font()

        for row_idx, note in enumerate(notes, start=2):
            is_alt = (row_idx % 2 == 0)
            fill = alt_fill if is_alt else None

            for col_idx, (_, field_name, _) in enumerate(columns, start=1):
                value = getattr(note, field_name, "")

                if field_name == "url" and value:
                    cell = ws.cell(row=row_idx, column=col_idx)
                    cell.value = _hyperlink_formula(value)
                    cell.font = Font(color="0563C1", underline="single", size=10)
                else:
                    cell = ws.cell(
                        row=row_idx,
                        column=col_idx,
                        value=_safe_cell_value(str(value)),
                    )
                    cell.font = normal_font

                cell.alignment = Alignment(
                    vertical="top", wrap_text=(field_name == "description")
                )
                cell.border = border
                if fill:
                    cell.fill = fill

        # ── Column widths ─────────────────────────────────────────────────────
        self._auto_adjust_columns(ws, columns, notes)

    def _auto_adjust_columns(self, ws, columns, notes: list[ReleaseNote]) -> None:
        """Set column widths based on content and hints."""
        for col_idx, (header, field_name, hint_width) in enumerate(columns, start=1):
            col_letter = get_column_letter(col_idx)

            # Sample up to 50 rows for width estimation
            sample_values = [header]
            for note in notes[:50]:
                val = getattr(note, field_name, "")
                # For URLs, just use hint
                if field_name == "url":
                    continue
                if val:
                    # Take first 80 chars for width estimation
                    sample_values.append(str(val)[:80])

            if field_name == "url":
                width = hint_width
            else:
                max_len = max((len(str(v)) for v in sample_values), default=hint_width)
                # Account for wide (CJK) characters
                width = min(
                    max(hint_width, int(max_len * 0.9)),
                    config.EXCEL_MAX_COL_WIDTH,
                )

            ws.column_dimensions[col_letter].width = max(
                width, config.EXCEL_MIN_COL_WIDTH
            )

    def _write_summary_sheet(self, wb: Workbook, result: ScrapingResult) -> None:
        """Add a summary sheet as the first sheet."""
        ws = wb.create_sheet(title="サマリー", index=0)
        header_fill = _header_fill()
        header_font = _header_font()
        normal_font = _normal_font()
        border = _thin_border()

        # Title
        ws.merge_cells("A1:B1")
        title_cell = ws["A1"]
        title_cell.value = f"Salesforce {result.version} リリースノート"
        title_cell.font = header_font
        title_cell.fill = header_fill
        title_cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 28

        rows = [
            ("取得日時", result.fetched_at.strftime("%Y-%m-%d %H:%M:%S")),
            ("総件数", str(result.total_count)),
            ("エラー件数", str(result.error_count)),
        ]

        # Category breakdown
        cat_counts = Counter(n.category for n in result.notes)
        for cat, count in sorted(cat_counts.items()):
            rows.append((f"  {cat}", str(count)))

        for row_num, (key, value) in enumerate(rows, start=2):
            key_cell = ws.cell(row=row_num, column=1, value=key)
            val_cell = ws.cell(row=row_num, column=2, value=value)
            key_cell.font = normal_font
            val_cell.font = normal_font
            key_cell.border = border
            val_cell.border = border
            if row_num % 2 == 0:
                key_cell.fill = _alt_fill()
                val_cell.fill = _alt_fill()

        ws.column_dimensions["A"].width = 35
        ws.column_dimensions["B"].width = 30
