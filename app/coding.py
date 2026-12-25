# SPDX-License-Identifier: GPL-3.0-or-later
"""Coding projects: a reproducible sample of concordance lines, a coding scheme (several dimensions,
one category per line and dimension), the codes of one or more coders, and analyses of the codes."""
from __future__ import annotations

import contextlib
import json
import re
import secrets
import threading
import time
from pathlib import Path

import numpy as np

from . import sampling, stats
from .relocate import _retry

_lock = threading.RLock()
ID_RX = re.compile(r"^[a-z0-9]{6,16}$")


def _new_id():
    return secrets.token_hex(4)


def _key(s, e):
    """One int64 per hit (start, end): hits of different queries are compared on these keys."""
    return (np.asarray(s, np.int64) << 32) | np.asarray(e, np.int64)


def merge_order(prev, keys, rng):
    """A random order of the hits `keys` that keeps as much as it can of `prev`, a random order of
    the hits of the previous query. Hits of both queries keep their relative order in `prev` (the
    restriction of a uniformly random order to a subset is a uniformly random order of the subset);
    the new hits are put in a random order with `rng`; the two sequences are interleaved by a random
    choice, with `rng`, of the places of the old hits. Each order of `keys` is then equally likely
    (it corresponds to exactly one interleaving and one order of each part), so the first n hits
    are a simple random sample of the new hits, and the sample lines of the previous query that are
    still hits come first among the old hits."""
    old = prev[np.isin(prev, keys)]
    new = keys[~np.isin(keys, prev)]
    new = new[rng.permutation(len(new))]
    is_new = rng.permutation(np.r_[np.zeros(len(old), bool), np.ones(len(new), bool)])
    out = np.empty(len(is_new), np.int64)
    out[~is_new] = old
    out[is_new] = new
    return out


def _clean_scheme(dims):
    """Give every dimension and category a stable id; drop empty names."""
    out = []
    seen_d = set()
    for d in dims or []:
        name = str(d.get("name", "")).strip()
        if not name:
            continue
        did = d.get("id") if d.get("id") and d.get("id") not in seen_d else _new_id()
        seen_d.add(did)
        cats, seen_c = [], set()
        for c in d.get("categories") or []:
            cname = str(c.get("name", "")).strip()
            if not cname:
                continue
            cid = c.get("id") if c.get("id") and c.get("id") not in seen_c else _new_id()
            seen_c.add(cid)
            cats.append({"id": cid, "name": cname})
        out.append({"id": did, "name": name, "categories": cats})
    return out


class CoderClash(ValueError):
    """An imported project has codes of coders who already have other codes here."""

    def __init__(self, coders):
        self.coders = coders
        super().__init__("This project already has other codes by " + ", ".join(coders))


def _has_codes(a, b):
    """Whether a coder's codes a contain all the codes b (concordance lines)."""
    return all(a.get(k, {}).get(d) == v for k, entry in b.items() for d, v in entry.items())


def merge_coders(cur, new, choice=None, has=_has_codes):
    """Add the coders of an imported copy, new = {coder: codes}, to those of the project, cur. For a
    coder of both, the codes that contain the other's are kept; if each has codes the other lacks,
    nothing is changed and CoderClash is raised, unless choice[coder] says what to do: another name
    for the imported codes, the same name (they replace the codes here), or "" (leave them out)."""
    choice = choice or {}
    out, clash = {}, []
    for coder, codes in new.items():
        to = str(choice.get(coder, coder)).strip()
        if not to:
            continue
        here = out.get(to, cur.get(to))
        if here is None or has(codes, here):
            out[to] = codes
        elif has(here, codes):
            continue
        elif to == coder and coder in choice and to not in out:
            out[to] = codes
        else:
            clash.append(coder)
    if clash:
        raise CoderClash(clash)
    cur.update(out)


def _removed(proj):
    """Indices of the lines taken out of the sample by hand."""
    return {i for i, ln in enumerate(proj["lines"]) if ln.get("removed")}


class DimensionLibrary:
    """Dimensions saved to be reused in other coding projects (any corpus): one JSON file in the
    data folder, a list of {name, categories: [names], saved}."""

    def __init__(self, root):
        self.path = Path(root) / "coding-dimensions.json"

    def _read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        return [d for d in data.get("dimensions", []) if isinstance(d, dict) and d.get("name")]

    def list(self):
        try:
            return self._read()
        except (OSError, ValueError):
            return []

    def _current(self):
        """The saved dimensions, before a change: an unreadable file is an error, not an empty
        list that the change would then write over the file."""
        try:
            return self._read()
        except (OSError, ValueError) as ex:
            raise ValueError(f"The saved dimensions cannot be read at the moment, so nothing was changed "
                             f"({self.path}: {ex})") from None

    def _write(self, dims):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"dimensions": dims}, ensure_ascii=False, indent=1), encoding="utf-8")
        _retry(lambda: tmp.replace(self.path))

    def save(self, name, categories):
        """Add a dimension, or replace the one with the same name."""
        name = str(name or "").strip()
        cats = []
        for c in categories or []:
            c = str(c.get("name", "") if isinstance(c, dict) else c).strip()
            if c and c not in cats:
                cats.append(c)
        if not name or len(cats) < 2:
            raise ValueError("A dimension needs a name and at least two categories")
        with _lock:
            dims = [d for d in self._current() if d["name"] != name]
            dims.append({"name": name, "categories": cats, "saved": time.strftime("%Y-%m-%d %H:%M")})
            dims.sort(key=lambda d: d["name"].casefold())
            self._write(dims)
        return self.list()

    def delete(self, name):
        with _lock:
            self._write([d for d in self._current() if d["name"] != name])
        return self.list()


class CodingStore:
    def __init__(self, corpus):
        self.c = corpus
        self.dir = Path(corpus.data_dir) / "coding"

    # ------------------------------------------------------------------ storage
    def _path(self, pid):
        if not ID_RX.match(pid or ""):
            raise ValueError("Bad project id")
        return self.dir / f"{pid}.json"

    def load(self, pid):
        p = self._path(pid)
        if not p.exists():
            raise ValueError("Unknown coding project")
        return json.loads(p.read_text(encoding="utf-8"))

    def save(self, proj):
        with _lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            p = self._path(proj["id"])
            proj["modified"] = time.strftime("%Y-%m-%d %H:%M")
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
            _retry(lambda: tmp.replace(p))     # Windows: the file may be open in an antivirus or a sync client

    @contextlib.contextmanager
    def edit(self, pid):
        """The project, to be changed in the `with` block and then saved (not if the block raises).
        One change at a time: requests that arrive together would otherwise all read the project
        before any of them saves it, and only the last one's change would be kept."""
        with _lock:
            proj = self.load(pid)
            yield proj
            self.save(proj)

    def list(self):
        out = []
        if self.dir.is_dir():
            for p in sorted(self.dir.glob("*.json")):
                try:
                    pr = json.loads(p.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                out.append(self.summary(pr))
        out.sort(key=lambda r: r.get("modified", ""), reverse=True)
        return out

    def summary(self, pr):
        if pr.get("kind") == "reading":
            from . import reading
            return reading.summary(pr)
        removed = _removed(pr)
        n = len(pr["lines"]) - len(removed)
        dims = [d["id"] for d in pr["dimensions"]]
        prog = {}
        for coder, codes in pr["codes"].items():
            done = sum(1 for k, v in codes.items() if dims and int(k) not in removed and all(v.get(d) for d in dims))
            prog[coder] = done
        return {"id": pr["id"], "name": pr["name"], "cql": pr["cql"], "subcorpus_name": pr.get("subcorpus_name"),
                "n_lines": n, "n_removed": len(removed), "total_hits": pr["total_hits"], "coders": list(pr["codes"]),
                "progress": prog, "created": pr.get("created"), "modified": pr.get("modified"), "n_dims": len(dims),
                "query_changes": len(pr.get("history") or [])}

    def delete(self, pid):
        with _lock:
            p = self._path(pid)
            if p.exists():
                p.unlink()

    # ------------------------------------------------------------------ sampling
    def _hits(self, spec):
        c = self.c
        s, e = c.hits(spec["cql"], spec.get("subcorpus"), spec.get("default_attr", "word"))
        return c._apply_filter(s, e, spec.get("filter"))

    def _order(self, proj, s, e):
        """Seeded random order of the hits (s, e) of the project's query, without the hits beyond
        max_per_doc per document: the sample is its first n hits. For a project whose query never
        changed, the order of the concordance's random sample (Corpus.sample_order). After changes
        of the query (proj["history"]), the order of the first query is carried over to each new
        query by merge_order, with a generator seeded by (seed, change number)."""
        seed, cap = proj["seed"], proj.get("max_per_doc") or 0
        hist = proj.get("history") or []
        if not hist:
            return self.c.sample_order(s, seed, cap)
        keys = _key(s, e)
        order = None
        for i, spec in enumerate([*hist, None]):
            ks = keys if spec is None else _key(*self._hits(spec))
            if order is None:
                order = ks[np.random.default_rng(int(seed)).permutation(len(ks))]
            else:
                order = merge_order(order, ks, np.random.default_rng([int(seed), i]))
        srt = np.argsort(keys, kind="stable")
        return self.c.cap_order(s, srt[np.searchsorted(keys[srt], order)], cap)

    def create(self, name, cql, sid, default_attr, flt, sample_size, seed, max_per_doc, dimensions, coder,
               query_text=None, qtype=None, cochran=None):
        c = self.c
        s, e = c.hits(cql, sid, default_attr)
        s, e = c._apply_filter(s, e, flt)
        if not len(s):
            raise ValueError("The query has no hits")
        if seed is None:
            seed = int(secrets.randbelow(10**6))
        coch = sampling.from_request(cochran, len(s))
        if coch:
            sample_size = coch["n"]
        order = self.c.sample_order(s, seed, max_per_doc)
        n = len(order) if not sample_size else min(int(sample_size), len(order))
        pick = order[:n]
        lines = [self._line(int(s[i]), int(e[i])) for i in pick]
        proj = {"id": _new_id(), "name": name.strip() or cql, "cql": cql, "query_text": query_text, "qtype": qtype,
                "default_attr": default_attr, "subcorpus": sid, "subcorpus_name": c.subcorpus_name(sid),
                "filter": flt, "seed": int(seed), "max_per_doc": int(max_per_doc or 0),
                "sample_size": int(sample_size or 0), "total_hits": int(len(s)),
                "eligible": int(len(order)), "cochran": coch, "dimensions": _clean_scheme(dimensions),
                "lines": lines, "codes": {(coder or "A").strip() or "A": {}},
                "created": time.strftime("%Y-%m-%d %H:%M"), "corpus": c.cid,
                "corpus_name": c.meta.get("name", c.cid), "index_built": c.meta.get("built")}
        self.save(proj)
        return proj

    def _line(self, a, b):
        c = self.c
        d = int(c.doc_id[a])
        ds = int(c.doc_starts[d])
        return {"s": a, "e": b, "doc": d, "file": c.docs[d]["file"], "offset": a - ds,
                "node": self._text(a, b)}

    def extend(self, proj, new_size):
        s, e = self._hits(proj)
        order = self._order(proj, s, e)
        have = {(ln["s"], ln["e"]) for ln in proj["lines"]}
        n = len(order) if not new_size else min(int(new_size), len(order))
        for i in order[:n]:
            key = (int(s[i]), int(e[i]))
            if key not in have:
                proj["lines"].append(self._line(*key))
                have.add(key)
        proj["sample_size"] = int(new_size or 0)
        proj["total_hits"] = int(len(s))
        proj["eligible"] = int(len(order))
        return proj

    SPEC = ("cql", "query_text", "qtype", "default_attr", "subcorpus", "subcorpus_name", "filter", "total_hits")

    def requery(self, proj, cql, sid, default_attr, flt, query_text=None, qtype=None, sample_size=None,
                dry_run=False):
        """Replace the project's query (and subcorpus, filter). The new sample is the first n hits of
        the new query in the order of _order, which keeps the lines of the old sample that are still
        hits as far as a simple random sample of the new hits allows; those lines keep their codes,
        notes and removal. n = sample_size (0 = every hit; None = as many lines as now). With
        dry_run, only the counts are returned."""
        c = self.c
        spec = {"cql": cql, "subcorpus": sid, "default_attr": default_attr, "filter": flt}
        s, e = self._hits(spec)
        if not len(s):
            raise ValueError("The new query has no hits")
        old_spec = {k: proj.get(k) for k in self.SPEC}
        old_spec.update(lines=len(proj["lines"]), until=time.strftime("%Y-%m-%d %H:%M"))
        trial = {**proj, "history": [*(proj.get("history") or []), old_spec]}
        order = self._order(trial, s, e)
        if sample_size is None:
            sample_size = len(proj["lines"])
        n = len(order) if not sample_size else min(int(sample_size), len(order))
        pick = order[:n]
        where = {(ln["s"], ln["e"]): i for i, ln in enumerate(proj["lines"])}
        remap = {}
        lines = []
        for j, (a, b) in enumerate(zip(s[pick].tolist(), e[pick].tolist())):
            i = where.get((a, b))
            if i is None:
                lines.append(self._line(a, b))
            else:
                remap[i] = j
                lines.append(proj["lines"][i])
        coded = {int(k) for codes in proj["codes"].values() for k in codes}
        out = {"total_hits": int(len(s)), "eligible": int(len(order)), "n": int(n), "kept": len(remap),
               "kept_coded": len(coded & remap.keys()), "dropped": len(proj["lines"]) - len(remap),
               "dropped_coded": len(coded - remap.keys()), "added": int(n) - len(remap)}
        if dry_run:
            return out
        proj.update(cql=cql, subcorpus=sid, default_attr=default_attr, filter=flt, query_text=query_text, qtype=qtype,
                    subcorpus_name=c.subcorpus_name(sid), total_hits=int(len(s)), eligible=int(len(order)),
                    sample_size=int(sample_size or 0), history=trial["history"], lines=lines)
        proj["codes"] = {coder: {str(remap[int(k)]): v for k, v in codes.items() if int(k) in remap}
                         for coder, codes in proj["codes"].items()}
        return out

    def set_removed(self, proj, line, removed):
        """Take a line out of the sample (e.g. a false positive) or put it back. Its codes are kept
        but every count and analysis leaves it out."""
        if not 0 <= line < len(proj["lines"]):
            raise ValueError("Bad line")
        if removed:
            proj["lines"][line]["removed"] = True
        else:
            proj["lines"][line].pop("removed", None)

    # ------------------------------------------------------------------ text
    def _text(self, a, b):
        c = self.c
        lw, ws, wcol = c._lex["word"], c.ws, c._cols["word"]
        out = []
        for p in range(a, b):
            out.append(lw[wcol[p]])
            if p < b - 1 and ws[p]:
                out.append(" ")
        return "".join(out)

    def check(self, proj):
        """Lines whose position no longer holds the same text (index rebuilt differently)."""
        c = self.c
        bad = 0
        for ln in proj["lines"]:
            if ln["e"] > c.N or ln["doc"] >= c.n_docs or c.docs[ln["doc"]]["file"] != ln["file"] \
                    or self._text(ln["s"], ln["e"]) != ln["node"]:
                bad += 1
        return bad

    def view(self, proj, coder, ctx=10):
        c = self.c
        out = []
        for i, ln in enumerate(proj["lines"]):
            a, b, d = ln["s"], ln["e"], ln["doc"]
            ok = b <= c.N and d < c.n_docs
            if ok:
                ds, de = int(c.doc_starts[d]), int(c.doc_starts[d + 1])
                left = self._text(max(ds, a - ctx), a)
                right = self._text(b, min(de, b + ctx))
                meta = c.docs[d]
            else:
                left = right = ""
                meta = {"file": ln["file"]}
            out.append({"i": i, "start": a, "end": b, "doc": d, "meta": meta,
                        "dpos": a - ds + 1 if ok else None, "left": left, "node": ln["node"],
                        "right": right, "ws_left": bool(ok and a > 0 and c.ws[a - 1]),
                        "ws_right": bool(ok and c.ws[b - 1]), "removed": bool(ln.get("removed"))})
        return out

    # ------------------------------------------------------------------ codes
    def set_code(self, proj, coder, line, dim, cat, note=None):
        coder = (coder or "").strip()
        if not coder:
            raise ValueError("Choose a coder name")
        if not 0 <= line < len(proj["lines"]):
            raise ValueError("Bad line")
        dims = {d["id"]: {x["id"] for x in d["categories"]} for d in proj["dimensions"]}
        codes = proj["codes"].setdefault(coder, {})
        entry = codes.setdefault(str(line), {})
        if dim is not None:
            if dim not in dims:
                raise ValueError("Unknown dimension")
            if cat is None:
                entry.pop(dim, None)
            elif cat not in dims[dim]:
                raise ValueError("Unknown category")
            else:
                entry[dim] = cat
        if note is not None:
            if note.strip():
                entry["_note"] = note.strip()
            else:
                entry.pop("_note", None)
        if not entry:
            codes.pop(str(line), None)
        return entry

    def set_scheme(self, proj, dimensions):
        proj["dimensions"] = _clean_scheme(dimensions)
        valid = {d["id"]: {x["id"] for x in d["categories"]} for d in proj["dimensions"]}
        for codes in proj["codes"].values():
            for k in list(codes):
                entry = codes[k]
                for dk in list(entry):
                    if dk != "_note" and (dk not in valid or entry[dk] not in valid[dk]):
                        entry.pop(dk)
                if not entry:
                    codes.pop(k)
        return proj

    def add_coder(self, proj, coder, copy_from=None):
        coder = (coder or "").strip()
        if not coder:
            raise ValueError("Empty coder name")
        if coder in proj["codes"]:
            raise ValueError("This coder already exists")
        proj["codes"][coder] = json.loads(json.dumps(proj["codes"].get(copy_from, {}))) if copy_from else {}
        return proj

    def merge_import(self, data, choice=None):
        """Import a project file. Same project id: the coders it contains are added (for coders
        of the same name, see merge_coders); otherwise it becomes a new project. One of the two copies may have
        more lines than the other (a sample enlarged in one of them): the first lines are the same."""
        if not isinstance(data, dict):
            raise ValueError("This is not a coding project file")
        with _lock:
            return self._merge_import(data, choice)

    def _merge_import(self, data, choice=None):
        if data.get("kind") == "reading":
            from . import reading
            if not ID_RX.match(str(data.get("id", ""))):
                data["id"] = _new_id()
            return reading.merge_import(self, data, choice)
        for k in ("id", "cql", "lines", "codes", "dimensions"):
            if not data.get(k) and (k not in data or k == "lines"):
                raise ValueError("This is not a coding project file")
        if not ID_RX.match(str(data["id"])):
            data["id"] = _new_id()
        try:
            cur = self.load(data["id"])
        except ValueError:
            cur = None
        if cur is None:
            bad = self.check(data)
            data["imported_mismatch"] = bad
            self.save(data)
            return data, "created", bad
        n = min(len(cur["lines"]), len(data["lines"]))
        if any((x["s"], x["e"]) != (y["s"], y["e"]) for x, y in zip(cur["lines"][:n], data["lines"][:n])):
            raise ValueError("Same project id but different lines (was the query changed in one of the copies?): "
                             "cannot merge")
        merge_coders(cur["codes"], data["codes"], choice)
        if len(data["lines"]) > len(cur["lines"]):
            cur["lines"] += data["lines"][n:]        # the lines here stay as they are (some may be removed)
            for k in ("sample_size", "total_hits", "eligible"):
                if k in data:
                    cur[k] = data[k]
        cur_ids = {d["id"] for d in cur["dimensions"]}
        for d in data["dimensions"]:
            if d["id"] not in cur_ids:
                cur["dimensions"].append(d)
            else:
                cd = next(x for x in cur["dimensions"] if x["id"] == d["id"])
                have = {x["id"] for x in cd["categories"]}
                cd["categories"] += [x for x in d["categories"] if x["id"] not in have]
        self.save(cur)
        return cur, "merged", 0

    # ------------------------------------------------------------------ analyses
    def _codes_vec(self, proj, coder, dim):
        d = next((x for x in proj["dimensions"] if x["id"] == dim), None)
        if d is None:
            raise ValueError("Choose a dimension")
        idx = {cat["id"]: k for k, cat in enumerate(d["categories"])}
        codes = proj["codes"].get(coder, {})
        v = np.full(len(proj["lines"]), -1, np.int64)
        removed = _removed(proj)
        for k, entry in codes.items():
            cat = entry.get(dim)
            if cat in idx and int(k) not in removed:
                v[int(k)] = idx[cat]
        return d, v

    def _group_vec(self, proj, coder, by, granularity="year", bin_size=1):
        """Integer code per line for a document attribute, a period, or another dimension."""
        c = self.c
        if by.startswith("dim:"):
            d, v = self._codes_vec(proj, coder, by[4:])
            return d["name"], [x["name"] for x in d["categories"]], v, None
        if by.startswith("time:"):
            attr = by[5:]
            per = c._periods(attr, granularity, bin_size)
            keys = sorted({per[ln["doc"]][0] for ln in proj["lines"] if ln["doc"] < c.n_docs and per[ln["doc"]]})
            labels = {}
            for ln in proj["lines"]:
                p = per[ln["doc"]] if ln["doc"] < c.n_docs else None
                if p:
                    labels[p[0]] = p[1]
            pos = {k: i for i, k in enumerate(keys)}
            v = np.array([pos[per[ln["doc"]][0]] if ln["doc"] < c.n_docs and per[ln["doc"]] else -1
                          for ln in proj["lines"]], np.int64)
            return attr, [labels[k] for k in keys], v, np.array(keys, float)
        attr = by[5:] if by.startswith("attr:") else by
        vals = [str(c.docs[ln["doc"]].get(attr, "")) if ln["doc"] < c.n_docs else "" for ln in proj["lines"]]
        meta = next((a for a in c._doc_attrs if a["name"] == attr), None)
        order = [str(x) for x in (meta["values"] or [])] if meta and meta.get("values") else []
        labs = sorted(set(vals), key=lambda x: (order.index(x) if x in order else 10**9, x))
        pos = {x: i for i, x in enumerate(labs)}
        return attr, [x or "(none)" for x in labs], np.array([pos[x] for x in vals], np.int64), None

    def analyse(self, proj, coder, kind, dim=None, by=None, coder2=None, granularity="year", bin_size=1,
                n_sim=10000):
        removed = _removed(proj)
        n_lines = len(proj["lines"]) - len(removed)
        total = proj["total_hits"]
        if kind == "summary":
            out = []
            codes = proj["codes"].get(coder, {})
            for d in proj["dimensions"]:
                _, v = self._codes_vec(proj, coder, d["id"])
                coded = v >= 0
                n = int(coded.sum())
                cnt = np.bincount(v[coded], minlength=len(d["categories"]))
                lo, hi = stats.wilson(cnt, n)
                cats = []
                for k, cat in enumerate(d["categories"]):
                    p = cnt[k] / n if n else None
                    cats.append({"id": cat["id"], "name": cat["name"], "n": int(cnt[k]), "p": p,
                                 "lo": None if np.isnan(lo[k]) else float(lo[k]),
                                 "hi": None if np.isnan(hi[k]) else float(hi[k]),
                                 "est": p * total if p is not None else None,
                                 "est_lo": float(lo[k]) * total if n else None,
                                 "est_hi": float(hi[k]) * total if n else None})
                # lines passed over: not coded, but before a coded line in the random order of the sample.
                # Without any, the coded lines are the first ones of that order: a random sample too
                todo = [i for i in np.flatnonzero(~coded).tolist() if i not in removed]
                last = int(np.flatnonzero(coded)[-1]) if n else -1
                out.append({"id": d["id"], "name": d["name"], "coded": n, "categories": cats,
                            "skipped": sum(i < last for i in todo)})
            notes = sum(1 for k, e in codes.items() if e.get("_note") and int(k) not in removed)
            return {"kind": kind, "dims": out, "n_lines": n_lines, "n_removed": len(removed), "total_hits": total,
                    "sampled_all": len(proj["lines"]) >= proj.get("eligible", total) and not proj.get("max_per_doc"),
                    "notes": notes}
        if kind in ("crosstab", "time"):
            d, v = self._codes_vec(proj, coder, dim)
            if kind == "time":
                if not by:
                    raise ValueError("Choose a time attribute")
                by = "time:" + by.split(":")[-1]
            gname, glabels, g, scores = self._group_vec(proj, coder, by, granularity, bin_size)
            ok = (v >= 0) & (g >= 0)
            res = stats.crosstab(g[ok], v[ok], len(glabels), len(d["categories"]), n_sim=n_sim)
            res.update(kind=kind, dim=d["name"], categories=[x["name"] for x in d["categories"]],
                       group=gname, groups=glabels, n_uncoded=int((v < 0).sum()) - len(removed))
            t = np.array(res["table"], float)
            rs = t.sum(1)
            lo, hi = stats.wilson(t, rs[:, None])
            res["row_pct"] = [[None if r == 0 else float(x / r) for x in row] for row, r in zip(t, rs)]
            res["row_lo"] = [[None if np.isnan(x) else float(x) for x in row] for row in lo]
            res["row_hi"] = [[None if np.isnan(x) else float(x) for x in row] for row in hi]
            # documents behind the lines of each group (dependence between lines of one document)
            docs = np.array([ln["doc"] for ln in proj["lines"]])
            res["group_docs"] = [int(len(np.unique(docs[ok & (g == i)]))) for i in range(len(glabels))]
            if kind == "time" and scores is not None:
                res["trend"] = [stats.cochran_armitage(t[:, k], rs, scores) for k in range(t.shape[1])]
                res["scores"] = scores.tolist()
            return res
        if kind == "agreement":
            if not coder2 or coder2 == coder:
                raise ValueError("Choose two different coders")
            out = []
            for d in proj["dimensions"]:
                _, a = self._codes_vec(proj, coder, d["id"])
                _, b = self._codes_vec(proj, coder2, d["id"])
                both = (a >= 0) & (b >= 0)
                r = stats.agreement(a[both], b[both], len(d["categories"])) or {"n": int(both.sum())}
                r.update(id=d["id"], name=d["name"], categories=[x["name"] for x in d["categories"]],
                         disagreements=[int(i) for i in np.flatnonzero(both & (a != b))])
                out.append(r)
            return {"kind": kind, "coder": coder, "coder2": coder2, "dims": out}
        raise ValueError(f"Unknown analysis {kind}")

    def export_rows(self, proj, ctx=10):
        dims = proj["dimensions"]
        names = {d["id"]: {x["id"]: x["name"] for x in d["categories"]} for d in dims}
        coders = list(proj["codes"])
        attrs = sorted({k for ln in self.view(proj, None, ctx) for k in ln["meta"] if k != "file"})
        rem = bool(_removed(proj))
        head = ["line", *(["removed"] if rem else []), "file", *attrs, "position", "left", "node", "right"]
        for cd in coders:
            head += [f"{cd}:{d['name']}" for d in dims] + [f"{cd}:note"]
        rows = [head]
        for ln in self.view(proj, None, ctx):
            r = [ln["i"] + 1, *(["yes" if ln["removed"] else ""] if rem else []), ln["meta"].get("file", ""),
                 *[ln["meta"].get(a, "") for a in attrs], ln["start"], ln["left"], ln["node"], ln["right"]]
            for cd in coders:
                e = proj["codes"][cd].get(str(ln["i"]), {})
                r += [names[d["id"]].get(e.get(d["id"]), "") for d in dims] + [e.get("_note", "")]
            rows.append(r)
        return rows
