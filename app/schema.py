# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-corpus metadata schema: what each document attribute is, how it is labelled, which
attributes are the defaults for grouping and time, and how documents are nested.

The schema is inferred from the documents' metadata (docs.json) when the corpus is loaded.
Choices made by the user are saved in <corpus>/schema.json, next to subcorpora.json, and
override the inferred values attribute by attribute; an index rebuild keeps them as long as
the attributes still exist. Without schema.json a corpus behaves as it did before schemas.

Attribute types
  category  discrete labels (author, genre): groups, subcorpora, colour bands
  number    numeric values (age, word count): numeric order, can serve as an axis
  date      YYYY, YYYY-MM or YYYY-MM-DD (any year 0001-9999, proleptic Gregorian calendar):
            time axis; its precision is that of its least precise value
  text      free text or identifiers (title, id): shown, never used to group

Hierarchy (`levels`): attributes whose values contain documents, outermost first, e.g.
["author", "work"] when documents are chapters. Text-level tests then take as unit of
observation the outermost level nested in the groups being compared (see Corpus._cluster_codes).
"""
from __future__ import annotations

import datetime as _dt
import json
import math
import re
from pathlib import Path

from .jsonfile import read_json

TYPES = ("category", "number", "date", "text")
PRECISIONS = ("year", "month", "day")
MAX_CATEGORY_VALUES = 300          # above this, an attribute cannot be used to group documents
DATE_VALUE_RE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
SCHEMA_FILE = "schema.json"
ID_NAME_RE = re.compile(r"(^|[._ -])id$", re.I)


def parse_date(v):
    """'1862' -> (1862, None, None); '1862-04' -> (1862, 4, None); '1862-04-03' -> (1862, 4, 3).
    None when the value is not a valid date in one of these forms."""
    m = DATE_VALUE_RE.match(str(v).strip()) if v is not None else None
    if not m:
        return None
    y = int(m.group(1))
    mo = int(m.group(2)) if m.group(2) else None
    d = int(m.group(3)) if m.group(3) else None
    if y < 1:
        return None
    if mo is not None and not 1 <= mo <= 12:
        return None
    if d is not None:
        try:
            _dt.date(y, mo, d)
        except ValueError:
            return None
    return y, mo, d


def precision_of(parsed) -> str:
    return "year" if parsed[1] is None else ("month" if parsed[2] is None else "day")


def date_number(parsed) -> float:
    """Exact time as a fraction of years (year + elapsed fraction), for correlations and plots.
    A year-only date is placed at mid-year, a month-only date at mid-month."""
    y, mo, d = parsed
    if mo is None:
        return y + 0.5
    if d is None:
        return y + (mo - 1) / 12 + 1 / 24
    return y + (mo - 1) / 12 + (d - 1) / 365


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None      # "nan" and "inf" are not numbers here


def _present(docs, k):
    return [d.get(k) for d in docs if d.get(k) not in (None, "")]


def infer_type(name: str, present: list) -> str:
    """Guess an attribute's type from its values (the user can change it)."""
    if not present:
        return "text"
    if ID_NAME_RE.search(name) and all(str(v).strip().isdigit() for v in present):
        return "text"             # document numbers, not years or quantities
    if all(parse_date(v) is not None for v in present):
        return "date"
    if all(_num(v) is not None for v in present):
        return "number"
    n_distinct = len(set(map(str, present)))
    if n_distinct > MAX_CATEGORY_VALUES:
        return "text"
    return "category"


def attribute_names(docs) -> list[str]:
    keys = []
    seen = set()
    for d in docs:
        for k in d:
            if k != "file" and k not in seen:
                seen.add(k)
                keys.append(k)
    return keys


def infer(docs) -> dict:
    names = attribute_names(docs)
    attrs = {}
    for k in names:
        attrs[k] = {"label": k, "type": infer_type(k, _present(docs, k))}
    return {"version": 1, "attributes": attrs, "levels": [], "default_group": None, "default_time": None,
            "kwic": None}


def load_saved(corpus_dir: Path | None, problems: list | None = None) -> dict:
    if corpus_dir is None:
        return {}
    data, problem = read_json(Path(corpus_dir) / SCHEMA_FILE)
    if problem and problems is not None:
        problems.append(problem)
    return data or {}


def validate(saved: dict, names: list[str]) -> dict:
    """Check a user schema against the corpus's attributes. Returns the cleaned schema
    (unknown keys dropped); raises ValueError on an invalid value."""
    if not isinstance(saved, dict):
        raise ValueError("The schema must be a JSON object")
    out = {}
    attrs = saved.get("attributes") or {}
    if not isinstance(attrs, dict):
        raise ValueError("`attributes` must be an object")
    clean = {}
    for k, v in attrs.items():
        if k not in names:
            continue          # attribute gone after a rebuild: ignored
        if not isinstance(v, dict):
            raise ValueError(f"attributes.{k} must be an object")
        c = {}
        if "label" in v and v["label"] is not None:
            if not isinstance(v["label"], str) or not v["label"].strip():
                raise ValueError(f"attributes.{k}.label must be a non-empty string")
            c["label"] = v["label"].strip()[:80]
        if "type" in v and v["type"] is not None:
            if v["type"] not in TYPES:
                raise ValueError(f"attributes.{k}.type must be one of {', '.join(TYPES)}")
            c["type"] = v["type"]
        if "bin_origin" in v and v["bin_origin"] is not None:
            if _num(v["bin_origin"]) is None:
                raise ValueError(f"attributes.{k}.bin_origin must be a number")
            c["bin_origin"] = _num(v["bin_origin"])
        if c:
            clean[k] = c
    out["attributes"] = clean
    levels = saved.get("levels") or []
    if not isinstance(levels, list) or not all(isinstance(x, str) for x in levels):
        raise ValueError("`levels` must be a list of attribute names")
    if len(set(levels)) != len(levels):
        raise ValueError("`levels` lists an attribute twice")
    out["levels"] = [x for x in levels if x in names]
    for key in ("default_group", "default_time"):
        v = saved.get(key)
        if v is not None and not isinstance(v, str):
            raise ValueError(f"`{key}` must be an attribute name")
        out[key] = v if v in names else None
    kw = saved.get("kwic")
    if kw is not None:
        if not isinstance(kw, list) or not all(isinstance(x, str) for x in kw):
            raise ValueError("`kwic` must be a list of attribute names")
        out["kwic"] = [x for x in kw if x in names]
    else:
        out["kwic"] = None
    return out


def effective(docs, saved: dict | None) -> dict:
    """Inferred schema with the user's choices applied."""
    sch = infer(docs)
    if not saved:
        return sch
    names = list(sch["attributes"])
    s = validate(saved, names)
    for k, v in s["attributes"].items():
        sch["attributes"][k].update(v)
    for key in ("levels", "default_group", "default_time", "kwic"):
        if s.get(key) is not None:
            sch[key] = s[key]
    return sch


def save(corpus_dir: Path, docs, schema: dict) -> dict:
    """Validate and store the user's schema; returns the effective schema."""
    names = attribute_names(docs)
    clean = validate(schema, names)
    clean["version"] = 1
    p = Path(corpus_dir) / SCHEMA_FILE
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(clean, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return effective(docs, clean)
