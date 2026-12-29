# SPDX-License-Identifier: GPL-3.0-or-later
"""Export an annotated corpus (or a subcorpus) for other tools.

Formats
  vert  one vertical file: one token per line with its attributes in tab-separated columns
        (word, tag, lemma, then pos and any other attribute of the index, such as sem), the
        documents in <doc> (or <text>) elements with their metadata as attributes, paragraphs in
        <p>, sentences in <s>, and <g/> ("glue") between two tokens that had no space between
        them. This is the input format of Sketch Engine and NoSketch Engine (word, tag, lemma
        first) and of the IMS Open Corpus Workbench (cwb-encode) used by CQPweb. Tokens are
        XML-escaped (& < >) and attribute values too (with "), as cwb-encode -x expects; import it back with
        import_vertical.py --unescape.
  xml   a zip archive with one XML file per document: <text> with the metadata, <p>, <s>, and one
        <w> element per token whose attributes are the annotation (lemma, tag, pos, sem...).
        Between two <w> elements, the text holds the original spacing (a space, or nothing).
        This is the "XML with word-level annotation" that #LancsBox and most XML-aware tools read.
  txt   a zip archive with one plain-text file per document, its running text rebuilt from the
        index (annotation.reconstruct), one paragraph per line.

Only the documents of the selection are exported: the whole corpus or a subcorpus, without the
excluded documents. The lower-cased form (lc) is derived from the word and is not exported.
"""
from __future__ import annotations

import re
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath
from xml.sax.saxutils import escape

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

WS_NONE, WS_SPACE, WS_NEWLINE = 0, 1, 2
FORMATS = ("vert", "xml", "txt")
# characters of XML names (XML 1.0, 5th edition, productions 4 and 4a) other than : . and -
_NAME_START = ("A-Z_a-z\xc0-\xd6\xd8-\xf6\xf8-\u02ff\u0370-\u037d\u037f-\u1fff\u200c-\u200d\u2070-\u218f"
               "\u2c00-\u2fef\u3001-\ud7ff\uf900-\ufdcf\ufdf0-\ufffd\U00010000-\U000effff")
_NAME_RE = re.compile(f"[^{_NAME_START}0-9\xb7\u0300-\u036f\u203f-\u2040]")
_START_RE = re.compile(f"[{_NAME_START}]")


def slug(name: str) -> str:
    """An ASCII file-name part for a corpus or subcorpus name."""
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower() or "corpus"


def token_attrs(corpus) -> list[str]:
    """The exported columns: word, tag, lemma first (Sketch Engine's order), then the others."""
    first = [a for a in ("word", "tag", "lemma", "pos") if a in corpus.attrs]
    return first + [a for a in corpus.attrs if a not in first and a != "lc"]


def xml_name(name: str, taken: set) -> str:
    """A valid XML attribute name for a metadata key (spaces and punctuation become _; accented
    and non-Latin letters are kept)."""
    n = _NAME_RE.sub("_", unicodedata.normalize("NFC", str(name).strip())) or "attr"
    if not _START_RE.match(n):
        n = "_" + n
    base, k = n, 2
    while n in taken:
        n = f"{base}_{k}"
        k += 1
    taken.add(n)
    return n


_XML_BAD = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")   # not allowed in XML 1.0


def _esc(s: str, ent: dict) -> str:
    return escape(_XML_BAD.sub("\ufffd", s), ent)


_ATTR_ENT = {'"': "&quot;", "\n": "&#10;", "\r": "&#13;", "\t": "&#9;"}


def _attr(v) -> str:
    """A double-quoted XML attribute value on one line (vertical structures are one line each)."""
    return '"' + _esc(str(v), _ATTR_ENT) + '"'


def _meta_attrs(doc: dict, n: int) -> str:
    """id="d<n>" (a CQPweb text id: letters, digits, _), then the document's metadata, its file
    name included (file=, which import_vertical.py takes as the document's file name)."""
    taken = {"id"}
    parts = [f'id="d{n}"']
    for k, v in doc.items():
        if isinstance(v, (dict, list)) or v is None:
            continue
        parts.append(f"{xml_name(k, taken)}={_attr(v)}")
    return " ".join(parts)


def _escaped_lexicons(corpus, attrs, quotes=False):
    ent = {'"': "&quot;"} if quotes else {}
    return {a: [_esc(s, ent) for s in corpus.lexicon(a)] for a in attrs}


def _structure(corpus, a: int, z: int):
    """For the tokens a..z-1 of one document: does a sentence start at each token, and does a
    paragraph end after each token (a line break followed by a new sentence, or the end)."""
    sent = corpus.sent[a:z]
    new_sent = np.ones(z - a, dtype=bool)
    new_sent[1:] = sent[1:] != sent[:-1]
    ends_sent = np.ones(z - a, dtype=bool)
    ends_sent[:-1] = new_sent[1:]
    ws = corpus.ws[a:z]
    para_end = (ws == WS_NEWLINE) & ends_sent
    para_end[-1] = True
    return new_sent, ends_sent, para_end, ws


def _doc_ids(corpus, sid) -> list[int]:
    return np.flatnonzero(corpus.doc_mask(sid)).tolist()


def iter_vertical(corpus, sid=None, struct: str = "doc"):
    """The vertical file, as chunks of text."""
    attrs = token_attrs(corpus)
    lex = _escaped_lexicons(corpus, attrs)
    cols = [corpus._cols[a] for a in attrs]
    for d in _doc_ids(corpus, sid):
        a, z = int(corpus.doc_starts[d]), int(corpus.doc_starts[d + 1])
        out = [f"<{struct} {_meta_attrs(corpus.docs[d], d + 1)}>"]
        if z > a:
            new_sent, ends_sent, para_end, ws = _structure(corpus, a, z)
            values = [[lx[i] for i in col[a:z].tolist()] for lx, col in zip(lex.values(), cols)]
            rows = ["\t".join(t) for t in zip(*values)]
            in_p = False
            for k in range(z - a):
                if not in_p:
                    out.append("<p>")
                    in_p = True
                if new_sent[k]:
                    out.append("<s>")
                out.append(rows[k])
                if ends_sent[k]:
                    out.append("</s>")
                    if para_end[k]:
                        out.append("</p>")
                        in_p = False
                if ws[k] == WS_NONE and not para_end[k]:
                    out.append("<g/>")
        out.append(f"</{struct}>")
        yield "\n".join(out) + "\n"


def document_xml(corpus, d: int, lex=None) -> str:
    """One document as XML with word-level annotation (see the module docstring)."""
    attrs = [x for x in token_attrs(corpus) if x != "word"]
    if lex is None:
        lex = _xml_lexicons(corpus)
    a, z = int(corpus.doc_starts[d]), int(corpus.doc_starts[d + 1])
    out = ['<?xml version="1.0" encoding="UTF-8"?>', f"<text {_meta_attrs(corpus.docs[d], d + 1)}>"]
    if z > a:
        new_sent, ends_sent, para_end, ws = _structure(corpus, a, z)
        words = [lex["word"][i] for i in corpus._cols["word"][a:z].tolist()]
        values = {x: [lex[x][i] for i in corpus._cols[x][a:z].tolist()] for x in attrs}
        in_p, line, n_s = False, [], 0
        for k in range(z - a):
            if not in_p:
                out.append("<p>")
                in_p = True
            if new_sent[k]:
                n_s += 1
                line.append(f'<s n="{n_s}">')
            at = " ".join(f'{x}="{values[x][k]}"' for x in attrs)
            line.append(f"<w {at}>{words[k]}</w>")
            if ends_sent[k]:
                line.append("</s>")
                if para_end[k] or ws[k] != WS_NONE:      # glued sentences stay on one line
                    out.append("".join(line))
                    line = []
                if para_end[k]:
                    out.append("</p>")
                    in_p = False
            elif ws[k] != WS_NONE:
                line.append(" ")
    out.append("</text>")
    return "\n".join(out) + "\n"


def _xml_lexicons(corpus):
    """Escaped lexicons for document_xml: the word as element text, the others as attribute values."""
    lex = _escaped_lexicons(corpus, [x for x in token_attrs(corpus) if x != "word"], quotes=True)
    lex["word"] = _escaped_lexicons(corpus, ["word"])["word"]
    return lex


def _entry_names(corpus, ids, ext):
    """A file name in the archive for each document: its path in the corpus, with / separators."""
    seen, names = set(), []
    for d in ids:
        f = str(corpus.docs[d].get("file") or f"doc{d + 1}").replace("\\", "/")
        p = PurePosixPath(*[x for x in PurePosixPath(f).parts if x not in ("", ".", "..", "/")] or [f"doc{d + 1}"])
        base = str(p.with_suffix("")) if p.suffix.lower() in (".txt", ".xml", ".vert") else str(p)
        name, k = f"{base}{ext}", 2
        while name.lower() in seen:
            name, k = f"{base}_{k}{ext}", k + 1
        seen.add(name.lower())
        names.append(name)
    return names


def write_zip(corpus, sid, fmt: str, fileobj) -> None:
    """The xml or txt export of the selection, as a zip archive written to fileobj."""
    ids = _doc_ids(corpus, sid)
    names = _entry_names(corpus, ids, ".xml" if fmt == "xml" else ".txt")
    with zipfile.ZipFile(fileobj, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        if fmt == "xml":
            lex = _xml_lexicons(corpus)
            for d, name in zip(ids, names):
                zf.writestr(name, document_xml(corpus, d, lex))
        else:
            from annotation.reconstruct import IndexText
            it = IndexText(corpus.data_dir / "index")
            for d, name in zip(ids, names):
                zf.writestr(name, it.text(d) + "\n")


def zip_tempfile(corpus, sid, fmt: str):
    """The zip export in a temporary file (deleted when closed), positioned at its start."""
    tmp = tempfile.TemporaryFile()
    write_zip(corpus, sid, fmt, tmp)
    tmp.seek(0)
    return tmp
