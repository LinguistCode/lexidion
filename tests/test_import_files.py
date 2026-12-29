# SPDX-License-Identifier: GPL-3.0-or-later
"""Files as other programs write them: encodings and separators of texts, web pages, tables and vertical
files, <text> as the document, numbers that are not years, names in exports."""
import json
from xml.etree import ElementTree as ET

import pytest

from annotation.documents import paragraphs
from annotation.metadata import load_metadata_csv, row_for
from annotation.textio import DAMAGED, decode, file_encoding
from annotation.vertical import sniff
from annotation.web import html_text
from app import export, schema
from test_annotation import _import, _tokens
from test_documents import POSIX, TT, run_build

FR = "« Été déjà à l’œuvre », dit-elle.\nDeuxième ligne.\n"


# ------------------------------------------------------------------ encodings
@pytest.mark.parametrize("raw, enc", [
    (FR.encode("utf-8"), "utf-8"), (FR.encode("utf-8-sig"), "utf-8"), (FR.encode("cp1252"), "cp1252"),
    (FR.encode("utf-16"), "utf-16"), (FR.encode("utf-16-le"), "utf-16-le"), (FR.encode("utf-16-be"), "utf-16-be"),
    (FR.encode("utf-32"), "utf-32"), (b"plain ascii", "utf-8"), (b"", "utf-8")])
def test_encoding_is_recognised(tmp_path, raw, enc):
    assert decode(raw) == (raw.decode("utf-8") if raw in (b"", b"plain ascii") else FR, enc)
    p = tmp_path / "x.txt"
    p.write_bytes(raw)
    assert file_encoding(p) == enc
    assert file_encoding(p, chunk=4) in (enc, "utf-8", "cp1252")       # a tiny part may not be enough, but no crash


def test_one_bad_byte_does_not_turn_utf8_into_windows_1252():
    text, enc = decode(FR.encode("utf-8") + b"caf\xe9")
    assert enc == DAMAGED and text == FR + "caf\ufffd"


def test_other_scripts_stay_utf8(tmp_path):
    for s in ("Страх и надежда", "恐怖と希望", "φόβος"):
        assert decode(s.encode("utf-8")) == (s, "utf-8")


def test_text_file_encodings_are_reported(tmp_path):
    seen = {}
    (tmp_path / "a.txt").write_bytes(FR.encode("cp1252"))
    (tmp_path / "b.txt").write_bytes(FR.encode("utf-8"))
    assert paragraphs(tmp_path / "a.txt", seen) == paragraphs(tmp_path / "b.txt", seen) == FR.splitlines()
    assert list(seen.values()) == ["cp1252"]


@pytest.mark.parametrize("head, enc, guessed", [
    ("", "cp1252", "cp1252"), ("", "utf-8", None), ('<meta charset="utf-8">', "utf-8", None),
    ('<meta charset="iso-8859-1">', "cp1252", None),            # browsers read this label as Windows-1252
    ('<meta charset="utf-8">', "cp1252", "cp1252"),             # a wrong declaration
    ('<meta charset="utf-16">', "utf-8", None), ("", "utf-16", None)])
def test_web_page_encodings(head, enc, guessed):
    r = html_text(f"<html><head>{head}</head><body><p>L’été « déjà »</p></body></html>".encode(enc))
    assert r["paragraphs"] == ["L’été « déjà »"] and r["guessed"] == guessed


@POSIX
def test_build_reports_the_files_not_in_utf8(tmp_path):
    src = tmp_path / "src"
    (src / "x").mkdir(parents=True)
    (src / "x" / "old.txt").write_bytes("Un café déjà froid .".encode("cp1252"))
    (src / "new.txt").write_text("Un café .", encoding="utf-8")
    (src / "meta.csv").write_bytes("file;année\nold.txt;1998\nnew.txt;2020\n".encode("cp1252"))
    out = tmp_path / "c" / "index"
    r = run_build("--input", src, "--output", out, "--metadata", src / "meta.csv", *TT)
    assert r.returncode == 0, r.stderr
    assert "1 file(s) not in UTF-8 read as Windows-1252: x/old.txt" in r.stderr
    assert json.loads((out / "meta.json").read_text(encoding="utf-8"))["encodings"] == {"Windows-1252": ["x/old.txt"]}
    from app.corpus import Corpus
    c = Corpus(out.parent)
    assert c.info()["encodings"] and _tokens(c).count("café") == 2
    assert [d["année"] for d in c.docs] == ["2020", "1998"]


# ------------------------------------------------------------------ metadata tables
@pytest.mark.parametrize("sep", [",", ";", "\t"])
@pytest.mark.parametrize("enc", ["utf-8", "utf-8-sig", "cp1252", "utf-16"])
def test_metadata_table_as_excel_writes_it(tmp_path, sep, enc):
    p = tmp_path / "m.csv"
    p.write_bytes(
                  "\r\n".join(sep.join(r) for r in (["file", "auteur", "note"], ["a.txt", "Zoé", f'"x{sep}y"'], ["", "", ""],
                                                    ["b.txt", "Noël", ""])).encode(enc))
    t = load_metadata_csv(p)
    assert len(t.rows) == 2
    assert row_for("a.txt", t) == {"auteur": "Zoé", "note": f"x{sep}y"} and row_for("b", t)["auteur"] == "Noël"


def test_commas_in_a_semicolon_table(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("title, subtitle, place;file\nA, b, c;a.txt\n", encoding="utf-8")
    assert row_for("a.txt", load_metadata_csv(p)) == {"title, subtitle, place": "A, b, c"}


# ------------------------------------------------------------------ vertical files
def test_text_structures_are_documents_when_there_is_no_doc(tmp_path, capsys):
    v = "<text id='t1' titre='L\"été'>\nfear\tNN\tfear\n</text>\n<text id=\"t2\">\nhope\tNN\thope\n</text>\n"
    c, _ = _import(tmp_path, v)
    assert [d["file"] for d in c.docs] == ["t1", "t2"] and c.docs[0]["titre"] == 'L"été'
    assert "each <text> is a document" in capsys.readouterr().out


def test_text_inside_doc_is_not_a_document(tmp_path):
    c, _ = _import(tmp_path, '<doc id="d">\n<text id="t">\nfear\tNN\tfear\n</text>\n<text id="u">\nwar\tNN\twar\n</text>\n</doc>\n')
    assert [d["file"] for d in c.docs] == ["d"]


def test_unknown_structures_are_named(tmp_path, capsys):
    v = '<article n="1">\nfear\tNN\tfear\n</article>\n<article n="2">\nwar\tNN\twar\n</article>\n'
    c, _ = _import(tmp_path, v)
    assert c.n_docs == 1 and "found: article" in capsys.readouterr().err
    p = tmp_path / "y.vert"
    p.write_text(v, encoding="utf-8")
    assert sniff([p])["structs"] == ["article"] and sniff([p])["doc_struct"] is None


def test_windows_1252_vertical(tmp_path, capsys):
    import import_vertical
    p = tmp_path / "x.vert"
    p.write_bytes('<doc id="é">\nété\tNOM\tété\n</doc>\n'.encode("cp1252"))
    import_vertical.main(["--input", str(p), "--output", str(tmp_path / "c" / "index"), "--name", "T", "--tagset", "tt-fr"])
    assert "x.vert is not UTF-8: read as Windows-1252" in capsys.readouterr().err
    assert "été" in json.loads((tmp_path / "c" / "index" / "word.lex.json").read_text(encoding="utf-8"))


def test_a_numeric_id_is_not_a_year(tmp_path):
    c, _ = _import(tmp_path, '<doc id="1850">\nfear\tNN\tfear\n</doc>\n<doc id="18620403">\nwar\tNN\twar\n</doc>\n'
                             '<doc id="speech_2001-09-11">\nwar\tNN\twar\n</doc>\n<doc id="7" filename="1862.txt">\nwar\tNN\twar\n</doc>\n')
    assert [d.get("year") for d in c.docs] == [None, None, "2001", "1862"]


def test_numeric_ids_are_identifiers_in_the_schema():
    assert schema.infer_type("id", ["1850", "1851"]) == schema.infer_type("doc.id", ["1", "2"]) == "text"
    assert schema.infer_type("year", ["1850", "1851"]) == "date" and schema.infer_type("period", ["1850"]) == "date"
    assert schema.infer_type("grid", ["1", "2"]) == "number"


# ------------------------------------------------------------------ exports
@pytest.mark.parametrize("name, out", [("année", "année"), ("anne\u0301e", "année"), ("жанр", "жанр"), ("ジャンル", "ジャンル"),
                                       ("lieu d'édition", "lieu_d_édition"), ("2e âge", "_2e_âge"), ("m²", "m_"), ("a×b", "a_b")])
def test_attribute_names_in_exports(name, out):
    n = export.xml_name(name, set())
    assert n == out and ET.fromstring(f'<text {n}="x"/>').attrib == {out: "x"}
