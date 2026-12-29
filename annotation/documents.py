# SPDX-License-Identifier: GPL-3.0-or-later
"""The text of a document file, as a list of paragraphs, for build_corpus.py.

Formats
  .txt          UTF-8, UTF-16 or Windows-1252 (see textio.py); one paragraph per non-empty line.
  .docx         Word: the paragraphs of the main text, tables included (one paragraph per cell
                paragraph), in document order. Headers, footers, footnotes, comments and deleted
                text (tracked changes) are left out; a line break inside a paragraph starts a new one.
  .pptx         PowerPoint: the text of each slide's shapes, slide by slide, in the presentation's
                order; one paragraph per text paragraph. Speaker notes are left out.
  .xlsx         Excel: every cell holding text (not numbers, dates or formulas' numeric results),
                sheet by sheet in the workbook's order, row by row; one paragraph per cell.
  .pdf          the text layer of each page (pypdf, layout mode), in page order. A paragraph ends
                where the vertical gap between two lines is larger than the line spacing; the
                lines of a paragraph are joined with a space. Running headers and footers, page
                numbers and footnotes are part of the text layer and are kept; scanned pages without
                a text layer give no text (no OCR); end-of-line hyphenation is left as it is.
  .html, .htm   a saved web page: its text, without scripts, styles, navigation, headers and
                footers (see annotation/web.py); the <main> or <article> element when there is one.

The Office formats are read from their XML (ECMA-376), without any other library.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

from .textio import LABELS, decode

SUFFIXES = (".txt", ".docx", ".pptx", ".xlsx", ".pdf", ".html", ".htm")

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
PR = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_SPACES = re.compile(r"[ \t  -​  　]+")


def document_files(folder: Path) -> list[Path]:
    """The documents in a folder and its sub-folders, sorted (Office's ~$ lock files left out)."""
    return sorted(p for p in Path(folder).rglob("*")
                  if p.is_file() and p.suffix.lower() in SUFFIXES and not p.name.startswith("~$"))


def paragraphs(path: Path, encodings: dict | None = None) -> list[str]:
    """The non-empty paragraphs of a document. A .txt file gives its non-empty lines, stripped and
    otherwise unchanged (as before other formats were read: an index of .txt files must not change);
    the other formats have whitespace runs collapsed to one space and soft hyphens removed.
    encodings: receives {path: encoding} for a text file or web page not read as UTF-8 (annotation/textio.py)."""
    ext = Path(path).suffix.lower()
    if ext == ".txt":
        text, enc = decode(Path(path).read_bytes())
        if enc != "utf-8" and encodings is not None:
            encodings[str(path)] = enc
        return [ln.strip() for ln in text.splitlines() if ln.strip()]
    if ext == ".docx":
        raw = _docx(path)
    elif ext == ".pptx":
        raw = _pptx(path)
    elif ext == ".xlsx":
        raw = _xlsx(path)
    elif ext == ".pdf":
        raw = _pdf(path)
    elif ext in (".html", ".htm"):
        from .web import html_text
        page = html_text(Path(path).read_bytes())
        raw = page["paragraphs"]
        if page["guessed"] and encodings is not None:
            encodings[str(path)] = page["guessed"]
    else:
        raise ValueError(f"Unsupported file type: {path}")
    return [p for p in (clean(x) for x in raw) if p]


def clean(s: str) -> str:
    return _SPACES.sub(" ", s.replace("­", "")).strip()


# --------------------------------------------------------------------------- Office files
def _xml(zf: zipfile.ZipFile, name: str):
    return ET.fromstring(zf.read(name))


def _rels(zf: zipfile.ZipFile, part: str) -> dict:
    """Relationship id -> target part (a path inside the package) for one part."""
    p = PurePosixPath(part)
    rels = p.parent / "_rels" / (p.name + ".rels")
    if str(rels) not in zf.namelist():
        return {}
    out = {}
    for r in _xml(zf, str(rels)).iter(PR + "Relationship"):
        t = r.get("Target", "")
        if r.get("TargetMode") == "External":
            continue
        target = PurePosixPath(t.lstrip("/")) if t.startswith("/") else p.parent / t
        parts = []
        for x in target.parts:           # resolve ../
            if x == "..":
                parts and parts.pop()
            elif x != ".":
                parts.append(x)
        out[r.get("Id")] = "/".join(parts)
    return out


MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_SKIP = {W + "del", W + "moveFrom", MC_FALLBACK}   # deleted text; the fallback copy of a drawing


def _docx_block(e, out: list):
    """The paragraphs inside e (the body, a table cell, a text box), in document order."""
    for ch in e:
        if ch.tag == W + "p":
            lines, boxes = [""], []
            _docx_runs(ch, lines, boxes)
            out += lines
            for box in boxes:                      # text boxes anchored in the paragraph: after it
                _docx_block(box, out)
        elif ch.tag not in _SKIP:
            _docx_block(ch, out)


def _docx_runs(e, lines: list, boxes: list):
    for ch in e:
        tag = ch.tag
        if tag == W + "t":
            lines[-1] += ch.text or ""
        elif tag == W + "tab":
            lines[-1] += " "
        elif tag in (W + "br", W + "cr"):
            if ch.get(W + "type") in (None, "textWrapping"):
                lines.append("")
        elif tag == W + "noBreakHyphen":
            lines[-1] += "-"
        elif tag == W + "txbxContent":
            boxes.append(ch)
        elif tag not in _SKIP:
            _docx_runs(ch, lines, boxes)


def _docx(path) -> list[str]:
    with zipfile.ZipFile(path) as zf:
        body = _xml(zf, "word/document.xml").find(W + "body")
        out: list[str] = []
        if body is not None:
            _docx_block(body, out)
        return out


def _slide_order(zf) -> list[str]:
    pres = "ppt/presentation.xml"
    rels = _rels(zf, pres)
    ids = _xml(zf, pres).find(P + "sldIdLst")
    if ids is None:
        return []
    return [rels[s.get(R + "id")] for s in ids.findall(P + "sldId") if s.get(R + "id") in rels]


def _pptx(path) -> list[str]:
    out = []
    with zipfile.ZipFile(path) as zf:
        for slide in _slide_order(zf):
            root = _xml(zf, slide)
            for alt in root.iter(MC + "AlternateContent"):      # the same shape twice, for older versions
                for old in alt.findall(MC + "Fallback") if alt.find(MC + "Choice") is not None else []:
                    alt.remove(old)
            for p in root.iter(A + "p"):
                lines, cur = [], []
                for e in p:
                    if e.tag in (A + "r", A + "fld"):
                        t = e.find(A + "t")
                        cur.append(t.text or "" if t is not None else "")
                    elif e.tag == A + "br":
                        lines.append("".join(cur))
                        cur = []
                lines.append("".join(cur))
                out += lines
    return out


def _xlsx(path) -> list[str]:
    out = []
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in _xml(zf, "xl/sharedStrings.xml").findall(S + "si"):
                shared.append("".join(t.text or "" for t in si.iter(S + "t")
                                      if not _in_phonetic(si, t)))
        book = "xl/workbook.xml"
        rels = _rels(zf, book)
        sheets = _xml(zf, book).find(S + "sheets")
        for sh in (sheets.findall(S + "sheet") if sheets is not None else []):
            part = rels.get(sh.get(R + "id"))
            if not part or part not in names:
                continue
            for c in _xml(zf, part).iter(S + "c"):
                t = c.get("t")
                if t == "s":
                    v = c.find(S + "v")
                    if v is not None and v.text is not None and v.text.strip().isdigit() and int(v.text) < len(shared):
                        out += shared[int(v.text)].splitlines()
                elif t == "inlineStr":
                    out += "".join(x.text or "" for x in c.iter(S + "t")).splitlines()
                elif t == "str":                 # a formula whose result is text
                    v = c.find(S + "v")
                    if v is not None and v.text:
                        out += v.text.splitlines()
    return out


def _in_phonetic(si, t) -> bool:
    """Japanese phonetic guides (<rPh>) are not part of the cell's text."""
    for rph in si.findall(S + "rPh"):
        if any(x is t for x in rph.iter(S + "t")):
            return True
    return False


# --------------------------------------------------------------------------- PDF
def _pdf(path) -> list[str]:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError("Reading PDF files needs the pypdf package (pip install pypdf)") from None
    out = []
    reader = PdfReader(str(path))
    for page in reader.pages:
        try:        # layout mode: a vertical gap between two blocks of text is an empty line
            text = page.extract_text(extraction_mode="layout") or ""
        except Exception:  # noqa: BLE001 - pypdf's layout mode fails on some pages
            text = page.extract_text() or ""
        para = []
        for line in text.splitlines():
            if line.strip():
                para.append(line.strip())
            elif para:
                out.append(" ".join(para))
                para = []
        if para:
            out.append(" ".join(para))
    return out


# ------------------------------------------------------------------------------------ tables
# A table of documents (CSV or TSV): one row per document, one column holding the text, the
# other columns holding the document's metadata. build_corpus.py --table writes each text to a
# .txt file and the other columns to a metadata table, then builds the corpus from them.
TABLE_SUFFIXES = (".csv", ".tsv", ".tab", ".txt")
TEXT_NAMES = ("text", "texte", "content", "contenu", "body")
ID_NAMES = ("file", "filename", "id", "doc", "doc_id", "document")
DELIMITERS = ("\t", ";", ",")
_WINDOWS_DEVICES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}


def _sniff(text: str) -> str:
    """The delimiter among tab, ; and , that splits the first rows into the same number of fields
    as the header, with the most fields (quotes and line breaks inside quoted cells respected)."""
    import csv
    import io
    sample = text[:256_000]
    best, key = None, None
    for d in DELIMITERS:
        rows = []
        reader = csv.reader(io.StringIO(sample, newline=""), delimiter=d)
        try:
            for row in reader:
                rows.append(row)
                if len(rows) > 51:
                    break
        except csv.Error:
            continue
        if len(rows) > 2 and len(sample) < len(text):
            rows = rows[:-1]                       # the last row may be cut by the sample
        if not rows or len(rows[0]) < 2:
            continue
        body = [r for r in rows[1:] if any(c.strip() for c in r)]
        same = sum(len(r) == len(rows[0]) for r in body) / len(body) if body else 1.0
        k = (same, len(rows[0]))
        if key is None or k > key:
            best, key = d, k
    if best is None:
        raise ValueError("The table has a single column: the first row must name the columns, "
                         "separated by tabs, semicolons or commas")
    return best


def _parse_table(path: Path) -> dict:
    import csv
    import io
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"File not found: {path}")
    text, encoding = decode(path.read_bytes())
    if not text.strip():
        raise ValueError(f"{path.name} is empty")
    delimiter = "\t" if path.suffix.lower() in (".tsv", ".tab") else _sniff(text)
    csv.field_size_limit(2**31 - 1)                # a cell can hold a whole book
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    header = next(reader, None)
    if not header:
        raise ValueError(f"{path.name} is empty")
    columns, seen = [], {}
    for i, h in enumerate(header, 1):
        h = h.strip() or f"column {i}"
        seen[h.lower()] = seen.get(h.lower(), 0) + 1
        columns.append(h if seen[h.lower()] == 1 else f"{h} ({seen[h.lower()]})")
    rows, numbers, empty = [], [], 0
    try:
        for k, row in enumerate(reader, 2):      # row numbers as in a spreadsheet: the header is row 1
            if not any(c.strip() for c in row):
                empty += 1
                continue
            if len(row) > len(columns):
                if any(c.strip() for c in row[len(columns):]):
                    raise ValueError(f"{path.name}, line {reader.line_num}: {len(row)} cells for {len(columns)} "
                                     "columns (a cell holding the delimiter must be in double quotes)")
                row = row[:len(columns)]
            rows.append(row + [""] * (len(columns) - len(row)))
            numbers.append(k)
    except csv.Error as ex:
        raise ValueError(f"{path.name}, line {reader.line_num}: {ex}") from None
    return {"columns": columns, "rows": rows, "numbers": numbers, "empty_rows": empty, "encoding": encoding, "delimiter": delimiter}


def _guess_columns(columns: list[str], rows: list[list[str]]) -> tuple[str, str | None]:
    low = [c.lower() for c in columns]
    text = next((columns[low.index(n)] for n in TEXT_NAMES if n in low), None)
    if text is None:      # the column with the longest cells on average
        means = [sum(len(r[j]) for r in rows) / max(1, len(rows)) for j in range(len(columns))]
        text = columns[max(range(len(columns)), key=lambda j: means[j])]
    ident = None
    for n in ID_NAMES:
        if n in low and columns[low.index(n)] != text:
            j = low.index(n)
            vals = [r[j].strip().lower() for r in rows]
            if all(vals) and len(set(vals)) == len(vals):
                ident = columns[j]
                break
    return text, ident


def inspect_table(path: Path) -> dict:
    """The columns of a table of documents, its number of rows, and the columns likely to hold
    the text and the documents' names."""
    t = _parse_table(path)
    text, ident = _guess_columns(t["columns"], t["rows"])
    j = t["columns"].index(text)
    return {"columns": t["columns"], "rows": len(t["rows"]), "empty_rows": t["empty_rows"],
            "encoding": LABELS[t["encoding"]], "delimiter": {"\t": "tab", ";": "semicolon", ",": "comma"}[t["delimiter"]],
            "text_column": text, "id_column": ident,
            "empty_texts": sum(1 for r in t["rows"] if not r[j].strip())}


def doc_name(value: str) -> str:
    """A document name usable as a file name on Windows, macOS and Linux."""
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", value).strip().rstrip(". ")[:120].rstrip(". ")
    if not s or s.split(".")[0].lower() in _WINDOWS_DEVICES:
        s = "_" + s
    return s


def read_table(path: Path, text_column: str | None = None, id_column: str | None = None) -> dict:
    """The documents of a table: {"columns", "text_column", "id_column", "encoding", "delimiter",
    "docs": [{"name", "row", "paragraphs", "meta"}], "skipped": [rows without text]}.

    - text_column: default the column named text (or texte, content, contenu, body; case
      ignored), else the column with the longest cells on average. Its paragraphs are its
      non-empty lines, stripped, as for a .txt file.
    - id_column: the documents' names; default a column named file, filename, id, doc, doc_id or
      document whose values are all present and distinct, else the row numbers (row0002 for the
      first row under the header, as in a spreadsheet). Names are made safe as file names
      (doc_name) and distinct (a repeated name gets " (2)", " (3)" ...).
    - meta: every other column, the name column included, values stripped; empty cells are left
      out. A column named file that is not the name column is renamed "file (table)", since file
      is the document's file name.
    Rows whose text is empty are skipped (their row numbers are in "skipped")."""
    t = _parse_table(path)
    cols, rows = t["columns"], t["rows"]
    guess_text, guess_id = _guess_columns(cols, rows)
    for c in (text_column, id_column):
        if c and c not in cols:
            raise ValueError(f"No column named {c!r} in {Path(path).name} (columns: {', '.join(cols)})")
    text_column = text_column or guess_text
    id_column = id_column if id_column is not None else (guess_id if text_column != guess_id else None)
    if id_column == text_column:
        raise ValueError("The text and the documents' names must come from different columns")
    jt = cols.index(text_column)
    ji = cols.index(id_column) if id_column else None
    width = max(4, len(str(t["numbers"][-1] if rows else 0)))
    docs, skipped, used = [], [], {}
    for k, r in zip(t["numbers"], rows):
        paras = [ln.strip() for ln in r[jt].splitlines() if ln.strip()]
        if not paras:
            skipped.append(k)
            continue
        base = doc_name(r[ji]) if ji is not None and r[ji].strip() else f"row{k:0{width}d}"
        if base.lower().endswith(".txt"):
            base = base[:-4]
        name, n = base, 1
        while name.lower() in used:
            n += 1
            name = f"{base} ({n})"
        used[name.lower()] = True
        meta = {}
        for j, c in enumerate(cols):
            if j == jt or not r[j].strip():
                continue
            if c.lower() == "file":
                if j == ji:
                    continue                    # the same as the document's file name
                c = "file (table)"
            meta[c] = r[j].strip()
        docs.append({"name": name, "row": k, "paragraphs": paras, "meta": meta})
    if not docs:
        raise ValueError(f"No row of {Path(path).name} has text in the column {text_column!r}")
    return {"columns": cols, "text_column": text_column, "id_column": id_column, "encoding": t["encoding"],
            "delimiter": t["delimiter"], "docs": docs, "skipped": skipped}
