# SPDX-License-Identifier: GPL-3.0-or-later
"""Word lists and emotion lexicons (e.g. the NRC Word-Emotion Association Lexicon, which users download
and upload themselves), turned into CQL queries so that every page of the app can use them."""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

import numpy as np

_lock = threading.RLock()


def slugify(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:40] or "lexicon"


def parse_lexicon(text: str, default_cat: str, header: bool = False):
    """Accepted formats (tab, comma or semicolon separated, one entry per line):
    - word <TAB> category <TAB> 0/1   (NRC Emotion Lexicon, word-level file: only rows with 1 are kept)
    - word, category
    - word, number                    (a scored list: every word goes to the default category)
    - word                            (a plain list)
    header: the text is a file, whose first line may be a header (in a typed list, "term" is a word).
    Words are lowercased; a final * means 'any ending' (terror* = terror, terrorist, terrorism...)."""
    cats: dict[str, set] = {}
    skipped = 0
    for i, line in enumerate(text.splitlines()):
        line = line.strip().lstrip("﻿")
        if not line or line.startswith("#"):
            continue
        parts = [p.strip().strip('"') for p in re.split(r"\t|;|,", line)]
        parts = [p for p in parts if p != ""]
        if not parts:
            continue
        if i == 0 and (header or len(parts) > 1) and parts[0].lower() in ("word", "term", "lemma", "english", "english word"):
            continue
        word = parts[0].lower()
        cat = default_cat
        if len(parts) >= 3 and re.fullmatch(r"-?\d+(\.\d+)?", parts[-1]):
            if float(parts[-1]) <= 0:
                continue
            cat = parts[1]
        elif len(parts) == 2 and not re.fullmatch(r"-?\d+(\.\d+)?", parts[1]):
            cat = parts[1]
        if " " in word or not word:
            skipped += 1          # multi-word entries are not matched (single tokens only)
            continue
        cats.setdefault(cat.strip() or default_cat, set()).add(word)
    return {k: sorted(v) for k, v in sorted(cats.items())}, skipped


class LexiconStore:
    def __init__(self, root: Path):
        self.dir = Path(root) / "lexicons"

    def _path(self, lid):
        if not re.fullmatch(r"[a-z0-9-]{1,40}", lid or ""):
            raise ValueError("Bad lexicon id")
        return self.dir / f"{lid}.json"

    def load(self, lid):
        p = self._path(lid)
        if not p.exists():
            raise ValueError("Unknown lexicon")
        return json.loads(p.read_text(encoding="utf-8"))

    def save(self, lex):
        with _lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            lex["modified"] = time.strftime("%Y-%m-%d %H:%M")
            p = self._path(lex["id"])
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(lex, ensure_ascii=False), encoding="utf-8")
            tmp.replace(p)

    def list(self):
        out = []
        if self.dir.is_dir():
            for p in sorted(self.dir.glob("*.json")):
                try:
                    x = json.loads(p.read_text(encoding="utf-8"))
                    out.append({"id": x["id"], "name": x["name"], "source": x.get("source", ""),
                                "categories": {k: len(v) for k, v in x["categories"].items()},
                                "stop": {k: v for k, v in x.get("stop", {}).items() if v}, "modified": x.get("modified")})
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    continue                      # not a lexicon, or unreadable at the moment
        return out

    def _unique_id(self, name):
        base = slugify(name)
        lid, k = base, 2
        while self._path(lid).exists():
            lid = f"{base[:36]}-{k}"
            k += 1
        return lid

    def create_from_text(self, name, text, filename=""):
        name = (name or Path(filename).stem or "lexicon").strip()
        cats, skipped = parse_lexicon(text, default_cat=name, header=bool(filename))
        if not cats:
            raise ValueError("No usable entries found (one word per line, or word<TAB>category, or the NRC word-level format)")
        with _lock:
            lex = {"id": self._unique_id(name), "name": name, "source": filename or "typed in", "categories": cats,
                   "stop": {}, "skipped_multiword": skipped, "created": time.strftime("%Y-%m-%d %H:%M")}
            self.save(lex)
        return lex

    def set_category(self, lid, category, words, name=None):
        """Replace the words of a category (no words: the category is removed), or add a new one.
        name: its new name, which its excluded words follow. Returns (lexicon, number of multi-word
        entries left out)."""
        name = (name or "").strip() or category
        cats, skipped = parse_lexicon("\n".join(words), name)
        new = cats.get(name, [])
        if skipped and not new:
            raise ValueError("Only multi-word entries: a word list matches single words.")
        with _lock:                    # two changes at once must not lose one another
            lex = self.load(lid)
            if name != category:
                if name in lex["categories"]:
                    raise ValueError(f"This lexicon already has a category “{name}”.")
                for part in ("categories", "stop"):      # same place in the list
                    lex[part] = {name if k == category else k: v for k, v in lex.get(part, {}).items()}
            lex["categories"][name] = new
            if not new:
                lex["categories"].pop(name)
            self.save(lex)
        return lex, skipped

    def set_stop(self, lid, category, add=None, remove=None):
        with _lock:
            lex = self.load(lid)
            st = set(lex.setdefault("stop", {}).get(category, []))
            st |= {w.lower() for w in add or []}
            st -= {w.lower() for w in remove or []}
            lex["stop"][category] = sorted(st)
            self.save(lex)
        return lex

    def delete(self, lid):
        p = self._path(lid)
        if p.exists():
            p.unlink()

    # ------------------------------------------------------------------ queries
    @staticmethod
    def cql(lex, category, attr="lemma"):
        words = [w for w in lex["categories"].get(category, []) if w not in set(lex.get("stop", {}).get(category, []))]
        if not words:
            raise ValueError("This category has no words (or all are excluded)")
        def esc(w):
            return re.escape(w).replace('"', '\\"')
        exact = [esc(w) for w in words if not w.endswith("*")]
        pref = [esc(w[:-1]) + ".*" for w in words if w.endswith("*") and len(w) > 1]
        rx = "|".join(exact + pref)
        return f'[{attr}="{rx}"%c]', len(words)

    def analyse(self, corpus, lid, category, attr="lemma", sid=None, group_attr=None, unit="tokens", top=60,
                group_subcorpora=None):
        lex = self.load(lid)
        c = corpus
        if category in lex["categories"] and not set(lex["categories"][category]) - set(
                lex.get("stop", {}).get(category, [])):
            cql, n_words, s = "", 0, np.zeros(0, np.int64)     # every word excluded: they can be put back
        else:
            cql, n_words = self.cql(lex, category, attr)
            s, _ = c.hits(cql, sid)
        dm = c.doc_mask(sid)
        ud = c.udoc(unit)
        size = int(ud[dm].sum())
        col = c._cols[attr]
        lexc = c._lex[attr]
        ids = col[s]
        cnt = np.bincount(ids, minlength=len(lexc))
        nz = np.flatnonzero(cnt)
        # merge case variants (lemma "Fear" / "fear")
        merged: dict[str, list] = {}
        for i in nz:
            k = lexc[i].lower()
            m = merged.setdefault(k, [0, []])
            m[0] += int(cnt[i])
            m[1].append(int(i))
        docs_of = {}
        if len(s):
            pairs = np.unique(c.doc_id[s].astype(np.int64) * len(lexc) + ids)
            dcount = np.bincount(pairs % len(lexc), minlength=len(lexc))
            for k, (_, idl) in merged.items():
                docs_of[k] = int(sum(dcount[i] for i in idl))
        words = sorted(merged.items(), key=lambda kv: -kv[1][0])
        total = int(len(s))
        top_rows = [{"word": k, "n": v[0], "pct": v[0] / total if total else 0, "pm": v[0] / size * 1e6 if size else 0,
                     "docs": docs_of.get(k, 0)} for k, v in words[:top]]
        n_docs = int(dm.sum())
        out = {"lexicon": lex["name"], "category": category, "cql": cql, "n_words": n_words,
               "words_found": len(merged), "total": total, "size": size, "pm": total / size * 1e6 if size else 0,
               "docs_with_hits": int(len(np.unique(c.doc_id[s]))) if total else 0, "n_docs": n_docs,
               "top": top_rows, "stop": lex.get("stop", {}).get(category, []), "attr": attr, "unit": unit}
        # top-word concentration: share of the category's hits made by its 5 most frequent words
        out["top5_share"] = sum(r["n"] for r in top_rows[:5]) / total if total else None
        if group_attr or group_subcorpora:
            grp = c._doc_groups(dm, group_attr, group_subcorpora, max_groups=40)
            hits_doc = np.bincount(c.doc_id[s], minlength=c.n_docs)
            gl = []
            for label, m in grp:
                idx = np.flatnonzero(m)
                h, z = hits_doc[idx], ud[idx]
                rel = h[z > 0] / z[z > 0] * 1e6
                gl.append({"label": label, "docs": int(len(idx)), "hits": int(h.sum()), "size": int(z.sum()),
                           "pm": float(h.sum() / z.sum() * 1e6) if z.sum() else 0.0,
                           "mean_doc": float(rel.mean()) if len(rel) else None,
                           "median_doc": float(np.median(rel)) if len(rel) else None})
            out["groups"] = gl
            out["group_attr"] = None if group_subcorpora else group_attr
            out["overlap_docs"] = c._overlap(grp)[0]
        return out
