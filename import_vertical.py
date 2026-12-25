#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Build a corpus index from vertical files, e.g. a Sketch Engine user corpus exported with
Manage corpus > Download > vertical. Tokens, tags and lemmas are kept exactly as in the file,
so queries and counts use Sketch Engine's own tokenisation and annotation.

The `tag` attribute holds the original tag (English TreeTagger tagset with Sketch Engine
modifications, French TreeTagger or FreeLing tags); `pos` holds Universal POS derived from it
(see docs/sketch-engine.md), which the app uses for punctuation, numbers and word classes.

Example:
  python import_vertical.py --input corpus.vert --data data --name "Presidents (SkE)"
  python import_vertical.py --input novels.vert --data data --name "Novels" --doc-struct chapter
  python import_vertical.py --input exports/ --data data --name "Mon corpus" --metadata meta.csv
"""
from __future__ import annotations

import argparse
import re
import sys
import time
import unicodedata
from pathlib import Path

from annotation.index_writer import IndexBuilder
from annotation.metadata import load_metadata_csv, match_report, print_match_report
from annotation.tagsets import TAGSETS
from annotation.textio import LABELS, file_encoding
from annotation.vertical import VerticalReader, language_of, parse_columns, sniff

VERT_SUFFIXES = {".vert", ".vrt", ".vertical", ".txt", ".tsv"}


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s or "corpus"


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--input", required=True, type=Path,
                   help="a vertical file, or a folder of them (.vert, .vrt, .vertical, .txt, .tsv)")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--data", type=Path, help="the app's data folder: the index goes to DATA/corpora/<id>/index")
    g.add_argument("--output", type=Path, help="exact index folder to create (advanced)")
    p.add_argument("--id", help="folder name of the corpus inside data/corpora (default: from --name)")
    p.add_argument("--name", default="My corpus", help="display name of the corpus")
    p.add_argument("--columns", help="column names in order, comma-separated: word, tag, lemma, lempos, _ "
                                     "(default: detected; Sketch Engine exports are word,tag,lempos)")
    p.add_argument("--tagset", choices=("auto",) + TAGSETS, default="auto",
                   help="tagset of the tag column, used to derive Universal POS (default: detected)")
    p.add_argument("--metadata", type=Path, help="optional CSV with a `file` column (matched against the "
                                                  "document's filename or id attribute)")
    p.add_argument("--folder-attr", help="attribute names for the folder levels of each document's filename, "
                                         "comma-separated (e.g. author,work)")
    p.add_argument("--doc-struct", help="structure that is the document, e.g. chapter (default: doc, or text "
                                        "without any doc; a nested archive_file wins). It inherits the attributes of the enclosing "
                                        "structures.")
    p.add_argument("--no-filename-dates", action="store_true",
                   help="do not read dates or years in the documents' file names")
    e = p.add_mutually_exclusive_group()
    e.add_argument("--unescape", dest="unescape", action="store_const", const=True, default=None,
                   help="decode XML entities (&amp; &lt; ...) in words, tags and lemmas (default: when the "
                        "file has entities and no bare & < >, as in Lexidion Lab's export)")
    e.add_argument("--no-unescape", dest="unescape", action="store_const", const=False,
                   help="keep XML entities as they are")
    p.add_argument("--semantic-tags", action="store_true",
                   help="also add USAS semantic tags (sem) with PyMUSAS (English and French; annotation/usas.py)")
    p.add_argument("--n-process", type=int, default=1, help="processes for --semantic-tags")
    p.add_argument("--no-inverted-index", action="store_true",
                   help="do not write the inverted index (see build_corpus.py --help)")
    return p.parse_args(argv)


def main(argv=None):
    a = parse_args(argv)
    if a.input.is_dir():
        paths = sorted(p for p in a.input.rglob("*") if p.is_file() and p.suffix.lower() in VERT_SUFFIXES)
    else:
        paths = [a.input]
    if not paths or not all(p.exists() for p in paths):
        sys.exit(f"No vertical file found at {a.input}")
    if a.output is None:
        a.output = a.data / "corpora" / (a.id or slugify(a.name)) / "index"

    sn = sniff(paths)
    columns = parse_columns(a.columns, sn)
    tagset = sn["tagset"] if a.tagset == "auto" else a.tagset
    if a.unescape is None:
        a.unescape = sn["escaped"]
    if "tag" in columns and "pos" not in columns and tagset is None:
        top = sorted(sn["tags"], key=sn["tags"].get, reverse=True)[:15]
        sys.exit(f"Could not recognise the tagset (most frequent tags: {' '.join(top)}). "
                 f"Give it with --tagset ({', '.join(TAGSETS)}).")
    if a.doc_struct is None and sn["doc_struct"]:
        a.doc_struct = sn["doc_struct"]
        print(f"No <doc> in the file: each <{a.doc_struct}> is a document")
    elif a.doc_struct is None and sn["structs"]:
        print("warning: no <doc> or <text> in the file: each file is one document. If one of its structures is "
              f"the document, name it with --doc-struct (found: {', '.join(sn['structs'])})", file=sys.stderr)
    for p in paths:
        if (enc := file_encoding(p)) != "utf-8":
            print(f"warning: {p.name} is not UTF-8: read as {LABELS[enc]}", file=sys.stderr)
    print(f"Columns: {', '.join(columns)}; tagset: {tagset or '-'}"
          + ("; XML entities decoded" if a.unescape else ""))

    t0 = time.time()
    csv_meta = load_metadata_csv(a.metadata) if a.metadata else {}
    reader = VerticalReader(columns, tagset, folder_attr=a.folder_attr, csv_meta=csv_meta, unescape=a.unescape,
                            doc_struct=a.doc_struct, filename_dates=not a.no_filename_dates)
    print(f"Reading {len(paths)} file(s) ...", flush=True)
    b = reader.build(paths)
    if not b.n_tokens:
        sys.exit("No tokens found")
    r = reader.report
    if r.bad_lines:
        print(f"warning: {r.bad_lines:,} line(s) with missing columns or an empty word", file=sys.stderr)
    if r.lempos_unsplit:
        print(f"warning: {r.lempos_unsplit:,} lempos value(s) without a -x suffix, kept whole", file=sys.stderr)
    if a.doc_struct and r.outside_struct:
        print(f"warning: {r.outside_struct:,} document(s) made of tokens outside <{a.doc_struct}>", file=sys.stderr)
    for ex in r.examples:
        print(f"  {ex}", file=sys.stderr)
    table = {}
    if a.metadata:
        table = {"metadata_table": match_report(b.docs_meta, csv_meta)}
        print_match_report(table["metadata_table"])

    if (a.output / "meta.json").exists():
        print(f"Note: replacing the existing index in {a.output} (its subcorpora are kept)")
    print("Writing the index ...", flush=True)
    meta = b.write(a.output, {
        "name": a.name,
        "model": f"vertical import ({tagset or ('pos column' if 'pos' in columns else 'no tags')})",
        "annotation": "vertical",
        "tagset": tagset,
        "language": language_of(tagset),
        "source_files": [p.name for p in paths],
        "columns": columns,
        "hyphenated_words": "kept",
        # whether the file says where the spaces were (<g/>): needed to rebuild the text (reannotate.py)
        "spacing": "glue" if r.glue else "none",
        **table,
    }, inverted_index=not a.no_inverted_index)
    if a.semantic_tags:
        from annotation.usas import add_after_build
        try:
            add_after_build(a.output, processes=a.n_process, inverted_index=not a.no_inverted_index,
                            log=lambda m: print(m, flush=True))
        except (ValueError, ImportError) as ex:
            sys.exit(f"Semantic tags: {ex}")
    print(f"Corpus id: {a.output.parent.name}")
    print(f"Done: {meta['n_docs']} documents, {meta['n_tokens']:,} tokens, {meta['n_sentences']:,} sentences "
          f"in {time.time() - t0:.0f}s -> {a.output}")
    return meta


if __name__ == "__main__":
    main()
