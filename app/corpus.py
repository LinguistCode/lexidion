# SPDX-License-Identifier: GPL-3.0-or-later
"""Corpus loading, subcorpora and the analyses behind each API endpoint."""
from __future__ import annotations

import json
import math
import re
import threading
from collections import OrderedDict
from pathlib import Path

import numpy as np

from . import ca as ca_mod
from . import ngrams, reflist, sampling, stats
from . import schema as schema_mod
from . import subcorpora as subc_mod
from .cql import CQLError, Matcher, literal, parse
from .invindex import InvertedIndex
from .jsonfile import read_json

PUNCT_POS = {"PUNCT", "SYM", "SPACE"}
NUM_POS = {"NUM"}
MAX_PARTS = 500          # columns of a lexical table (parts of the corpus)


class LRU(OrderedDict):
    def __init__(self, size):
        super().__init__()
        self.size = size

    def get(self, k, default=None):
        if k in self:
            self.move_to_end(k)
            return self[k]
        return default

    def put(self, k, v):
        self[k] = v
        self.move_to_end(k)
        while len(self) > self.size:
            self.popitem(last=False)


def _narrow(col: np.ndarray, n_types: int) -> np.ndarray:
    """Smallest unsigned integer type for ids 0..n_types-1."""
    for dt in (np.uint8, np.uint16):
        if n_types <= np.iinfo(dt).max + 1:
            return col.astype(dt) if col.dtype != dt else col
    return col


def _fin(x):
    """float, or None for NaN / infinity (undefined statistics; JSON has no NaN)."""
    x = float(x)
    return x if np.isfinite(x) else None


def _check_stat(stat):
    if stat not in stats.CPN_STATS:
        raise ValueError(f"Unknown association measure {stat}: use one of {', '.join(stats.CPN_STATS)}")


_ATTR_UNITS = {"lemma": "lemmas", "lc": "lower-cased word forms", "word": "word forms", "tag": "tags", "pos": "POS tags"}


_num = schema_mod._num


class _ByAttr(dict):
    """{token attribute: data}; a corpus without the attribute (sem is optional) is a user error."""
    def __missing__(self, attr):
        raise ValueError(f"This corpus has no attribute {attr!r}; available: {', '.join(sorted(self))}")


class Corpus:
    def __init__(self, data_dir: Path, ref_dir: Path | None = None, cid: str = "main"):
        """data_dir holds index/ and subcorpora.json; ref_dir holds imported frequency lists."""
        self.data_dir = Path(data_dir)
        self.cid = cid
        idx = self.data_dir / "index"
        if not (idx / "meta.json").exists():
            raise FileNotFoundError(f"No index found in {idx}. Run build_corpus.py first.")
        self.meta = json.loads((idx / "meta.json").read_text(encoding="utf-8"))
        self.attrs = list(self.meta["attrs"])
        self._lex = _ByAttr({a: json.loads((idx / f"{a}.lex.json").read_text(encoding="utf-8")) for a in self.attrs})
        # Columns are stored as int32; in memory each one gets the narrowest unsigned type
        # that holds its lexicon ids (uint8 for pos/tag, uint16 for word/lemma up to 65,536 types).
        self._cols = _ByAttr({a: _narrow(np.load(idx / f"{a}.npy"), len(self._lex[a])) for a in self.attrs})
        self._lex_index: dict[str, dict] = {}
        self._rank: dict[str, np.ndarray] = {}
        self.ws = np.load(idx / "ws.npy")
        self.sent = np.load(idx / "sent.npy")
        self.doc_starts = np.load(idx / "doc_starts.npy").astype(np.int64)
        self.N = int(len(self.ws))
        self.n_docs = len(self.doc_starts) - 1
        self.doc_len = np.diff(self.doc_starts)
        self.doc_id = np.repeat(np.arange(self.n_docs, dtype=np.int32), self.doc_len)
        self.docs = json.loads((idx / "docs.json").read_text(encoding="utf-8"))
        pos_lex = self._lex["pos"]
        punct_tab = np.array([p in PUNCT_POS for p in pos_lex])
        num_tab = np.array([p in NUM_POS for p in pos_lex])
        self.is_punct = punct_tab[self._cols["pos"]]
        self.is_num = num_tab[self._cols["pos"]]
        # "letters only" = spaCy's Token.is_alpha (str.isalpha) on spaCy's default tokenisation.
        # When the index keeps hyphenated words whole (God-fearing), each letters-only part
        # counts, as it would have after spaCy's default split (God / - / fearing).
        def alpha_parts(w):
            if w.isalpha():
                return 1
            parts = w.split("-")
            if len(parts) > 1 and all(parts):
                return sum(p.isalpha() for p in parts)
            return 0
        parts_tab = np.array([alpha_parts(w) for w in self._lex["word"]], dtype=np.uint8)
        alpha_w = parts_tab[self._cols["word"]]
        self.is_alpha = alpha_w > 0
        # counting units: token masks (None = every token) and per-token weights
        self.unit_masks = {"tokens": None, "words": ~self.is_punct,
                           "nopunctnum": ~(self.is_punct | self.is_num), "alpha": self.is_alpha}
        weights = {"alpha": alpha_w}
        self.unit_doc = {}
        for u, m in self.unit_masks.items():
            if m is None:
                self.unit_doc[u] = self.doc_len.copy()
            else:
                self.unit_doc[u] = self._per_doc_sum(weights.get(u, m))
        del alpha_w, weights
        # posting lists on disk (optional: without them anchors are found by scanning columns)
        self.inv = InvertedIndex(idx, self.N, {a: len(self._lex[a]) for a in self.attrs})
        self.matcher = Matcher(self)
        self.lock = threading.RLock()
        self._outside = {}
        self._hits_cache = LRU(24)
        self._tokmask_cache = LRU(12)
        self._freq_cache = LRU(24)
        self.problems: list[str] = []    # damaged files of the corpus, shown in Corpus info
        self.schema = schema_mod.effective(self.docs, schema_mod.load_saved(self.data_dir, self.problems))
        self._doc_attrs = self._analyse_doc_attrs()
        self.subc_path = self.data_dir / "subcorpora.json"
        self.subcorpora = self._load_subcorpora()
        self.ref_dir = Path(ref_dir) if ref_dir else self.data_dir / "reference"
        self._ref_cache = LRU(8)
        self.excl_path = self.data_dir / "excluded.json"
        self.exclusions = self._load_exclusions()
        self._dup_cache = LRU(4)
        self._dist_cache = LRU(6)
        self._ngram_cache = LRU(4)       # word lists and n-gram tables (ngrams.table)
        self._wl_order = LRU(4)          # filtered and sorted rows of a word list, for paging

    def _per_doc_sum(self, w):
        """Sum of a per-token array over each document (int64), without a corpus-length cumsum."""
        out = np.zeros(self.n_docs, np.int64)
        nonempty = self.doc_len > 0
        if nonempty.any():
            out[nonempty] = np.add.reduceat(w, self.doc_starts[:-1][nonempty], dtype=np.int64)
        return out

    # ------------------------------------------------------------------ basics
    def attr(self, name):
        return self._cols[name]

    def lexicon(self, name):
        return self._lex[name]

    def lex_index(self, name):
        d = self._lex_index.get(name)
        if d is None:
            d = self._lex_index[name] = {s: i for i, s in enumerate(self._lex[name])}
        return d

    def rank(self, name):
        r = self._rank.get(name)
        if r is None:
            lex = self._lex[name]
            order = sorted(range(len(lex)), key=lambda i: (lex[i].casefold(), lex[i]))
            r = np.empty(len(lex), np.int64)
            r[np.asarray(order, dtype=np.int64)] = np.arange(len(lex))
            self._rank[name] = r
        return r

    UNITS = ("tokens", "words", "nopunctnum", "alpha")

    def udoc(self, unit):
        if unit not in self.unit_doc:
            raise ValueError(f"Unknown counting unit {unit}")
        return self.unit_doc[unit]

    def _analyse_doc_attrs(self):
        """One entry per document attribute, from the schema: type, label, values (when there are
        at most MAX_CATEGORY_VALUES distinct ones), whether it can group documents, and for dates
        their precision. `numeric` (all values are numbers) is kept for older clients."""
        out = []
        for k, spec in self.schema["attributes"].items():
            typ = spec["type"]
            present = [v for v in (d.get(k) for d in self.docs) if v not in (None, "")]
            numeric = bool(present) and all(_num(v) is not None for v in present)
            precision, n_valid = None, len(present)
            if typ == "date":
                parsed = [schema_mod.parse_date(v) for v in present]
                ok = [x for x in parsed if x is not None]
                n_valid = len(ok)
                precs = {schema_mod.precision_of(x) for x in ok}
                precision = next((p for p in schema_mod.PRECISIONS if p in precs), None)
                def key(v):
                    p = schema_mod.parse_date(v)
                    return (0, p[0], p[1] or 0, p[2] or 0, "") if p else (1, 0, 0, 0, str(v))
            elif typ == "number":
                n_valid = sum(_num(v) is not None for v in present)
                key = lambda v: (0, _num(v), "") if _num(v) is not None else (1, 0.0, str(v))
            else:
                key = lambda v: (_num(v) if numeric else 0, str(v))
            distinct = sorted(set(present), key=key)
            values = distinct if len(distinct) <= schema_mod.MAX_CATEGORY_VALUES else None
            groupable = (values is not None and len(distinct) >= 1 and typ != "text"
                         and not (typ == "date" and precision in ("month", "day")))
            nums = [x for x in map(_num, present) if x is not None] if typ == "number" else []
            out.append({"name": k, "label": spec.get("label") or k, "type": typ, "numeric": numeric,
                        "n_values": len(distinct), "values": values, "groupable": groupable,
                        "precision": precision, "n_missing": self.n_docs - len(present),
                        "n_invalid": len(present) - n_valid,
                        **({"range": [min(nums), max(nums)],
                            "decimals": not all(float(x).is_integer() for x in nums)} if nums else {}),
                        **({"bin_origin": spec["bin_origin"]} if "bin_origin" in spec else {})})
        return out

    def attr_meta(self, name):
        return next((a for a in self._doc_attrs if a["name"] == name), None)

    def default_group_attr(self):
        """The schema's default grouping attribute, else the first category that can group
        documents, else the first attribute that can."""
        g = self.schema.get("default_group")
        a = self.attr_meta(g) if g else None
        if a and a["groupable"]:
            return g
        cand = [a for a in self._doc_attrs if a["groupable"]]
        cat = [a for a in cand if a["type"] == "category"]
        return (cat or cand or [{"name": None}])[0]["name"]

    def attr_numbers(self, name):
        """Per document: the attribute as a number (dates as fractional years), NaN when absent."""
        a = self.attr_meta(name)
        out = np.full(self.n_docs, np.nan)
        if a is None or a["type"] not in ("date", "number"):
            return out
        for i, d in enumerate(self.docs):
            v = d.get(name)
            if a["type"] == "date":
                p = schema_mod.parse_date(v)
                if p is not None:
                    out[i] = schema_mod.date_number(p)
            else:
                x = _num(v)
                if x is not None:
                    out[i] = x
        return out

    def set_schema(self, new):
        """Validate and save the user's schema (schema.json), then apply it."""
        with self.lock:
            self.schema = schema_mod.save(self.data_dir, self.docs, new)
            self._doc_attrs = self._analyse_doc_attrs()
        return self.schema

    def info(self):
        sizes = {}
        for a in self._doc_attrs:
            if a["values"] is None or not a["groupable"]:
                continue
            col = {}
            for d, ln in zip(self.docs, self.doc_len):
                v = d.get(a["name"], "")
                c = col.setdefault(v, [0, 0])
                c[0] += 1
                c[1] += int(ln)
            sizes[a["name"]] = [{"value": v, "docs": c[0], "tokens": c[1]} for v, c in
                                sorted(col.items(), key=lambda kv: (_num(kv[0]) or 0, str(kv[0])))]
        return {
            "id": self.cid,
            "hyphenated_words": self.meta.get("hyphenated_words", "split"),
            "name": self.meta.get("name", "Corpus"),
            "tokens": self.N,
            "words": int(self.N - self.is_punct.sum()),
            "units": {u: int(v.sum()) for u, v in self.unit_doc.items()},
            "docs": self.n_docs,
            "sentences": self._n_sentences(),
            "attrs": self.attrs,
            "doc_attrs": self._doc_attrs,
            "schema": self.schema,
            "time_attrs": self.time_attrs(),
            "default_group": self.default_group_attr(),
            "sizes": sizes,
            "built": self.meta.get("built"),
            "model": self.meta.get("model"),
            "reannotated_from": self.meta.get("reannotated_from"),
            "metadata_table": self.meta.get("metadata_table"),
            "encodings": self.meta.get("encodings"),
            "tagset": self.meta.get("tagset"),
            "language": self.meta.get("language"),
            "semantic_tags": self.meta.get("semantic_tags") if "sem" in self.attrs else None,
            "subcorpora": self.list_subcorpora(),
            "excluded": {"docs": int(self.excluded.sum()), "tokens": int(self.doc_len[self.excluded].sum()),
                         "units": {u: int(v[self.excluded].sum()) for u, v in self.unit_doc.items()}},
            "reference_lists": self.reference_lists(),
            "problems": self.problems,
        }

    def _n_sentences(self):
        """Sentences of the documents that are not excluded."""
        n = int(self.meta.get("n_sentences", 0))
        if not self.excluded.any():
            return n
        out = self.excluded[self.doc_id]
        return n - int(len(np.unique(self.sent[out])))

    # ------------------------------------------------------------------ patterns
    WH = {"whether", "if", "why", "how", "what", "when", "where", "who", "whom", "which"}
    NODE_POS = {"NOUN": "N", "VERB": "V", "ADJ": "ADJ", "PROPN": "N", "AUX": "V"}
    # Tags that the English pattern analyses rely on, by tagset: Penn Treebank (spaCy) and the
    # English TreeTagger tagset (Sketch Engine), where "that" as a subordinator is IN/that and
    # base-form verbs are VB (be), VH (have) and VV (other verbs).
    PATTERN_TAGS = {
        "penn": {"that": ("IN", "WDT"), "base": ("VB",), "ing": ("VBG",)},
        "tt-en": {"that": ("IN/that", "WDT"), "base": ("VB", "VH", "VV"), "ing": ("VBG", "VHG", "VVG")},
    }

    def _pattern_tags(self):
        """Tag classes for the English pattern analyses; refuses corpora in other languages."""
        lang = self.meta.get("language") or "en"
        if lang != "en":
            raise ValueError("Pattern analyses are defined for English only "
                             f"(this corpus is annotated as {lang!r})")
        pt = self.PATTERN_TAGS["tt-en" if self.meta.get("tagset") == "tt-en" else "penn"]
        return {k: (set(v), "|".join(v)) for k, v in pt.items()}

    def _pattern_cql(self, tmpl):
        pt = self._pattern_tags()
        return tmpl.replace("%THAT%", pt["that"][1]).replace("%BASE%", pt["base"][1]).replace("%ING%", pt["ing"][1])

    def _pattern_of(self, p, end, sent_id):
        """Hunston & Francis-style label for what follows a node ending at p (exclusive), and the CQL
        of that continuation. Up to two adverbs are skipped."""
        lc, pos, tag = self._lex["lc"], self._lex["pos"], self._lex["tag"]
        L, P_, T = self._cols["lc"], self._cols["pos"], self._cols["tag"]
        pt = self._pattern_tags()
        THAT, BASE, ING = pt["that"], pt["base"], pt["ing"]
        q = p
        skipped = 0
        while q < end and skipped < 2 and pos[P_[q]] == "ADV" and lc[L[q]] not in self.WH and lc[L[q]] != "not" \
                and self.sent[q] == sent_id:
            q += 1
            skipped += 1
        adv = '[pos="ADV" & lc!="whether|if|why|how|what|when|where|who|whom|which|not"]{0,2} '
        if q >= end or self.sent[q] != sent_id:
            return "(end)", None
        w, ps, tg = lc[L[q]], pos[P_[q]], tag[T[q]]
        if w == "that" and tg in THAT[0]:
            return "that", adv + f'[lc="that" & tag="{THAT[1]}"]'
        if w in self.WH:
            return "wh", adv + '[lc="whether|if|why|how|what|when|where|who|whom|which"]'
        if w == "to" and q + 1 < end and self.sent[q + 1] == sent_id and tag[T[q + 1]] in BASE[0]:
            return "to-inf", adv + f'[lc="to"] [tag="{BASE[1]}"]'
        if tg in ING[0]:
            return "-ing", adv + f'[tag="{ING[1]}"]'
        if ps == "ADP" or (w == "to"):
            if w == "to":
                return "to n", adv + f'[lc=="to"] [tag!="{BASE[1]}"]'
            return f"{w} n", adv + f'[lc=={literal(w)} & pos="ADP" & tag!="{ING[1]}"]'
        if ps in ("NOUN", "PROPN", "PRON", "DET", "NUM", "ADJ"):
            return "n", adv + (f'[pos="NOUN|PROPN|PRON|DET|NUM|ADJ" & tag!="{ING[1]}" & lc!="whether|if|why|how|what|when|where|who|whom|which" '
                               f'& !(lc="that" & tag="{THAT[1]}")]')
        if ps in ("VERB", "AUX"):
            return "+ verb", adv + f'[pos="VERB|AUX" & tag!="{ING[1]}"]'
        if ps == "PUNCT" or ps == "CCONJ":
            return "(end)", None
        return f"other ({ps})", None

    def pattern_profile(self, lemma, sid=None, group_attr=None, min_freq=2, n_sim=2000, group_subcorpora=None):
        """What follows each use of a lemma, by part of speech of the node: complementation patterns
        in the style of Hunston & Francis (2000), e.g. N that, N of n, V to-inf, ADJ about n.
        Groups: the values of group_attr, or the subcorpora group_subcorpora, which must not share
        documents (the chi-squared test needs each use in one group only)."""
        lemma = lemma.strip()
        if not lemma:
            raise ValueError("Type a lemma")
        self._pattern_tags()
        node_q = f'[lemma=={literal(lemma)}%c]'
        s, e = self.hits(node_q, sid)
        if not len(s):
            raise ValueError(f"No occurrence of the lemma {lemma}")
        pos_lex = self._lex["pos"]
        P_ = self._cols["pos"]
        de = self.doc_starts[1:][self.doc_id[s]]
        labels, cqls = [], {}
        for a, b, end in zip(s.tolist(), e.tolist(), de.tolist()):
            npos = self.NODE_POS.get(pos_lex[P_[a]], pos_lex[P_[a]])
            lab, q = self._pattern_of(b, end, self.sent[a])
            full = f"{npos} {lab}"
            labels.append(full)
            if full not in cqls:
                pos_list = [k for k, v in self.NODE_POS.items() if v == npos] or [pos_lex[P_[a]]]
                node = f'[lemma=={literal(lemma)}%c & pos="{"|".join(pos_list)}"]'
                cqls[full] = f"{node} {q} within s" if q else None
        labels = np.array(labels)
        node_pos = np.array([x.split(" ", 1)[0] for x in labels])
        uniq, cnt = np.unique(labels, return_counts=True)
        tot_pos = {p: int((node_pos == p).sum()) for p in set(node_pos.tolist())}
        size = self.size(sid)
        rows = []
        for lab, c in sorted(zip(uniq.tolist(), cnt.tolist()), key=lambda x: (-tot_pos[x[0].split(" ", 1)[0]], x[0].split(" ", 1)[0], -x[1])):
            if c < min_freq:
                continue
            npos = lab.split(" ", 1)[0]
            rows.append({"pattern": lab, "node_pos": npos, "n": int(c), "pct_pos": c / tot_pos[npos],
                         "pct_all": c / len(labels), "pm": c / size * 1e6 if size else 0, "cql": cqls.get(lab)})
        out = {"lemma": lemma, "total": int(len(labels)), "by_pos": tot_pos, "rows": rows, "size": size}
        if group_attr or group_subcorpora:
            dm = self.doc_mask(sid)
            grp = self._doc_groups(dm, group_attr, group_subcorpora, max_groups=40)
            overlap = self._overlap(grp)[0]
            G = np.array([m for _, m in grp])[:, self.doc_id[s]]        # groups × uses
            keep_lab = [r["pattern"] for r in rows]
            li = {l: k for k, l in enumerate(keep_lab)}
            x = np.array([li.get(l, -1) for l in labels])
            if overlap:   # a use counts in several groups: percentages, but no test (it needs independent groups)
                ct = {"table": [np.bincount(x[g & (x >= 0)], minlength=len(keep_lab)) for g in G]}
            else:
                ok = G.any(axis=0) & (x >= 0)
                ct = stats.crosstab(G.argmax(axis=0)[ok], x[ok], len(grp), len(keep_lab),
                                    n_sim=n_sim if ok.sum() <= 20000 else 0)
            tbl = np.array(ct["table"], float)
            gsize = [int(self.doc_len[m].sum()) for _, m in grp]
            for k, r in enumerate(rows):
                r["groups"] = [{"n": int(tbl[gk, k]), "pct": float(tbl[gk, k] / tbl[gk].sum()) if tbl[gk].sum() else None,
                                "pm": float(tbl[gk, k] / gsize[gk] * 1e6) if gsize[gk] else None,
                                "res": (ct.get("adj_residuals") or [[None] * len(rows)] * len(grp))[gk][k]} for gk in range(len(grp))]
            out["groups"] = [{"label": l, "n": int(tbl[k].sum()), "size": gsize[k]} for k, (l, _) in enumerate(grp)]
            out["test"] = {k: ct.get(k) for k in ("chi2", "df", "p", "p_sim", "cramers_v", "small_expected", "cells", "n")}
            out["overlap_docs"] = overlap
            out["group_attr"] = None if group_subcorpora else group_attr
            out["grouped_by"] = "subcorpora" if group_subcorpora else self.attr_meta(group_attr)["label"]
            out["ungrouped"] = int((~G.any(axis=0)).sum())     # uses outside every chosen subcorpus
        return out

    SHELL_PATTERNS = [
        ("N-cl (that)", "N-cl", 'NODE [lc="that" & tag="%THAT%"]', "the fear that …"),
        ("N-cl (to)", "N-cl", 'NODE [lc="to"] [tag="%BASE%"]', "the decision to …"),
        ("N-cl (wh)", "N-cl", 'NODE [lc="whether|if|why|how|what|when|where|who"]', "the question whether …"),
        ("N-be-cl", "N-be-cl", 'NODE [lemma="be"] [pos="ADV|PART"]{0,2} [lc="that|to|whether|why|how|what|when|where"]',
         "the fear is that …"),
        ("th-N", "th-N", '[lc="this|that|these|those|such" & tag!="%THAT%"] [pos="ADJ|ADV"]{0,2} NODE', "this fear …"),
        ("th-be-N", "th-be-N", '[lc="this|that|these|those|it" & tag!="%THAT%"] [lemma="be"] [pos="ADV|PART"]{0,2} '
         '[pos="DET|PRON" & lc!="no"]? [pos="ADJ|ADV"]{0,2} NODE', "this is the fear …"),
    ]

    def shell_patterns(self, nouns, sid=None, group_attr=None, group_subcorpora=None):
        """Schmid's (2000) lexico-grammatical patterns of shell nouns, for each noun lemma.
        Groups (descriptive, no test): the values of group_attr or the subcorpora group_subcorpora;
        a document in several subcorpora counts in each."""
        nouns = list(dict.fromkeys(n.strip() for n in nouns if n.strip()))
        if not nouns:
            raise ValueError("Type one or more noun lemmas")
        self._pattern_tags()
        dm = self.doc_mask(sid)
        grp = self._doc_groups(dm, group_attr, group_subcorpora, max_groups=40) if (group_attr or group_subcorpora) else []
        gsize = [int(self.doc_len[m].sum()) for _, m in grp]
        size = self.size(sid)
        rows = []
        for noun in nouns:
            node = f'[lemma=={literal(noun)}%c & pos="NOUN"]'
            s_all, _ = self.hits(node, sid)
            nall = int(len(s_all))
            g_all = [int(m[self.doc_id[s_all]].sum()) for _, m in grp]
            for label, family, tmpl, example in self.SHELL_PATTERNS:
                cql = self._pattern_cql(tmpl).replace("NODE", node) + " within s"
                s, _ = self.hits(cql, sid)
                r = {"noun": noun, "pattern": label, "family": family, "example": example, "cql": cql, "n": int(len(s)),
                     "noun_total": nall, "pct_noun": len(s) / nall if nall else None,
                     "pm": len(s) / size * 1e6 if size else 0, "docs": int(len(np.unique(self.doc_id[s]))) if len(s) else 0}
                if grp:
                    cnt = [int(m[self.doc_id[s]].sum()) for _, m in grp]
                    r["groups"] = [{"n": int(cnt[k]), "pm": float(cnt[k] / gsize[k] * 1e6) if gsize[k] else None,
                                    "pct_noun": float(cnt[k] / g_all[k]) if g_all[k] else None} for k in range(len(grp))]
                rows.append(r)
        out = {"rows": rows, "size": size, "nouns": nouns}
        if grp:
            out["groups"] = [{"label": l, "size": gsize[k]} for k, (l, _) in enumerate(grp)]
            out["group_attr"] = None if group_subcorpora else group_attr
            out["overlap_docs"] = self._overlap(grp)[0]
        return out

    # ------------------------------------------------------------------ distributional thesaurus
    POS_CLASS = {"NOUN": 0, "PROPN": 0, "VERB": 1, "ADJ": 2, "ADV": 3}
    POS_LABEL = ["N", "V", "ADJ", "ADV"]

    def _lemma_lc(self):
        if not hasattr(self, "_llc"):
            lex = self._lex["lemma"]
            low = [x.lower() for x in lex]
            names, inv = np.unique(np.array(low, dtype=object), return_inverse=True)
            self._llc = (np.asarray(inv, np.int64).ravel(), [str(x) for x in names])
            ptab = np.full(len(self._lex["pos"]), -1, np.int8)
            for i, p in enumerate(self._lex["pos"]):
                ptab[i] = self.POS_CLASS.get(p, -1)
            self._pclass = ptab[self._cols["pos"]]
        return self._llc

    def _dist_model(self, dm, window, min_freq, max_ctx=20000):
        key = ("dist", hash(dm.tobytes()), window, min_freq)
        with self.lock:
            hit = self._dist_cache.get(key)
        if hit is not None:
            return hit
        from scipy import sparse
        lmap, names = self._lemma_lc()
        keep = dm[self.doc_id] & (self._pclass >= 0) & self.is_alpha
        lc_ids = lmap[self._cols["lemma"][keep]]
        pcl = self._pclass[keep]
        sent = self.sent[keep]
        item = lc_ids * 4 + pcl
        n_tok = len(item)
        if n_tok < 100:
            return None
        ui, ic = np.unique(item, return_counts=True)
        cand = ui[ic >= min_freq]
        uc, cc = np.unique(lc_ids, return_counts=True)
        ok = cc >= min_freq
        uc, cc = uc[ok], cc[ok]
        if len(uc) > max_ctx:
            top = np.argsort(-cc, kind="stable")[:max_ctx]
            uc, cc = uc[np.sort(top)], cc[np.sort(top)]
        it_idx = np.searchsorted(cand, item)
        it_idx = np.where((it_idx < len(cand)) & (cand[np.minimum(it_idx, len(cand) - 1)] == item), it_idx, -1)
        cx_idx = np.searchsorted(uc, lc_ids)
        cx_idx = np.where((cx_idx < len(uc)) & (uc[np.minimum(cx_idx, len(uc) - 1)] == lc_ids), cx_idx, -1)
        C = sparse.csr_matrix((len(cand), len(uc)), dtype=np.float64)
        for d in range(1, window + 1):
            same = sent[d:] == sent[:-d]
            a_i, b_c = it_idx[:-d], cx_idx[d:]
            m = same & (a_i >= 0) & (b_c >= 0)
            b_i, a_c = it_idx[d:], cx_idx[:-d]
            m2 = same & (b_i >= 0) & (a_c >= 0)
            rows = np.concatenate([a_i[m], b_i[m2]])
            cols = np.concatenate([b_c[m], a_c[m2]])
            C = C + sparse.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=C.shape)
        C.sum_duplicates()
        r = np.asarray(C.sum(1)).ravel()
        col = np.asarray(C.sum(0)).ravel()
        pa = col ** 0.75
        pa = pa / pa.sum() if pa.sum() else pa
        C = C.tocoo()
        with np.errstate(divide="ignore", invalid="ignore"):
            pmi = np.log(C.data / (r[C.row] * pa[C.col]))
        okp = pmi > 0
        M = sparse.csr_matrix((pmi[okp], (C.row[okp], C.col[okp])), shape=C.shape)
        norm = np.sqrt(np.asarray(M.multiply(M).sum(1)).ravel())
        norm[norm == 0] = 1
        M = sparse.diags(1 / norm) @ M
        freq = dict(zip(ui.tolist(), ic.tolist()))
        model = {"M": M.tocsr(), "cand": cand, "ctx": uc, "names": names, "freq": np.array([freq[x] for x in cand]),
                 "n_tok": int(n_tok)}
        with self.lock:
            self._dist_cache.put(key, model)
        return model

    def _neighbours(self, model, lemma, pos, top):
        if model is None:                    # under 100 content words
            return None
        names = model["names"]
        try:
            lid = names.index(lemma.lower())
        except ValueError:
            lid = -1
        cand = model["cand"]
        rows = [k for k in range(4) if pos is None or self.POS_LABEL[k] == pos]
        best = None
        for k in rows:
            j = np.searchsorted(cand, lid * 4 + k)
            if lid >= 0 and j < len(cand) and cand[j] == lid * 4 + k:
                if best is None or model["freq"][j] > model["freq"][best]:
                    best = j
        if best is None:
            return None
        M = model["M"]
        v = M[best]
        sims = np.asarray((M @ v.T).todense()).ravel()
        sims[best] = -1
        order = np.argsort(-sims, kind="stable")[:top]
        vt = v.toarray().ravel()
        out = []
        for j in order:
            if sims[j] <= 1e-6:
                break
            prod = M[j].multiply(v)
            prod = prod.tocoo()
            sh = prod.col[np.argsort(-prod.data)[:6]]
            key = int(cand[j])
            out.append({"word": names[key // 4], "pos": self.POS_LABEL[key % 4], "sim": float(sims[j]),
                        "freq": int(model["freq"][j]), "shared": [names[int(model["ctx"][c])] for c in sh]})
        tkey = int(cand[best])
        return {"target": names[tkey // 4], "target_pos": self.POS_LABEL[tkey % 4], "target_freq": int(model["freq"][best]),
                "rows": out, "n_tok": model["n_tok"], "vocab": int(len(cand)),
                "top_contexts": [names[int(model["ctx"][c])] for c in np.argsort(-vt)[:10] if vt[c] > 0]}

    def similar_words(self, lemma, pos=None, sid=None, group_attr=None, window=4, min_freq=10, top=30,
                      group_subcorpora=None):
        lemma = lemma.strip()
        if not lemma:
            raise ValueError("Type a lemma")
        dm = self.doc_mask(sid)
        out = {"lemma": lemma, "window": window, "min_freq": min_freq}
        if group_attr or group_subcorpora:
            res = []
            grp = self._doc_groups(dm, group_attr, group_subcorpora, max_groups=12)
            for label, m in grp:
                r = self._neighbours(self._dist_model(m, window, min_freq), lemma, pos, top)
                res.append({"label": label, **(r or {"rows": [], "missing": True})})
            out["groups"] = res
            out["group_attr"] = None if group_subcorpora else group_attr
            out["overlap_docs"] = self._overlap(grp)[0]
        else:
            model = self._dist_model(dm, window, min_freq)
            if model is None:
                raise ValueError("Too few content words in this selection")
            r = self._neighbours(model, lemma, pos, top)
            if r is None:
                raise ValueError(f"{lemma} is not frequent enough here (min. frequency {min_freq})")
            out["groups"] = [{"label": self.subcorpus_name(sid), **r}]
        return out

    # ------------------------------------------------------------------ excluded documents
    def _load_exclusions(self):
        data, problem = read_json(self.excl_path)
        files = (data or {}).get("files", {})
        if problem:
            self.problems.append(problem)
        self._set_excluded(files)
        return files

    def excl_key(self, i):
        """The name of document i in excluded.json: its file, or "file #n" for the n-th document of
        that file name when several have it (chapters of a vertical file)."""
        k = self.doc_keys[i]
        return k if isinstance(k, str) else f"{k['file']} #{k['n']}"

    def _excl_index(self):
        """{name in excluded.json: document}. A bare file name shared by several documents stands
        for the last of them, as in the files written before names were numbered."""
        idx = {d["file"]: i for i, d in enumerate(self.docs)}
        idx.update((self.excl_key(i), i) for i in range(self.n_docs))
        return idx

    def _set_excluded(self, files):
        idx = self._excl_index()
        m = np.zeros(self.n_docs, bool)
        for f in files:
            if f in idx:
                m[idx[f]] = True
        self.excluded = m

    def set_exclusions(self, add=None, remove=None, clear=False):
        """add: {name: reason}; remove: [name] (see excl_key). Excluded documents are left out of every search,
        count and statistic, including the whole corpus."""
        known = self._excl_index()
        with self.lock:
            files = {} if clear else dict(self.exclusions)
            for f, why in (add or {}).items():
                if f in known:
                    files[f] = why or ""
            for f in remove or []:
                files.pop(f, None)
            if self.n_docs and len({known[f] for f in files if f in known}) >= self.n_docs:
                raise ValueError("At least one document must stay in the corpus")
            self.exclusions = files
            self._set_excluded(files)
            tmp = self.excl_path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"files": files}, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.excl_path)
            self._subcorpora_changed()
        return self.list_exclusions()

    def list_exclusions(self):
        idx = self._excl_index()
        out = []
        for f, why in self.exclusions.items():
            i = idx.get(f)
            out.append({"file": f, "reason": why, "doc": i, "meta": self.docs[i] if i is not None else None,
                        "tokens": int(self.doc_len[i]) if i is not None else None})
        return out

    # ------------------------------------------------------------------ duplicates
    def find_duplicates(self, k=5, min_sim=0.5, max_df=20, min_shared=10):
        """Exact and near-duplicate documents. Each document becomes the set of its word k-grams
        (lowercased, punctuation left out); k-grams found in more than max_df documents (formulas
        such as 'God bless the United States of America') are ignored. For every pair sharing
        k-grams: Jaccard = shared / union (same text?) and containment = shared / smaller set
        (one text inside the other?). Pairs with either measure >= min_sim are grouped into
        clusters (connected components)."""
        key = (k, min_sim, max_df, min_shared)
        with self.lock:
            hit = self._dup_cache.get(key)
        if hit is None:
            hit = self._duplicate_pairs(k, min_sim, max_df, min_shared)
            with self.lock:
                self._dup_cache.put(key, hit)
        clusters = self._duplicate_clusters(*hit)
        return {"clusters": clusters, "k": k, "min_sim": min_sim, "max_df": max_df,
                "n_pairs": len(hit[0]), "docs_involved": int(sum(len(c["docs"]) for c in clusters)),
                "by_kind": {kd: sum(1 for c in clusters if c["kind"] == kd) for kd in ("exact", "near", "overlap")}}

    def _duplicate_pairs(self, k, min_sim, max_df, min_shared):
        """(pairs, words per document, hash of each document's words) for find_duplicates."""
        keep = ~self.is_punct
        ids = self._cols["lc"][keep].astype(np.uint64)
        docs = self.doc_id[keep].astype(np.int64)
        n_d = np.bincount(docs, minlength=self.n_docs)
        cs = np.concatenate([[0], np.cumsum(n_d)])
        M = len(ids)
        # exact duplicates: hash of the whole word sequence
        P = np.uint64(1099511628211)
        # (in-place arithmetic throughout: these arrays are corpus-sized, so temporaries dominate peak memory)
        with np.errstate(over="ignore"):
            pw = np.full(max(M, 1), P, np.uint64)
            np.cumprod(pw, out=pw)
            off = np.arange(M)
            off -= cs[docs]                                   # position within the document
            term = pw[off]
            del pw, off
            term *= ids
            doc_hash = np.zeros(self.n_docs, np.uint64)
            np.add.at(doc_hash, docs, term)
            del term
        # k-gram shingles
        valid = np.arange(M) <= cs[1:][docs] - k
        h = np.zeros(M, np.uint64)
        sh = np.empty(M, np.uint64)
        with np.errstate(over="ignore"):
            for j in range(min(k, M)):          # M < k: no shingle at all
                sh[M - j:] = 0
                sh[:M - j] = ids[j:]
                h *= P
                h += sh
                h += np.uint64(j + 1)
        del sh, ids
        hv, dv = h[valid], docs[valid]
        del h, valid
        o = np.lexsort((dv, hv))
        hv, dv = hv[o], dv[o]
        first = np.r_[np.ones(min(len(hv), 1), bool), (hv[1:] != hv[:-1]) | (dv[1:] != dv[:-1])]
        hv, dv = hv[first], dv[first]                       # unique (shingle, doc)
        start = np.r_[0, np.flatnonzero(hv[1:] != hv[:-1]) + 1][:len(hv)]     # empty: every text is shorter than k
        df = np.diff(np.r_[start, len(hv)])
        informative = np.repeat(df <= max_df, df)
        size = np.bincount(dv[informative], minlength=self.n_docs)   # distinct informative k-grams per document
        keys = []
        for g in range(2, max_df + 1):
            st = start[df == g]
            if not len(st):
                continue
            block = dv[st[:, None] + np.arange(g)[None, :]]  # (n_shingles, g) documents
            for a in range(g):
                for b in range(a + 1, g):
                    keys.append(block[:, a] * self.n_docs + block[:, b])
        pairs = []
        if keys:
            allk = np.concatenate(keys)
            uk, cnt = np.unique(allk, return_counts=True)
            sel = cnt >= min_shared
            uk, cnt = uk[sel], cnt[sel]
            a, b = uk // self.n_docs, uk % self.n_docs
            sa, sb = size[a], size[b]
            jac = cnt / (sa + sb - cnt)
            con = cnt / np.minimum(sa, sb)
            ok = (jac >= min_sim) | (con >= min_sim)
            for x, y, c, j, cn in zip(a[ok], b[ok], cnt[ok], jac[ok], con[ok]):
                pairs.append({"a": int(x), "b": int(y), "shared": int(c), "jaccard": float(j), "containment": float(cn),
                              "exact": bool(doc_hash[x] == doc_hash[y] and n_d[x] == n_d[y])})
        # exact duplicates that the k-gram step may miss (short texts, very many copies)
        seen = {(p["a"], p["b"]) for p in pairs}
        order = np.lexsort((np.arange(self.n_docs), n_d, doc_hash))
        for i in range(1, len(order)):
            x, y = int(order[i - 1]), int(order[i])
            if doc_hash[x] == doc_hash[y] and n_d[x] == n_d[y] and n_d[x] > 0:
                a_, b_ = min(x, y), max(x, y)
                if (a_, b_) not in seen:
                    pairs.append({"a": a_, "b": b_, "shared": int(size[a_]), "jaccard": 1.0, "containment": 1.0, "exact": True})
                    seen.add((a_, b_))
        return pairs, n_d, doc_hash

    def _duplicate_clusters(self, pairs, n_d, doc_hash):
        """The pairs grouped into clusters. In each one a text is kept: excluded documents are not
        candidates while the cluster has others, so that its last copy is never suggested."""
        parent = list(range(self.n_docs))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for p in pairs:
            ra, rb = find(p["a"]), find(p["b"])
            if ra != rb:
                parent[rb] = ra
        groups: dict[int, list] = {}
        for p in pairs:
            groups.setdefault(find(p["a"]), []).append(p)
        clusters = []
        for root, ps in groups.items():
            members = sorted({p["a"] for p in ps} | {p["b"] for p in ps})
            # keep the longest text; on ties, the shortest file name (so "x.txt" beats "x-1.txt")
            keeper = max([d for d in members if not self.excluded[d]] or members, key=lambda d: (int(n_d[d]), -len(self.docs[d]["file"]), -d))
            sim_to_keeper = {}
            for p in ps:
                for x, y in ((p["a"], p["b"]), (p["b"], p["a"])):
                    if y == keeper:
                        sim_to_keeper[x] = p
            docs_out = []
            for d in members:
                p = sim_to_keeper.get(d)
                if p is None and d != keeper and doc_hash[d] == doc_hash[keeper] and n_d[d] == n_d[keeper]:
                    p = {"exact": True, "jaccard": 1.0, "containment": 1.0}    # only paired with another copy
                same = bool(p and (p["exact"] or p["jaccard"] >= 0.9))
                docs_out.append({"doc": d, "key": self.excl_key(d), "file": self.docs[d]["file"], "meta": self.docs[d], "words": int(n_d[d]),
                                 "start": int(self.doc_starts[d]), "keeper": d == keeper,
                                 "jaccard": p["jaccard"] if p else None, "containment": p["containment"] if p else None,
                                 "exact": p["exact"] if p else False, "suggest_exclude": d != keeper and same,
                                 "excluded": bool(self.excluded[d])})
            best = max(ps, key=lambda p: p["jaccard"])
            kind = "exact" if all(p["exact"] for p in ps) else "near" if best["jaccard"] >= 0.9 else "overlap"
            clusters.append({"kind": kind, "docs": docs_out, "pairs": ps, "max_jaccard": best["jaccard"],
                             "max_containment": max(p["containment"] for p in ps)})
        rank = {"exact": 0, "near": 1, "overlap": 2}
        clusters.sort(key=lambda c: (rank[c["kind"]], -c["max_jaccard"], -c["max_containment"]))
        return clusters

    # ------------------------------------------------------------------ subcorpora
    # Definitions and their semantics: see app/subcorpora.py.
    def _load_subcorpora(self):
        self._subc_masks = {}
        self.subc_gen = getattr(self, "subc_gen", 0) + 1
        data, problem = read_json(self.subc_path, list)
        if problem:
            self.problems.append(problem)
        return [s for s in data or [] if isinstance(s, dict) and s.get("id") and s.get("name")]

    def _save_subcorpora(self):
        tmp = self.subc_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.subcorpora, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.subc_path)

    def _subcorpora_changed(self):
        """Called with the lock held after any change to the subcorpora or the exclusions: drops
        every cached result that depends on them."""
        self._subc_masks = {}
        self.subc_gen += 1
        self._tokmask_cache.clear()
        self._hits_cache.clear()
        self._freq_cache.clear()
        # (a result still being computed is not cached: its put() compares subc_gen)
        if hasattr(self, "_ngram_cache"):
            self._ngram_cache.clear()
            self._wl_order.clear()

    @property
    def doc_keys(self):
        k = getattr(self, "_doc_keys", None)
        if k is None:
            k = self._doc_keys = subc_mod.doc_keys(self.docs)
        return k

    def _subc_entry(self, sid):
        sc = next((s for s in self.subcorpora if s["id"] == sid), None)
        if sc is None:
            raise ValueError(f"Unknown subcorpus {sid}")
        return sc

    def _definition_mask(self, entry):
        """(documents selected by a definition, before exclusions; listed documents not found)."""
        if subc_mod.kind_of(entry) == "documents":
            return subc_mod.list_mask(self.doc_keys, entry)
        return subc_mod.rule_mask(self.docs, entry), 0

    def _subc_mask(self, sid):
        hit = self._subc_masks.get(sid)
        if hit is None:
            hit = self._subc_masks[sid] = self._definition_mask(self._subc_entry(sid))
        return hit

    def _selection_size(self, raw):
        """Sizes of a selection of documents (raw = before exclusions)."""
        m = raw & ~self.excluded
        return {"docs": int(m.sum()), "tokens": int(self.doc_len[m].sum()),
                "units": {u: int(v[m].sum()) for u, v in self.unit_doc.items()},
                "excluded_docs": int((raw & self.excluded).sum())}

    def _attr_labels(self):
        return {a["name"]: a["label"] for a in self._doc_attrs}

    def list_subcorpora(self):
        out = []
        labels = self._attr_labels()
        for s in self.subcorpora:
            raw, missing = self._subc_mask(s["id"])
            out.append({**s, "kind": subc_mod.kind_of(s), **self._selection_size(raw), "missing_docs": missing,
                        "description": subc_mod.describe(s, labels)})
        return out

    def _normalise_subcorpus(self, defn):
        return subc_mod.normalise(defn, {a["name"]: a for a in self._doc_attrs}, self.doc_keys)

    def preview_subcorpus(self, defn=None, sid=None, with_ids=False):
        """Size of a definition (not saved) or of a saved subcorpus; with_ids: the documents'
        positions in the corpus (excluded documents left out)."""
        if sid:
            raw, missing = self._subc_mask(sid)
        else:
            entry = self._normalise_subcorpus(defn or {})
            raw, missing = self._definition_mask(entry)
        res = {**self._selection_size(raw), "missing_docs": missing,
               "corpus": {"docs": int((~self.excluded).sum()), "tokens": int(self.doc_len[~self.excluded].sum())}}
        if with_ids:
            res["doc_ids"] = np.flatnonzero(raw & ~self.excluded).tolist()
        return res

    def save_subcorpus(self, name, filters=None, ranges=None, sid=None, dates=None, documents=None, docs=None):
        """Create (sid None) or replace a subcorpus. documents: corpus positions of the documents
        of a list subcorpus; docs: their keys. Raises ValueError for a definition that selects no
        document (nothing is saved then)."""
        name = subc_mod.clean_name(name)
        defn = {"filters": filters or {}, "ranges": ranges or {}, "dates": dates or {}}
        if documents is not None:
            defn["documents"] = documents
        elif docs is not None:
            defn["docs"] = docs
        entry = {"id": sid or subc_mod.new_id(), "name": name, **self._normalise_subcorpus(defn)}
        if sid and not any(s["id"] == sid for s in self.subcorpora):
            raise ValueError(f"Unknown subcorpus {sid}")
        raw, _ = self._definition_mask(entry)
        if not (raw & ~self.excluded).any():
            raise ValueError("This selection contains no document: nothing was saved"
                             + (" (its documents are all excluded on the Duplicates page)" if raw.any() else ""))
        with self.lock:
            self._check_name(name, entry["id"])
            i = next((k for k, s in enumerate(self.subcorpora) if s["id"] == entry["id"]), None)
            if i is None:
                self.subcorpora.append(entry)
            else:
                self.subcorpora[i] = entry
            self._save_subcorpora()
            self._subcorpora_changed()
        return entry

    def _check_name(self, name, sid=None):
        if any(s["name"].casefold() == name.casefold() and s["id"] != sid for s in self.subcorpora):
            raise ValueError(f"A subcorpus named “{name}” already exists")

    def rename_subcorpus(self, sid, name):
        name = subc_mod.clean_name(name)
        with self.lock:
            sc = self._subc_entry(sid)
            self._check_name(name, sid)
            sc["name"] = name
            self._save_subcorpora()
            self.subc_gen += 1
        return sc

    def delete_subcorpus(self, sid):
        with self.lock:
            self.subcorpora = [s for s in self.subcorpora if s["id"] != sid]
            self._save_subcorpora()
            self._subcorpora_changed()

    def subcorpus_name(self, sid):
        if not sid or sid == "all":
            return "Whole corpus"
        return self._subc_entry(sid)["name"]

    def documents_table(self):
        """Every document: position, metadata, size and whether it is excluded."""
        return [{"i": i, "meta": d, "tokens": int(self.doc_len[i]), "excluded": bool(self.excluded[i])}
                for i, d in enumerate(self.docs)]

    def attr_values(self, name, q="", limit=200):
        """Distinct values of a document attribute containing q (case ignored), most documents
        first, with their numbers of documents and tokens (excluded documents left out)."""
        a = self.attr_meta(name)
        if a is None:
            raise ValueError(f"Unknown document attribute {name!r}")
        q = (q or "").casefold()
        col: dict[str, list[int]] = {}
        for d, ln, ex in zip(self.docs, self.doc_len, self.excluded):
            if ex:
                continue
            v = d.get(name)
            v = "" if v is None else str(v)
            c = col.setdefault(v, [0, 0])
            c[0] += 1
            c[1] += int(ln)
        items = [(v, c) for v, c in col.items() if not q or q in v.casefold()]
        items.sort(key=lambda kv: (-kv[1][0], kv[0]))
        return {"attr": name, "n_matching": len(items),
                "values": [{"value": v, "docs": c[0], "tokens": c[1]} for v, c in items[:max(1, int(limit))]]}

    def hit_documents(self, cql, sid=None, default_attr="word", flt=None, sample=None):
        """Documents containing at least one line of a concordance (after its filter and sample)."""
        s, e = self.hits(cql, sid, default_attr)
        s, e = self._apply_filter(s, e, flt)
        s, e, smp = self._apply_sample(s, e, sample)
        ids = np.unique(self.doc_id[s]).tolist() if len(s) else []
        return {"doc_ids": ids, "lines": int(len(s)), "sample": smp}

    def doc_mask(self, sid, extra_filters: dict | None = None) -> np.ndarray:
        """Documents of a subcorpus that match regexes on their attributes. When several documents
        have the same file name, `file` also takes the name of one of them, "file #n" (excl_key)."""
        m = ~self.excluded
        if sid and sid != "all":
            m = m & self._subc_mask(sid)[0]
        for k, rx in (extra_filters or {}).items():
            try:
                r = re.compile(rx)
            except re.error as ex:
                raise CQLError(f"Invalid regex in <doc {k}=...>: {ex}") from None
            m &= np.array([r.fullmatch(str(d.get(k, ""))) is not None
                           or (k == "file" and "#" in rx and r.fullmatch(self.excl_key(i)) is not None)
                           for i, d in enumerate(self.docs)])
        return m

    def token_mask(self, sid) -> np.ndarray:
        key = sid or "all"
        with self.lock:
            tm = self._tokmask_cache.get(key)
            if tm is None:
                tm = self.doc_mask(sid)[self.doc_id]
                self._tokmask_cache.put(key, tm)
        return tm

    def positions(self, doc_mask: np.ndarray) -> np.ndarray:
        if doc_mask.all():
            return np.arange(self.N, dtype=np.int64)
        idx = np.flatnonzero(doc_mask)
        return np.concatenate([np.arange(self.doc_starts[i], self.doc_starts[i + 1]) for i in idx]) \
            if len(idx) else np.zeros(0, np.int64)

    def size(self, sid) -> int:
        return int(self.doc_len[self.doc_mask(sid)].sum())

    # ------------------------------------------------------------------ queries
    def hits(self, cql: str, sid=None, default_attr="word"):
        key = (cql.strip(), sid or "all", default_attr)
        with self.lock:
            cached = self._hits_cache.get(key)
            gen = self.subc_gen
        if cached is not None:
            return cached
        q = parse(cql, set(self.attrs), default_attr)
        dm = self._query_mask(sid, q)
        s, e = self.matcher.run(q, self.query_starts(q, dm))
        res = (s, e)
        with self.lock:
            if gen == self.subc_gen:     # else a subcorpus or the exclusions changed meanwhile
                self._hits_cache.put(key, res)
        return res

    def query_starts(self, q, doc_mask: np.ndarray) -> np.ndarray:
        """Start positions to try for a parsed query in the documents of doc_mask: the
        candidates from the query's anchors (see Matcher.candidate_starts) or, when no
        anchor is selective enough, every position. Same matches either way."""
        starts = self.matcher.candidate_starts(q, int(self.doc_len[doc_mask].sum()))
        if starts is None:
            return self.positions(doc_mask)
        if not doc_mask.all():
            starts = starts[doc_mask[self.doc_id[starts]]]
        return starts

    def _query_mask(self, sid, q) -> np.ndarray:
        m = self.doc_mask(sid, q.doc_filters)
        for f in q.doc_neg_filters:
            m &= ~self.doc_mask(None, f)
        return m

    def query_doc_mask(self, cql, sid=None, default_attr="word"):
        """Documents searched by a query: the subcorpus, restricted by any `within <doc .../>`
        and `!within <doc .../>` clause."""
        return self._query_mask(sid, parse(cql, set(self.attrs), default_attr))

    @staticmethod
    def build_cql(text: str, qtype: str = "simple", match_case: bool = False) -> str:
        """Sketch Engine-style query types -> CQL."""
        text = (text or "").strip()
        if qtype == "cql":
            return text
        if not text:
            raise CQLError("Empty query")
        if qtype == "simple":
            # as in Sketch Engine: each word matches its form OR its lemma
            return Corpus.simple_to_cql(text, "word" if match_case else "lc", with_lemma=True, match_case=match_case)
        flag = "" if match_case else "%c"
        esc = lambda w: re.escape(w).replace('"', '\\"')
        words = text.split()
        if qtype == "lemma":
            return " ".join(f'[lemma="{esc(w)}"{flag}]' for w in words)
        if qtype in ("phrase", "word"):
            return " ".join(f'[word="{esc(w)}"{flag}]' for w in words)
        if qtype == "character":
            return f'[word=".*{esc(text)}.*"{flag}]'
        raise CQLError(f"Unknown query type {qtype}")

    @staticmethod
    def simple_to_cql(text: str, attr="lc", with_lemma=False, match_case=False) -> str:
        parts = []
        for w in text.split():
            rx = "".join(".*" if ch == "*" else "." if ch == "?" else re.escape(ch) for ch in w)
            if attr == "lc":
                rx = rx.lower()
            rx = rx.replace(chr(34), chr(92) + chr(34))
            if with_lemma:
                parts.append(f'[{attr}="{rx}" | lemma="{rx}"{"" if match_case else "%c"}]')
            else:
                parts.append(f'[{attr}="{rx}"]')
        if not parts:
            raise CQLError("Empty query")
        return " ".join(parts)

    def _apply_filter(self, s, e, flt):
        """Positive/negative context filter: flt = dict(attr, value, left, right, mode). With
        flt["node"] = {attr, value} instead: the hits whose own form is that value (a row of the
        frequency list by node). flt["prev"]: a filter applied before."""
        if flt and flt.get("prev"):
            s, e = self._apply_filter(s, e, flt["prev"])
        if flt and flt.get("node"):
            if not len(s):
                return s, e
            forms, inv, _ = self._node_forms(s, e, flt["node"]["attr"])
            keep = np.array([f == flt["node"]["value"] for f in forms], bool)[inv]
            return s[keep], e[keep]
        if not flt or not flt.get("value"):
            return s, e
        attr = flt.get("attr", "lemma")
        col, lex = self._cols[attr], self._lex[attr]
        try:
            rx = re.compile(flt["value"], re.IGNORECASE if flt.get("icase") else 0)
        except re.error as ex:
            raise CQLError(f"Invalid filter regex: {ex}") from None
        tab = np.fromiter((rx.fullmatch(x) is not None for x in lex), bool, len(lex))
        found = np.zeros(len(s), bool)
        offsets = [(-k, s) for k in range(1, int(flt.get("left", 5)) + 1)] + \
                  [(k - 1, e) for k in range(1, int(flt.get("right", 5)) + 1)]
        if flt.get("include_node"):
            for k in range(int((e - s).max()) if len(s) else 0):
                p = s + k
                ok = p < e
                found[ok] |= tab[col[p[ok]]]
        for off, base in offsets:
            p = base + off
            ok = (p >= 0) & (p < self.N)
            ok[ok] &= self.doc_id[p[ok]] == self.doc_id[s[ok]]
            found[ok] |= tab[col[p[ok]]]
        keep = found if flt.get("mode", "pos") == "pos" else ~found
        return s[keep], e[keep]

    NODE_TOKENS = 30     # longer matches are told apart by their first 30 tokens

    def _node_forms(self, s, e, attr):
        """The distinct forms of the hits in attr: (forms, form of each hit, hits per form)."""
        col, lex = self._cols[attr], self._lex[attr]
        L = int(min((e - s).max(), self.NODE_TOKENS))
        if L == 1:
            ids, inv, cnt = np.unique(col[s], return_inverse=True, return_counts=True)
            return [lex[i] for i in ids], np.asarray(inv).ravel(), cnt
        mat = np.full((len(s), L), -1, np.int64)
        for k in range(L):
            p = s + k
            ok = p < e
            mat[ok, k] = col[p[ok]]
        ids, inv, cnt = np.unique(mat, axis=0, return_inverse=True, return_counts=True)
        return [" ".join(lex[x] for x in row if x >= 0) for row in ids.tolist()], np.asarray(inv).ravel(), cnt

    def sample_order(self, s, seed, max_per_doc=0):
        """Seeded random order of the hits; with max_per_doc, a hit is dropped once its document has
        that many earlier hits in this order. The first n of this order are the sample, so a larger n
        keeps the lines of a smaller one. Coding projects use the same order."""
        return self.cap_order(s, np.random.default_rng(int(seed)).permutation(len(s)), max_per_doc)

    def cap_order(self, s, perm, max_per_doc=0):
        """perm (an order of the hits s) without the hits whose document already has max_per_doc
        earlier hits in it (0 = no limit)."""
        if max_per_doc and max_per_doc > 0 and len(s):
            d = self.doc_id[s[perm]]
            o = np.argsort(d, kind="stable")
            ds = d[o]
            first = np.r_[0, np.flatnonzero(ds[1:] != ds[:-1]) + 1]
            rank = np.arange(len(ds)) - np.repeat(first, np.diff(np.r_[first, len(ds)]))
            r = np.empty(len(ds), np.int64)
            r[o] = rank
            perm = perm[r < max_per_doc]
        return perm

    def _apply_sample(self, s, e, sample):
        """The sampled hits and a description of the sample (None without a sample). With
        sample["cochran"] (see sampling.from_request), n is Cochran's sample size for the
        len(s) hits and replaces sample["n"]."""
        if not sample:
            return s, e, None
        per_doc = int(sample.get("per_doc") or 0)
        seed = int(sample.get("seed") or 0)
        coch = sampling.from_request(sample.get("cochran"), len(s))
        n = coch["n"] if coch else int(sample.get("n") or 0)
        order = self.sample_order(s, seed, per_doc)
        pick = np.sort(order[:n] if n > 0 else order)
        info = {"N": int(len(s)), "n": n, "seed": seed, "per_doc": per_doc, "drawn": int(len(pick)), "eligible": int(len(order)),
                "cochran": coch}
        return s[pick], e[pick], info

    def sample_size(self, cql, sid=None, default_attr="word", flt=None, cochran=None, per_doc=0, seed=0):
        """Cochran's sample size for the hits of a query (after the filter), without drawing it.
        eligible = hits left once at most per_doc per document are kept (depends on the seed)."""
        s, e = self.hits(cql, sid, default_attr)
        s, _ = self._apply_filter(s, e, flt)
        res = sampling.from_request(cochran or {}, len(s))
        eligible = len(self.sample_order(s, seed, per_doc)) if per_doc else len(s)
        return {**res, "eligible": int(eligible), "per_doc": int(per_doc or 0)}

    def _sort(self, s, e, sort, attr):
        n = len(s)
        if sort in (None, "", "none") or n < 2:
            return np.arange(n)
        if sort == "random":
            return np.random.default_rng(12345).permutation(n)
        rank = self.rank(attr)
        col = self._cols[attr]

        def key_at(p, base):
            ok = (p >= 0) & (p < self.N)
            out = np.full(len(p), -1, np.int64)
            ok[ok] &= self.doc_id[p[ok]] == self.doc_id[base[ok]]
            out[ok] = rank[col[p[ok]]]
            return out

        if sort == "node":
            keys = [key_at(s, s), key_at(s + 1, s), key_at(e, s)]
        elif sort.startswith("left"):
            k = int(sort[4:] or 1)
            keys = [key_at(s - k - i, s) for i in range(3)] + [key_at(s, s)]
        elif sort.startswith("right"):
            k = int(sort[5:] or 1)
            keys = [key_at(e - 1 + k + i, s) for i in range(3)] + [key_at(s, s)]
        else:
            raise ValueError(f"Unknown sort {sort}")
        return np.lexsort(tuple(reversed(keys)))

    def _tokens(self, a, b, attrs=None):
        """[word, lemma, tag, pos, (sem,) ws] for each token of a..b-1."""
        attrs = attrs or (("word", "lemma", "tag", "pos") + (("sem",) if "sem" in self._cols else ()))
        a, b = int(a), int(b)
        cols = [self._cols[x][a:b] for x in attrs]
        lexs = [self._lex[x] for x in attrs]
        ws = self.ws[a:b]
        return [[lexs[j][int(cols[j][i])] for j in range(len(attrs))] + [int(ws[i])] for i in range(b - a)]

    def doc_label(self, d):
        meta = self.docs[d]
        return {k: v for k, v in meta.items()}

    def kwic(self, cql, sid=None, default_attr="word", page=1, page_size=50, sort="none",
             sort_attr="lc", ctx=8, flt=None, view="kwic", unit="tokens", sample=None):
        s, e = self.hits(cql, sid, default_attr)
        s, e = self._apply_filter(s, e, flt)
        all_hits = len(s)
        all_docs = int(len(np.unique(self.doc_id[s]))) if all_hits else 0
        s, e, sample = self._apply_sample(s, e, sample)
        order = self._sort(s, e, sort, sort_attr)
        total = len(s)
        size = int(self.udoc(unit)[self.query_doc_mask(cql, sid, default_attr)].sum())
        page = max(1, int(page))
        page_size = max(1, min(int(page_size), 500))
        sel = order[(page - 1) * page_size: page * page_size]
        lines = []
        for i in sel:
            a, b = int(s[i]), int(e[i])
            d = int(self.doc_id[a])
            ds, de = self.doc_starts[d], self.doc_starts[d + 1]
            if view == "sentence":
                ls = int(np.searchsorted(self.sent, self.sent[a], "left"))
                re_ = int(np.searchsorted(self.sent, self.sent[b - 1], "right"))
                lo, hi = max(ds, ls), min(de, re_)
            else:
                lo, hi = max(ds, a - ctx), min(de, b + ctx)
            lines.append({
                "id": int(i), "start": a, "end": b, "doc": d, "meta": self.doc_label(d),
                "dpos": a - int(ds) + 1,      # position of the node in its document, from 1
                "left": self._tokens(lo, a),
                "node": self._tokens(a, min(b, a + self.KWIC_NODE_MAX)),
                "node_more": max(0, b - a - self.KWIC_NODE_MAX),   # tokens of a long match not shown
                "right": self._tokens(b, hi),
            })
        return {"total": total, "pm": all_hits / size * 1e6 if size else 0.0, "size": size,
                "page": page, "page_size": page_size, "lines": lines,
                "docs_with_hits": int(len(np.unique(self.doc_id[s]))) if total else 0,
                "all_hits": all_hits, "all_docs": all_docs, "sample": sample}

    KWIC_NODE_MAX = 100   # tokens of a match shown in the KWIC view (a whole <s/> or <doc/> can be long)

    def kwic_all(self, cql, sid=None, default_attr="word", sort="none", sort_attr="lc", ctx=8,
                 flt=None, limit=200_000, sample=None, counts=None):
        """(sample description or None, generator of (doc, position, left, node, right)). The query,
        filter and sample are checked before the generator is returned, so errors come first.
        counts, a dict if given, receives the number of hits of the query ("hits"), of those the
        filter keeps ("filtered"), and of lines the generator yields ("lines", at most limit)."""
        s, e = self.hits(cql, sid, default_attr)
        n_hits = len(s)
        s, e = self._apply_filter(s, e, flt)
        n_filtered = len(s)
        s, e, info = self._apply_sample(s, e, sample)
        if counts is not None:
            counts.update(hits=int(n_hits), filtered=int(n_filtered), lines=int(min(len(s), limit)))
        return info, self._kwic_rows(s, e, sort, sort_attr, ctx, limit)

    def _kwic_rows(self, s, e, sort, sort_attr, ctx, limit):
        order = self._sort(s, e, sort, sort_attr)[:limit]
        lw, ws = self._lex["word"], self.ws
        wcol = self._cols["word"]

        def text(a, b):
            out = []
            for p in range(a, b):
                out.append(lw[wcol[p]])
                if p < b - 1 and ws[p]:
                    out.append(" ")
            return "".join(out)

        for i in order:
            a, b = int(s[i]), int(e[i])
            d = int(self.doc_id[a])
            ds, de = int(self.doc_starts[d]), int(self.doc_starts[d + 1])
            yield d, a, text(max(ds, a - ctx), a), text(a, b), text(b, min(de, b + ctx))

    def context(self, start, end, width=120):
        start, end = int(start), int(end)
        if not 0 <= start < end <= self.N:
            raise ValueError("This position is not in the corpus (its index was rebuilt)")
        d = int(self.doc_id[start])
        ds, de = int(self.doc_starts[d]), int(self.doc_starts[d + 1])
        a, b = max(ds, start - width), min(de, end + width)
        return {"doc": d, "meta": self.doc_label(d), "start": start, "end": end,
                "tokens": self._tokens(a, b), "offset": a,
                "at_doc_start": a == ds, "at_doc_end": b == de}

    # ------------------------------------------------------------------ ARF
    def _unit_rank(self, doc_mask, unit):
        """Position of every token in the text made of the selected documents and counting unit
        (tokens outside it get the position of the previous kept token), and that text's length."""
        keep = doc_mask[self.doc_id]
        um = self.unit_masks[unit]
        if um is not None:
            keep = keep & um
        r = np.cumsum(keep, dtype=np.int64) - 1
        return np.maximum(r, 0), int(r[-1] + 1) if len(r) else 0

    def arf_of(self, starts, doc_mask, unit, groups=None):
        rank, n = self._unit_rank(doc_mask, unit)
        g = np.zeros(len(starts), np.int64) if groups is None else np.asarray(groups)
        return stats.arf_grouped(g, rank[starts], n)

    # ------------------------------------------------------------------ frequency
    PLOT_BINS = 1000      # bins of a lane of the dispersion plot
    ROW_BINS = 100        # bins of the plot of one document (by="doc")
    MAX_LANES = 60

    def _positions_in_docs(self, s, unit):
        """Position of each hit (its first token) in its document, counted in the unit's tokens
        (a token outside the unit gets the position of the previous kept token of the document)."""
        rank, _ = self._unit_rank(np.ones(self.n_docs, bool), unit)
        before = np.concatenate([[0], np.cumsum(self.udoc(unit))])
        d = self.doc_id[s]
        return d, np.maximum(rank[s] - before[d], 0)

    def dispersion_plot(self, s, dm, unit, lane_of_doc, labels, bins=PLOT_BINS):
        """Dispersion plot (the barcode plot of Whelk in #LancsBox X or the concordance plot of
        AntConc): the documents of each lane laid end to end in corpus order, as one text of the
        unit's tokens, cut into `bins` equal bins. lane_of_doc: lane of every document, -1 = none.
        Each lane: label, size (tokens of the unit), hits, documents, the non-empty bins as
        [bin, hits] and, for at most 300 documents, the bins where its documents start."""
        ud = self.udoc(unit)
        lane_of_doc = np.where(dm, lane_of_doc, -1)
        off = np.zeros(self.n_docs, np.int64)
        lanes = []
        d, pos = self._positions_in_docs(s, unit)
        lane = lane_of_doc[d]
        for li, label in enumerate(labels):
            idx = np.flatnonzero(lane_of_doc == li)
            size = int(ud[idx].sum())
            off[idx] = np.cumsum(ud[idx]) - ud[idx]
            sel = lane == li
            lane_info = {"label": label, "size": size, "hits": int(sel.sum()), "docs": int(len(idx)), "bins": []}
            if size:
                b = np.minimum((off[d[sel]] + pos[sel]) * bins // size, bins - 1)
                cnt = np.bincount(b, minlength=bins)
                nz = np.flatnonzero(cnt)
                lane_info["bins"] = np.stack([nz, cnt[nz]], axis=1).tolist()
                if len(idx) <= 300:
                    lane_info["doc_starts"] = sorted(set((off[idx][1:] * bins // size).tolist()))
            lanes.append(lane_info)
        return {"bins": bins, "unit": unit, "lanes": lanes}

    PROG_GRID = 1000         # points of a progression curve
    PROG_EXACT = 5000        # up to this many hits, the cumulative curve is drawn from the positions
    PROG_KDE_GRID = 1 << 18  # grid of the kernel estimate (one point per token in a shorter text)
    PROG_MIN_H = 3           # smallest bandwidth, in grid steps (linear binning error below 1%)
    PROG_MAX_QUERIES = 8

    def progression(self, cqls, sid=None, default_attr="word", flt=None, unit="tokens", bandwidth=None):
        """Progression of one or more queries through the selection (the documents of the subcorpus
        searched by the first query, laid end to end in corpus order, as for ARF): x = position of a
        hit's first token among the unit's N tokens. The concordance filter applies to the first
        query only. For each query:
          - the cumulative frequency F(x) = number of hits before position x: the sorted positions
            (up to PROG_EXACT hits) or F at the PROG_GRID + 1 points k N / PROG_GRID;
          - a kernel estimate of the rate of hits along the text (stats.kde_reflected: Gaussian
            kernel reflected at both ends), per million tokens of the unit, at the PROG_GRID
            points (k + 1/2) N / PROG_GRID; its mean over the text is the query's relative
            frequency. Bandwidth: `bandwidth` tokens for every query, else Silverman's rule of
            thumb on each query's positions (stats.bw_silverman); never below PROG_MIN_H grid steps
            (3 tokens up to 262,144 tokens, N / 87,381 beyond)."""
        if not cqls:
            raise ValueError("No query")
        if len(cqls) > self.PROG_MAX_QUERIES:
            raise ValueError(f"At most {self.PROG_MAX_QUERIES} queries at once")
        dm = self.query_doc_mask(cqls[0], sid, default_attr)
        rank, n_pos = self._unit_rank(dm, unit)
        size = int(self.udoc(unit)[dm].sum())
        g = self.PROG_GRID
        m = max(1, min(self.PROG_KDE_GRID, n_pos))
        step = n_pos / m if n_pos else 1.0
        series = []
        for k, cql in enumerate(cqls):
            try:
                s, e = self.hits(cql, sid, default_attr)
            except CQLError as ex:
                raise CQLError(f"Query {k + 1} ({cql}): {ex}") from None
            if k == 0:
                s, e = self._apply_filter(s, e, flt)
            s = s[dm[self.doc_id[s]]] if len(s) else s
            pos = np.sort(rank[s]).astype(np.int64)
            n = int(len(pos))
            item = {"cql": cql, "hits": n, "pm": n / size * 1e6 if size else 0.0}
            if n <= self.PROG_EXACT:
                item["positions"] = pos.tolist()
            else:
                item["cumulative"] = np.searchsorted(pos, np.arange(g + 1) * n_pos / g, side="left").tolist()
            dens = None
            if n_pos:
                x = pos + 0.5                       # token p covers [p, p + 1)
                h0 = float(bandwidth) if bandwidth else stats.bw_silverman(x)
                if h0 is not None:
                    h = max(h0, self.PROG_MIN_H * step)
                    lam = stats.kde_reflected(x, n_pos, h, m)       # hits per token of the x axis
                    xs = (np.arange(g) + 0.5) * n_pos / g
                    grid = (np.arange(m) + 0.5) * step
                    # per million tokens of the unit, scaled so that the mean is n / size (the
                    # x axis counts a hyphenated word once, `size` once per part for "alpha")
                    vals = np.interp(xs, grid, lam) * 1e6 * (n_pos / size if size else 0)
                    dens = {"bandwidth": h, "rule": "fixed" if bandwidth else "silverman",
                            "requested": h0, "clamped": h > h0, "values": vals.tolist()}
            item["density"] = dens
            series.append(item)
        out = {"unit": unit, "size": n_pos, "unit_size": size, "docs": int(dm.sum()), "grid": g,
               "kde_grid": m, "kernel": "gaussian", "series": series}
        if dm.sum() <= 300:
            um = self.unit_masks[unit]
            per_doc = self.doc_len if um is None else np.bincount(self.doc_id[um], minlength=self.n_docs)
            out["doc_starts"] = sorted(set(np.cumsum(per_doc[dm])[:-1].tolist()))
        return out

    def frequency(self, cql, sid=None, default_attr="word", by="doc_attr", attr=None, flt=None, limit=1000,
                  unit="tokens", zero_docs=False):
        """by: "doc_attr" (one row per value of the document attribute attr), "doc" (one row per
        document, with the positions of its hits in ROW_BINS bins; zero_docs: list the documents
        without hits too) or "node" (one row per matched form). "plot" is the dispersion plot of the
        hits: one lane per value of attr (by doc_attr, at most MAX_LANES), else the whole selection."""
        s, e = self.hits(cql, sid, default_attr)
        s, e = self._apply_filter(s, e, flt)
        dm = self.query_doc_mask(cql, sid, default_attr)
        ud = self.udoc(unit)
        size = int(ud[dm].sum())
        hits_per_doc = np.bincount(self.doc_id[s], minlength=self.n_docs)
        disp = stats.dispersion(hits_per_doc[dm], ud[dm])
        summary = {"total": int(len(s)), "size": size, "pm": len(s) / size * 1e6 if size else 0,
                   "dispersion": disp}
        if len(s):
            _, _, arf = self.arf_of(s, dm, unit)
            summary["arf"] = float(arf[0])
        rows, gof = [], None
        plot = None
        if by != "doc_attr":
            plot = self.dispersion_plot(s, dm, unit, np.zeros(self.n_docs, np.int64), ["Whole selection"])
        if by == "doc_attr":
            a = attr or self.default_group_attr() or (self._doc_attrs[0]["name"] if self._doc_attrs else None)
            if a is None:
                raise ValueError("This corpus has no document metadata")
            numeric = next((x["numeric"] for x in self._doc_attrs if x["name"] == a), False)
            cats: dict[str, list] = {}
            for i in np.flatnonzero(dm):
                v = str(self.docs[i].get(a, ""))
                c = cats.setdefault(v, [0, 0, 0, 0])
                c[0] += int(hits_per_doc[i])
                c[1] += int(ud[i])
                c[2] += 1
                c[3] += int(hits_per_doc[i] > 0)
            keys = sorted(cats, key=lambda v: (_num(v) if numeric and _num(v) is not None else 0, v))
            if len(keys) <= self.MAX_LANES:
                lane_of = {k: i for i, k in enumerate(keys)}
                lod = np.array([lane_of.get(str(doc.get(a, "")), -1) for doc in self.docs], np.int64)
                plot = self.dispersion_plot(s, dm, unit, lod, [k or "(none)" for k in keys])
            for k in keys:
                h, sz, nd, nh = cats[k]
                rows.append({"value": k or "(none)", "hits": h, "size": sz, "pm": h / sz * 1e6 if sz else 0,
                             "docs": nd, "docs_with_hits": nh})
            gof = stats.goodness_of_fit([r["hits"] for r in rows], [r["size"] for r in rows])
            if gof:
                for r, ex, res in zip([r for r in rows if r["size"] > 0], gof["expected"], gof["residuals"]):
                    r["expected"] = ex
                    r["residual"] = res
        elif by == "doc":
            idx = np.flatnonzero(dm)
            if not zero_docs:
                idx = idx[hits_per_doc[idx] > 0]
            order = idx[np.argsort(-hits_per_doc[idx], kind="stable")][:limit]
            d, pos = self._positions_in_docs(s, unit)
            # bin of each hit in its own document, then the non-empty bins of each listed document
            b = np.minimum(pos * self.ROW_BINS // np.maximum(ud[d], 1), self.ROW_BINS - 1)
            key = np.unique(d * self.ROW_BINS + b, return_counts=True)
            per_doc: dict[int, list] = {}
            for k, c in zip(key[0].tolist(), key[1].tolist()):
                per_doc.setdefault(k // self.ROW_BINS, []).append([k % self.ROW_BINS, c])
            for i in order:
                rows.append({"value": self.docs[i]["file"], "name": self.excl_key(i), "doc": int(i), "meta": self.docs[i],
                             "hits": int(hits_per_doc[i]), "size": int(ud[i]),
                             "pm": hits_per_doc[i] / ud[i] * 1e6 if ud[i] else 0.0,
                             "bins": per_doc.get(int(i), [])})
            summary["docs_listed"] = int(len(order))
            summary["docs_total"] = int(len(idx))
        elif by == "node":
            a = attr or "lc"
            summary["nodes_total"] = 0
            if len(s):
                forms, inv, cnt = self._node_forms(s, e, a)
                order = np.argsort(-cnt, kind="stable")[:limit]
                gid, _, arf = self.arf_of(s, dm, unit, inv)
                arf_of = dict(zip(gid.tolist(), arf.tolist()))
                rows = [{"value": forms[i], "hits": int(cnt[i]), "arf": arf_of.get(int(i))} for i in order]
                summary["nodes_total"] = len(forms)
            summary["nodes_listed"] = len(rows)
            for r in rows:
                r["pct"] = r["hits"] / len(s) * 100 if len(s) else 0
        else:
            raise ValueError(f"Unknown frequency type {by}")
        return {"summary": summary, "rows": rows, "gof": gof, "by": by, "attr": attr, "plot": plot,
                "row_bins": self.ROW_BINS if by == "doc" else None}

    # ------------------------------------------------------------------ word lists and n-grams
    WL_SORTS = ("freq", "range", "dp", "juilland_d", "arf", "item")

    def ngram_table(self, sid, attr="lc", unit="words", n=1, skip=0, within_s=True):
        """ngrams.table for a subcorpus, cached (see ngrams.py for the definitions)."""
        within_s = bool(within_s) and n > 1
        key = (sid or "all", attr, unit, int(n), int(skip), within_s)
        with self.lock:
            hit = self._ngram_cache.get(key)
            gen = self.subc_gen
        if hit is not None:
            return hit
        res = ngrams.table(self, self.doc_mask(sid), attr, unit, int(n), int(skip), within_s)
        with self.lock:
            if gen == self.subc_gen:
                self._ngram_cache.put(key, res)
        return res

    def _wl_items(self, t, idx):
        lex = self._lex[t["attr"]]
        return [ngrams.item_string(lex, t["ids"][i]) for i in idx]

    def wordlist_order(self, sid=None, attr="lc", unit="words", n=1, skip=0, within_s=True, min_freq=1,
                       min_range=1, item_regex="", sort="freq"):
        """The table of ngram_table and the rows that pass the filters, in the order of `sort`:
        frequency, range, Juilland's D or ARF (largest first), DP (most even first) or item (alphabetical).
        Ties are broken by frequency, then alphabetically."""
        if sort not in self.WL_SORTS:
            raise ValueError(f"Unknown sort {sort}")
        gen = self.subc_gen
        t = self.ngram_table(sid, attr, unit, n, skip, within_s)
        key = (sid or "all", attr, unit, int(n), int(skip), bool(within_s) and n > 1, int(min_freq), int(min_range),
               item_regex, sort)
        with self.lock:
            hit = self._wl_order.get(key)
        if hit is not None:
            return t, hit
        rx = ngrams.compile_filter(item_regex)
        idx = np.flatnonzero((t["f"] >= min_freq) & (t["range"] >= min_range))
        strings = None
        if rx is not None or sort == "item" or n > 1:
            strings = self._wl_items(t, idx)
        if rx is not None:
            ok = np.fromiter((rx.fullmatch(s) is not None for s in strings), bool, len(strings))
            idx = idx[ok]
            strings = [s for s, o in zip(strings, ok) if o]
        if n == 1:
            alpha = self.rank(attr)[t["ids"][idx, 0]]
        else:   # alphabetical rank of the n-gram strings (casefolded, as Corpus.rank)
            order = sorted(range(len(idx)), key=lambda i: (strings[i].casefold(), strings[i]))
            alpha = np.empty(len(idx), np.int64)
            alpha[np.asarray(order, np.int64)] = np.arange(len(idx))
        f = t["f"][idx]
        if sort == "item":
            o = np.argsort(alpha, kind="stable")
        else:
            if sort in ("dp", "juilland_d") and t["dp"] is None:
                raise ValueError("Dispersion needs at least two documents")
            if sort == "dp":
                primary = t["dp"][idx]
            else:
                primary = -{"freq": t["f"], "range": t["range"], "arf": t["arf"],
                            "juilland_d": t["juilland_d"]}[sort][idx].astype(float)
            o = np.lexsort((alpha, -f, primary))
        res = idx[o]
        with self.lock:
            if gen == self.subc_gen:
                self._wl_order.put(key, res)
        return t, res

    def wl_row(self, t, i, item=None):
        N = t["N"]
        f = int(t["f"][i])
        row = {"item": item if item is not None else self._wl_items(t, [i])[0], "f": f,
               "pm": f / N * 1e6 if N else 0.0, "range": int(t["range"][i]),
               "range_pct": float(t["range"][i] / t["parts"] * 100) if t["parts"] else 0.0,
               "dp": None if t["dp"] is None else float(t["dp"][i]),
               "dp_norm": None if t["dp_norm"] is None else float(t["dp_norm"][i]),
               **{k: None if t[k] is None else _fin(t[k][i]) for k in ("sd", "cv", "juilland_d")},
               "arf": float(t["arf"][i])}
        row["cql"] = self.item_cql(t["attr"], t["ids"][i], t["skip"], t["within_s"], t["unit"])
        return row

    def item_cql(self, attr, ids, skip, within_s, unit):
        """The query that gives the lines counted for an item or an n-gram (ids in the lexicon of
        attr): in the counting unit, when some tokens of an item are outside it."""
        lex, out = self._lex[attr], self._outside_unit(attr, unit)
        return ngrams.ngram_cql(attr, [lex[int(x)] for x in ids], skip, within_s, unit,
                                () if out is None else {lex[int(x)] for x in ids if out[x]})

    def _outside_unit(self, attr, unit):
        """For each item of attr: does it have tokens outside the counting unit? None = never."""
        um = self.unit_masks[unit]
        if um is None:
            return None
        out = self._outside.get((attr, unit))
        if out is None:
            out = self._outside[(attr, unit)] = np.bincount(self._cols[attr][~um], minlength=len(self._lex[attr])) > 0
        return out

    def wordlist(self, sid=None, attr="lc", unit="words", n=1, skip=0, within_s=True, min_freq=1, min_range=1,
                 item_regex="", sort="freq", page=1, page_size=100):
        """A page of the word list (n = 1) or n-gram list of a subcorpus, with its totals."""
        if n > 1 and min_freq < 2:
            min_freq = 2   # n-grams seen once are not kept (ngrams.table)
        t, order = self.wordlist_order(sid, attr, unit, n, skip, within_s, min_freq, min_range, item_regex, sort)
        page_size = max(1, min(int(page_size), 1000))
        pages = max(1, -(-len(order) // page_size))
        page = max(1, min(int(page), pages))
        sel = order[(page - 1) * page_size: page * page_size]
        rows = [self.wl_row(t, int(i)) for i in sel]
        return {"rows": rows, "page": page, "pages": pages, "page_size": page_size, "total": int(len(order)),
                "summary": {"N": t["N"], "parts": t["parts"], "types": t["types"], "occurrences": t["occurrences"],
                            "n": t["n"], "skip": t["skip"], "within_s": t["within_s"], "attr": attr, "unit": unit,
                            "min_freq": int(min_freq), "min_range": int(min_range),
                            "subcorpus": self.subcorpus_name(sid)}}

    # ------------------------------------------------------------------ collocations
    def _freqs(self, sid, attr, unit="tokens"):
        key = (sid or "all", attr, unit)
        with self.lock:
            f = self._freq_cache.get(key)
            gen = self.subc_gen
        if f is None:
            m = self.token_mask(sid).copy()
            um = self.unit_masks[unit]
            if um is not None:
                m &= um
            f = np.bincount(self._cols[attr][m], minlength=len(self._lex[attr]))
            with self.lock:
                if gen == self.subc_gen:
                    self._freq_cache.put(key, f)
        return f

    def collocations(self, cql, sid=None, default_attr="word", attr="lemma", left=5, right=5,
                     within_s=True, exclude_punct=True, min_fab=3, min_fb=3, sort="logdice",
                     limit=200, flt=None, unit="tokens", expected="ske", min_stat=None):
        """expected: "ske" = Sketch Engine's definitions (f_AB = window positions, E = f_A f_B / N);
        "span" = span-based contingency table of Evert (2008) (see _span_table, stats.association_span).
        f_B and N are counted in the documents that the query searches (query_doc_mask).
        sort: a key of stats.CPN_STATS; min_stat: optional cut-off, collocates whose value of the
        sort statistic is below it are left out. The result's "cpn" is the collocation parameters
        notation of Brezina, McEnery & Wattam (2015) for these settings."""
        if expected not in ("ske", "span"):
            raise ValueError(f"Unknown expected-frequency model {expected}")
        _check_stat(sort)
        s, e = self.hits(cql, sid, default_attr)
        s, e = self._apply_filter(s, e, flt)
        col = self._cols[attr]
        V = len(self._lex[attr])
        f_a = len(s)
        # the sample is what the query searches: with `within <doc …>`, no hit can lie elsewhere
        dm = self.query_doc_mask(cql, sid, default_attr)
        restricted = not np.array_equal(dm, self.doc_mask(sid))
        n = int(self.udoc(unit)[dm].sum())
        flts = [_ATTR_UNITS.get(attr, attr)]
        if within_s:
            flts.append("within sentences")
        if exclude_punct:
            flts.append("punctuation excluded")
        head = {"docs_searched": int(dm.sum()) if restricted else None, "attr": attr, "sort": sort, "min_stat": min_stat, "expected": expected,
                "cpn": stats.cpn(sort, expected, min_stat, left, right, min_fb, max(1, min_fab), flts)}
        if f_a == 0:
            return {"f_a": 0, "n": n, "rows": [], "candidates": 0, **head}
        lcount = np.zeros(V, np.int64)
        rcount = np.zeros(V, np.int64)
        for side, offsets, base in (("l", range(1, left + 1), s), ("r", range(1, right + 1), e - 1)):
            for k in offsets:
                p = base - k if side == "l" else base + k
                ok = (p >= 0) & (p < self.N)
                pk = p[ok]
                sk = s[ok]
                good = self.doc_id[pk] == self.doc_id[sk]
                if within_s:
                    good &= self.sent[pk] == self.sent[sk]
                if exclude_punct:
                    good &= ~self.is_punct[pk]
                cnt = np.bincount(col[pk[good]], minlength=V)
                if side == "l":
                    lcount += cnt
                else:
                    rcount += cnt
        f_ab = lcount + rcount
        f_b = np.bincount(col[dm[self.doc_id]], minlength=V) if restricted else self._freqs(sid, attr, "tokens")
        extra = {}
        if expected == "span":
            f_ab, r1, c1, n_s = self._span_table(s, e, attr, left, right, within_s, exclude_punct,
                                                 self._unit_tokens(dm, unit))
            extra.update(span_tokens=r1, sample=n_s)
        cand = np.flatnonzero((f_ab >= max(1, min_fab)) & (f_b >= min_fb))
        if expected == "span":
            st = stats.association_span(f_ab[cand], r1, c1[cand], n_s, f_a, f_b[cand])
        else:
            st = stats.association(f_ab[cand], f_a, f_b[cand], n)
        key = np.nan_to_num(st[sort], nan=-np.inf)
        # without a cut-off, collocates whose statistic is undefined are listed last, as before
        keep = np.flatnonzero(key >= min_stat) if min_stat is not None else np.arange(len(cand))
        order = keep[np.argsort(-key[keep], kind="stable")[:limit]]
        lex = self._lex[attr]
        rows = []
        for j in order:
            i = cand[j]
            rows.append({"item": lex[i], "f_ab": int(f_ab[i]), "f_b": int(f_b[i]),
                         "left": int(lcount[i]), "right": int(rcount[i]),
                         **{k: _fin(v[j]) for k, v in st.items() if k != "freq"}})
        return {"f_a": int(f_a), "n": n, "rows": rows, "candidates": int(len(keep)), **head, **extra}

    # ------------------------------------------------------------------ keywords
    def reference_lists(self):
        if not self.ref_dir.exists():
            return []
        return sorted(p.name for p in self.ref_dir.iterdir()
                      if p.suffix.lower() in (".csv", ".tsv", ".txt") and p.is_file())

    def _reference_vector(self, name, attr):
        """Frequencies of the `attr` items in an imported list, and the size of the list's corpus. Items are
        matched as they are written, and lower-cased only against the lower-cased forms (lc)."""
        lowercase = attr == "lc"
        key = (name, attr)
        hit = self._ref_cache.get(key)
        if hit is not None:
            return hit
        path = self.ref_dir / Path(name).name
        if not path.exists():
            raise ValueError(f"Reference list {name} not found in data/reference/")
        idx = self.lex_index(attr)
        vec = np.zeros(len(self._lex[attr]), np.int64)
        ref = reflist.parse(path.read_bytes())
        total = 0
        for item, freq in ref["items"]:
            total += freq
            i = idx.get(item.lower() if lowercase else item)
            if i is not None:
                vec[i] += freq
        res = (vec, ref["total"] or total)
        self._ref_cache.put(key, res)
        return res

    def _list_note(self, name, attr):
        """Warning when a list without any capital is matched with items that have some (word, lemma):
        *American* is then absent from the reference, whatever its real frequency."""
        if attr not in ("word", "lemma"):
            return None
        items = reflist.parse((self.ref_dir / Path(name).name).read_bytes())["items"]
        if any(x != x.lower() for x, _ in items) or not any(x != x.lower() for x in self._lex[attr]):
            return None
        return ("The list has no capital letter, but the items compared do (American, I): those look absent from the "
                "reference. Use word forms (lowercased), or a list that keeps capitals.")

    def _docfreqs(self, sid, attr, unit="tokens"):
        """Number of documents of the selection in which each item occurs, and the number of documents."""
        key = ("df", sid or "all", attr, unit)
        with self.lock:
            f = self._freq_cache.get(key)
            gen = self.subc_gen
        if f is None:
            m = self.token_mask(sid).copy()
            um = self.unit_masks[unit]
            if um is not None:
                m &= um
            V = len(self._lex[attr])
            k = np.unique(self.doc_id[m].astype(np.int64) * V + self._cols[attr][m])
            f = (np.bincount(k % V, minlength=V), int(self.doc_mask(sid).sum()))
            with self.lock:
                if gen == self.subc_gen:
                    self._freq_cache.put(key, f)
        return f

    def docfreqs_in(self, other: "Corpus", sid, attr, unit):
        f, n = other._docfreqs(sid, attr, unit)
        idx = self.lex_index(attr)
        olex = other.lexicon(attr)
        nz = np.flatnonzero(f)
        mine = np.fromiter((idx.get(olex[i], -1) for i in nz), np.int64, len(nz))
        ok = mine >= 0
        return np.bincount(mine[ok], weights=f[nz][ok], minlength=len(self._lex[attr])).astype(np.int64), n

    def freqs_in(self, other: "Corpus", sid, attr, unit):
        """Frequencies of this corpus's `attr` items counted in another corpus (matched by string),
        and the total size of that corpus (all its items, matched or not)."""
        key = ("x", other.cid, id(other), other.subc_gen, sid or "all", attr, unit)
        with self.lock:
            hit = self._freq_cache.get(key)
        if hit is not None:
            return hit
        f = other._freqs(sid, attr, unit).astype(np.int64)
        idx = self.lex_index(attr)
        olex = other.lexicon(attr)
        nz = np.flatnonzero(f)
        mine = np.fromiter((idx.get(olex[i], -1) for i in nz), np.int64, len(nz))
        ok = mine >= 0
        vec = np.bincount(mine[ok], weights=f[nz][ok], minlength=len(self._lex[attr])).astype(np.int64)
        res = (vec, int(f.sum()))
        with self.lock:
            self._freq_cache.put(key, res)
        return res

    @staticmethod
    def _key_select(st, a, b, min_freq, p_max, bonferroni, direction, sort, limit):
        """Keyword selection shared by every keyness analysis. st: stats.keyness of the candidate
        items, whose focus and reference counts are a and b. Returns (the rows to list, in order;
        the significant rows; the number of tests; the threshold of p)."""
        n_tests = max(1, len(a))
        alpha = 1.0 if p_max >= 1 else (p_max / n_tests if bonferroni else p_max)
        pos = (st["ll"] > 0) & (a >= min_freq)
        neg = (st["ll"] < 0) & (b >= min_freq)
        sig = st["p"] <= alpha
        sel = {"positive": pos, "negative": neg, "both": pos | neg}[direction] & sig
        j = np.flatnonzero(sel)
        key = st.get(sort, st["ll"])[j]
        if direction == "negative":
            order = j[np.argsort(key if sort in ("ll", "log_ratio", "pct_diff", "simple_maths") else -key, kind="stable")]
        elif direction == "both":
            # simple maths is a ratio (1 = no difference): distance from 1 on a log scale
            mag = np.abs(np.log(key)) if sort == "simple_maths" else np.abs(key)
            order = j[np.argsort(-mag, kind="stable")]
        else:
            order = j[np.argsort(-key, kind="stable")]
        return order[:limit], j, n_tests, alpha

    def _shared_docs(self, focus, ref_type, ref_id, ref_corpus):
        """Documents of a chosen reference that are also in the focus (mask), or None. The tests compare two
        independent samples, so such a document is counted in the focus only: the null hypothesis (one
        frequency in both) is the same, whereas tokens counted on both sides would make G² too small."""
        if ref_type != "subcorpus" and not (ref_type == "corpus" and ref_corpus is self):
            return None
        fm, rm = self.doc_mask(focus), self.doc_mask(ref_id)
        shared = fm & rm
        if not shared.any() or (ref_id or "all") == (focus or "all"):
            return None
        if not (rm & ~fm).any():
            raise ValueError(f"Every document of the reference ({self.subcorpus_name(ref_id)}) is also in the focus "
                             f"({self.subcorpus_name(focus)}), so nothing is left to compare it with. Swap the two, or "
                             "choose another reference.")
        return shared

    def _freqs_docs(self, mask, attr, unit):
        """(frequency, number of documents) of each item in the documents of the mask."""
        m = self._unit_tokens(mask, unit)
        V = len(self._lex[attr])
        ids = self._cols[attr][m].astype(np.int64)
        docs = np.unique(self.doc_id[m].astype(np.int64) * V + ids) % V
        return np.bincount(ids, minlength=V), np.bincount(docs, minlength=V)

    def keywords(self, focus=None, ref_type="rest", ref_id=None, ref_list=None, attr="lc",
                 unit="nopunctnum", min_freq=5, item_regex="", sm_n=1.0,
                 sort="ll", direction="positive", p_max=0.05, bonferroni=True, limit=500,
                 ref_corpus: "Corpus | None" = None, basis="tokens", n=1, skip=0,
                 within_s=True):
        """Keywords (n = 1) or key n-grams / skip-grams (n >= 2, see _keywords_ngrams)."""
        if unit not in self.unit_masks:
            raise ValueError(f"Unknown counting unit {unit}")
        if attr not in self.attrs:
            raise ValueError(f"Unknown attribute {attr}")
        if n != 1 or skip:
            return self._keywords_ngrams(focus, ref_type, ref_id, attr, unit, int(n), int(skip), within_s, min_freq,
                                         item_regex, sm_n, sort, direction, p_max, bonferroni, limit, ref_corpus,
                                         basis)
        if basis == "texts":
            return self._keywords_texts(focus, ref_type, ref_id, attr, unit, min_freq, item_regex, sm_n, sort,
                                        direction, p_max, bonferroni, limit, ref_corpus)
        a = self._freqs(focus, attr, unit).astype(np.int64)
        if ref_type == "rest":
            if (focus or "all") == "all":
                raise ValueError("The focus is the whole corpus, so there is no 'rest': choose a subcorpus as focus, "
                                 "or another subcorpus or a frequency list as reference")
            b = self._freqs(None, attr, unit).astype(np.int64) - a
            ref_name = "Rest of corpus"
            d = int(b.sum())
        elif ref_type == "subcorpus":
            if (ref_id or "all") == (focus or "all"):
                raise ValueError("Focus and reference are the same subcorpus")
            b = self._freqs(ref_id, attr, unit).astype(np.int64)
            ref_name = self.subcorpus_name(ref_id)
            d = int(b.sum())
        elif ref_type == "corpus":
            if ref_corpus is None:
                raise ValueError("Choose a reference corpus")
            if ref_corpus is self and (ref_id or "all") == (focus or "all"):
                raise ValueError("Focus and reference are the same")
            b, d = self.freqs_in(ref_corpus, ref_id, attr, unit)
            ref_name = ref_corpus.meta.get("name", ref_corpus.cid) + \
                ("" if (ref_id or "all") == "all" else f" / {ref_corpus.subcorpus_name(ref_id)}")
        elif ref_type == "list":
            if not ref_list:
                raise ValueError("Choose a reference list")
            b, d = self._reference_vector(ref_list, attr)
            ref_name = ref_list
        else:
            raise ValueError(f"Unknown reference type {ref_type}")
        shared = self._shared_docs(focus, ref_type, ref_id, ref_corpus)
        if shared is not None:
            b = b - self._freqs_docs(shared, attr, unit)[0]
            d = int(b.sum())
        c = int(a.sum())
        if c == 0 or d == 0:
            raise ValueError("Focus or reference corpus is empty")
        lex = self._lex[attr]
        note = self._list_note(ref_list, attr) if ref_type == "list" else None
        cand = (a >= min_freq) | (b >= min_freq)
        if item_regex:
            try:
                rx = re.compile(item_regex)
            except re.error as ex:
                raise ValueError(f"Invalid item filter: {ex}") from None
            cand &= np.fromiter((rx.fullmatch(x) is not None for x in lex), bool, len(lex))
        idx = np.flatnonzero(cand)
        st = stats.keyness(a[idx], b[idx], c, d, sm_n)
        order, j, n_tests, alpha = self._key_select(st, a[idx], b[idx], min_freq, p_max, bonferroni, direction,
                                                    sort, limit)
        rows = [{"item": lex[idx[k]], "cql": self.item_cql(attr, [idx[k]], 0, False, unit), "focus": int(a[idx[k]]), "ref": int(b[idx[k]]),
                 **{name: float(v[k]) for name, v in st.items()}} for k in order]
        if rows:  # ARF of each item in the focus corpus
            keep = self.token_mask(focus)
            um = self.unit_masks[unit]
            if um is not None:
                keep = keep & um
            colk = self._cols[attr][keep]
            ids = idx[order]
            hit = np.isin(colk, ids)
            gid, _, arf = stats.arf_grouped(colk[hit], np.flatnonzero(hit), len(colk))
            arf_of = dict(zip(gid.tolist(), arf.tolist()))
            for r, i in zip(rows, ids):
                r["arf_focus"] = arf_of.get(int(i))
        focus_name = self.subcorpus_name(focus)
        if ref_type == "corpus":
            focus_name = self.meta.get("name", self.cid) + ("" if (focus or "all") == "all" else f" / {focus_name}")
        return {"focus_name": focus_name, "ref_name": ref_name, "focus_size": c,
                "ref_size": int(d), "n_tests": int(n_tests), "alpha": alpha, "n_significant": int(len(j)),
                "attr": attr, "rows": rows, "shared_docs": 0 if shared is None else int(shared.sum()),
                **({"ref_note": note} if note else {})}

    def _keywords_ngrams(self, focus, ref_type, ref_id, attr, unit, n, skip, within_s, min_freq, item_regex, sm_n,
                         sort, direction, p_max, bonferroni, limit, ref_corpus, basis):
        """Key n-grams and key skip-grams: the keyness statistics of keywords() on n-gram counts
        (ngrams.py). Occurrences (basis "tokens"): a, b = occurrences of the n-gram, c, d = all
        n-gram occurrences of the same kind (n, skip) in the focus and the reference. Texts:
        a, b = documents containing the n-gram, c, d = documents. Against another corpus, items
        are matched by string, as for keywords; n-grams with an item unknown in the focus corpus
        count in d but are not listed."""
        ngrams.check_params(n, skip)
        if ref_type == "list":
            raise ValueError("Key n-grams need a reference made of documents (the rest of the corpus, a subcorpus "
                             "or another corpus), not a frequency list")
        within_s = bool(within_s)
        lex = self._lex[attr]
        V = len(lex) + 1          # id len(lex): an item of the reference corpus unknown here

        def keep_of(c, dm):
            k = dm[c.doc_id]
            u = c.unit_masks[unit]
            return k & u if u is not None else k

        fm = self.doc_mask(focus)
        shared = self._shared_docs(focus, ref_type, ref_id, ref_corpus)
        if ref_type in ("rest", "subcorpus"):
            if ref_type == "rest":
                if (focus or "all") == "all":
                    raise ValueError("The focus is the whole corpus, so there is no 'rest': choose a subcorpus as "
                                     "focus, or another subcorpus as reference")
                rm = self.doc_mask(None) & ~fm
                ref_name = "Rest of corpus"
            else:
                if (ref_id or "all") == (focus or "all"):
                    raise ValueError("Focus and reference are the same subcorpus")
                rm = self.doc_mask(ref_id)
                ref_name = self.subcorpus_name(ref_id)
            if shared is not None:
                rm = rm & ~shared
            (res,), dicts, T = ngrams.count([(self, self._cols[attr], keep_of(self, fm | rm))], n, skip, within_s, V)
            g, doc, st = res
            inf, inr = fm[doc], rm[doc]
            ga, da, sa = g[inf], doc[inf], st[inf]
            gb, db = g[inr], doc[inr]
            ref_docs = self.n_docs
        elif ref_type == "corpus":
            if ref_corpus is None:
                raise ValueError("Choose a reference corpus")
            if ref_corpus is self and (ref_id or "all") == (focus or "all"):
                raise ValueError("Focus and reference are the same")
            idx = self.lex_index(attr)
            mp = np.fromiter((idx.get(x, len(lex)) for x in ref_corpus.lexicon(attr)), np.int64,
                             len(ref_corpus.lexicon(attr)))
            rm = ref_corpus.doc_mask(ref_id)
            if shared is not None:
                rm = rm & ~shared
            (fa, fb), dicts, T = ngrams.count([(self, self._cols[attr], keep_of(self, fm)),
                                               (ref_corpus, mp[ref_corpus.attr(attr)], keep_of(ref_corpus, rm))],
                                              n, skip, within_s, V)
            ga, da, sa = fa
            gb, db, _ = fb
            ref_docs = ref_corpus.n_docs
            ref_name = ref_corpus.meta.get("name", ref_corpus.cid) + \
                ("" if (ref_id or "all") == "all" else f" / {ref_corpus.subcorpus_name(ref_id)}")
        else:
            raise ValueError(f"Unknown reference type {ref_type}")
        fa_occ = np.bincount(ga, minlength=T)
        fb_occ = np.bincount(gb, minlength=T)
        if basis == "texts":
            a = np.bincount(ngrams.uniq(ga * self.n_docs + da) // self.n_docs, minlength=T)
            b = np.bincount(ngrams.uniq(gb * ref_docs + db) // ref_docs, minlength=T)
            c, d = int(fm.sum()), int(rm.sum())
        else:
            a, b = fa_occ, fb_occ
            c, d = int(a.sum()), int(b.sum())
        if c == 0 or d == 0:
            raise ValueError("Focus or reference is empty")
        cand = np.flatnonzero((a >= min_freq) | (b >= min_freq))
        ids = ngrams.decode(cand, dicts, V)
        known = (ids < len(lex)).all(axis=1)
        cand, ids = cand[known], ids[known]
        strings = [ngrams.item_string(lex, r) for r in ids]
        rx = ngrams.compile_filter(item_regex)
        if rx is not None:
            ok = np.fromiter((rx.fullmatch(x) is not None for x in strings), bool, len(strings))
            cand, ids = cand[ok], ids[ok]
            strings = [x for x, o in zip(strings, ok) if o]
        a, b = a.astype(np.int64), b.astype(np.int64)
        st = stats.keyness(a[cand], b[cand], c, d, sm_n)
        order, j, n_tests, alpha = self._key_select(st, a[cand], b[cand], min_freq, p_max, bonferroni, direction,
                                                    sort, limit)
        rows = []
        for k in order:
            t = cand[k]
            r = {"item": strings[k], "focus": int(a[t]), "ref": int(b[t]),
                 **{name: float(v[k]) for name, v in st.items()},
                 "cql": self.item_cql(attr, ids[k], skip, within_s, unit)}
            if basis == "texts":
                r.update(focus_tokens=int(fa_occ[t]), ref_tokens=int(fb_occ[t]),
                         pct_focus=a[t] / c * 100, pct_ref=b[t] / d * 100)
            rows.append(r)
        if rows and basis != "texts":   # ARF of each n-gram in the focus (text of its tokens of the unit)
            kf = keep_of(self, fm)
            rank = np.cumsum(kf, dtype=np.int64) - 1
            listed = cand[order]
            hit = np.isin(ga, listed)
            gid, _, arf = stats.arf_grouped(ga[hit], rank[sa[hit]], int(kf.sum()))
            arf_of = dict(zip(gid.tolist(), arf.tolist()))
            for r, t in zip(rows, listed):
                r["arf_focus"] = arf_of.get(int(t))
        focus_name = self.subcorpus_name(focus)
        if ref_type == "corpus":
            focus_name = self.meta.get("name", self.cid) + ("" if (focus or "all") == "all" else f" / {focus_name}")
        out = {"focus_name": focus_name, "ref_name": ref_name, "focus_size": c, "ref_size": d,
               "n_tests": int(n_tests), "alpha": alpha, "n_significant": int(len(j)), "attr": attr, "rows": rows,
               "n": n, "skip": skip, "within_s": within_s, "shared_docs": 0 if shared is None else int(shared.sum())}
        if basis == "texts":
            out["basis"] = "texts"
        return out

    def _keywords_texts(self, focus, ref_type, ref_id, attr, unit, min_freq, item_regex, sm_n, sort, direction,
                        p_max, bonferroni, limit, ref_corpus):
        """Text dispersion keyness (Egbert & Biber 2019): the same keyness statistics, computed on the
        number of texts (documents) containing each item instead of its number of occurrences."""
        a, c = self._docfreqs(focus, attr, unit)
        a = a.astype(np.int64)
        fa = self._freqs(focus, attr, unit).astype(np.int64)
        if ref_type == "rest":
            if (focus or "all") == "all":
                raise ValueError("The focus is the whole corpus, so there is no 'rest': choose a subcorpus as focus")
            b_all, n_all = self._docfreqs(None, attr, unit)
            b, d = b_all.astype(np.int64) - a, n_all - c
            fb = self._freqs(None, attr, unit).astype(np.int64) - fa
            ref_name = "Rest of corpus"
        elif ref_type == "subcorpus":
            if (ref_id or "all") == (focus or "all"):
                raise ValueError("Focus and reference are the same subcorpus")
            b, d = self._docfreqs(ref_id, attr, unit)
            b = b.astype(np.int64)
            fb = self._freqs(ref_id, attr, unit).astype(np.int64)
            ref_name = self.subcorpus_name(ref_id)
        elif ref_type == "corpus":
            if ref_corpus is None:
                raise ValueError("Choose a reference corpus")
            b, d = self.docfreqs_in(ref_corpus, ref_id, attr, unit)
            fb, _ = self.freqs_in(ref_corpus, ref_id, attr, unit)
            ref_name = ref_corpus.meta.get("name", ref_corpus.cid) + \
                ("" if (ref_id or "all") == "all" else f" / {ref_corpus.subcorpus_name(ref_id)}")
        else:
            raise ValueError("Keywords based on texts need a reference made of documents (not a frequency list)")
        shared = self._shared_docs(focus, ref_type, ref_id, ref_corpus)
        if shared is not None:
            sf, sdf = self._freqs_docs(shared, attr, unit)
            fb, b, d = fb - sf, b - sdf, d - int(shared.sum())
        if c == 0 or d == 0:
            raise ValueError("Focus or reference has no documents")
        lex = self._lex[attr]
        cand = (a >= min_freq) | (b >= min_freq)
        if item_regex:
            try:
                rx = re.compile(item_regex)
            except re.error as ex:
                raise ValueError(f"Invalid item filter: {ex}") from None
            cand &= np.fromiter((rx.fullmatch(x) is not None for x in lex), bool, len(lex))
        idx = np.flatnonzero(cand)
        st = stats.keyness(a[idx], b[idx], c, d, sm_n)
        order, j, n_tests, alpha = self._key_select(st, a[idx], b[idx], min_freq, p_max, bonferroni, direction,
                                                    sort, limit)
        rows = [{"item": lex[idx[k]], "cql": self.item_cql(attr, [idx[k]], 0, False, unit), "focus": int(a[idx[k]]), "ref": int(b[idx[k]]),
                 "focus_tokens": int(fa[idx[k]]), "ref_tokens": int(fb[idx[k]]),
                 "pct_focus": a[idx[k]] / c * 100, "pct_ref": b[idx[k]] / d * 100,
                 **{name: float(v[k]) for name, v in st.items()}} for k in order]
        focus_name = self.subcorpus_name(focus)
        if ref_type == "corpus":
            focus_name = self.meta.get("name", self.cid) + ("" if (focus or "all") == "all" else f" / {focus_name}")
        return {"focus_name": focus_name, "ref_name": ref_name, "focus_size": int(c), "ref_size": int(d),
                "n_tests": int(n_tests), "alpha": alpha, "n_significant": int(len(j)), "attr": attr, "rows": rows,
                "basis": "texts", "shared_docs": 0 if shared is None else int(shared.sum())}

    # ------------------------------------------------------------------ group comparisons
    # ------------------------------------------------------------------ units of observation
    # Text-level statistics treat each unit as an independent observation. When documents are
    # nested in larger units (chapters in works, works in authors: the schema's `levels`), the
    # documents of one unit are not independent, and tests on documents understate the variance
    # (pseudo-replication). The unit of observation is then the outermost level that is nested
    # in the groups compared: its documents are pooled (hits and sizes summed) and the pooled
    # units are tested; the bootstrap resamples units with replacement and keeps each unit's
    # documents as they are, which is the strategy recommended for hierarchical data by Davison
    # & Hinkley (1997: section 3.8) and Ren et al. (2010).
    def _cluster_codes(self, attr):
        """Integer code per document for the values of attr; a document without a value is a
        unit of its own (negative code)."""
        col = [d.get(attr) for d in self.docs]
        index: dict[str, int] = {}
        out = np.empty(self.n_docs, np.int64)
        for i, v in enumerate(col):
            if v in (None, ""):
                out[i] = -1 - i
            else:
                out[i] = index.setdefault(str(v), len(index))
        return out

    @staticmethod
    def _crossing(codes, masks):
        """(number of units with documents in more than one group, number of distinct units)."""
        groups_of: dict[int, set] = {}
        for g, m in enumerate(masks):
            for c in np.unique(codes[m]).tolist():
                groups_of.setdefault(c, set()).add(g)
        return sum(len(v) > 1 for v in groups_of.values()), len(groups_of)

    def resolve_units(self, cluster, masks, group_attr=None):
        """Unit of observation for text-level statistics over the document masks `masks`.
        cluster: "auto" (default: the outermost schema level, other than the grouping
        attribute, whose units each fall in a single group and that has more units than there
        are groups), "documents" / None, or an attribute name (used even if crossed).
        Returns (codes or None, description)."""
        masks = [m for m in masks if m.any()]
        if cluster in (None, "", "none", "documents", "document"):
            return None, {"attr": None, "label": "documents", "mode": "documents", "crossed": 0}
        if cluster == "auto":
            crossing_levels = []
            for lv in self.schema.get("levels") or []:
                if lv == group_attr or self.attr_meta(lv) is None:
                    continue
                codes = self._cluster_codes(lv)
                crossed, n_units = self._crossing(codes, masks)
                if crossed == 0 and n_units > len(masks):
                    return codes, {"attr": lv, "label": self.attr_meta(lv)["label"], "mode": "auto",
                                   "crossed": 0}
                # a level above the groups (each group inside one of its units) is no problem;
                # one that cuts across the groups is
                if crossed and any(len(np.unique(codes[m])) > 1 for m in masks):
                    crossing_levels.append(self.attr_meta(lv)["label"])
            note = None
            if crossing_levels:
                note = (f"{', '.join(crossing_levels)} cut(s) across these groups, so no level of the hierarchy "
                        "can be the unit: documents are, and documents of the same unit are treated as "
                        "independent.")
            return None, {"attr": None, "label": "documents", "mode": "auto", "crossed": 0, "note": note}
        meta = self.attr_meta(cluster)
        if meta is None:
            raise ValueError(f"Unknown attribute {cluster}")
        codes = self._cluster_codes(cluster)
        crossed, _ = self._crossing(codes, masks)
        note = None
        if crossed:
            note = (f"{crossed} {meta['label']} value(s) have documents in more than one group: their "
                    "documents are pooled within each group, and the groups are not independent samples.")
        return codes, {"attr": cluster, "label": meta["label"], "mode": "chosen", "crossed": int(crossed),
                       "note": note}

    @staticmethod
    def _pool_units(codes, idx, *cols):
        """Sum each per-document column over the units of the documents idx (unchanged when
        codes is None). Returns the pooled columns, in the order of the units' codes."""
        if codes is None:
            return cols
        _, inv = np.unique(codes[idx], return_inverse=True)
        inv = np.asarray(inv).ravel()
        n = int(inv.max()) + 1 if len(inv) else 0
        return tuple(np.bincount(inv, weights=np.asarray(c, float), minlength=n) for c in cols)

    MAX_PAIR_GROUPS = 12     # groups compared two by two: 66 pairs

    def compare(self, cql, sid=None, default_attr="word", flt=None, unit="tokens", group_attr=None,
                group_subcorpora=None, min_size=0, n_boot=2000, seed=12345, cluster="auto"):
        """Compare the frequency of a query between groups of documents, at corpus level
        (log-likelihood, Log Ratio with CI) and at text level (relative frequencies per unit of
        observation: Kruskal-Wallis, Mann-Whitney U, Welch's t, bootstrap over units). The unit
        is the document, or a level of the hierarchy that contains documents (resolve_units)."""
        s, e = self.hits(cql, sid, default_attr)
        s, e = self._apply_filter(s, e, flt)
        base = self.query_doc_mask(cql, sid, default_attr)
        ud = self.udoc(unit)
        hits_doc = np.bincount(self.doc_id[s], minlength=self.n_docs)
        usable = base & (ud >= max(1, int(min_size)))
        excluded = int((base & ~usable).sum())

        groups = []  # (label, doc mask)
        if group_subcorpora:
            for g in group_subcorpora:
                groups.append((self.subcorpus_name(g), self.doc_mask(g)))
        else:
            attr = group_attr or self.default_group_attr()
            meta = self.attr_meta(attr)
            if meta is None:
                raise ValueError("Choose a metadata attribute to group documents by")
            vals = [str(v) for v in (meta["values"] or [])]
            present = sorted({str(self.docs[i].get(attr, "")) for i in np.flatnonzero(usable)},
                             key=lambda v: (vals.index(v) if v in vals else 10**9, v))
            if len(present) > self.MAX_PAIR_GROUPS:
                raise ValueError(f"{attr} has {len(present)} values in this selection: too many groups to compare "
                                 "pairwise. Use subcorpora (e.g. year ranges) instead.")
            col = np.array([str(d.get(attr, "")) for d in self.docs])
            for v in present:
                groups.append((v or "(none)", col == v))
        if len(groups) < 2:
            raise ValueError("At least two groups with documents are needed")

        masks = [m & usable for _, m in groups]
        overlap = int((np.sum(masks, axis=0) > 1).sum())
        codes, units = self.resolve_units(cluster, masks, None if group_subcorpora else attr)
        rng = np.random.default_rng(seed)
        G = []
        for (label, _), m in zip(groups, masks):
            idx = np.flatnonzero(m)
            h, z = hits_doc[idx], ud[idx]
            H, Z = int(h.sum()), int(z.sum())
            hu, zu = self._pool_units(codes, idx, h, z)
            rel = hu / zu * 1e6 if len(idx) else np.zeros(0)
            G.append({"label": label, "docs": int(len(idx)), "docs_with_hits": int((h > 0).sum()), "hits": H,
                      "units": int(len(hu)), "units_with_hits": int((hu > 0).sum()),
                      "size": Z, "pm": H / Z * 1e6 if Z else 0.0, "rel": rel,
                      "boot": stats.bootstrap_rel(hu, zu, n_boot, rng) * 1e6 if len(idx) and n_boot else None,
                      "hu": hu, "zu": zu, "desc": stats.describe(rel)})
        if sum(g["docs"] > 0 for g in G) < 2:
            raise ValueError("At least two groups with documents are needed")
        # the bootstrap test over few units rejects too often (simulated in docs/metadata.md: about
        # 10% instead of 5% with 6 units per group, 8% with 12): flag it; the permutation test keeps
        # the nominal level when the units are exchangeable under H0
        units["min_units"] = int(min(g["units"] for g in G if g["docs"]))
        units["few_units"] = bool(n_boot) and units["min_units"] < 20

        # no test between groups that share documents: the samples would not be independent. Their
        # frequencies and effect sizes describe them all the same.
        clash = self._overlap_pairs([(l, m) for (l, _), m in zip(groups, masks)])
        kw = stats.kruskal([g["rel"] for g in G if g["docs"]]) if len(G) > 2 and not clash else None
        prng = np.random.default_rng([seed, 1])      # permutations: own stream, bootstrap unchanged
        pairs = []
        for i in range(len(G)):
            for j in range(i + 1, len(G)):
                A, B = G[i], G[j]
                if not A["docs"] or not B["docs"]:
                    continue
                k = stats.keyness(np.array([A["hits"]]), np.array([B["hits"]]), A["size"], B["size"])
                lr, lo, hi = stats.log_ratio_ci(A["hits"], B["hits"], A["size"], B["size"])
                row = {"a": A["label"], "b": B["label"], "pm_a": A["pm"], "pm_b": B["pm"],
                       "ll": float(k["ll"][0]), "ll_p": float(k["p"][0]), "lr": lr, "lr_lo": lo, "lr_hi": hi,
                       "mean_a": A["desc"]["mean"], "mean_b": B["desc"]["mean"],
                       "median_a": A["desc"]["median"], "median_b": B["desc"]["median"],
                       **stats.text_level_pair(A["rel"], B["rel"])}
                row["shared_docs"] = clash.get((i, j), 0)
                if row["shared_docs"]:
                    row.update({k: None for k in ("ll", "ll_p", "lr_lo", "lr_hi", "mw_u", "mw_p", "welch_t", "welch_p")})
                elif A["boot"] is not None and B["boot"] is not None:
                    if min(A["units"], B["units"]) > 1:
                        row.update(stats.bootstrap_pair(A["boot"], B["boot"]))
                    else:         # resampling a single unit always gives it back: no variation to test
                        row.update(boot_p=None, boot_lr_lo=None, boot_lr_hi=None)
                    row.update(stats.permutation_pair(A["hu"], A["zu"], B["hu"], B["zu"], n_boot, prng))
                pairs.append(row)
        m = max(1, sum(not r["shared_docs"] for r in pairs))      # the pairs tested
        for r in pairs:
            for key in ("ll_p", "mw_p", "welch_p", "boot_p", "perm_p"):
                if r.get(key) is not None:
                    r[key + "_adj"] = min(1.0, r[key] * m)
        out_groups = []
        for g in G:
            out_groups.append({k: v for k, v in g.items() if k not in ("rel", "boot", "hu", "zu")})
        return {"groups": out_groups, "pairs": pairs, "kruskal": kw, "n_pairs": m, "excluded_small": excluded,
                "min_size": int(min_size), "overlap_docs": overlap, "n_boot": int(n_boot), "unit": unit,
                "total_hits": int(len(s)), "units": units}

    # ------------------------------------------------------------------ lexical diversity
    def lexical_diversity(self, sid=None, attr="lc", unit="words", window=500, group_attr=None,
                          group_subcorpora=None, min_size=0, max_groups=40, cluster="auto"):
        """Per document and per group: tokens, types, TTR, Dugast's Uber index and MATTR
        (Covington & McFall 2010; windows never cross documents). Text-level tests on the
        per-unit values: Kruskal-Wallis, pairwise Mann-Whitney U (Bonferroni). The unit is the
        document, or a level of the hierarchy (resolve_units): a unit's MATTR is then the mean
        type count over all the windows of its documents divided by W (the windows of longer
        documents weigh more, as in the group values), and its Uber index the mean of its
        documents' indices."""
        if unit not in self.unit_masks:
            raise ValueError(f"Unknown counting unit {unit}")
        W = int(window)
        base = self.doc_mask(sid)
        keep = self.token_mask(sid)
        um = self.unit_masks[unit]
        if um is not None:
            keep = keep & um
        ids = self._cols[attr][keep].astype(np.int64)
        docs = self.doc_id[keep].astype(np.int64)
        M = len(ids)
        if M == 0:
            raise ValueError("No tokens in this selection")
        V = len(self._lex[attr])
        n_d = np.bincount(docs, minlength=self.n_docs)
        cs = np.concatenate([[0], np.cumsum(n_d)])
        # previous / next occurrence of the same type in the same document
        key = docs * V + ids
        o = np.argsort(key, kind="stable")
        ks = key[o]
        same = ks[1:] == ks[:-1]
        prev = np.full(M, -1, np.int64)
        nxt = np.full(M, np.iinfo(np.int64).max // 2, np.int64)
        prev[o[1:][same]] = o[:-1][same]
        nxt[o[:-1][same]] = o[1:][same]
        del key, ks, o
        first = prev < 0
        types_d = np.bincount(docs[first], minlength=self.n_docs)
        # MATTR: number of types in the window [s, s+W) for every s; D(s+1) = D(s) - [next(s) >= s+W] + [prev(s+W) <= s]
        end_t = cs[1:][docs]                                  # end (exclusive) of each token's document
        t = np.arange(M, dtype=np.int64)
        valid = t <= end_t - W - 1                            # t has a successor window
        tv = t[valid]
        delta = -(nxt[tv] >= tv + W).astype(np.int64) + (prev[tv + W] <= tv).astype(np.int64)
        wsum = np.bincount(docs[valid], weights=delta * (end_t[valid] - W - tv), minlength=self.n_docs)
        F = np.concatenate([[0], np.cumsum(first, dtype=np.int64)])
        long = n_d >= W
        starts = cs[:-1]
        d0 = np.zeros(self.n_docs)
        d0[long] = F[starts[long] + W] - F[starts[long]]
        nwin = np.where(long, n_d - W + 1, 0)
        sum_d = nwin * d0 + wsum                               # sum over windows of the number of types
        with np.errstate(all="ignore"):
            mattr_d = np.where(long, sum_d / (nwin * W), np.nan)
            ttr_d = np.where(n_d > 0, types_d / n_d, np.nan)
        uber_d = stats.uber(n_d, types_d)

        usable = base & (n_d >= max(1, int(min_size)))
        excluded = int((base & ~usable).sum())

        codes = None
        units = {"attr": None, "label": "documents", "mode": "documents", "crossed": 0}

        def unit_values(idx):
            """Per unit of observation: MATTR (documents of at least W tokens) and Uber index."""
            if codes is None:
                mat, ub = mattr_d[idx], uber_d[idx]
                return mat[~np.isnan(mat)], ub[~np.isnan(ub)]
            li = idx[long[idx]]
            sw, nw_ = self._pool_units(codes, li, sum_d[li], nwin[li])
            mat = sw / (nw_ * W) if len(li) else np.zeros(0)
            ui = idx[~np.isnan(uber_d[idx])]
            su, cnt = self._pool_units(codes, ui, uber_d[ui], np.ones(len(ui)))
            ub = su / cnt if len(ui) else np.zeros(0)
            return mat, ub

        def summarise(label, m):
            idx = np.flatnonzero(m)
            n = int(n_d[idx].sum())
            tm = m[docs]
            v = int(np.count_nonzero(np.bincount(ids[tm], minlength=V))) if n else 0
            nw = int(nwin[idx].sum())
            mat, ub = unit_values(idx)
            return {"label": label, "docs": int(len(idx)), "docs_mattr": int(long[idx].sum()), "tokens": n, "types": v,
                    "ttr": v / n if n else None, "uber": float(stats.uber(n, v)) if n and v < n else None,
                    "mattr": float(sum_d[idx].sum() / (nw * W)) if nw else None,
                    "units_mattr": int(len(mat)), "units_uber": int(len(ub)),
                    "desc_mattr": stats.describe(mat), "desc_uber": stats.describe(ub),
                    "_mattr": mat, "_uber": ub}

        groups, tests, trend = [], {}, None
        grouped = bool(group_attr or group_subcorpora)
        if grouped:
            dg = self._doc_groups(usable, group_attr, group_subcorpora, max_groups)
            codes, units = self.resolve_units(cluster, [m for _, m in dg], None if group_subcorpora else group_attr)
        overall = summarise("All", usable)
        if grouped:
            G = [summarise(l, m) for l, m in dg]
            groups = G
            clash = {(dg[i][0], dg[j][0]) for i, j in self._overlap_pairs(dg)}
            for metric in ("mattr", "uber"):
                vals = [(g["label"], g["_" + metric]) for g in G if len(g["_" + metric])]
                tests[metric] = {"kruskal": stats.kruskal([v for _, v in vals]) if len(vals) > 2 and not clash else None,
                                 "pairs": stats.pairwise_mw(vals, clash) if len(vals) <= self.MAX_PAIR_GROUPS else []}
            meta = self.attr_meta(group_attr) if group_attr else None
            if meta and meta["type"] in ("date", "number"):
                idx = np.flatnonzero(usable & long)
                xs = self.attr_numbers(group_attr)[idx]
                idx = idx[~np.isnan(xs)]
                if codes is None:
                    x, y = self.attr_numbers(group_attr)[idx], mattr_d[idx]
                else:     # per unit: mean time of its documents, pooled MATTR
                    sx, cnt, sw, nw_ = self._pool_units(codes, idx, self.attr_numbers(group_attr)[idx],
                                                        np.ones(len(idx)), sum_d[idx], nwin[idx])
                    x, y = sx / cnt, sw / (nw_ * W)
                trend = {"attr": group_attr, "mattr": stats.spearman(x, y)}
        label_of = {}
        if grouped:
            for l, m in dg:
                for i in np.flatnonzero(m):
                    label_of.setdefault(int(i), l)
        rows = []
        for i in np.flatnonzero(usable):
            rows.append({"doc": int(i), "file": self.docs[i]["file"], "group": label_of.get(int(i)),
                         "tokens": int(n_d[i]), "types": int(types_d[i]),
                         "ttr": None if np.isnan(ttr_d[i]) else float(ttr_d[i]),
                         "uber": None if np.isnan(uber_d[i]) else float(uber_d[i]),
                         "mattr": None if np.isnan(mattr_d[i]) else float(mattr_d[i])})
        strip = lambda g: {k: v for k, v in g.items() if not k.startswith("_")}
        return {"overall": strip(overall), "groups": [strip(g) for g in groups], "tests": tests, "trend": trend,
                "docs": rows, "window": W, "attr": attr, "unit": unit, "excluded_small": excluded,
                "min_size": int(min_size), "short_docs": int((usable & ~long).sum()), "units": units,
                "overlap_docs": self._overlap(dg)[0] if grouped else 0}

    # ------------------------------------------------------------------ change over time
    def time_attrs(self):
        """Attributes that can serve as a time axis: dates (most precise first), then numbers.
        The schema's default_time comes first."""
        rank = {"day": 0, "month": 1, "year": 2}
        dates = sorted((a for a in self._doc_attrs if a["type"] == "date" and a["precision"]),
                       key=lambda a: rank[a["precision"]])
        nums = [a for a in self._doc_attrs if a["type"] == "number" and a["n_missing"] + a["n_invalid"] < self.n_docs]
        out = [a["name"] for a in dates + nums]
        d = self.schema.get("default_time")
        if d in out:
            out.remove(d)
            out.insert(0, d)
        return out

    def _periods(self, attr, granularity="year", bin_size=1):
        """Per document: (sort key, label, exact time as a number) or None (no valid value).
        Bins of `bin_size` years (dates) or units (numbers) start at origin + k * bin_size, where
        origin is the attribute's bin_origin in the schema (default 0: 1850-1859 for decades)."""
        a = self.attr_meta(attr)
        if a is None:
            raise ValueError(f"Unknown attribute {attr}")
        if a["type"] not in ("date", "number"):
            raise ValueError(f"{a['label']} is not a date or a number: it cannot be used as time")
        b = float(bin_size)
        if not (np.isfinite(b) and b > 0):
            raise ValueError("The size of the periods must be a positive number")
        if a["type"] == "date":
            b = max(1, int(b))
        origin = float(a.get("bin_origin", 0))
        # a decimal size is not exact in binary (0.3 / 0.1 = 2.9999…): a value within 1e-9 bin of a limit is on it
        start = lambda v: origin + np.floor((v - origin) / b + 1e-9) * b
        res = [None] * self.n_docs
        if a["type"] == "date":
            if granularity not in ("year", "quarter", "month"):
                raise ValueError(f"Unknown granularity {granularity}")
            if granularity != "year" and a["precision"] == "year":
                raise ValueError(f"{a['label']} has documents dated by year only: "
                                 f"choose years, not {granularity}s")
            for i, d in enumerate(self.docs):
                p = schema_mod.parse_date(d.get(attr))
                if p is None:
                    continue
                y, mo = p[0], p[1]
                t = schema_mod.date_number(p)
                if granularity == "month":
                    res[i] = (y + (mo - 1) / 12, f"{y}-{mo:02d}", t)
                elif granularity == "quarter":
                    q = (mo - 1) // 3 + 1
                    res[i] = (y + (q - 1) / 4, f"{y}-Q{q}", t)
                else:
                    k = int(start(y))
                    res[i] = (k, str(k) if b == 1 else f"{k}–{k + b - 1}", t)
            return res
        vals = [_num(d.get(attr)) for d in self.docs]
        present = [v for v in vals if v is not None]
        if not present:
            raise ValueError(f"{a['label']} has no numeric values")
        integers = all(float(v).is_integer() for v in present) and origin.is_integer() and b.is_integer()
        for i, v in enumerate(vals):
            if v is None:
                continue
            k = float(f"{start(v):.12g}")         # 0.30000000000000004 -> 0.3
            if b == 1 and integers:
                lab = f"{k:.12g}"
            elif integers:
                lab = f"{k:.12g}–{k + b - 1:.12g}"
            else:
                lab = f"[{k:.12g}, {k + b:.12g})"
            res[i] = (k, lab, v)
        return res

    def _period_groups(self, dm, attr, granularity, bin_size):
        per = self._periods(attr, granularity, bin_size)
        keys = {}
        for i in np.flatnonzero(dm):
            if per[i] is None:
                continue
            keys.setdefault((per[i][0], per[i][1]), []).append(i)
        ordered = sorted(keys.items(), key=lambda kv: kv[0][0])
        return per, [(k[0], k[1], np.asarray(v, dtype=np.int64)) for k, v in ordered]

    def over_time(self, cql, sid=None, default_attr="word", flt=None, unit="tokens", time_attr=None,
                  granularity="year", bin_size=1, band_attr=None, frac=0.5, n_boot=1000, min_size=0, seed=7,
                  cluster="auto", band_subcorpora=None):
        """Frequency per period with bootstrap 95% CIs (units of observation resampled within
        each period), LOWESS fit, peaks/troughs, Mann-Kendall trend over periods, and Spearman's
        rho between the time and the relative frequency of each unit (resolve_units: documents,
        or a level of the hierarchy whose units fall in single periods; a unit's time is the mean
        time of its documents)."""
        s, e = self.hits(cql, sid, default_attr)
        s, e = self._apply_filter(s, e, flt)
        ta = self.time_attrs()
        if not ta:
            raise ValueError("This corpus has no date or numeric metadata to use as time")
        time_attr = time_attr or ta[0]
        dm = self.query_doc_mask(cql, sid, default_attr)
        ud = self.udoc(unit)
        dm &= ud >= max(1, int(min_size))
        hits_doc = np.bincount(self.doc_id[s], minlength=self.n_docs)
        per, groups = self._period_groups(dm, time_attr, granularity, bin_size)
        if len(groups) < 2:
            raise ValueError("Fewer than two time periods in this selection")
        pmasks = []
        for _, _, idx in groups:
            m = np.zeros(self.n_docs, bool)
            m[idx] = True
            pmasks.append(m)
        codes, units = self.resolve_units(cluster, pmasks, time_attr)
        rng = np.random.default_rng(seed)
        rows = []
        tu, ru = [], []
        # bands (descriptive): each period is labelled by the value of band_attr, or the subcorpus
        # among band_subcorpora, that holds most of its documents
        band_masks = [(self.subcorpus_name(b), self.doc_mask(b)) for b in band_subcorpora or []]
        for key, label, idx in groups:
            h, z = hits_doc[idx], ud[idx]
            H, Z = int(h.sum()), int(z.sum())
            t = np.array([per[i][2] for i in idx], float)
            hu, zu, st, cnt = self._pool_units(codes, idx, h, z, t, np.ones(len(idx)))
            tu.append(st / cnt)
            ru.append(hu / zu * 1e6)
            row = {"key": float(key), "label": label, "docs": int(len(idx)), "docs_with_hits": int((h > 0).sum()),
                   "units": int(len(hu)), "hits": H, "size": Z, "pm": H / Z * 1e6 if Z else 0.0}
            if n_boot and len(hu) > 1:
                bs = stats.bootstrap_rel(hu, zu, n_boot, rng) * 1e6
                b_lo, b_hi = (float(v) for v in np.percentile(bs, [2.5, 97.5]))
                # the percentile bootstrap collapses with few hits (all units at 0 hits: [0, 0]); the
                # exact Poisson interval of the pooled count is the least uncertainty a count has, so
                # the interval is the wider of the two at each end
                p_lo, p_hi = (v / Z * 1e6 for v in stats.poisson_ci(H))
                row["ci_lo"], row["ci_hi"] = min(b_lo, p_lo), max(b_hi, p_hi)
                row["ci_poisson"] = p_lo < b_lo or p_hi > b_hi
            else:
                row["ci_lo"] = row["ci_hi"] = None
                row["ci_poisson"] = False
            if band_masks:
                cnt = {l: int(m[idx].sum()) for l, m in band_masks}
                rest = int((~np.any([m[idx] for _, m in band_masks], axis=0)).sum())
                if rest:
                    cnt["(none)"] = rest
                cnt = {k: v for k, v in cnt.items() if v}
                row["band"] = max(cnt, key=cnt.get)
                row["band_mixed"] = len(cnt) > 1
            elif band_attr:
                vals = [str(self.docs[i].get(band_attr, "")) for i in idx]
                cnt = {}
                for v in vals:
                    cnt[v] = cnt.get(v, 0) + 1
                row["band"] = max(cnt, key=cnt.get)
                row["band_mixed"] = len(cnt) > 1
            rows.append(row)
        x = np.array([r["key"] for r in rows])
        y = np.array([r["pm"] for r in rows])
        fit = stats.lowess(x, y, frac)
        for r, f in zip(rows, fit):
            r["lowess"] = float(f)
            r["status"] = ""
            if r["ci_lo"] is not None and r["units"] >= 5:   # bootstrap CIs need enough units
                if r["ci_lo"] > f:
                    r["status"] = "peak"
                elif r["ci_hi"] < f:
                    r["status"] = "trough"
        # text level: time of each unit vs its relative frequency
        tdoc, rdoc = np.concatenate(tu), np.concatenate(ru)
        return {"time_attr": time_attr, "time_attrs": ta, "granularity": granularity, "bin_size": bin_size,
                "rows": rows, "trend": stats.trend(x, y), "spearman_docs": stats.spearman(tdoc, rdoc),
                "total_hits": int(len(s)), "unit": unit, "frac": frac, "n_boot": int(n_boot), "units": units,
                "excluded_no_time": int((dm & np.array([p is None for p in per])).sum())}

    def fluctuation(self, cql, sid=None, default_attr="word", flt=None, time_attr=None, granularity="year",
                    bin_size=1, attr="lemma", left=5, right=5, within_s=True, exclude_punct=True, stat="logdice",
                    top_n=20, min_fab=3, min_node=10, frac=0.5, unit="tokens", expected="ske",
                    min_size=0):
        """Collocate fluctuation in the spirit of Usage Fluctuation Analysis (McEnery, Brezina & Baker 2019):
        the top collocates of the node in each period, and how much the set changes between adjacent periods."""
        _check_stat(stat)
        s, e = self.hits(cql, sid, default_attr)
        s, e = self._apply_filter(s, e, flt)
        ta = self.time_attrs()
        if not ta:
            raise ValueError("This corpus has no date or numeric metadata to use as time")
        time_attr = time_attr or ta[0]
        dm = self.query_doc_mask(cql, sid, default_attr)
        dm &= self.udoc(unit) >= max(1, int(min_size))          # as in over_time
        per, groups = self._period_groups(dm, time_attr, granularity, bin_size)
        col = self._cols[attr]
        V = len(self._lex[attr])
        lex = self._lex[attr]
        doc_of_hit = self.doc_id[s]
        periods = []
        for key, label, idx in groups:
            pmask = np.zeros(self.n_docs, bool)
            pmask[idx] = True
            sel = pmask[doc_of_hit]
            ps, pe = s[sel], e[sel]
            tokmask = pmask[self.doc_id]
            n = int(self.udoc(unit)[idx].sum())
            info = {"key": float(key), "label": label, "node": int(len(ps)), "size": n, "collocates": [],
                    "enough": len(ps) >= min_node}
            if len(ps) and n:
                fab = np.zeros(V, np.int64)
                for side, rng_, base in (("l", range(1, left + 1), ps), ("r", range(1, right + 1), pe - 1)):
                    for k in rng_:
                        p = base - k if side == "l" else base + k
                        ok = (p >= 0) & (p < self.N)
                        pk, sk = p[ok], ps[ok]
                        good = self.doc_id[pk] == self.doc_id[sk]
                        if within_s:
                            good &= self.sent[pk] == self.sent[sk]
                        if exclude_punct:
                            good &= ~self.is_punct[pk]
                        fab += np.bincount(col[pk[good]], minlength=V)
                fb = np.bincount(col[tokmask], minlength=V)
                if expected == "span":
                    fab, r1, c1, n_s = self._span_table(ps, pe, attr, left, right, within_s, exclude_punct,
                                                        self._unit_tokens(pmask, unit))
                cand = np.flatnonzero(fab >= max(1, min_fab))
                if len(cand) and expected == "span":
                    st = stats.association_span(fab[cand], r1, c1[cand], n_s, len(ps), fb[cand])
                elif len(cand):
                    st = stats.association(fab[cand], len(ps), fb[cand], n)
                if len(cand):
                    sc = np.nan_to_num(st[stat], nan=-np.inf)
                    order = np.argsort(-sc, kind="stable")[:top_n]
                    order = order[np.isfinite(sc[order])]       # undefined scores are not ranked
                    info["collocates"] = [{"item": lex[cand[j]], "f_ab": int(fab[cand[j]]), "score": float(sc[j])}
                                          for j in order]
            periods.append(info)
        sets = [set(c["item"] for c in p["collocates"]) if p["enough"] else None for p in periods]
        change = []
        for i in range(1, len(periods)):
            a, b = sets[i - 1], sets[i]
            if a is None or b is None or not (a or b):
                change.append(None)
                continue
            dice = 2 * len(a & b) / (len(a) + len(b)) if (a or b) else 1.0
            change.append({"from": periods[i - 1]["label"], "to": periods[i]["label"], "key": periods[i]["key"],
                           "overlap": dice, "change": 1 - dice,
                           "new": sorted(b - a), "lost": sorted(a - b)})
        valid = [c for c in change if c]
        if len(valid) >= 3:
            fit = stats.lowess([c["key"] for c in valid], [c["change"] for c in valid], frac)
            for c, f in zip(valid, fit):
                c["lowess"] = float(f)
        # classification over the periods with enough data
        usable = [i for i, x in enumerate(sets) if x is not None]
        items = sorted(set().union(*[sets[i] for i in usable])) if usable else []
        n_p = len(usable)
        classes = []
        for it in items:
            pres = [it in sets[i] for i in usable]
            share = sum(pres) / n_p
            first, last = pres.index(True), n_p - 1 - pres[::-1].index(True)
            if share >= 0.8:
                cls = "consistent"
            elif first > 0 and last == n_p - 1 and share >= 0.5 * (n_p - first) / n_p:
                cls = "initiating"
            elif first == 0 and last < n_p - 1 and share >= 0.5 * (last + 1) / n_p:
                cls = "terminating"
            elif share <= 0.25:
                cls = "transient"
            else:
                cls = "intermittent"
            classes.append({"item": it, "class": cls, "periods": int(sum(pres)), "presence": pres})
        order = {"consistent": 0, "initiating": 1, "terminating": 2, "intermittent": 3, "transient": 4}
        classes.sort(key=lambda c: (order[c["class"]], -c["periods"], c["item"]))
        return {"periods": [{k: v for k, v in p.items()} for p in periods], "change": change, "classes": classes,
                "usable_labels": [periods[i]["label"] for i in usable], "time_attr": time_attr,
                "attr": attr, "stat": stat, "top_n": top_n, "min_node": min_node, "expected": expected}

    # ------------------------------------------------------------------ collocates across groups
    def _window_counts(self, s, e, attr, left, right, within_s, exclude_punct):
        col = self._cols[attr]
        V = len(self._lex[attr])
        lc = np.zeros(V, np.int64)
        rc = np.zeros(V, np.int64)
        for side, offs, base in (("l", range(1, left + 1), s), ("r", range(1, right + 1), e - 1)):
            for k in offs:
                p = base - k if side == "l" else base + k
                ok = (p >= 0) & (p < self.N)
                pk, sk = p[ok], s[ok]
                good = self.doc_id[pk] == self.doc_id[sk]
                if within_s:
                    good &= self.sent[pk] == self.sent[sk]
                if exclude_punct:
                    good &= ~self.is_punct[pk]
                cnt = np.bincount(col[pk[good]], minlength=V)
                if side == "l":
                    lc += cnt
                else:
                    rc += cnt
        return lc, rc

    def _span_table(self, s, e, attr, left, right, within_s, exclude_punct, sample):
        """Span-based counts for surface co-occurrence (Evert 2008). sample: boolean mask of the counted
        tokens (selected documents × counting unit). Node tokens are left out of the sample, and so is
        punctuation when exclude_punct. Returns O11 per item (sample tokens of the item inside the union
        of the node's spans, each token once), R1 (sample tokens inside that union), C1 per item and N."""
        N = self.N
        d = np.zeros(N + 1, np.int32)
        np.add.at(d, s, 1)
        np.add.at(d, e, -1)
        samp = sample & ~(np.cumsum(d[:N]) > 0)
        del d
        if exclude_punct:
            samp &= ~self.is_punct
        span = np.zeros(N, bool)
        for side, offs, base in (("l", range(1, left + 1), s), ("r", range(1, right + 1), e - 1)):
            for k in offs:
                p = base - k if side == "l" else base + k
                ok = (p >= 0) & (p < N)
                pk, sk = p[ok], s[ok]
                good = self.doc_id[pk] == self.doc_id[sk]
                if within_s:
                    good &= self.sent[pk] == self.sent[sk]
                span[pk[good]] = True
        span &= samp
        col = self._cols[attr]
        V = len(self._lex[attr])
        return (np.bincount(col[span], minlength=V), int(span.sum()),
                np.bincount(col[samp], minlength=V), int(samp.sum()))

    def _unit_tokens(self, doc_mask, unit):
        m = doc_mask[self.doc_id]
        um = self.unit_masks[unit]
        return m if um is None else m & um

    @staticmethod
    def _overlap(groups):
        """(number of documents in more than one of the groups, labels of the first two groups
        that share documents) for a list of (label, document mask)."""
        if len(groups) < 2:
            return 0, None
        M = np.array([m for _, m in groups])
        n = int((M.sum(axis=0) > 1).sum())
        if not n:
            return 0, None
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if (M[i] & M[j]).any():
                    return n, (groups[i][0], groups[j][0])
        return n, None

    @staticmethod
    def _overlap_pairs(groups):
        """{(i, j): number of shared documents} for the pairs of groups that share some."""
        M = np.array([m for _, m in groups], dtype=np.int64)
        S = M @ M.T
        return {(i, j): int(S[i, j]) for i in range(len(M)) for j in range(i + 1, len(M)) if S[i, j]}

    def _doc_groups(self, base, group_attr=None, group_subcorpora=None, max_groups=8):
        groups = []
        if group_subcorpora:
            for g in group_subcorpora:
                groups.append((self.subcorpus_name(g), self.doc_mask(g) & base))
        else:
            attr = group_attr or self.default_group_attr()
            meta = self.attr_meta(attr)
            if meta is None:
                raise ValueError("Choose a metadata attribute to group documents by")
            vals = [str(v) for v in (meta["values"] or [])]
            colv = np.array([str(d.get(attr, "")) for d in self.docs])
            present = sorted(set(colv[base]), key=lambda v: (vals.index(v) if v in vals else 10**9, v))
            for v in present:
                groups.append((str(v) or "(none)", (colv == v) & base))
        groups = [(l, m) for l, m in groups if m.any()]
        if len(groups) < 2:
            raise ValueError("At least two groups with documents are needed")
        if len(groups) > max_groups:
            raise ValueError(f"{len(groups)} groups: too many to compare side by side (max {max_groups}). "
                             "Use subcorpora instead.")
        return groups

    def collocations_by_group(self, cql, sid=None, default_attr="word", flt=None, attr="lemma", left=5, right=5,
                              within_s=True, exclude_punct=True, min_fab=3, min_fb=3, sort="logdice", top_n=30,
                              group_attr=None, group_subcorpora=None, unit="tokens", p_max=0.05, expected="ske",
                              min_stat=None):
        """Collocates of one node in several groups of documents, side by side: the top_n of each
        group, among those whose sort statistic is at least min_stat there. Also the collocates
        that are key for each group: co-occurrence counts of the group vs the other groups pooled,
        relative to the number of window positions in each (log-likelihood, Log Ratio)."""
        _check_stat(sort)
        s, e = self.hits(cql, sid, default_attr)
        s, e = self._apply_filter(s, e, flt)
        base = self.query_doc_mask(cql, sid, default_attr)
        if group_subcorpora:           # as in _doc_groups: a subcorpus without documents here is dropped
            group_subcorpora = [g for g in group_subcorpora if (self.doc_mask(g) & base).any()]
        groups = self._doc_groups(base, group_attr, group_subcorpora)
        lex = self._lex[attr]
        col = self._cols[attr]
        V = len(lex)
        G = []
        doc_of_hit = self.doc_id[s]
        for label, dm in groups:
            sel = dm[doc_of_hit]
            gs, ge = s[sel], e[sel]
            lc, rc = self._window_counts(gs, ge, attr, left, right, within_s, exclude_punct)
            fab = lc + rc
            tok = dm[self.doc_id]
            fb = np.bincount(col[tok], minlength=V)
            n = int(self.udoc(unit)[dm].sum())
            g = {"label": label, "f_a": int(len(gs)), "n": n, "fab": fab, "lc": lc, "rc": rc, "fb": fb,
                 "w": int(fab.sum())}
            if expected == "span":
                # O11 per item, R1 = tokens in the spans (the window slots of the "key for" test)
                g["fab"], g["w"], g["c1"], g["n_s"] = self._span_table(gs, ge, attr, left, right, within_s,
                                                                       exclude_punct, self._unit_tokens(dm, unit))
            G.append(g)
        def assoc(g, idx):
            if expected == "span":
                return stats.association_span(g["fab"][idx], g["w"], g["c1"][idx], g["n_s"], g["f_a"], g["fb"][idx])
            return stats.association(g["fab"][idx], g["f_a"], g["fb"][idx], g["n"])

        cand = set()
        for g in G:
            if not g["f_a"]:
                continue
            c = np.flatnonzero((g["fab"] >= max(1, min_fab)) & (g["fb"] >= min_fb))
            if not len(c):
                continue
            st = assoc(g, c)
            key = np.nan_to_num(st[sort], nan=-np.inf)
            if min_stat is not None:
                c, key = c[key >= min_stat], key[key >= min_stat]
            cand.update(int(i) for i in c[np.argsort(-key, kind="stable")[:top_n]])
        cand = np.array(sorted(cand), dtype=np.int64)
        rows = [{"item": lex[i], "groups": []} for i in cand]
        n_tests = max(1, len(cand) * len(G))
        alpha = p_max / n_tests
        tot_fab = sum(g["fab"] for g in G)
        tot_w = sum(g["w"] for g in G)
        # the "key for" test sets a group against the others pooled: with groups that share
        # documents the two samples are not independent (shared co-occurrences on both sides), so
        # it is left out and only the side-by-side collocates are given
        overlap = self._overlap(groups)[0]
        for gi, g in enumerate(G):
            if len(cand) and g["f_a"]:
                st = assoc(g, cand)
            else:
                st = None
            rest_fab = tot_fab[cand] - g["fab"][cand] if len(cand) else np.zeros(0)
            rest_w = tot_w - g["w"]
            if len(cand) and g["w"] and rest_w and not overlap:
                k = stats.keyness(g["fab"][cand], rest_fab, g["w"], rest_w)
            else:
                k = None
            for j, i in enumerate(cand):
                fab = int(g["fab"][i])
                rows[j]["groups"].append({
                    "f_ab": fab, "left": int(g["lc"][i]), "right": int(g["rc"][i]), "f_b": int(g["fb"][i]),
                    "score": _fin(st[sort][j]) if st is not None and fab > 0 else None,
                    "logdice": _fin(st["logdice"][j]) if st is not None and fab > 0 else None,
                    "ll": float(k["ll"][j]) if k is not None else None,
                    "p": float(k["p"][j]) if k is not None else None,
                    "log_ratio": float(k["log_ratio"][j]) if k is not None else None,
                })
        for r in rows:
            best = None
            for gi, g in enumerate(r["groups"]):
                if g["ll"] is not None and g["ll"] > 0 and g["p"] <= alpha and g["log_ratio"] >= 1:
                    if best is None or g["ll"] > r["groups"][best]["ll"]:
                        best = gi
            r["key_for"] = G[best]["label"] if best is not None else None
            present = [g["f_ab"] >= max(1, min_fab) for g in r["groups"]]
            r["shared"] = int(sum(present))
            sc = [g["score"] if g["score"] is not None else -np.inf for g in r["groups"]]
            r["max_score"] = _fin(max(sc))
        rows.sort(key=lambda r: np.inf if r["max_score"] is None else -r["max_score"])
        return {"groups": [{"label": g["label"], "f_a": g["f_a"], "n": g["n"], "window": g["w"],
                            "subcorpus": group_subcorpora[i] if group_subcorpora else None} for i, g in enumerate(G)],
                "rows": rows, "attr": attr, "sort": sort, "alpha": alpha, "n_tests": n_tests, "top_n": top_n, "min_stat": min_stat,
                "expected": expected, "overlap_docs": overlap}

    # ------------------------------------------------------------------ lexical tables, CA
    def parts(self, sid=None, group_attr=None, group_subcorpora=None, by_doc=False, max_parts=MAX_PARTS):
        """Parts of the selection that make the columns of a lexical table: the values of a
        document attribute, each document, or chosen subcorpora (which may overlap).
        Returns (labels, code, masks): when the parts do not overlap, code[d] is the part of
        document d (-1: none) and masks is None; otherwise code is None and masks lists the
        document mask of each part. max_parts None = no limit."""
        base = self.doc_mask(sid)
        if by_doc:
            idx = np.flatnonzero(base)
            if max_parts is not None and len(idx) > max_parts:
                raise ValueError(f"{len(idx)} documents: too many columns (max {max_parts}). "
                                 "Choose a subcorpus or group the documents by an attribute.")
            if len(idx) < 2:
                raise ValueError("At least two documents are needed")
            labels, seen = [], {}
            for d in idx:
                name = re.split(r"[\\/]", str(self.docs[d].get("file", d)))[-1]
                name = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", name) or str(d)
                seen[name] = seen.get(name, 0) + 1
                labels.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
            code = np.full(self.n_docs, -1, np.int64)
            code[idx] = np.arange(len(idx))
            return labels, code, None
        groups = self._doc_groups(base, group_attr, group_subcorpora,
                                  max_groups=max_parts if max_parts is not None else 10 ** 9)
        labels, masks = [g[0] for g in groups], [g[1] for g in groups]
        if (np.sum(masks, axis=0) > 1).any():
            return labels, None, masks
        code = np.full(self.n_docs, -1, np.int64)
        for j, m in enumerate(masks):
            code[m] = j
        return labels, code, None

    def contingency(self, sid=None, attr="lemma", unit="words", group_attr=None, group_subcorpora=None,
                    by_doc=False, max_parts=MAX_PARTS):
        """Lexical table: occurrences of every `attr` item (rows, lexicon ids) in each part
        (columns), counting the tokens of `unit` only. Returns a dict with "matrix" (scipy.sparse
        CSR, items x parts, int64), "labels", "sizes" (tokens of the unit per part), "docs",
        "doc_ids" (the document of each column when by_doc), "masks" (documents of each part, when
        some parts share documents, else None) and "overlap" (True when a document belongs to several parts: then the columns are not a partition and some tokens are counted
        more than once)."""
        from scipy import sparse
        if attr not in self.attrs:
            raise ValueError(f"Unknown attribute {attr}")
        if unit not in self.unit_masks:
            raise ValueError(f"Unknown counting unit {unit}")
        labels, code_doc, masks = self.parts(sid, group_attr, group_subcorpora, by_doc, max_parts)
        V, P = len(self._lex[attr]), len(labels)
        um = self.unit_masks[unit]
        col = self._cols[attr]
        udoc = self.udoc(unit)
        if code_doc is not None:
            code = code_doc[self.doc_id]
            sel = code >= 0
            if um is not None:
                sel &= um
            key = code[sel] * V + col[sel]
            if V * P <= 20_000_000:
                counts = np.bincount(key, minlength=V * P).reshape(P, V)
                M = sparse.csr_matrix(counts.T)
            else:
                k, cnt = np.unique(key, return_counts=True)
                M = sparse.csr_matrix((cnt, (k % V, k // V)), shape=(V, P))
            inpart = code_doc >= 0
            sizes = np.bincount(code_doc[inpart], weights=udoc[inpart], minlength=P).astype(np.int64).tolist()
            docs = np.bincount(code_doc[inpart], minlength=P).tolist()
        else:
            cols = []
            for m in masks:
                t = m[self.doc_id]
                if um is not None:
                    t &= um
                cols.append(sparse.csr_matrix(np.bincount(col[t], minlength=V)[:, None]))
            M = sparse.hstack(cols, format="csr")
            sizes = [int(udoc[m].sum()) for m in masks]
            docs = [int(m.sum()) for m in masks]
        M = M.astype(np.int64)
        doc_ids = np.flatnonzero(code_doc >= 0)[np.argsort(code_doc[code_doc >= 0], kind="stable")].tolist() \
            if by_doc else None
        return {"matrix": M, "labels": labels, "sizes": sizes, "docs": docs, "doc_ids": doc_ids,
                "overlap": masks is not None, "masks": masks, "attr": attr, "unit": unit}

    def item_order(self, attr, f, ok, item_regex="", max_rows=0):
        """Ids of the items with ok[i] (and matching item_regex), most frequent first (ties in
        alphabetical order), at most max_rows of them (0 = all). Returns (ids, number before the cut)."""
        cand = np.flatnonzero(ok)
        rx = ngrams.compile_filter(item_regex)
        if rx is not None:
            lex = self._lex[attr]
            cand = cand[np.fromiter((rx.fullmatch(lex[i]) is not None for i in cand), bool, len(cand))]
        n = len(cand)
        cand = cand[np.lexsort((self.rank(attr)[cand], -f[cand]))]
        return (cand[:int(max_rows)] if max_rows else cand), n

    CA_CLUSTER = ("cols", "rows", "none")

    def correspondence(self, sid=None, attr="lemma", unit="words", group_attr=None, group_subcorpora=None,
                       by_doc=False, min_freq=10, max_rows=200, item_regex="", row_sup=(), col_sup=(),
                       cluster="cols", cluster_axes=0, k=0, n_axes=10):
        """Correspondence analysis of the lexical table items x parts (Greenacre 2017; Lebart, Piron
        & Morineau 2006) and Ward clustering of the parts or of the items (app/ca.py).

        Active rows: the items with a frequency >= min_freq in the active parts (and matching
        item_regex), the max_rows most frequent of them; row_sup: items projected as supplementary
        rows; col_sup: labels of parts projected as supplementary columns. cluster_axes: number of
        axes used by the clustering (0 = all, i.e. chi-square distances). k: clusters (0 = suggested)."""
        if cluster not in self.CA_CLUSTER:
            raise ValueError(f"Unknown clustering {cluster}")
        ct = self.contingency(sid, attr, unit, group_attr, group_subcorpora, by_doc)
        M, labels = ct["matrix"], ct["labels"]
        col_sup = [str(x) for x in (col_sup or [])]
        absent_sup = [x for x in col_sup if x not in labels]      # e.g. a year that the subcorpus lacks
        act = [j for j, l in enumerate(labels) if l not in col_sup]
        sup = [j for j, l in enumerate(labels) if l in col_sup]
        if len(act) < 2:
            raise ValueError("At least two active parts (columns) are needed")
        Ma = M[:, act]
        f = np.asarray(Ma.sum(axis=1)).ravel()
        lex = self._lex[attr]
        idx = self.lex_index(attr)
        sup_items, unknown_items = [], []
        for it in row_sup or []:
            it = str(it).strip()
            if not it or it in sup_items:
                continue
            (sup_items if it in idx else unknown_items).append(it)
        sup_ids = np.array([idx[it] for it in sup_items], np.int64)
        ok = f >= max(1, int(min_freq))
        ok[sup_ids] = False
        cand, n_cand = self.item_order(attr, f, ok, item_regex, max(2, int(max_rows)))
        if len(cand) < 2:
            raise ValueError(f"Only {len(cand)} item(s) with frequency >= {min_freq}: lower the threshold")
        T = Ma[cand].toarray().astype(float)
        keep_c = T.sum(axis=0) > 0
        empty_parts = [labels[act[j]] for j in np.flatnonzero(~keep_c)]
        act = [a for a, kc in zip(act, keep_c) if kc]
        T = T[:, keep_c]
        if len(act) < 2:
            raise ValueError("Fewer than two parts contain the selected items")
        Rs = Ma[sup_ids][:, np.flatnonzero(keep_c)].toarray() if len(sup_ids) else None
        Cs = M[cand][:, sup].toarray() if sup else None
        res = ca_mod.correspondence(T, Rs, Cs)
        K = len(res["eig"])
        if K == 0:
            raise ValueError("The table has no inertia: every part has the same profile")
        q = min(K, max(1, int(n_axes)))
        tot = res["total"]

        def num(a):
            return [_fin(x) for x in np.asarray(a)[:q]]

        def points(side, names, freqs, extra=None):
            out = []
            for i, name in enumerate(names):
                p = {"label": name, "f": int(freqs[i]), "mass": float(res[side[0]][i]),
                     "inertia_pct": float(res[side]["inertia"][i] / tot * 100),
                     "coord": num(res[side]["principal"][i]), "std": num(res[side]["standard"][i]),
                     "ctr": num(res[side]["ctr"][i] * 100), "cos2": num(res[side]["cos2"][i])}
                if extra:
                    p.update(extra(i))
                out.append(p)
            return out

        rows = points("row", [lex[i] for i in cand], T.sum(axis=1))
        cols = points("col", [labels[j] for j in act], T.sum(axis=0),
                      lambda i: {"size": ct["sizes"][act[i]], "docs": ct["docs"][act[i]]})

        def sup_points(r, names, extra):
            out = []
            for i, name in enumerate(names):
                has = r["n"][i] > 0
                out.append({"label": name, "f": int(r["n"][i]), "sup": True,
                            "coord": num(r["principal"][i]) if has else None,
                            "cos2": num(r["cos2"][i]) if has else None, **extra(i)})
            return out
        rows_sup = sup_points(res["row_sup"], sup_items, lambda i: {}) if "row_sup" in res else []
        cols_sup = sup_points(res["col_sup"], [labels[j] for j in sup], lambda i: {
            "size": ct["sizes"][sup[i]], "docs": ct["docs"][sup[i]]}) if "col_sup" in res else []
        # active columns that share documents: juxtaposed tables, not one contingency table (no χ²)
        over = [(labels[a], labels[b]) for a, b in self._overlap_pairs([(l, m) for l, m in zip(labels, ct["masks"])])
                if a in act and b in act] if ct["masks"] else []
        out = {
            "attr": attr, "unit": unit, "n": int(res["n"]), "total_inertia": tot,
            "chi2": None if over else tot * res["n"],
            "I": len(cand), "J": len(act), "K": K, "candidates": int(n_cand), "min_freq": int(min_freq),
            "max_rows": int(max_rows), "item_regex": item_regex, "overlap": bool(over), "overlap_pairs": over,
            "tokens_in_parts": int(sum(ct["sizes"][j] for j in act)), "empty_parts": empty_parts,
            "unknown_items": unknown_items, "absent_sup": absent_sup,
            "eig": [{"axis": a + 1, "eigenvalue": float(v), "pct": float(v / tot * 100),
                     "cum": float(res["eig"][:a + 1].sum() / tot * 100)} for a, v in enumerate(res["eig"])],
            "rows": rows, "cols": cols, "rows_sup": rows_sup, "cols_sup": cols_sup,
        }
        if cluster != "none":
            side = "col" if cluster == "cols" else "row"
            pts = res[side]["principal"]
            n_pts = len(pts)
            qa = K if not cluster_axes else min(K, max(1, int(cluster_axes)))
            if n_pts > ca_mod.MAX_CLUSTER_POINTS:
                raise ValueError(f"Too many {('parts' if side == 'col' else 'items')} to cluster ({n_pts}; "
                                 f"at most {ca_mod.MAX_CLUSTER_POINTS})")
            if n_pts >= 3:
                merges, heights = ca_mod.ward(pts[:, :qa], res[side[0]])
                W = ca_mod.within(heights)
                sug = ca_mod.suggest_k(heights)
                kk = sug if not k else max(1, min(int(k), n_pts))
                out["clustering"] = {
                    "of": cluster, "axes": qa, "merges": merges.tolist(), "heights": heights.tolist(),
                    "within": W.tolist(), "inertia": float(heights.sum()), "suggested": sug, "k": kk,
                    "clusters": ca_mod.cut(merges, n_pts, kk).tolist(), "order": ca_mod.leaf_order(merges, n_pts),
                    "between_pct": float((1 - W[kk - 1] / W[0]) * 100) if W[0] > 0 else None,
                }
        return out
