#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Build a searchable corpus index from document files or web pages.

Each file is one document: .txt (UTF-8), .docx, .pptx, .xlsx, .pdf, .html or .htm (see
annotation/documents.py for what is read in each format). With --urls instead of --input, the
pages listed in a file (one address per line) are downloaded, and with --depth 1 the pages they
link to on the same site (annotation/web.py); their text and a metadata table (url, site,
title, date, lang, depth, fetched) are kept in <output>/sources/pages. With --table, the documents
are the rows of a CSV or TSV table: one column holds the text, the other columns are the
documents' metadata (annotation/documents.py, read_table); the texts and the metadata are kept
in <output>/sources/table, and the documents keep the table's order. Otherwise metadata comes
from three sources, merged in this order (later wins):
  1. the sub-folders the file sits in     -> attributes named by --folder-attr
                                            (one name per level: author,work)
  2. a date found in the file name         -> `date` (YYYY-MM-DD) and `year`
     (years 1000-2099 not glued to a letter or digit: `Balzac_1835` gives
     1835, `ch2003` gives nothing; --no-filename-dates turns this off)
  3. an optional CSV given with --metadata -> any columns; must have a `file`
     column holding the file name (with or without its extension, or the path
     relative to --input). A `date` column (YYYY, YYYY-MM or YYYY-MM-DD) also sets `year`.

Tokenisation, lemmatisation and tagging use spaCy by default. With --pipeline treetagger
they use unitok + TreeTagger with Sketch Engine's conventions instead (English or French; see
docs/sketch-engine.md). To use Sketch Engine's own annotation, export the corpus from Sketch
Engine as a vertical file and run import_vertical.py. Run this on a fast machine (your laptop),
then copy the output folder to the NAS.

Example:
  python build_corpus.py --input ~/corpus --output ./data/index \
      --folder-attr author --metadata ~/corpus/metadata.csv --n-process 4
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import re
import sys
import time
from array import array
from pathlib import Path

import numpy as np

from annotation.metadata import load_metadata_csv, match_report, print_match_report, row_for

ATTRS = ["word", "lc", "lemma", "tag", "pos"]
# same rules as annotation/metadata.py (tests/test_schema.py checks that the two agree)
DATE_RE = re.compile(r"(?<![^\W_])(1\d{3}|20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")
YEAR_RE = re.compile(r"(?<![^\W_])(1\d{3}|20\d{2})(?!\d)")
DATE_VALUE_RE = re.compile(r"^(\d{4})(?:-(0[1-9]|1[0-2])(?:-(\d{2}))?)?$")
WS_NONE, WS_SPACE, WS_NEWLINE = 0, 1, 2


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", type=Path, help="folder of documents (.txt, .docx, .pptx, .xlsx, .pdf, .html; "
                                                "searched recursively)")
    src.add_argument("--urls", type=Path, help="text file with the addresses of web pages, one per line")
    src.add_argument("--table", type=Path, help="CSV or TSV table: one row per document, a column of text, "
                                                "the other columns as metadata")
    p.add_argument("--text-column", help="with --table: the column holding the text (default: guessed)")
    p.add_argument("--id-column", help="with --table: the column naming the documents (default: guessed; "
                                       "an empty value: the row numbers)")
    p.add_argument("--depth", type=int, choices=(0, 1), default=0,
                   help="with --urls: 1 also downloads the pages they link to on the same site")
    p.add_argument("--max-pages", type=int, default=200, help="with --urls: at most this many pages (default 200)")
    p.add_argument("--delay", type=float, default=1.0,
                   help="with --urls: seconds between two requests to the same site (default 1)")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--data", type=Path,
                   help="the app's data folder: the index goes to DATA/corpora/<id>/index, "
                        "where <id> is made from --name (or given with --id)")
    g.add_argument("--output", type=Path, help="exact index folder to create (advanced)")
    p.add_argument("--id", help="folder name of the corpus inside data/corpora (default: from --name)")
    p.add_argument("--metadata", type=Path, help="optional CSV with a `file` column and any metadata columns")
    p.add_argument("--folder-attr", default="folder",
                   help="attribute name(s) for the sub-folder levels, comma-separated, "
                        "e.g. author,work for corpus/hugo/miserables/ch01.txt (default: folder)")
    p.add_argument("--no-filename-dates", action="store_true",
                   help="do not read dates or years in file names")
    p.add_argument("--model", default="en_core_web_sm", help="spaCy model (default: en_core_web_sm)")
    p.add_argument("--n-process", type=int, default=1, help="spaCy worker processes")
    p.add_argument("--batch-size", type=int, default=256)
    p.add_argument("--name", default="My corpus", help="display name of the corpus")
    p.add_argument("--pipeline", choices=("spacy", "treetagger"), default="spacy",
                   help="annotation: spaCy (default) or unitok + TreeTagger with Sketch Engine's conventions")
    p.add_argument("--language", choices=("en", "fr"), default="en", help="language for --pipeline treetagger")
    p.add_argument("--treetagger", type=Path, help="TreeTagger folder (with bin/ and lib/), for --pipeline treetagger")
    p.add_argument("--unitok", type=Path, help="unitok folder (with unitok.py and configs/), for --pipeline treetagger")
    p.add_argument("--split-hyphens", action="store_true",
                   help="split hyphenated words (God-fearing -> God - fearing) as spaCy does by default. "
                        "Without this option they stay one token, as in Sketch Engine.")
    p.add_argument("--semantic-tags", action="store_true",
                   help="also add USAS semantic tags (sem) with PyMUSAS (English and French; annotation/usas.py)")
    p.add_argument("--no-inverted-index", action="store_true",
                   help="do not write the inverted index (faster CQL queries; 4 bytes per token "
                        "and attribute on disk, not loaded in RAM). Build it later with "
                        "python -m app.invindex <corpus folder>")
    return p.parse_args()


def _valid_date(y, m, d) -> bool:
    try:
        datetime.date(int(y), int(m), int(d))
        return True
    except ValueError:
        return False


def filename_date(stem: str):
    """(date, None) or (None, year) or (None, None) for a file name without extension."""
    for m in DATE_RE.finditer(stem):
        if _valid_date(*m.groups()):
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}", None
    y = YEAR_RE.search(stem)
    return None, (y.group(1) if y else None)


def year_of_date(v):
    """The year of a YYYY, YYYY-MM or YYYY-MM-DD value, else None."""
    m = DATE_VALUE_RE.match(str(v).strip())
    if not m or (m.group(3) and not _valid_date(m.group(1), m.group(2), m.group(3))):
        return None
    return m.group(1)


def doc_metadata(path: Path, root: Path, folder_attr: str, csv_meta: dict, filename_dates: bool = True) -> dict:
    rel = path.relative_to(root)
    meta: dict[str, str] = {"file": str(rel)}
    names = [n.strip() for n in folder_attr.split(",") if n.strip()]
    for name, part in zip(names, rel.parts[:-1]):  # one attribute per folder level
        meta[name] = part
    if filename_dates:
        date, year = filename_date(path.stem)
        if date:
            meta["date"] = date
        elif year:
            meta["year"] = year
    row = row_for(rel.as_posix(), csv_meta)
    if row is not None:
        meta.update({k: v for k, v in row.items() if v != ""})
    if meta.get("date") and year_of_date(meta["date"]):
        meta["year"] = year_of_date(meta["date"])
    return meta


def slugify(name: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s or "corpus"


def keep_hyphenated_words(nlp):
    """Stop spaCy from splitting words at a plain hyphen (God-fearing stays one token).
    Dashes (–, —, --) between words are still split: "Government—we" -> Government — we."""
    from spacy.util import compile_infix_regex
    old = "(?:-|–|—|--|---|——|~)"
    infixes, changed = [], False
    for pat in nlp.Defaults.infixes:
        if old in pat:
            pat = pat.replace(old, "(?:–|—|--|---|——|~)")
            changed = True
        infixes.append(pat)
    if not changed:
        sys.exit("Could not adjust spaCy's hyphen rule for this spaCy version; use --split-hyphens")
    nlp.tokenizer.infix_finditer = compile_infix_regex(infixes).finditer


UNREADABLE: list[str] = []
ENCODINGS: dict[str, str] = {}        # files not read as UTF-8 (annotation/textio.py)


def read_paragraphs(path: Path) -> list[str]:
    """The paragraphs of a document file; a file that cannot be read gives an empty document (and
    a warning)."""
    from annotation.documents import paragraphs
    try:
        return paragraphs(path, ENCODINGS)
    except Exception as ex:  # noqa: BLE001 - a damaged file must not stop the build
        UNREADABLE.append(str(path))
        print(f"warning: could not read {path.name} ({type(ex).__name__}: {ex}); it is kept as an empty "
              "document", file=sys.stderr, flush=True)
        return []


def fetch_web_pages(a):
    """--urls: download the pages into <output>/sources and read them from there."""
    from annotation.web import fetch, write_pages
    if a.metadata:
        sys.exit("--metadata cannot be used with --urls (the pages' metadata come from the web)")
    urls = [ln.strip() for ln in a.urls.read_text(encoding="utf-8-sig").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]
    if not urls:
        sys.exit(f"No address in {a.urls}")
    print(f"Downloading {len(urls)} page(s)" + (", and the pages they link to on the same site" if a.depth else "")
          + " ...", flush=True)
    pages = fetch(urls, depth=a.depth, max_pages=a.max_pages, delay=a.delay,
                  log=lambda m: print(m, flush=True))
    if not pages:
        sys.exit("No page could be downloaded")
    folder = a.output / "sources" / "pages"
    a.metadata = write_pages(pages, folder)
    a.input, a.folder_attr, a.no_filename_dates = folder, "", True
    print(f"{len(pages)} page(s) downloaded, kept in {folder}", flush=True)


def read_table_source(a):
    """--table: write each row's text to <output>/sources/table/<name>.txt and the other columns to
    metadata.csv there; the documents are read from there, in the table's order."""
    from annotation.documents import read_table
    if a.metadata:
        sys.exit("--metadata cannot be used with --table (the table's columns are the metadata)")
    try:
        t = read_table(a.table, a.text_column, a.id_column)
    except ValueError as ex:
        sys.exit(str(ex))
    folder = a.output / "sources" / "table"
    folder.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for d in t["docs"] for k in d["meta"]))
    files = []
    with open(folder / "metadata.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["file", *keys])
        for d in t["docs"]:
            p = folder / f"{d['name']}.txt"
            p.write_text("\n".join(d["paragraphs"]) + "\n", encoding="utf-8")
            files.append(p)
            w.writerow([p.name, *(d["meta"].get(k, "") for k in keys)])
    a.input, a.metadata, a.folder_attr, a.no_filename_dates = folder, folder / "metadata.csv", "", True
    sep = {"\t": "tab", ";": "semicolon", ",": "comma"}[t["delimiter"]]
    print(f"{len(files)} documents read from {a.table.name} ({t['encoding']}, {sep}-separated; text: column "
          f"{t['text_column']!r}; names: " + (f"column {t['id_column']!r}" if t["id_column"] else "row numbers") + ")",
          flush=True)
    if t["skipped"]:
        print(f"warning: {len(t['skipped'])} row(s) without text skipped (rows "
              f"{', '.join(map(str, t['skipped'][:10]))}{' ...' if len(t['skipped']) > 10 else ''})", file=sys.stderr)
    return files


def main():
    a = parse_args()
    if a.pipeline == "treetagger":
        if not a.treetagger or not a.unitok:
            sys.exit("--pipeline treetagger needs --treetagger DIR and --unitok DIR")
    else:
        try:
            import spacy  # noqa: F401
        except ImportError:
            sys.exit("spaCy is not installed: pip install -r requirements-build.txt")

    if a.output is None:
        a.output = a.data / "corpora" / (a.id or slugify(a.name)) / "index"
    if (a.output / "meta.json").exists():
        print(f"Note: replacing the existing index in {a.output} (its subcorpora are kept)")
    if a.urls:
        fetch_web_pages(a)
    from annotation.documents import SUFFIXES, document_files
    files = read_table_source(a) if a.table else document_files(a.input)
    if not files:
        sys.exit(f"No documents ({', '.join(SUFFIXES)}) found under {a.input}")
    csv_meta = load_metadata_csv(a.metadata) if a.metadata else {}
    docs_meta = [doc_metadata(p, a.input, a.folder_attr, csv_meta, not a.no_filename_dates) for p in files]
    if a.metadata:
        rep = match_report(docs_meta, csv_meta)
        print_match_report(rep)
        a.metadata_table = rep

    if a.pipeline == "treetagger":
        return build_treetagger(a, files, docs_meta)

    res = annotate_spacy(lambda d: read_paragraphs(files[d]), len(files), a.model, a.n_process, a.batch_size,
                         a.split_hyphens)
    write_spacy_index(a.output, res, docs_meta, {"name": a.name, **source_meta(a), **encodings_meta(a)},
                      inverted_index=not a.no_inverted_index)
    semantic_tags(a)
    report_unreadable()
    print(f"Corpus id: {a.output.parent.name}")
    print(f"Done: {len(files)} documents, {res['n_tokens']:,} tokens, {res['n_sentences']:,} sentences "
          f"in {time.time() - res['t0']:.0f}s -> {a.output}")


def annotate_spacy(paragraphs_of, n_docs: int, model: str, n_process: int = 1, batch_size: int = 256,
                   split_hyphens: bool = False) -> dict:
    """Annotate n_docs documents with spaCy; paragraphs_of(d) gives the paragraphs (strings) of
    document d. Returns the columns of the index (see write_spacy_index). Also used by
    reannotate.py, with the paragraphs rebuilt from another index."""
    import spacy
    print(f"Loading the spaCy model {model} ...", flush=True)
    try:
        nlp = spacy.load(model, exclude=["parser", "ner"])
    except OSError as ex:
        sys.exit(f"spaCy model {model} is not installed ({ex})")
    if "senter" in nlp.disabled:
        nlp.enable_pipe("senter")
    nlp.max_length = 5_000_000
    if not split_hyphens:
        keep_hyphenated_words(nlp)

    lex = {k: {} for k in ATTRS}
    cols = {k: array("i") for k in ATTRS}
    ws = array("B")
    sent = array("i")
    doc_starts = [0]

    def ids(attr, value):
        d = lex[attr]
        i = d.get(value)
        if i is None:
            i = d[value] = len(d)
        return i

    def tasks():
        for di in range(n_docs):
            paras = paragraphs_of(di)
            for pi, para in enumerate(paras):
                yield para, (di, pi == len(paras) - 1)
            if not paras:
                yield "", (di, True)

    t0 = time.time()
    sent_id = -1
    current_doc = 0
    every = max(1, min(50, n_docs // 100))   # progress line every `every` documents
    print(f"Annotating {n_docs} documents ...", flush=True)
    for sdoc, (di, last_para) in nlp.pipe(tasks(), as_tuples=True, batch_size=batch_size, n_process=n_process):
        while current_doc < di:  # close finished documents (also empty ones)
            doc_starts.append(len(ws))
            current_doc += 1
            if current_doc % every == 0:
                el = time.time() - t0
                print(f"  {current_doc}/{n_docs} docs, {len(ws):,} tokens, {len(ws)/max(el,1e-9):,.0f} tok/s", flush=True)
        first = True
        for tok in sdoc:
            if tok.is_space:
                if len(ws) and doc_starts[-1] < len(ws):
                    ws[-1] = WS_NEWLINE
                continue
            if first or tok.is_sent_start:
                sent_id += 1
                first = False
            cols["word"].append(ids("word", tok.text))
            cols["lc"].append(ids("lc", tok.lower_))
            lemma = tok.lemma_ or tok.text
            if not split_hyphens and "-" in tok.text[1:-1] and not tok.is_punct:
                # hyphenated compound kept whole: spaCy's suffix rules give odd lemmas
                # (God-fearing -> god-feare), so use the form itself, as Sketch Engine does
                lemma = tok.text if tok.pos_ == "PROPN" else tok.lower_
            cols["lemma"].append(ids("lemma", lemma))
            cols["tag"].append(ids("tag", tok.tag_ or "_"))
            cols["pos"].append(ids("pos", tok.pos_ or "_"))
            ws.append(WS_SPACE if tok.whitespace_ else WS_NONE)
            sent.append(sent_id)
        if len(ws) > doc_starts[-1]:
            ws[-1] = WS_NEWLINE  # paragraph end
    while len(doc_starts) < n_docs + 1:
        doc_starts.append(len(ws))
    print(f"  {n_docs}/{n_docs} docs, {len(ws):,} tokens", flush=True)
    return {"lex": lex, "cols": cols, "ws": ws, "sent": sent, "doc_starts": doc_starts, "n_tokens": len(ws),
            "n_sentences": sent_id + 1, "model": model, "language": nlp.lang, "spacy_version": spacy.__version__,
            "hyphenated_words": "split" if split_hyphens else "kept", "t0": t0}


def write_spacy_index(out: Path, res: dict, docs_meta: list[dict], meta_extra: dict, inverted_index: bool = True) -> dict:
    """Write the result of annotate_spacy as an index (format 1) in the folder `out`."""
    print("Writing the index ...", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    lex, cols = res["lex"], res["cols"]
    for k in ATTRS:
        np.save(out / f"{k}.npy", np.frombuffer(cols[k], dtype=np.int32))
        inv = [None] * len(lex[k])
        for s, i in lex[k].items():
            inv[i] = s
        (out / f"{k}.lex.json").write_text(json.dumps(inv, ensure_ascii=False), encoding="utf-8")
    np.save(out / "ws.npy", np.frombuffer(res["ws"], dtype=np.uint8))
    np.save(out / "sent.npy", np.frombuffer(res["sent"], dtype=np.int32))
    np.save(out / "doc_starts.npy", np.asarray(res["doc_starts"], dtype=np.int64))
    (out / "docs.json").write_text(json.dumps(docs_meta, ensure_ascii=False), encoding="utf-8")
    meta = {
        "format": 1,
        "name": meta_extra.get("name", "My corpus"),
        "n_tokens": res["n_tokens"],
        "n_docs": len(docs_meta),
        "n_sentences": res["n_sentences"],
        "attrs": ATTRS,
        "model": res["model"],
        "language": res["language"],
        "spacy_version": res["spacy_version"],
        "hyphenated_words": res["hyphenated_words"],
        "built": time.strftime("%Y-%m-%d %H:%M"),
        **{k: v for k, v in meta_extra.items() if k != "name"},
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    if inverted_index:
        print("Building the inverted index ...", flush=True)
        from app.invindex import build as build_inverted_index
        build_inverted_index(out)
    return meta


def source_meta(a) -> dict:
    """meta.json: where the documents came from, and how the metadata table matched them."""
    table = {"metadata_table": a.metadata_table} if getattr(a, "metadata_table", None) else {}
    if a.urls:
        return {"source": "web", "web_depth": a.depth}
    if a.table:
        return {"source": "table", "table": a.table.name}
    return table


def semantic_tags(a):
    if a.semantic_tags:
        from annotation.usas import add_after_build
        try:
            add_after_build(a.output, processes=a.n_process, inverted_index=not a.no_inverted_index,
                            log=lambda m: print(m, flush=True))
        except (ValueError, ImportError) as ex:
            sys.exit(f"Semantic tags: {ex}")


def encodings_meta(a) -> dict:
    """meta.json: the files not read as UTF-8, by encoding (shown in Corpus info); also printed."""
    from annotation.textio import LABELS
    out: dict[str, list[str]] = {}
    for p, enc in ENCODINGS.items():
        out.setdefault(LABELS[enc], []).append(Path(p).relative_to(a.input).as_posix())
    for enc, names in out.items():
        print(f"warning: {len(names)} file(s) not in UTF-8 read as {enc}: {', '.join(names[:10])}"
              + (" ..." if len(names) > 10 else ""), file=sys.stderr)
    return {"encodings": out} if out else {}


def report_unreadable():
    if UNREADABLE:
        print(f"warning: {len(UNREADABLE)} file(s) could not be read and are empty documents: "
              + ", ".join(Path(p).name for p in UNREADABLE[:10]) + (" ..." if len(UNREADABLE) > 10 else ""),
              file=sys.stderr)


def build_treetagger(a, files, docs_meta):
    from annotation.treetagger import build
    b, extra = build([read_paragraphs(p) for p in files], docs_meta, a.language, a.treetagger, a.unitok)
    meta = b.write(a.output, {"name": a.name, **extra, **source_meta(a), **encodings_meta(a)}, inverted_index=not a.no_inverted_index)
    semantic_tags(a)
    report_unreadable()
    print(f"Corpus id: {a.output.parent.name}")
    print(f"Done: {meta['n_docs']} documents, {meta['n_tokens']:,} tokens, {meta['n_sentences']:,} sentences -> {a.output}")
    return meta


if __name__ == "__main__":
    main()
