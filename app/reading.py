# SPDX-License-Identifier: GPL-3.0-or-later
"""Reading projects: coding whole documents while reading them.

A reading project is a coding project (same folder, dimensions, coders, notes, exports) of kind
"reading". Instead of a sample of concordance lines, it holds a list of documents; each coder
marks *segments* in them, any run of consecutive tokens of one document, and gives each segment
at most one category per dimension. Segments may overlap, also within one coder and one
category. A coder can also *highlight* a passage (colour and note, no category): highlights are
reminders and never enter the analyses.

Codes of a coder (proj["codes"][coder]):
    segments    [{id, doc, s, e, text, codes: {dim id: cat id}, note}]   s, e: corpus token
                positions, e exclusive; text: the words, to detect a rebuilt index
    highlights  [{id, doc, s, e, text, color, note}]
    done        [document numbers the coder has finished reading]

The analyses are descriptive or text-level. Segments are chosen by the reader, not drawn at
random, so there is no sampling error to estimate on them: no confidence interval on shares and
no extrapolation. Counts are related to the size of the documents read (rates per 1,000 words),
groups of documents are compared on per-document rates (Kruskal-Wallis), and agreement between
two coders is measured at the level of tokens.
"""
from __future__ import annotations

import secrets
import time

import numpy as np

from . import stats
from .coding import _clean_scheme, _new_id, merge_coders

KIND = "reading"
MAX_DOCS = 5000
COLORS = ("yellow", "green", "blue", "pink", "orange")


def is_reading(proj):
    return proj.get("kind") == KIND


# ------------------------------------------------------------------ creation and documents
def create(store, name, sid, mode, n, seed, dimensions, coder):
    """mode: "all" (the documents of the subcorpus, in corpus order) or "random" (n of them, in a
    seeded random order: a simple random sample without replacement, read in the order drawn)."""
    c = store.c
    docs = np.flatnonzero(c.doc_mask(sid) & (c.doc_len > 0))
    if not len(docs):
        raise ValueError("No document in this selection")
    if seed is None:
        seed = int(secrets.randbelow(10**6))
    if mode == "random":
        if not n or n < 1:
            raise ValueError("Give the number of documents to draw")
        docs = docs[np.random.default_rng(int(seed)).permutation(len(docs))][:int(n)]
    elif mode != "all":
        raise ValueError("Unknown selection of documents")
    if len(docs) > MAX_DOCS:
        raise ValueError(f"{len(docs)} documents: a reading project takes at most {MAX_DOCS}. "
                         "Draw a random sample, or choose a smaller subcorpus.")
    proj = {"id": _new_id(), "kind": KIND, "name": (name or "").strip() or "Reading",
            "subcorpus": sid, "subcorpus_name": c.subcorpus_name(sid), "selection": mode,
            "seed": int(seed) if mode == "random" else None, "n_eligible": int(c.doc_mask(sid).sum()),
            "documents": [{"doc": int(d), "file": c.docs[d]["file"]} for d in docs],
            "dimensions": _clean_scheme(dimensions), "codes": {(coder or "A").strip() or "A": _empty()},
            "created": time.strftime("%Y-%m-%d %H:%M"), "corpus": c.cid,
            "corpus_name": c.meta.get("name", c.cid), "index_built": c.meta.get("built")}
    store.save(proj)
    return proj


def _empty():
    return {"segments": [], "highlights": [], "done": []}


def coder_data(proj, coder):
    coder = (coder or "").strip()
    if coder not in proj["codes"]:
        raise ValueError("Unknown coder")
    data = proj["codes"][coder]
    for k, v in _empty().items():
        data.setdefault(k, v)
    return data


def _doc_index(proj, doc):
    if not any(x["doc"] == doc for x in proj["documents"]):
        raise ValueError("This document is not in the project")


def document(store, proj, k, coder):
    """The k-th document of the project: its tokens ([word, space after: 0 none, 1 space,
    2 paragraph break]), metadata and the coder's segments and highlights in it."""
    c = store.c
    if not 0 <= k < len(proj["documents"]):
        raise ValueError("Bad document number")
    d = proj["documents"][k]["doc"]
    if d >= c.n_docs or c.docs[d]["file"] != proj["documents"][k]["file"]:
        raise ValueError("This document is no longer in the corpus at the same place (the corpus was rebuilt)")
    a, b = int(c.doc_starts[d]), int(c.doc_starts[d + 1])
    lw, wcol = c._lex["word"], c._cols["word"]
    ws = c.ws[a:b].tolist()
    sent = c.sent[a:b]
    words = [lw[i] for i in wcol[a:b].tolist()]
    data = coder_data(proj, coder)
    return {"k": k, "doc": d, "start": a, "meta": c.docs[d], "tokens": [[w, s] for w, s in zip(words, ws)],
            "sent": (np.r_[0, np.flatnonzero(np.diff(sent)) + 1]).tolist(),
            "segments": [x for x in data["segments"] if x["doc"] == d],
            "highlights": [x for x in data["highlights"] if x["doc"] == d],
            "done": d in data["done"], "n": len(proj["documents"])}


def _span(store, proj, doc, s, e):
    c = store.c
    _doc_index(proj, doc)
    a, b = int(c.doc_starts[doc]), int(c.doc_starts[doc + 1])
    s, e = int(s), int(e)
    if not a <= s < e <= b:
        raise ValueError("A segment must be a run of tokens of one document")
    return s, e, store._text(s, e)


def _check_codes(proj, codes):
    dims = {d["id"]: {x["id"] for x in d["categories"]} for d in proj["dimensions"]}
    out = {}
    for dim, cat in (codes or {}).items():
        if dim not in dims:
            raise ValueError("Unknown dimension")
        if cat is None:
            continue
        if cat not in dims[dim]:
            raise ValueError("Unknown category")
        out[dim] = cat
    return out


def add(store, proj, coder, what, doc, s, e, codes=None, note=None, color=None):
    """Add a segment (what = "segment") or a highlight; returns it."""
    data = coder_data(proj, coder)
    s, e, text = _span(store, proj, int(doc), s, e)
    item = {"id": _new_id(), "doc": int(doc), "s": s, "e": e, "text": text}
    if what == "segment":
        item["codes"] = _check_codes(proj, codes)
        if note and note.strip():
            item["note"] = note.strip()
        data["segments"].append(item)
    elif what == "highlight":
        item["color"] = color if color in COLORS else COLORS[0]
        if note and note.strip():
            item["note"] = note.strip()
        data["highlights"].append(item)
    else:
        raise ValueError("Unknown kind of mark")
    return item


def _find(data, item_id):
    for key in ("segments", "highlights"):
        for i, x in enumerate(data[key]):
            if x["id"] == item_id:
                return key, i, x
    raise ValueError("Unknown segment")


def update(store, proj, coder, item_id, codes=None, note=None, color=None, s=None, e=None, to_segment=False):
    """Change a segment's categories (codes: {dim: cat or None}, merged into the current ones),
    note or bounds; a highlight's colour, note or bounds. to_segment turns a highlight into a
    segment (its note kept, no category yet)."""
    data = coder_data(proj, coder)
    key, i, item = _find(data, item_id)
    if s is not None or e is not None:
        item["s"], item["e"], item["text"] = _span(store, proj, item["doc"], item["s"] if s is None else s,
                                                   item["e"] if e is None else e)
    if note is not None:
        if note.strip():
            item["note"] = note.strip()
        else:
            item.pop("note", None)
    if key == "segments" and codes is not None:
        cur = {**item.get("codes", {}), **{k: v for k, v in codes.items()}}
        item["codes"] = _check_codes(proj, cur)
    if key == "highlights":
        if color is not None:
            item["color"] = color if color in COLORS else COLORS[0]
        if to_segment:
            data["highlights"].pop(i)
            item.pop("color", None)
            item["codes"] = {}
            data["segments"].append(item)
    return item


def delete(proj, coder, item_id):
    data = coder_data(proj, coder)
    key, i, _ = _find(data, item_id)
    data[key].pop(i)


def set_done(proj, coder, doc, done):
    data = coder_data(proj, coder)
    _doc_index(proj, doc)
    if done and doc not in data["done"]:
        data["done"].append(int(doc))
    elif not done and doc in data["done"]:
        data["done"].remove(doc)


def set_scheme(proj, dimensions):
    proj["dimensions"] = _clean_scheme(dimensions)
    valid = {d["id"]: {x["id"] for x in d["categories"]} for d in proj["dimensions"]}
    for data in proj["codes"].values():
        for seg in data.get("segments", []):
            seg["codes"] = {k: v for k, v in seg.get("codes", {}).items() if k in valid and v in valid[k]}


def add_coder(proj, coder, copy_from=None):
    import json
    coder = (coder or "").strip()
    if not coder:
        raise ValueError("Empty coder name")
    if coder in proj["codes"]:
        raise ValueError("This coder already exists")
    proj["codes"][coder] = json.loads(json.dumps(proj["codes"][copy_from])) if copy_from else _empty()


def check(store, proj):
    """Segments and highlights whose position no longer holds the same words."""
    c = store.c
    bad = 0
    for data in proj["codes"].values():
        for x in [*data.get("segments", []), *data.get("highlights", [])]:
            if x["e"] > c.N or store._text(x["s"], x["e"]) != x["text"]:
                bad += 1
    return bad


def summary(proj):
    dims = [d["id"] for d in proj["dimensions"]]
    prog = {coder: len(data.get("done", [])) for coder, data in proj["codes"].items()}
    nseg = {coder: len(data.get("segments", [])) for coder, data in proj["codes"].items()}
    return {"id": proj["id"], "kind": KIND, "name": proj["name"], "subcorpus_name": proj.get("subcorpus_name"),
            "n_docs": len(proj["documents"]), "coders": list(proj["codes"]), "progress": prog, "segments": nseg,
            "created": proj.get("created"), "modified": proj.get("modified"), "n_dims": len(dims)}


def _has_marks(a, b):
    """Whether a coder's passages, highlights and documents read a contain all those of b."""
    return all(x in a.get(k, []) for k in _empty() for x in b.get(k, []))


def merge_import(store, data, choice=None):
    """Import a reading project file: a new project, or the coders of a copy of the same project."""
    for k in ("id", "documents", "codes", "dimensions"):
        if k not in data:
            raise ValueError("This is not a coding project file")
    try:
        cur = store.load(data["id"])
    except ValueError:
        cur = None
    if cur is None:
        store.save(data)
        return data, "created", check(store, data)
    if not is_reading(cur) or [x["file"] for x in cur["documents"]] != [x["file"] for x in data["documents"]]:
        raise ValueError("Same project id but different documents: cannot merge")
    merge_coders(cur["codes"], data["codes"], choice, _has_marks)
    cur_ids = {d["id"] for d in cur["dimensions"]}
    for d in data["dimensions"]:
        if d["id"] not in cur_ids:
            cur["dimensions"].append(d)
        else:
            cd = next(x for x in cur["dimensions"] if x["id"] == d["id"])
            have = {x["id"] for x in cd["categories"]}
            cd["categories"] += [x for x in d["categories"] if x["id"] not in have]
    store.save(cur)
    return cur, "merged", 0


# ------------------------------------------------------------------ links with concordance lines
def passages_over(store, lines):
    """For concordance lines [(line, doc, s, e)], the passages of every reading project of the corpus
    that contain the whole hit [s, e). A passage whose words changed (rebuilt corpus) is skipped.
    Returns {line: [{pid, project, coder, codes: [{dim, cat}], note}]}, with dimension and category
    names (a concordance project has its own scheme: names are what the two can share)."""
    by_doc = {}
    for i, d, s, e in lines:
        by_doc.setdefault(d, []).append((s, e, i))
    out = {}
    if not by_doc or not store.dir.is_dir():
        return out
    for path in sorted(store.dir.glob("*.json")):
        try:
            proj = store.load(path.stem)
        except (ValueError, OSError):
            continue
        if not is_reading(proj):
            continue
        names = {d["id"]: (d["name"], {x["id"]: x["name"] for x in d["categories"]}) for d in proj["dimensions"]}
        for coder, data in proj["codes"].items():
            for x in data.get("segments", []):
                hits = [(s, e, i) for s, e, i in by_doc.get(x["doc"], ()) if x["s"] <= s and e <= x["e"]]
                if not hits or x["e"] > store.c.N or store._text(x["s"], x["e"]) != x["text"]:
                    continue
                codes = [{"dim": names[d][0], "cat": names[d][1][c]} for d, c in x.get("codes", {}).items()
                         if d in names and c in names[d][1]]
                for _, _, i in hits:
                    out.setdefault(i, []).append({"pid": proj["id"], "project": proj["name"], "coder": coder,
                                                  "codes": codes, "note": x.get("note") or ""})
    return out


# ------------------------------------------------------------------ analyses
def _read_docs(proj, coder):
    """The documents the coder has marked as read; if none, every document of the project."""
    data = coder_data(proj, coder)
    in_proj = [x["doc"] for x in proj["documents"]]
    done = [d for d in in_proj if d in set(data["done"])]
    return (done, "done") if done else (in_proj, "all")


def _covered(segs):
    """Tokens covered by the union of the segments (positions counted once)."""
    if not segs:
        return 0
    iv = sorted((x["s"], x["e"]) for x in segs)
    tot, cs, ce = 0, iv[0][0], iv[0][1]
    for s, e in iv[1:]:
        if s > ce:
            tot += ce - cs
            cs, ce = s, e
        else:
            ce = max(ce, e)
    return tot + ce - cs


def analyse(store, proj, coder, kind, dim=None, by=None, coder2=None):
    c = store.c
    words = c.udoc("words")
    if kind == "summary":
        docs, basis = _read_docs(proj, coder)
        dset = set(docs)
        segs = [x for x in coder_data(proj, coder)["segments"] if x["doc"] in dset]
        size = int(words[docs].sum()) if docs else 0
        tokens = int(c.doc_len[docs].sum()) if docs else 0
        out = []
        for d in proj["dimensions"]:
            cats = []
            for cat in d["categories"]:
                ss = [x for x in segs if x.get("codes", {}).get(d["id"]) == cat["id"]]
                cats.append({"id": cat["id"], "name": cat["name"], "n": len(ss),
                             "share": len(ss) / len(segs) if segs else None,
                             "per_1000": len(ss) / size * 1000 if size else None,
                             "docs": len({x["doc"] for x in ss}),
                             "tokens": _covered(ss), "coverage": _covered(ss) / tokens if tokens else None})
            uncoded = sum(1 for x in segs if not x.get("codes", {}).get(d["id"]))
            out.append({"id": d["id"], "name": d["name"], "categories": cats, "uncoded": uncoded})
        return {"kind": kind, "dims": out, "n_segments": len(segs), "n_docs": len(docs), "basis": basis,
                "words": size, "tokens": tokens,
                "notes": sum(1 for x in segs if x.get("note")),
                "highlights": len([x for x in coder_data(proj, coder)["highlights"] if x["doc"] in dset])}
    if kind == "groups":
        d = next((x for x in proj["dimensions"] if x["id"] == dim), None)
        if d is None:
            raise ValueError("Choose a dimension")
        attr = (by or "").removeprefix("attr:")
        if not c.attr_meta(attr):
            raise ValueError("Choose a document attribute")
        docs, basis = _read_docs(proj, coder)
        segs = coder_data(proj, coder)["segments"]
        vals = [str(c.docs[x].get(attr, "")) for x in docs]
        order = [str(v) for v in (c.attr_meta(attr)["values"] or [])]
        labels = sorted(set(vals), key=lambda v: (order.index(v) if v in order else 10**9, v))
        # per document: segments of each category, words
        K = len(d["categories"])
        cidx = {x["id"]: k for k, x in enumerate(d["categories"])}
        pos = {doc: i for i, doc in enumerate(docs)}
        cnt = np.zeros((len(docs), K))
        for x in segs:
            k = cidx.get(x.get("codes", {}).get(d["id"]))
            if k is not None and x["doc"] in pos:
                cnt[pos[x["doc"]], k] += 1
        w = words[docs].astype(float)
        rate = np.divide(cnt * 1000, w[:, None], out=np.full_like(cnt, np.nan), where=w[:, None] > 0)
        gi = np.array([labels.index(v) for v in vals])
        groups = []
        for g, lab in enumerate(labels):
            m = gi == g
            groups.append({"label": lab or "(none)", "docs": int(m.sum()), "words": int(w[m].sum()),
                           "categories": [{"n": int(cnt[m, k].sum()),
                                           "per_1000": float(cnt[m, k].sum() / w[m].sum() * 1000) if w[m].sum() else None,
                                           "desc": stats.describe(rate[m, k][~np.isnan(rate[m, k])])}
                                          for k in range(K)]})
        tests = []
        for k in range(K):
            samples = [rate[gi == g, k] for g in range(len(labels))]
            samples = [x[~np.isnan(x)] for x in samples]
            samples = [x for x in samples if len(x)]
            t = stats.kruskal(samples) if len(samples) > 1 else None
            if t and t.get("p") is not None:
                t["p_adj"] = min(1.0, t["p"] * K)
            tests.append(t)
        return {"kind": kind, "dim": d["name"], "categories": [x["name"] for x in d["categories"]],
                "attr": attr, "groups": groups, "tests": tests, "basis": basis, "n_docs": len(docs)}
    if kind == "agreement":
        if not coder2 or coder2 == coder or coder2 not in proj["codes"]:
            raise ValueError("Choose two different coders")
        a_docs = set(_read_docs(proj, coder)[0]) if coder_data(proj, coder)["done"] else set()
        b_docs = set(_read_docs(proj, coder2)[0]) if coder_data(proj, coder2)["done"] else set()
        docs = sorted(a_docs & b_docs)
        if not docs:
            raise ValueError("No document marked as read by both coders")
        # the tokens of those documents, as one axis
        starts = c.doc_starts[docs].astype(np.int64)
        lens = c.doc_len[docs].astype(np.int64)
        off = np.r_[0, np.cumsum(lens)]
        n = int(off[-1])
        place = {int(dd): (int(s), int(o)) for dd, s, o in zip(docs, starts, off[:-1])}

        def mask(cd, dim_id, cat_id):
            m = np.zeros(n + 1, np.int32)
            for x in coder_data(proj, cd)["segments"]:
                if x["doc"] in place and x.get("codes", {}).get(dim_id) == cat_id:
                    s0, o = place[x["doc"]]
                    m[x["s"] - s0 + o] += 1
                    m[x["e"] - s0 + o] -= 1
            return np.cumsum(m[:n]) > 0

        out = []
        for d in proj["dimensions"]:
            cats = []
            for cat in d["categories"]:
                a, b = mask(coder, d["id"], cat["id"]), mask(coder2, d["id"], cat["id"])
                al = stats._alpha(a.astype(np.int64), b.astype(np.int64), 2) if n > 1 else np.nan
                both, either = int((a & b).sum()), int((a | b).sum())
                cats.append({"name": cat["name"], "alpha": None if np.isnan(al) else float(al),
                             "tokens_a": int(a.sum()), "tokens_b": int(b.sum()), "both": both,
                             "jaccard": both / either if either else None,
                             "agreement": float((a == b).mean()) if n else None})
            out.append({"name": d["name"], "categories": cats})
        return {"kind": kind, "coder": coder, "coder2": coder2, "dims": out, "n_docs": len(docs), "tokens": n}
    raise ValueError(f"Unknown analysis {kind}")


# ------------------------------------------------------------------ export
def export_rows(store, proj):
    c = store.c
    dims = proj["dimensions"]
    names = {d["id"]: {x["id"]: x["name"] for x in d["categories"]} for d in dims}
    docs = [x["doc"] for x in proj["documents"]]
    attrs = sorted({k for d in docs if d < c.n_docs for k in c.docs[d] if k != "file"})
    head = ["coder", "type", "file", *attrs, "start", "end", "tokens", "text",
            *[d["name"] for d in dims], "colour", "note", "document read"]
    rows = [head]
    for coder, data in proj["codes"].items():
        done = set(data.get("done", []))
        for typ, key in (("segment", "segments"), ("highlight", "highlights")):
            for x in sorted(data.get(key, []), key=lambda x: (x["s"], x["e"])):
                d = x["doc"]
                meta = c.docs[d] if d < c.n_docs else {"file": ""}
                ds = int(c.doc_starts[d]) if d < c.n_docs else 0
                rows.append([coder, typ, meta.get("file", ""), *[meta.get(a, "") for a in attrs],
                             x["s"] - ds, x["e"] - ds, x["e"] - x["s"], x["text"],
                             *[names[dd["id"]].get(x.get("codes", {}).get(dd["id"]), "") for dd in dims],
                             x.get("color", ""), x.get("note", ""), "yes" if d in done else ""])
    return rows
