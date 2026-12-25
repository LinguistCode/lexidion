# SPDX-License-Identifier: GPL-3.0-or-later
"""Imported frequency lists (.csv, .tsv, .txt), used as a reference by Keywords.

One item per line, tab-separated if the line has a tab, else comma-separated ("..." protects a comma).
With a header line that names a frequency column (freq, frequency, count...), the frequency is read there
and the item in the column named item, word, lemma...; without one, the item is the first column and the
frequency the last one that holds a number. A line `#total <tab> n` gives the size of the reference corpus
(default: the sum of the frequencies)."""
from __future__ import annotations

import csv
import math
import re

FREQ_NAMES = {"freq", "freq.", "frequency", "raw frequency", "absolute frequency", "raw freq", "count", "occurrences"}
ITEM_NAMES = {"item", "word", "lemma", "term", "type", "form", "token", "word form"}
TOTAL_NAMES = ("#total", "total:", "#size")
THOUSANDS = re.compile(r"\d{1,3}(,\d{3})+(\.\d+)?")


def decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _count(s: str):
    """A frequency: 1234, 1 234, 1,234 (not negative), else None."""
    s = re.sub(r"[\s'’]", "", s)
    if THOUSANDS.fullmatch(s):
        s = s.replace(",", "")
    try:
        x = float(s)
    except ValueError:
        return None
    return int(x) if math.isfinite(x) and x >= 0 else None


def parse(raw: bytes) -> dict:
    """{"items": [(item, frequency)], "total": declared size or None, "skipped": lines without a
    frequency (header and comments not counted)}."""
    items, total, skipped = [], None, 0
    item_col, freq_col = 0, None
    seen = False                          # a line that is not a comment was read (the header is the first one)
    for line in decode(raw).splitlines():
        if not line.strip():
            continue
        if "\t" in line:
            parts = [p.strip().strip('"') for p in line.split("\t")]
        else:
            parts = [p.strip() for p in next(csv.reader([line], skipinitialspace=True))]
        if parts[0].lower() in TOTAL_NAMES and len(parts) > 1:
            total = _count(",".join(p for p in parts[1:] if p))
            continue
        low = [p.lower() for p in parts]
        if not seen and any(p in FREQ_NAMES for p in low[1:] or low):
            freq_col = next(i for i, p in enumerate(low) if p in FREQ_NAMES)
            item_col = next((i for i, p in enumerate(low) if p in ITEM_NAMES), 0 if freq_col else 1)
            seen = True
            continue
        if freq_col is not None:
            freq = _count(parts[freq_col]) if freq_col < len(parts) else None
        else:
            freq = next((f for p in reversed(parts[1:]) if (f := _count(p)) is not None), None)
        item = parts[item_col] if item_col < len(parts) else ""
        if freq is None or not item:
            skipped += not line.startswith("#") and seen
            seen = seen or not line.startswith("#")
            continue
        seen = True
        items.append((item, freq))
    return {"items": items, "total": total, "skipped": skipped}
