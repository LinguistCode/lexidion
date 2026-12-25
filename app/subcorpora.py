# SPDX-License-Identifier: GPL-3.0-or-later
"""Subcorpus definitions: validation and the documents they select.

A subcorpus is a set of documents, saved in <corpus>/subcorpora.json as a definition of one of
two kinds:

- text types (a rule on document metadata, as Sketch Engine's text type selection):
    filters  {attr: [values]}  the document's value is one of these ("" = no value);
    ranges   {attr: [lo, hi]}  number attributes, lo <= value <= hi (either end may be None);
    dates    {attr: [lo, hi]}  date attributes, "YYYY", "YYYY-MM" or "YYYY-MM-DD" (either end may
                               be None): the whole period of the document's date lies between the
                               start of lo's period and the end of hi's period.
  Conditions on different attributes are combined with *and*, the values of one attribute with
  *or*. A rule follows the corpus: after a rebuild, new documents that match it join it.

- a list of documents (ticked one by one, or the documents of a concordance):
    docs     [key, ...]        a document's key is its `file`; when several documents share a
                               `file` (chapters of a vertical file), {"file": f, "n": k} names the
                               k-th of them (1-based, in corpus order).
  A list is fixed: documents that disappear after a rebuild are counted as missing.

A document left out of the corpus on the Duplicates page is left out of every subcorpus.
"""
from __future__ import annotations

import datetime as _dt
import re
import uuid

import numpy as np

from . import schema as schema_mod

KINDS = ("text_types", "documents")
MAX_NAME = 120


_num = schema_mod._num


# ------------------------------------------------------------------ dates
def date_period(v):
    """'2001' -> (first, last) day ordinals of 2001; '2001-02' -> of February 2001; None if invalid."""
    p = schema_mod.parse_date(v)
    if p is None:
        return None
    y, mo, d = p
    if mo is None:
        return _dt.date(y, 1, 1).toordinal(), _dt.date(y, 12, 31).toordinal()
    if d is None:
        first = _dt.date(y, mo, 1)
        nxt = _dt.date(y + (mo == 12), mo % 12 + 1, 1) if y < 9999 or mo < 12 else None
        last = (nxt.toordinal() - 1) if nxt else _dt.date(9999, 12, 31).toordinal()
        return first.toordinal(), last
    o = _dt.date(y, mo, d).toordinal()
    return o, o


def _bound(v):
    """A bound as given by a client: None/'' -> None, 2001 or 2001.0 -> '2001', '2001-02' kept."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, bool):
        raise ValueError("Invalid bound")
    if isinstance(v, (int, float)):
        if float(v) != int(v):
            raise ValueError(f"Invalid date {v!r}: use YYYY, YYYY-MM or YYYY-MM-DD")
        v = f"{int(v):04d}"
    return str(v).strip()


# ------------------------------------------------------------------ document keys
def doc_keys(docs) -> list:
    """The key of each document (see the module docstring)."""
    count: dict[str, int] = {}
    for d in docs:
        f = str(d.get("file", ""))
        count[f] = count.get(f, 0) + 1
    seen: dict[str, int] = {}
    out = []
    for d in docs:
        f = str(d.get("file", ""))
        if count[f] == 1:
            out.append(f)
        else:
            seen[f] = seen.get(f, 0) + 1
            out.append({"file": f, "n": seen[f]})
    return out


def key_str(k) -> str:
    """A hashable form of a key."""
    return k if isinstance(k, str) else f"{k.get('file', '')}\x00{int(k.get('n', 0))}"


# ------------------------------------------------------------------ validation
def normalise(defn: dict, attrs: dict, keys: list) -> dict:
    """Check a definition sent by a client and return its stored form (without id and name).
    attrs: {name: attribute description from Corpus._analyse_doc_attrs}; keys: doc_keys(docs).
    defn may give the documents as `documents` (corpus positions, from the interface) or as
    `docs` (keys, as stored). Raises ValueError with a message for the user."""
    filters = defn.get("filters") or {}
    ranges = defn.get("ranges") or {}
    dates = defn.get("dates") or {}
    positions = defn.get("documents")
    listed = defn.get("docs")
    for what, v in (("filters", filters), ("ranges", ranges), ("dates", dates)):
        if not isinstance(v, dict):
            raise ValueError(f"`{what}` must be an object")
    out_f, out_r, out_d = {}, {}, {}
    for k, vals in filters.items():
        if k not in attrs:
            raise ValueError(f"Unknown document attribute {k!r}")
        if not isinstance(vals, (list, tuple)):
            raise ValueError(f"filters.{k} must be a list of values")
        vs = list(dict.fromkeys("" if v is None else str(v) for v in vals))
        if vs:
            out_f[k] = vs
    for k, pair in ranges.items():
        if k not in attrs:
            raise ValueError(f"Unknown document attribute {k!r}")
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError(f"ranges.{k} must be [from, to]")
        lo, hi = (None if x in (None, "") else _num(x) for x in pair)
        if any(x not in (None, "") and _num(x) is None for x in pair):
            raise ValueError(f"{attrs[k]['label']}: the bounds must be numbers")
        if lo is None and hi is None:
            continue
        if lo is not None and hi is not None and lo > hi:
            raise ValueError(f"{attrs[k]['label']}: 'from' ({lo:.15g}) is after 'to' ({hi:.15g})")
        out_r[k] = [lo, hi]
    for k, pair in dates.items():
        if k not in attrs:
            raise ValueError(f"Unknown document attribute {k!r}")
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError(f"dates.{k} must be [from, to]")
        lo, hi = (_bound(x) for x in pair)
        for x in (lo, hi):
            if x is not None and date_period(x) is None:
                raise ValueError(f"{attrs[k]['label']}: {x!r} is not a date (YYYY, YYYY-MM or YYYY-MM-DD)")
        if lo is None and hi is None:
            continue
        if lo is not None and hi is not None and date_period(lo)[0] > date_period(hi)[1]:
            raise ValueError(f"{attrs[k]['label']}: 'from' ({lo}) is after 'to' ({hi})")
        out_d[k] = [lo, hi]
    doc_list = None
    if positions is not None:
        if not isinstance(positions, (list, tuple)):
            raise ValueError("`documents` must be a list of document numbers")
        idx = set()
        for p in positions:
            if isinstance(p, bool) or not isinstance(p, int) or not 0 <= p < len(keys):
                raise ValueError(f"Unknown document number {p!r}")
            idx.add(p)
        doc_list = [keys[i] for i in sorted(idx)]
    elif listed is not None:
        if not isinstance(listed, (list, tuple)):
            raise ValueError("`docs` must be a list")
        seen, doc_list = set(), []
        for k in listed:
            if isinstance(k, dict):
                k = {"file": str(k.get("file", "")), "n": int(k.get("n", 0))}
            elif not isinstance(k, str):
                raise ValueError("`docs` must list file names")
            s = key_str(k)
            if s not in seen:
                seen.add(s)
                doc_list.append(k)
    if doc_list is not None:
        if out_f or out_r or out_d:
            raise ValueError("A subcorpus is either a selection of text types or a list of documents, not both")
        if not doc_list:
            raise ValueError("Tick at least one document")
        return {"kind": "documents", "docs": doc_list}
    if not (out_f or out_r or out_d):
        raise ValueError("Choose at least one value, range or date, or tick documents")
    return {"kind": "text_types", "filters": out_f, "ranges": out_r, "dates": out_d}


def kind_of(entry: dict) -> str:
    return "documents" if entry.get("docs") is not None else "text_types"


# ------------------------------------------------------------------ selection
def rule_mask(docs, entry: dict) -> np.ndarray:
    """Documents matching a text-type rule (exclusions not applied)."""
    n = len(docs)
    m = np.ones(n, bool)
    for k, vals in (entry.get("filters") or {}).items():
        vs = set(map(str, vals))
        m &= np.fromiter((str(d.get(k) if d.get(k) is not None else "") in vs for d in docs), bool, n)
    for k, (lo, hi) in (entry.get("ranges") or {}).items():
        nums = np.fromiter((_num(d.get(k)) if _num(d.get(k)) is not None else np.nan for d in docs), float, n)
        if lo not in (None, ""):
            m &= nums >= float(lo)
        if hi not in (None, ""):
            m &= nums <= float(hi)
    for k, (lo, hi) in (entry.get("dates") or {}).items():
        a = date_period(lo)[0] if lo not in (None, "") else None
        b = date_period(hi)[1] if hi not in (None, "") else None
        ok = np.zeros(n, bool)
        for i, d in enumerate(docs):
            p = date_period(d.get(k)) if d.get(k) not in (None, "") else None
            ok[i] = p is not None and (a is None or p[0] >= a) and (b is None or p[1] <= b)
        m &= ok
    return m


def list_mask(keys: list, entry: dict) -> tuple[np.ndarray, int]:
    """Documents of a list, and the number of listed documents no longer in the corpus."""
    pos = {key_str(k): i for i, k in enumerate(keys)}
    m = np.zeros(len(keys), bool)
    missing = 0
    for k in entry.get("docs") or []:
        i = pos.get(key_str(k))
        if i is None:
            missing += 1
        else:
            m[i] = True
    return m, missing


def new_id() -> str:
    return uuid.uuid4().hex[:8]


NAME_RX = re.compile(r"\s+")


def clean_name(name) -> str:
    name = NAME_RX.sub(" ", str(name or "")).strip()
    if not name:
        raise ValueError("A subcorpus needs a name")
    if len(name) > MAX_NAME:
        raise ValueError(f"The name is too long (at most {MAX_NAME} characters)")
    return name


def shorten(name: str, suffix: str = "") -> str:
    """The name with a suffix, cut with … to the longest name allowed."""
    room = MAX_NAME - len(suffix)
    return (name if len(name) <= room else name[:room - 1].rstrip() + "…") + suffix


def describe(entry: dict, labels: dict) -> str:
    """A one-line description of a definition for tables and CSV headers."""
    if kind_of(entry) == "documents":
        n = len(entry.get("docs") or [])
        return f"{n:,} document{'s' if n != 1 else ''} chosen one by one"
    parts = []
    for k, v in (entry.get("filters") or {}).items():
        parts.append(f"{labels.get(k, k)} ∈ {{{', '.join(x if x != '' else '(no value)' for x in v)}}}")
    for k, (lo, hi) in (entry.get("ranges") or {}).items():
        f = lambda x: "…" if x in (None, "") else f"{float(x):.15g}"
        parts.append(f"{f(lo)} ≤ {labels.get(k, k)} ≤ {f(hi)}")
    for k, (lo, hi) in (entry.get("dates") or {}).items():
        parts.append(f"{labels.get(k, k)} from {lo or '…'} to {hi or '…'}")
    return "; ".join(parts) or "every document"
