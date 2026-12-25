# SPDX-License-Identifier: GPL-3.0-or-later
"""Document metadata for imported corpora: file-name dates, folder levels and a CSV.

Same rules as build_corpus.py (kept separate so that the two scripts evolve independently):
a date in the file name gives `date` (YYYY-MM-DD) and `year`, sub-folder levels are named with
--folder-attr, and a CSV with a `file` column adds or overrides attributes.

File-name dates: years 1000-2099, not glued to a preceding letter or digit (so `ch2003` is not a
year), optionally followed by month and day (1862-04-03, 1862_04_03, 18620403); the date must
exist in the calendar. `filename_dates=False` (--no-filename-dates) turns this off.
A `date` (from the CSV or the vertical file) in the form YYYY, YYYY-MM or YYYY-MM-DD sets `year`.

A CSV row applies to a document when its `file` value equals the document's path, file name or
file name without extension (tried in this order; a value with a folder is only compared with the
path), after Unicode NFC normalisation of both sides (a name typed with a
precomposed "ï" matches a file name stored with "i" + combining diaeresis, as macOS writes it).
No other tolerance (case, apostrophes...): match_report() lists the documents left without a row
and the rows that match no document, and build_corpus.py / import_vertical.py print them and keep
them in meta.json (`metadata_table`), shown in Corpus info.
"""
from __future__ import annotations

import datetime
import re
import sys
import unicodedata
from pathlib import PurePosixPath

from .textio import read_metadata_rows

DATE_RE = re.compile(r"(?<![^\W_])(1\d{3}|20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")
YEAR_RE = re.compile(r"(?<![^\W_])(1\d{3}|20\d{2})(?!\d)")
DATE_VALUE_RE = re.compile(r"^(\d{4})(?:-(0[1-9]|1[0-2])(?:-(\d{2}))?)?$")


def _valid(y, m, d) -> bool:
    try:
        datetime.date(int(y), int(m), int(d))
        return True
    except ValueError:
        return False


def filename_date(stem: str):
    """(date, None) or (None, year) or (None, None) for a file name without extension."""
    for m in DATE_RE.finditer(stem):
        if _valid(*m.groups()):
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}", None
    y = YEAR_RE.search(stem)
    return None, (y.group(1) if y else None)


def year_of_date(v):
    """The year of a YYYY, YYYY-MM or YYYY-MM-DD value, else None."""
    m = DATE_VALUE_RE.match(str(v).strip())
    if not m:
        return None
    if m.group(3) and not _valid(m.group(1), m.group(2), m.group(3)):
        return None
    return m.group(1)


class MetadataTable(dict):
    """{name variant (NFC): the row's attributes}, plus the table's name and its rows in order
    as (file value, attributes), the same dict objects as the values."""
    def __init__(self, name: str = ""):
        super().__init__()
        self.name = name
        self.rows: list[tuple[str, dict]] = []


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


# only these are extensions: "1.5" and "St. Ives" are names
EXTENSIONS = {".txt", ".text", ".md", ".vert", ".vrt", ".vertical", ".xml", ".htm", ".html", ".doc", ".docx",
              ".odt", ".rtf", ".pdf", ".ppt", ".pptx", ".xls", ".xlsx", ".csv", ".tsv", ".epub", ".json"}


def _key(file: str) -> str:
    return _nfc(file.strip()).replace("\\", "/")


def _no_ext(key: str) -> str:
    p = PurePosixPath(key)
    return key[:-len(p.suffix)] if p.suffix.lower() in EXTENSIONS else key


def name_variants(file: str) -> list[str]:
    """The names a document is looked up by, most precise first: path, path without extension, file
    name, file name without extension (NFC)."""
    key = _key(file)
    name = PurePosixPath(key).name
    return list(dict.fromkeys((key, _no_ext(key), name, _no_ext(name))))


def load_metadata_csv(path) -> MetadataTable:
    """A CSV as Excel or a script writes it: comma, semicolon or tab; UTF-8, UTF-16 or Windows-1252."""
    t = read_metadata_rows(path)
    if "file" not in t["columns"]:
        sys.exit(f"{path}: the CSV needs a header row with a `file` column")
    rows = [dict(zip(t["columns"], r)) for r in t["rows"]]
    if not rows:
        sys.exit(f"{path}: the CSV has a header but no row")
    out = MetadataTable(PurePosixPath(str(path).replace("\\", "/")).name)
    for r in rows:
        key = (r.pop("file") or "").strip()
        clean = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        out.rows.append((key, clean))
        out[_key(key)] = clean
    for key, clean in out.rows:            # x.txt in the table, document x (vertical files): only if no row is x
        out.setdefault(_no_ext(_key(key)), clean)
    return out


def row_for(file: str, csv_meta: dict):
    """The CSV row (attributes) for a document's `file`, or None."""
    for key in name_variants(file):
        if key in csv_meta:
            return csv_meta[key]
    return None


def match_report(docs_meta: list[dict], csv_meta: MetadataTable) -> dict:
    """For meta.json: the documents with no row in the table and the rows that match no document
    (by their `file` value, in table order)."""
    used = set()
    missing = []
    for d in docs_meta:
        row = row_for(d["file"], csv_meta)
        if row is None:
            missing.append(d["file"])
        else:
            used.add(id(row))
    unused = [key for key, row in csv_meta.rows if id(row) not in used]
    return {"name": csv_meta.name, "rows": len(csv_meta.rows), "documents_without_row": missing,
            "rows_without_document": unused}


def print_match_report(rep: dict, limit: int = 20):
    """Warnings naming the unmatched documents and rows (the first `limit` of each)."""
    def names(xs):
        return ", ".join(xs[:limit]) + (f" ... (+{len(xs) - limit:,})" if len(xs) > limit else "")
    if rep["documents_without_row"]:
        n = len(rep["documents_without_row"])
        print(f"warning: {n:,} document(s) have no row in {rep['name']}: {names(rep['documents_without_row'])}",
              file=sys.stderr)
    if rep["rows_without_document"]:
        n = len(rep["rows_without_document"])
        print(f"warning: {n:,} row(s) of {rep['name']} match no document: {names(rep['rows_without_document'])}",
              file=sys.stderr)


def enrich(meta: dict, folder_attr: str | None, csv_meta: dict, filename_dates: bool = True) -> dict:
    """meta must hold `file` (a path with / separators). Returns meta with date/year,
    folder attributes and CSV columns added."""
    p = PurePosixPath(meta["file"].replace("\\", "/"))
    if folder_attr:
        names = [n.strip() for n in folder_attr.split(",") if n.strip()]
        for name, part in zip(names, p.parts[:-1]):
            meta.setdefault(name, part)
    if "date" not in meta and filename_dates:
        date, year = filename_date(p.stem)
        if date:
            meta["date"] = date
        elif year and "year" not in meta:
            meta["year"] = year
    row = row_for(meta["file"], csv_meta)
    if row is not None:
        meta.update({k: v for k, v in row.items() if v != ""})
    if meta.get("date") and year_of_date(meta["date"]):
        meta["year"] = year_of_date(meta["date"])
    return meta
