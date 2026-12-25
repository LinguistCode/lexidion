# SPDX-License-Identifier: GPL-3.0-or-later
"""Corpus export (app/export.py, /api/export): the vertical file read back by import_vertical.py,
the XML archive parsed and compared with the index, the plain-text archive, subcorpora and
exclusions, and the endpoint."""
from __future__ import annotations

import io
import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from corpus_factory import T, random_docs, write_index

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import export  # noqa: E402
from app.corpus import Corpus  # noqa: E402
from annotation.reconstruct import IndexText  # noqa: E402

H = {"X-Corpus-App": "1"}


def tricky_docs():
    """Characters that need escaping, a hyphenated word, and metadata keys that are not XML names."""
    docs = random_docs(n_docs=12, seed=5)
    docs[1]["sents"].insert(0, T('AT&T/AT&T/NNP/PROPN says/say/VBZ/VERB "/"/``/PUNCT a<b/a<b/NN/NOUN '
                                 'God-fearing/god-fearing/JJ/ADJ ./././PUNCT'))
    docs[1]["meta"].update({"title": 'Say "hi" & <bye>', "1st key": "x", "naïve": "é"})
    return docs


def make_corpus(path: Path) -> Corpus:
    """The tricky corpus with every kind of spacing: glue inside sentences and between them,
    paragraphs (line break at a sentence end) and a line break inside a sentence."""
    d = write_index(path, tricky_docs(), "Export test")
    idx = d / "index"
    ws = np.load(idx / "ws.npy")
    sent = np.load(idx / "sent.npy")
    starts = np.load(idx / "doc_starts.npy")
    rng = np.random.default_rng(1)
    ends = np.ones(len(ws), bool)
    ends[:-1] = sent[1:] != sent[:-1]
    last = np.zeros(len(ws), bool)
    last[starts[1:] - 1] = True
    r = rng.random(len(ws))
    ws = np.where(last, 2, np.where(r < 0.15, 0, np.where(r < 0.3, 2, 1))).astype(np.uint8)
    np.save(idx / "ws.npy", ws)
    assert ((ws == 0) & ends & ~last).any() and ((ws == 2) & ~ends).any() and ((ws == 2) & ends & ~last).any()
    return Corpus(d)


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    return make_corpus(tmp_path_factory.mktemp("exp") / "exp")


def vert_text(c, sid=None, struct="doc"):
    return "".join(export.iter_vertical(c, sid, struct))


def expected_ws(c, a=0, z=None):
    """The spacing a vertical file can carry: none or a space inside a paragraph, a line break at
    its end. A line break inside a sentence (a whitespace run in the text) becomes a space."""
    z = len(c.ws) if z is None else z
    ws = c.ws[a:z].copy()
    sent = c.sent[a:z]
    ends = np.ones(z - a, bool)
    ends[:-1] = sent[1:] != sent[:-1]
    ws[(ws == 2) & ~ends] = 1
    return ws


def para_texts(c, d):
    """The paragraphs of document d rebuilt from the spacing a vertical file can carry."""
    a, z = int(c.doc_starts[d]), int(c.doc_starts[d + 1])
    ws, lex = expected_ws(c, a, z), c.lexicon("word")
    text = "".join(lex[i] + ("", " ", "\n")[s] for i, s in zip(c._cols["word"][a:z].tolist(), ws.tolist()))
    return text.strip("\n").split("\n")


def test_vertical_round_trip(corpus, tmp_path):
    import import_vertical
    f = tmp_path / "c.vert"
    f.write_text(vert_text(corpus), encoding="utf-8")
    out = tmp_path / "back" / "index"
    # nothing to give: columns (with pos), escaping and glue are detected
    meta = import_vertical.main(["--input", str(f), "--output", str(out), "--no-filename-dates",
                                 "--no-inverted-index"])
    assert meta["columns"] == ["word", "tag", "lemma", "pos"]
    back = Corpus(out.parent)
    for a in ("word", "tag", "lemma", "pos"):
        assert [back.lexicon(a)[i] for i in back._cols[a]] == [corpus.lexicon(a)[i] for i in corpus._cols[a]], a
    assert np.array_equal(back.doc_starts, corpus.doc_starts)
    assert np.array_equal(back.sent, corpus.sent)
    assert np.array_equal(back.ws, expected_ws(corpus))
    assert json.loads((out / "meta.json").read_text())["spacing"] == "glue"
    names = {"1st key": "_1st_key", }       # metadata keys made XML names
    for n, (d0, d1) in enumerate(zip(corpus.docs, back.docs)):
        assert d1 == {"id": f"d{n + 1}", **{names.get(k, k): str(v) for k, v in d0.items()}}
    # the text rebuilt from the imported index: the original's, a line break inside a sentence
    # (a whitespace run) being a space
    t1 = IndexText(out)
    for d in range(len(corpus.docs)):
        assert t1.text(d) == "\n".join(para_texts(corpus, d))


def test_sniff_escaping_and_pos(tmp_path):
    from annotation.vertical import parse_columns, sniff
    f = tmp_path / "a.vert"
    f.write_text("<doc>\n<s>\nAT&amp;T\tNP\tAT&amp;T-n\n</s>\n</doc>\n", encoding="utf-8")
    sn = sniff([f])
    assert sn["escaped"] and not sn["pos"] and parse_columns(None, sn) == ["word", "tag", "lempos"]
    # a bare & (Sketch Engine's export is not escaped): entities are left alone
    f.write_text("<doc>\nAT&T\tNP\tAT&T-n\n&amp;\tSYM\t&amp;-x\n</doc>\n", encoding="utf-8")
    assert not sniff([f])["escaped"]
    # a 4th column that is not UPOS throughout is not taken as pos
    f.write_text("<doc>\na\tDT\ta\tDET\nb\tNN\tb\tnoun\n</doc>\n", encoding="utf-8")
    assert parse_columns(None, sniff([f])) == ["word", "tag", "lemma", "_"]


def test_vertical_shape(corpus):
    v = vert_text(corpus)
    lines = v.splitlines()
    assert lines[0].startswith('<doc id="d1" file="')
    assert v.count("<doc ") == v.count("</doc>") == len(corpus.docs)
    assert v.count("<s>") == v.count("</s>") == int(corpus.sent.max()) + 1
    assert v.count("<p>") == v.count("</p>")
    tok = [x for x in lines if not x.startswith("<")]
    assert len(tok) == len(corpus.ws)
    assert all(len(x.split("\t")) == 4 for x in tok)          # word, tag, lemma, pos (lc left out)
    assert "AT&amp;T\tNNP\tAT&amp;T\tPROPN" in tok and "a&lt;b\tNN\ta&lt;b\tNOUN" in tok
    assert '"\t``\t"\tPUNCT' in tok                           # quotes need no escaping in text
    assert 'title="Say &quot;hi&quot; &amp; &lt;bye&gt;"' in v
    assert '_1st_key="x"' in v and 'naïve="é"' in v
    # every <g/> stands between two tokens of the same paragraph
    for i, x in enumerate(lines):
        if x == "<g/>":
            assert lines[i + 1] not in ("</p>", "</doc>") and lines[i - 1] != "<p>"
    assert vert_text(corpus, struct="text").startswith('<text id="d1"')


def test_xml_documents(corpus):
    buf = io.BytesIO()
    export.write_zip(corpus, None, "xml", buf)
    zf = zipfile.ZipFile(buf)
    names = zf.namelist()
    assert len(names) == len(corpus.docs)
    assert names[0] == corpus.docs[0]["file"].replace(".txt", ".xml")
    lexw = corpus.lexicon("word")
    for d, name in enumerate(names):
        root = ET.fromstring(zf.read(name))
        assert root.tag == "text" and root.get("id") == f"d{d + 1}" and root.get("file") == corpus.docs[d]["file"]
        a, z = int(corpus.doc_starts[d]), int(corpus.doc_starts[d + 1])
        ws_ = root.findall(".//w")
        assert [w.text for w in ws_] == [lexw[i] for i in corpus._cols["word"][a:z]]
        for at in ("lemma", "tag", "pos"):
            assert [w.get(at) for w in ws_] == [corpus.lexicon(at)[i] for i in corpus._cols[at][a:z]]
        assert all(set(w.attrib) == {"lemma", "tag", "pos"} for w in ws_)
        sents = root.findall(".//s")
        assert len(sents) == len(np.unique(corpus.sent[a:z]))
        assert [s.get("n") for s in sents] == [str(k) for k in range(1, len(sents) + 1)]
        # the text between the <w> elements is the spacing: one <p> per paragraph, a sentence per
        # line unless glued to the previous one; a line break inside a sentence becomes a space
        paras = [" ".join("".join(p.itertext()).strip().split("\n")) for p in root.findall("p")]
        assert paras == para_texts(corpus, d)
    d1 = ET.fromstring(zf.read(names[1]))
    assert d1.get("title") == 'Say "hi" & <bye>' and d1.get("_1st_key") == "x"
    assert [w.text for w in d1.findall(".//w")][:4] == ["AT&T", "says", '"', "a<b"]


def test_xml_spacing(tmp_path):
    """A hand-made spacing: glue inside and between sentences, a paragraph, nothing else."""
    d = write_index(tmp_path / "s", [{"file": "x.txt", "sents": [
        T("Hi/hi/UH/INTJ ,/,/,/PUNCT you/you/PRP/PRON ./././PUNCT"), T("Go/go/VB/VERB !/!/./PUNCT"),
        T("End/end/NN/NOUN ./././PUNCT")]}])
    np.save(d / "index" / "ws.npy", np.array([0, 1, 0, 0, 0, 2, 0, 2], np.uint8))
    c = Corpus(d)
    xml = export.document_xml(c, 0)
    root = ET.fromstring(xml)
    assert ["".join(p.itertext()).strip() for p in root.findall("p")] == ["Hi, you.Go!", "End."]
    assert IndexText(d / "index").text(0) == "Hi, you.Go!\nEnd."
    v = vert_text(c).splitlines()
    assert v[1:] == ["<p>", "<s>", "Hi\tUH\thi\tINTJ", "<g/>", ",\t,\t,\tPUNCT", "you\tPRP\tyou\tPRON", "<g/>",
                     ".\t.\t.\tPUNCT", "</s>", "<g/>", "<s>", "Go\tVB\tgo\tVERB", "<g/>", "!\t.\t!\tPUNCT",
                     "</s>", "</p>", "<p>", "<s>", "End\tNN\tend\tNOUN", "<g/>", ".\t.\t.\tPUNCT", "</s>", "</p>",
                     "</doc>"]


def test_text_archive(corpus):
    buf = io.BytesIO()
    export.write_zip(corpus, None, "txt", buf)
    zf = zipfile.ZipFile(buf)
    it = IndexText(corpus.data_dir / "index")
    assert [zf.read(n).decode() for n in zf.namelist()] == [it.text(d) + "\n" for d in range(len(corpus.docs))]


def test_selection_and_names(tmp_path):
    c = make_corpus(tmp_path / "sel")
    sid = c.save_subcorpus("Speaker B", filters={"speaker": ["B"]})["id"]
    c.set_exclusions(add={c.docs[1]["file"]: "test"})           # docs[1] is a speaker B document
    want = [d for d in range(len(c.docs)) if c.docs[d]["speaker"] == "B" and d != 1]
    assert c.docs[1]["speaker"] == "B" and len(want) == 3
    starts = [x.split(" file=")[0] for x in vert_text(c, sid).splitlines() if x.startswith("<doc ")]
    assert starts == [f'<doc id="d{d + 1}"' for d in want]
    assert vert_text(c).count("<doc ") == len(c.docs) - 1
    buf = io.BytesIO()
    export.write_zip(c, sid, "xml", buf)
    assert zipfile.ZipFile(buf).namelist() == [c.docs[d]["file"].replace(".txt", ".xml") for d in want]


def test_entry_names_are_unique_posix_paths():
    """Unique without regard to case (Windows and macOS file systems)."""
    class C:
        docs = [{"file": "a\\b.txt"}, {"file": "a/b.txt"}, {"file": "../x.vert"}, {"file": ""}, {"file": "A/B.TXT"}]
    assert export._entry_names(C, range(5), ".xml") == ["a/b.xml", "a/b_2.xml", "x.xml", "doc4.xml", "A/B_3.xml"]


def test_xml_name():
    taken = {"id"}
    assert [export.xml_name(k, taken) for k in ("id", "date of birth", "2x", "", "é")] == \
        ["id_2", "date_of_birth", "_2x", "attr", "é"]


def test_endpoint(tmp_path, monkeypatch):
    make_corpus(tmp_path / "data" / "corpora" / "exp")
    monkeypatch.setenv("CORPUS_DATA", str(tmp_path / "data"))
    import importlib
    import app.main as m
    m = importlib.reload(m)
    cl = TestClient(m.app)
    r = cl.get("/api/export", params={"corpus": "exp", "format": "vert"}, headers=H)
    assert r.status_code == 200 and r.headers["content-disposition"] == 'attachment; filename="export-test.vert"'
    assert r.text == vert_text(m.registry.get("exp"))
    for fmt in ("xml", "txt"):
        r = cl.get("/api/export", params={"corpus": "exp", "format": fmt}, headers=H)
        assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
        assert f'filename="export-test-{fmt}.zip"' in r.headers["content-disposition"]
        assert len(zipfile.ZipFile(io.BytesIO(r.content)).namelist()) == 13
    assert cl.get("/api/export", params={"corpus": "exp", "format": "docx"}, headers=H).status_code == 400
    assert cl.get("/api/export", params={"corpus": "exp", "subcorpus": "nope"}, headers=H).status_code == 400
