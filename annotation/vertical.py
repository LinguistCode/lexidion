# SPDX-License-Identifier: GPL-3.0-or-later
"""Read vertical files (one token per line, XML-like structures), such as the export of a
Sketch Engine user corpus (Manage corpus > Download > vertical), into an index.

Format handled
  token lines   tab-separated columns; by default word, tag, lemma, as in Sketch Engine's
                documentation. A lemma column holding lempos values (lemma + "-" + one lower-case
                letter, e.g. "nation-n", "the-x") is detected and the suffix removed.
                A 4th column of Universal POS tags (as in Lexidion Lab's own export) is
                detected and copied as `pos`; otherwise `pos` is derived from the tags.
                XML entities (&amp; &lt; ...) are decoded when the file has them and no bare & < >.
  <g/>          "glue": no space between the tokens on either side.
  <s> </s>      sentence. Outside <s>, a sentence ends after a sentence-final tag (SENT, Fp, Fit, Fat).
  <p> </p>      paragraph (also <head>): the last token before the boundary ends a line.
  <doc ...>     document; its attributes become document metadata, and its filename, file or id
                attribute (the first present) its file name. A document structure nested in
                another (Sketch Engine's <archive_file> for each file of an uploaded .zip) is the
                document, and the outer one's attributes are kept with a prefix (doc.filename).
  <text ...>    document, when the file has no <doc> (CQPweb's name for it).
  --doc-struct  another structure as the document, e.g. `chapter` for <doc author=".." title="..">
                <chapter n="1"> ... </chapter> ... </doc>: each chapter is a document; it inherits
                the attributes of the structures around it under their own names (author, title),
                or with the structure's name as prefix (doc.n) when the chapter has an attribute of
                that name. Tokens outside any <chapter> form documents of their own (counted in
                the report).
Tokens are kept exactly as they are in the file: no re-tokenisation, no change to tags or lemmas.
"""
from __future__ import annotations

import html
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .index_writer import WS_NEWLINE, WS_NONE, WS_SPACE, IndexBuilder
from .metadata import enrich
from .tagsets import LANGUAGE, detect_tagset, to_upos
from .textio import codec, file_encoding

# attribute values in double or, as XML and CWB also allow, single quotes
STRUCT_RE = re.compile(r"""^<(/?)([A-Za-z_][\w.:-]*)((?:\s+[\w.:-]+\s*=\s*(?:"[^"]*"|'[^']*'))*)\s*(/?)>$""")
ATTR_RE = re.compile(r"""([\w.:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
LEMPOS_RE = re.compile(r"^(.+)-([a-z])$")
DOC_STRUCTS = ("doc", "archive_file")
PARA_STRUCTS = {"p", "head"}
SENT_FINAL_TAGS = {"SENT", "Fp", "Fit", "Fat"}
SENT_CLOSERS = {'"', "'", "''", ")", "]", "”", "’", "»", ".", "!", "?", "…"}
ELLIPSIS_DOTS = {".", "…", "..."}
COLUMN_NAMES = {"word", "tag", "lemma", "lempos", "pos", "_"}
UPOS = {"ADJ", "ADP", "ADV", "AUX", "CCONJ", "DET", "INTJ", "NOUN", "NUM", "PART", "PRON", "PROPN", "PUNCT",
        "SCONJ", "SYM", "VERB", "X"}
ENTITY_RE = re.compile(r"&(?:amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);")
RAW_RE = re.compile(r"[<>]|&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);)")


@dataclass
class _Doc:
    meta: dict
    words: list = field(default_factory=list)
    tags: list = field(default_factory=list)
    lemmas: list = field(default_factory=list)
    pos: list = field(default_factory=list)
    spaces: list = field(default_factory=list)
    breaks: list = field(default_factory=list)   # True: a sentence starts at this token


@dataclass
class Report:
    files: int = 0
    tokens: int = 0
    docs: int = 0
    bad_lines: int = 0
    lempos_unsplit: int = 0
    outside_struct: int = 0      # documents made of tokens outside the --doc-struct structure
    glue: int = 0                # <g/> marks: without any, the spacing of the text is unknown
    examples: list = field(default_factory=list)

    def warn(self, msg):
        if len(self.examples) < 5:
            self.examples.append(msg)


TAGS_RE = re.compile(r'<[^<>\t]*>')


def split_tags(line):
    """A line made only of several structure tags ("</s><s>", "</p> <p>") as its separate tags,
    so that they are read as structures and never as a token; any other line unchanged."""
    if line.count("<") < 2 or "\t" in line:
        return [line]
    tags = TAGS_RE.findall(line)
    if len(tags) >= 2 and not TAGS_RE.sub("", line).strip() and all(STRUCT_RE.match(t) for t in tags):
        return tags
    return [line]


def iter_lines(paths):
    for p in paths:
        with open(p, encoding=codec(file_encoding(p)), errors="replace") as f:
            for line in f:
                for part in split_tags(line.rstrip("\n").rstrip("\r")):
                    yield p, part


def sniff(paths, n_lines=200_000):
    """Number of columns, whether the third column is lempos, and the tagset, from the first lines."""
    ncols, tags, third, lempos_like, fourth, upos_like, ent, raw = {}, {}, 0, 0, 0, 0, 0, 0
    structs: dict[str, int] = {}             # structures opened with attributes, <text> with or without
    for i, (_, line) in enumerate(iter_lines(paths)):
        if i >= n_lines:
            break
        m = STRUCT_RE.match(line)
        if m and not m.group(1) and (m.group(3) or m.group(2) in (*DOC_STRUCTS, "text")):
            structs[m.group(2)] = structs.get(m.group(2), 0) + 1
        if not line or m:
            continue
        parts = line.split("\t")
        ncols[len(parts)] = ncols.get(len(parts), 0) + 1
        if len(parts) >= 2:
            tags[parts[1]] = tags.get(parts[1], 0) + 1
        if len(parts) >= 3:
            third += 1
            lempos_like += bool(LEMPOS_RE.match(parts[2]))
        if len(parts) >= 4:
            fourth += 1
            upos_like += parts[3] in UPOS
        for x in parts[:3]:
            ent += bool(ENTITY_RE.search(x))
            raw += bool(RAW_RE.search(x))
    n = max(ncols, key=ncols.get) if ncols else 0
    return {"ncols": n, "lempos": third > 0 and lempos_like / third >= 0.95, "tagset": detect_tagset(tags),
            "tags": tags,
            # a 4th column of Universal POS: the export of Lexidion Lab (word, tag, lemma, pos ...)
            "pos": fourth > 0 and upos_like == fourth,
            # XML entities and no bare & < >: the file is escaped (Corpus Workbench, cwb-encode -x input)
            "escaped": ent > 0 and raw == 0,
            # the structure to take as the document when it is not <doc>, and the others to choose from
            "doc_struct": "text" if "text" in structs and not any(x in structs for x in DOC_STRUCTS) else None,
            "structs": [] if any(x in structs for x in (*DOC_STRUCTS, "text")) else sorted(structs)}


def parse_columns(spec: str | None, sniffed: dict) -> list[str]:
    if spec:
        cols = [c.strip() for c in spec.split(",")]
        bad = [c for c in cols if c not in COLUMN_NAMES]
        if bad or "word" not in cols:
            sys.exit(f"--columns: unknown name(s) {bad}; use word, tag, lemma, lempos, pos or _ (ignore), "
                     "and include word")
        return cols
    n = sniffed["ncols"]
    if n >= 4 and sniffed.get("pos"):
        return ["word", "tag", "lempos" if sniffed["lempos"] else "lemma", "pos"] + ["_"] * (n - 4)
    if n >= 3:
        return ["word", "tag", "lempos" if sniffed["lempos"] else "lemma"] + ["_"] * (n - 3)
    if n == 2:
        return ["word", "tag"]
    return ["word"]


class VerticalReader:
    def __init__(self, columns, tagset, folder_attr=None, csv_meta=None, unescape=False, doc_struct=None,
                 filename_dates=True):
        self.columns = columns
        self.doc_struct = doc_struct
        self.doc_structs = DOC_STRUCTS + ((doc_struct,) if doc_struct and doc_struct not in DOC_STRUCTS else ())
        self.filename_dates = filename_dates
        self.tagset = tagset
        self.folder_attr = folder_attr
        self.csv_meta = csv_meta or {}
        self.unescape = unescape
        self.report = Report()
        idx = {c: i for i, c in enumerate(columns) if c != "_"}
        self.i_word = idx["word"]
        self.i_tag = idx.get("tag")
        self.i_lemma = idx.get("lemma", idx.get("lempos"))
        self.lempos = "lempos" in idx
        self.i_pos = idx.get("pos")

    # ------------------------------------------------------------------ building
    def build(self, paths, builder: IndexBuilder | None = None) -> IndexBuilder:
        b = builder or IndexBuilder()
        stack: list[list] = []   # open document structures: [name, attrs, had_child_doc]
        doc: _Doc | None = None
        cur_file = None
        in_s = False
        new_sent = True
        after_final = False
        glue = False

        def doc_meta():
            if not stack:
                return {"file": Path(cur_file).name}
            inner_name, inner_attrs, _ = stack[-1]
            meta = {}
            if self.doc_struct:
                if inner_name != self.doc_struct:
                    self.report.outside_struct += 1
                for name, attrs, _ in stack[:-1]:
                    for k, v in attrs.items():
                        meta[f"{name}.{k}" if k in inner_attrs or k in ("file", "filename", "id") else k] = v
            else:
                for name, attrs, _ in stack[:-1]:
                    meta.update({f"{name}.{k}": v for k, v in attrs.items()})
            meta.update(inner_attrs)
            meta["file"] = inner_attrs.get("filename") or inner_attrs.get("file") or inner_attrs.get("id") or \
                f"{Path(cur_file).name}#{len(b.docs_meta) + 1}"
            return meta

        def flush(force=False):
            nonlocal doc
            if doc is not None and (doc.words or force):
                self._add_doc(b, doc)
            doc = None

        def ensure_doc():
            nonlocal doc
            if doc is None:
                doc = _Doc(doc_meta())
            return doc

        for path, line in iter_lines(paths):
            if path != cur_file:
                if cur_file is not None:
                    flush()
                    stack.clear()
                cur_file = path
                self.report.files += 1
                in_s, new_sent, glue, after_final = False, True, False, False
            if not line.strip():
                continue
            m = STRUCT_RE.match(line)
            if m:
                closing, name, attrs, selfclosing = m.group(1), m.group(2), m.group(3), m.group(4)
                if name == "g":
                    glue = True
                    self.report.glue += 1
                elif name in self.doc_structs:
                    if closing:
                        if stack and stack[-1][0] == name:
                            _, _, had_child = stack[-1]
                            if not had_child:
                                ensure_doc()    # an empty document still counts
                            flush(force=not had_child)
                            stack.pop()
                        new_sent, glue, after_final = True, False, False
                    elif not selfclosing:
                        flush()
                        if stack:
                            stack[-1][2] = True
                        stack.append([name, {k: html.unescape(v or w) for k, v, w in ATTR_RE.findall(attrs)}, False])
                        new_sent, glue, after_final = True, False, False
                elif name == "s":
                    in_s = not closing
                    new_sent, after_final = True, False
                elif name in PARA_STRUCTS:
                    if doc is not None and doc.words:
                        doc.spaces[-1] = WS_NEWLINE
                    new_sent, after_final = True, False
                continue
            parts = line.split("\t")
            if len(parts) < len(self.columns):
                self.report.bad_lines += 1
                self.report.warn(f"{Path(path).name}: {len(parts)} column(s) instead of {len(self.columns)}: {line[:80]!r}")
                parts += [""] * (len(self.columns) - len(parts))
            word = parts[self.i_word]
            if self.unescape:
                word = html.unescape(word)
            if not word:
                self.report.bad_lines += 1
                continue
            tag = parts[self.i_tag] if self.i_tag is not None else ""
            lemma = parts[self.i_lemma] if self.i_lemma is not None else word
            if self.unescape:
                tag, lemma = html.unescape(tag), html.unescape(lemma)
            if self.lempos:
                lm = LEMPOS_RE.match(lemma)
                if lm:
                    lemma = lm.group(1)
                else:
                    self.report.lempos_unsplit += 1
            d = ensure_doc()
            glued = glue and bool(d.words)
            if glued and d.spaces[-1] == WS_SPACE:
                d.spaces[-1] = WS_NONE
            glue = False
            # a closing quote or bracket glued to the sentence-final mark stays in that sentence
            # (said so." | Next), as in Sketch Engine's segmentation
            # and so do the dots of a spaced ellipsis (". . .")
            stay = after_final and ((glued and word in SENT_CLOSERS) or word in ELLIPSIS_DOTS)
            d.words.append(word)
            d.tags.append(tag)
            d.lemmas.append(lemma or word)
            if self.i_pos is not None:
                d.pos.append(parts[self.i_pos])
            d.spaces.append(WS_SPACE)
            d.breaks.append(new_sent and not stay)
            after_final = (not in_s) and (tag in SENT_FINAL_TAGS or stay)
            new_sent = after_final
        flush()
        self.report.tokens = b.n_tokens
        self.report.docs = len(b.docs_meta)
        return b

    def _add_doc(self, b: IndexBuilder, d: _Doc):
        starts = [i for i, br in enumerate(d.breaks) if br] or [0]
        if starts[0] != 0:
            starts.insert(0, 0)
        bounds = starts + [len(d.words)]
        for a, z in zip(bounds, bounds[1:]):
            if a == z:
                continue
            tags = d.tags[a:z]
            lemmas = d.lemmas[a:z]
            if self.i_pos is not None:          # a pos column: copied
                upos = d.pos[a:z]
            else:
                upos = to_upos(self.tagset, tags, lemmas) if self.tagset else ["X"] * (z - a)
            b.add_sentence(d.words[a:z], lemmas, tags, upos, d.spaces[a:z])
        # a document known by a number (id="1850") is not a document of that year
        file = d.meta["file"]
        dates = self.filename_dates and not (file.isdigit() and file == d.meta.get("id"))
        b.end_doc(enrich(d.meta, self.folder_attr, self.csv_meta, dates))


def language_of(tagset: str | None) -> str | None:
    return LANGUAGE.get(tagset)
