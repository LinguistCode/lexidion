# SPDX-License-Identifier: GPL-3.0-or-later
"""The encoding of text files, and the separator of metadata tables.

Order of the tests: byte-order mark (UTF-8, UTF-16, UTF-32); UTF-16 without a mark (one byte in two is
zero, as in Western European text); valid UTF-8; else Windows-1252, the encoding of older Windows
programs in Western Europe. Windows-1252 accepts almost any bytes, so it is a guess: it is reported (see
build_corpus.py), never silent. A file that is mostly valid UTF-8 with a few bad bytes stays UTF-8,
with those bytes shown as �."""
from __future__ import annotations

import codecs
import csv
import io
import re

BOMS = ((codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF32_LE, "utf-32"), (codecs.BOM_UTF32_BE, "utf-32"),
        (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16"))     # UTF-32 LE starts like UTF-16 LE
DAMAGED = "utf-8, damaged"
LABELS = {"utf-8": "UTF-8", "utf-16": "UTF-16", "utf-16-le": "UTF-16", "utf-16-be": "UTF-16", "utf-32": "UTF-32",
          "cp1252": "Windows-1252", DAMAGED: "UTF-8 with invalid bytes (shown as �)"}
MOSTLY = re.compile(r"[^\x00-\x7f�]")


def encoding_of(raw: bytes) -> str:
    """A key of LABELS."""
    for bom, enc in BOMS:
        if raw.startswith(bom):
            return enc
    head = raw[:4096]
    if len(head) >= 4:
        even, odd = head[::2].count(0) / len(head[::2]), head[1::2].count(0) / len(head[1::2])
        if odd > 0.4 and even < 0.1:
            return "utf-16-le"
        if even > 0.4 and odd < 0.1:
            return "utf-16-be"
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="replace")
        return DAMAGED if len(MOSTLY.findall(text)) > text.count("�") else "cp1252"


def codec(encoding: str) -> str:
    """The Python codec for a key of LABELS."""
    return "utf-8-sig" if encoding in ("utf-8", DAMAGED) else encoding


def decode(raw: bytes) -> tuple[str, str]:
    """(text, key of LABELS)."""
    enc = encoding_of(raw)
    return raw.decode(codec(enc), errors="replace"), enc


def file_encoding(path, chunk: int = 1 << 24) -> str:
    """encoding_of for a large file, without holding it in memory: decided on the first part that is
    not valid UTF-8."""
    dec = codecs.getincrementaldecoder("utf-8")()
    first = True
    with open(path, "rb") as f:
        while part := f.read(chunk):
            if first and (enc := encoding_of(part[:4096])) in ("utf-16", "utf-32", "utf-16-le", "utf-16-be"):
                return enc
            first = False
            try:
                dec.decode(part)
            except UnicodeDecodeError:
                return encoding_of(part)
    return "utf-8"


def read_metadata_rows(path) -> dict:
    """A metadata table: {"columns", "rows", "encoding", "delimiter"}. The separator is the one (comma,
    semicolon, tab) that gives a column named `file`, else the most columns."""
    with open(path, "rb") as f:
        text, enc = decode(f.read())
    best = None
    for d in (",", ";", "\t"):
        header = [h.strip() for h in next(csv.reader(io.StringIO(text, newline=""), delimiter=d), [])]
        k = ("file" in header, len(header))
        if best is None or k > best[0]:
            best = (k, d, header)
    _, delimiter, header = best
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    next(reader, None)
    return {"columns": header, "rows": [r for r in reader if any(c.strip() for c in r)], "encoding": enc, "delimiter": delimiter}
