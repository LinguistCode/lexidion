# SPDX-License-Identifier: GPL-3.0-or-later
"""Excel workbooks (.xlsx, Office Open XML) for exports, written with openpyxl in write-only mode
(rows go to a temporary file as they come, so 200,000 concordance lines do not sit in memory as
cells).

Every text is written as text, never as a formula: a token such as "=" or "=)" or a context that
starts with "=", "+", "-" or "@" stays what it is (and an exported file cannot run a formula).
Characters that XML 1.0 forbids (control characters other than tab, line feed and carriage
return) become U+FFFD, and a text longer than Excel's 32,767 characters per cell is cut, ending
with "…"."""
from __future__ import annotations

import io
import math
import os
from copy import copy
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

MAX_CELL = 32767          # characters in a cell (Excel's limit)
MAX_ROWS = 1_048_576      # rows in a sheet, header included
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

BOLD = Font(bold=True)
ALIGN = {"right": Alignment(horizontal="right"), "center": Alignment(horizontal="center")}   # left: default


@dataclass
class Column:
    name: str
    width: float | None = None     # in characters; None = Excel's default
    align: str | None = None       # left | center | right
    bold: bool = False


@dataclass
class Sheet:
    title: str                     # at most 31 characters, none of []:*?/\
    columns: Sequence[Column]
    rows: Iterable[Sequence]
    freeze: str | None = "A2"      # first cell that scrolls (A2 = the header row stays)
    autofilter: bool = True
    wrap: Sequence[int] = field(default_factory=tuple)   # indexes of columns whose text wraps


def clean(s: str) -> str:
    s = ILLEGAL_CHARACTERS_RE.sub("�", s)
    return s if len(s) <= MAX_CELL else s[:MAX_CELL - 1] + "…"


def _cell(ws, v, style=None):
    """A cell for v, or v itself when nothing needs a cell (faster). Numbers stay numbers (NaN and
    infinities, which a sheet cannot hold, become text); everything else is text."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        v = "yes" if v else "no"
    if isinstance(v, (int, float)) and not (isinstance(v, float) and not math.isfinite(v)):
        if style is None:
            return v
        c = WriteOnlyCell(ws, value=v)
    else:
        s = clean(str(v))
        if style is None and s[0] not in "=#":
            return s
        c = WriteOnlyCell(ws, value=s)
        c.data_type = "s"          # "=..." would otherwise be stored as a formula, "#N/A" as an error
    if style is not None:
        c._style = copy(style)     # the template's style indexes (setting font/alignment per cell is slow)
    return c


def _style(ws, font, alignment):
    """The style of a cell with this font and alignment (None if both are the default)."""
    if font is None and alignment is None:
        return None
    c = WriteOnlyCell(ws)
    if font is not None:
        c.font = font
    if alignment is not None:
        c.alignment = alignment
    return c._style


def workbook(sheets: Sequence[Sheet]) -> bytes:
    """The .xlsx file of the sheets, in order. Raises ValueError if a sheet has more rows than
    Excel can open."""
    wb = Workbook(write_only=True)
    try:
        return _write(wb, sheets)
    except BaseException:
        for ws in wb.worksheets:        # finish the sheets' XML and delete their temporary files
            try:
                ws.close()
            except Exception:  # noqa: BLE001 (already closed, or never started)
                pass
            if getattr(ws, "_writer", None) is not None and os.path.exists(ws._writer.out):
                ws._writer.cleanup()
        raise


def _write(wb, sheets) -> bytes:
    for sh in sheets:
        ws = wb.create_sheet(sh.title[:31])
        cols = list(sh.columns)
        for i, col in enumerate(cols, 1):
            if col.width:
                ws.column_dimensions[get_column_letter(i)].width = col.width
        if sh.freeze:
            ws.freeze_panes = sh.freeze
        bold = _style(ws, BOLD, None)
        ws.append([_cell(ws, c.name, bold) for c in cols])
        wrap = set(sh.wrap)
        styles = [_style(ws, BOLD if c.bold else None,
                         Alignment(horizontal=c.align, vertical="top", wrap_text=True) if i in wrap
                         else ALIGN.get(c.align)) for i, c in enumerate(cols)]
        n = 1
        for row in sh.rows:
            n += 1
            if n > MAX_ROWS:
                raise ValueError(f"More than {MAX_ROWS - 1:,} rows: too many for one Excel sheet")
            ws.append([_cell(ws, v, styles[i]) if i < len(styles) else _cell(ws, v)
                       for i, v in enumerate(row)])
        if sh.autofilter and cols:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(n, 1)}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parameters_sheet(items: Iterable[tuple[str, object]], title: str = "Parameters") -> Sheet:
    """A two-column sheet: parameter, value."""
    return Sheet(title, [Column("Parameter", 30, bold=True), Column("Value", 100)], list(items),
                 freeze=None, autofilter=False, wrap=(1,))
