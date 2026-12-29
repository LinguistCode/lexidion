# SPDX-License-Identifier: GPL-3.0-or-later
"""Regressions of the bug hunt in the tools other than the concordance and the coding page
(2026-12-25): each test is a case that gave a wrong result, lost data or failed."""
import json
import threading

import numpy as np
import pytest
from fastapi.testclient import TestClient

from annotation.metadata import load_metadata_csv, name_variants
from app import export, reflist, subcorpora, xlsx
from app.corpus import Corpus
from app.cql import CQLError, literal, parse
from app.jsonfile import read_json
from app.lexicons import LexiconStore
from corpus_factory import HAND_DOCS, T, write_index

ATTRS = {"word", "lc", "lemma", "tag", "pos"}


def doc(file, words, **meta):
    return {"file": file, "meta": meta, "sents": [T(" ".join(f"{w}/{w.lower()}/NN/NOUN" for w in words.split()))]}


@pytest.fixture()
def hand(tmp_path):
    """A corpus of its own, for the tests that change it."""
    return Corpus(write_index(tmp_path / "hand", HAND_DOCS, "Hand corpus"))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    import importlib
    write_index(tmp_path / "corpora" / "hand", HAND_DOCS, "Hand corpus")
    monkeypatch.setenv("CORPUS_DATA", str(tmp_path))
    monkeypatch.delenv("CORPUS_PASSWORD", raising=False)
    import app.main as main
    main = importlib.reload(main)
    with TestClient(main.app) as c:
        c.data = tmp_path
        yield c


# ------------------------------------------------------------------ files that hold the user's work
@pytest.mark.parametrize("raw", [b'[{"id": "x", "na', b"\x00\x00\x00", b'{"a": 1}', b"\xff\xfe\x00"])
def test_a_damaged_file_is_kept_and_reported(tmp_path, raw):
    d = write_index(tmp_path / "hand", HAND_DOCS)
    (d / "subcorpora.json").write_bytes(raw)
    c = Corpus(d)
    assert c.subcorpora == [] and any(p.startswith("subcorpora.json is damaged") for p in c.info()["problems"])
    c.save_subcorpus("New", {"speaker": ["A"]}, {})           # writes subcorpora.json again
    assert (d / "subcorpora.json.damaged").read_bytes() == raw


def test_read_json(tmp_path):
    p = tmp_path / "x.json"
    assert read_json(p) == (None, None)
    p.write_text('{"a": 1}', encoding="utf-8-sig")
    assert read_json(p) == ({"a": 1}, None)
    p.write_text("{", encoding="utf-8")
    read_json(p)
    p.write_text("[", encoding="utf-8")
    read_json(p)
    assert (tmp_path / "x.json.damaged").read_text() == "{" and (tmp_path / "x.json.damaged2").read_text() == "["


def test_words_excluded_at_the_same_time_are_all_kept(tmp_path):
    st = LexiconStore(tmp_path)
    words = [f"w{i}" for i in range(12)]
    lid = st.create_from_text("L", "\n".join(words))["id"]
    ts = [threading.Thread(target=st.set_stop, args=(lid, "L"), kwargs={"add": [w]}) for w in words]
    [t.start() for t in ts], [t.join() for t in ts]
    assert st.load(lid)["stop"]["L"] == sorted(words)


# ------------------------------------------------------------------ CQL
def test_document_conditions_add_up(hand):
    def n(q):
        return len(hand.hits(q)[0])
    assert n('"fear"%c') == 7
    assert n('"fear"%c within <doc speaker="B"/>') == 3
    assert n('"fear"%c within <doc speaker="B"/> within <doc year="2005"/>') == 1
    assert n('"fear"%c within <doc speaker="B"/> within <doc speaker="A"/>') == 0     # gave A's hits
    assert n('"fear"%c within <doc speaker="A|B" speaker="(?i)b|c"/>') == 3
    assert n('<s/> containing "fear"%c within <doc speaker="B"/>') == 2
    assert n('<s/> containing "fear"%c !within <doc speaker="B"/>') == 2
    assert n('(union [lemma="fear"] [lemma="terror"]) within <doc speaker="C"/>') == 2
    with pytest.raises(CQLError, match="can only be restricted by"):
        hand.hits('<s/> containing "fear" within s')


def test_quoted_and_accented_attribute_names(tmp_path):
    c = Corpus(write_index(tmp_path / "c", [doc("a", "fear", **{"text type": "novel", "année": 1850}),
                                            doc("b", "fear", **{"text type": "poem", "année": 1900})]))
    assert len(c.hits('"fear" within <doc "text type"="novel"/>')[0]) == 1
    assert len(c.hits('"fear" within <doc année="1900"/>')[0]) == 1


def test_literal_comparison_takes_any_character(tmp_path):
    odd = ['a.b', 'x\\y', '"', 'c\\"d', "\\"]
    c = Corpus(write_index(tmp_path / "c", [{"file": "a", "sents": [[(w, w, "NN", "NOUN") for w in odd + ["axb"]]]}]))
    for i, w in enumerate(odd):
        assert c.hits(f"[word=={literal(w)}]")[0].tolist() == [i]


def test_nested_parentheses_are_an_error_not_a_crash():
    with pytest.raises(CQLError, match="nested"):
        parse("(" * 20000 + '"a"' + ")" * 20000, ATTRS)


# ------------------------------------------------------------------ hits, filters, frequencies
def test_frequency_row_and_its_concordance_have_the_same_hits(hand):
    q = '[lemma="fear" | lemma="of"] [pos="NOUN|ADP"]'
    res = hand.frequency(q, by="node", attr="lemma")
    assert res["summary"]["nodes_total"] == res["summary"]["nodes_listed"] == len(res["rows"])
    s, e = hand.hits(q)
    for r in res["rows"]:
        kept = hand._apply_filter(s, e, {"node": {"attr": "lemma", "value": r["value"]}})[0]
        assert len(kept) == r["hits"]
    assert sum(r["hits"] for r in res["rows"]) == len(s)


def test_filters_follow_one_another(client):
    q = {"query": "fear", "qtype": "simple"}
    near = {"attr": "lc", "value": "of", "left": 2, "right": 2}
    everything = client.post("/api/kwic", json=q).json()["total"]
    one = client.post("/api/kwic", json={**q, "filter": near}).json()["total"]
    left = client.post("/api/kwic", json={**q, "filter": {**near, "mode": "neg"}}).json()["total"]
    assert one + left == everything and one and left
    both = {"attr": "lc", "value": "of", "left": 2, "right": 2, "mode": "neg", "prev": near}
    assert client.post("/api/kwic", json={**q, "filter": both}).json()["total"] == 0
    assert client.post("/api/kwic", json={**q, "filter": {"prev": near}}).json()["total"] == one


def test_an_attribute_the_corpus_lacks_is_a_message(client):
    r = client.post("/api/wordlist", json={"attr": "sem"})
    assert r.status_code == 400 and "sem" in r.json()["detail"]


def test_counts_computed_before_a_change_are_not_kept(hand, monkeypatch):
    """The exclusions change while a search is running: its result must not be served afterwards."""
    run = hand.matcher.run

    def slow(*a):
        res = run(*a)
        monkeypatch.setattr(hand.matcher, "run", run)
        hand.set_exclusions(add={"a/2001_one.txt": ""})
        return res
    monkeypatch.setattr(hand.matcher, "run", slow)
    assert len(hand.hits('"fear"%c')[0]) == 7
    assert len(hand.hits('"fear"%c')[0]) == 4


def test_sentences_of_excluded_documents_are_not_counted(hand):
    assert hand.info()["sentences"] == 7
    hand.set_exclusions(add={"a/2001_one.txt": ""})
    assert hand.info()["sentences"] == 5


# ------------------------------------------------------------------ exclusions and duplicates
def test_documents_of_the_same_file_are_excluded_one_by_one(tmp_path):
    d = write_index(tmp_path / "c", [doc("book", "one two"), doc("book", "three four"), doc("other", "five")])
    c = Corpus(d)
    keys = [c.excl_key(i) for i in range(3)]
    assert len(set(keys)) == 3
    c.set_exclusions(add={keys[0]: ""})
    assert c.excluded.tolist() == [True, False, False]
    assert Corpus(d).excluded.tolist() == [True, False, False]
    with pytest.raises(ValueError, match="At least one document"):
        c.set_exclusions(add={keys[1]: "", "other": ""})


def test_duplicates_keep_a_copy_that_is_still_in_the_corpus(tmp_path):
    text = " ".join(f"w{i}" for i in range(40))
    c = Corpus(write_index(tmp_path / "c", [doc("a", text), doc("b", text), doc("c", text), doc("z", "other words here")]))

    def suggested():
        docs = c.find_duplicates()["clusters"][0]["docs"]
        return {x["file"] for x in docs if x["keeper"]}, {x["file"] for x in docs if x["suggest_exclude"]}
    assert suggested() == ({"a"}, {"b", "c"})
    c.set_exclusions(add={"a": ""})
    keeper, out = suggested()
    assert keeper == {"b"} and "b" not in out


def test_duplicates_of_short_texts(tmp_path):
    c = Corpus(write_index(tmp_path / "c", [doc("a", "one two"), doc("b", "three four")]))
    assert c.find_duplicates(k=7)["clusters"] == []


# ------------------------------------------------------------------ groups
def test_no_bootstrap_test_with_a_single_document(tmp_path):
    c = Corpus(write_index(tmp_path / "c", [doc("a", "fear a b c", g="x"), doc("b", "fear fear b c", g="y"), doc("c", "d e f g", g="y")]))
    p = c.compare('"fear"', group_attr="g", n_boot=200)["pairs"][0]
    assert p["boot_p"] is None and p["boot_lr_lo"] is None


def test_collocations_by_group_name_the_subcorpus_of_each_group(client):
    ids = []
    for sp in "AB":
        r = client.post("/api/subcorpora", json={"name": sp, "filters": {"speaker": [sp]}}).json()
        ids = [s["id"] for s in r["subcorpora"]]
    res = client.post("/api/collocations/groups", json={"query": "fear", "qtype": "simple", "group_subcorpora": ids, "min_fab": 1, "min_fb": 1})
    assert res.status_code == 200, res.text
    assert [g["subcorpus"] for g in res.json()["groups"] if g["label"] in "AB"] == ids


# ------------------------------------------------------------------ subcorpora
def test_split_gives_every_value_a_subcorpus(tmp_path, monkeypatch, client):
    long = "The " + "very " * 40 + "long title"
    write_index(client.data / "corpora" / "s", [doc("a", "x", t="Poem"), doc("b", "x", t="poem"), doc("c", "x", t=long + " 1"),
                                                doc("d", "x", t=long + " 2")])
    r = client.post("/api/subcorpora/split", json={"corpus": "s", "attr": "t"}).json()
    subs = r["subcorpora"]
    assert r["skipped"] == [] and len(subs) == 4 and [s["docs"] for s in subs] == [1] * 4
    assert len({s["name"].casefold() for s in subs}) == 4
    again = client.post("/api/subcorpora/split", json={"corpus": "s", "attr": "t"}).json()
    assert len(again["subcorpora"]) == 4


def test_a_number_that_is_not_finite_is_no_number():
    assert subcorpora._num("nan") is None and subcorpora._num("inf") is None and subcorpora._num("1850") == 1850


# ------------------------------------------------------------------ reference lists
@pytest.mark.parametrize("raw, items, total", [
    (b"the\t1,234\nof\t20\n", [("the", 1234), ("of", 20)], None),
    (b"rank,word,freq,per million\n1,the,500,99.5\n2,of,300,60\n", [("the", 500), ("of", 300)], None),
    (b"word\tfreq\tdocs\nthe\t500\t3\n", [("the", 500)], None),
    (b'"a,b",5\n#total,1000\n', [("a,b", 5)], 1000),
    ("été\t5\n".encode("cp1252"), [("été", 5)], None),
    ("été\t5\n".encode("utf-16"), [("été", 5)], None),
    (b'\xef\xbb\xbf"# My corpus, 2 | N = 9"\nitem,frequency,per_million,arf\nthe,500,9.5,3\n', [("the", 500)], None),   # our own CSV
    (b"x\t-4\ny\tnan\nz\t2\n", [("z", 2)], None),
])
def test_reference_list_formats(raw, items, total):
    r = reflist.parse(raw)
    assert r["items"] == items and r["total"] == total


def test_a_file_without_frequencies_does_not_replace_a_reference_list(client):
    def up(raw):
        return client.post("/api/reference", files={"file": ("ref.csv", raw)})
    assert up(b"fear,10\nwar,x\n").json()["read"] == 1
    assert up(b"no frequencies here\n").status_code == 400
    assert (client.data / "reference" / "ref.csv").read_bytes() == b"fear,10\nwar,x\n"


# ------------------------------------------------------------------ lexicons
def test_lexicon_words_and_quotes(tmp_path):
    st = LexiconStore(tmp_path / "lex")
    assert st.create_from_text("typed", "term\nfear")["categories"]["typed"] == ["fear", "term"]      # not a header
    assert st.create_from_text("", "word\nfear", "f.txt")["categories"]["f"] == ["fear"]              # a header
    c = Corpus(write_index(tmp_path / "c", [{"file": "a", "sents": [[('o"c', 'o"c', "NN", "NOUN"), ("oc", "oc", "NN", "NOUN")]]}]))
    lid = st.create_from_text("q", 'o"c')["id"]
    assert st.analyse(c, lid, "q")["total"] == 1
    st.set_stop(lid, "q", add=['o"c'])
    assert st.analyse(c, lid, "q")["total"] == 0                       # so that the words can be put back


# ------------------------------------------------------------------ metadata tables
def test_a_row_applies_to_the_document_it_names(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("file ,who\na/x.txt,first\nb/x.txt,second\nSt. Ives,ives\nSt. Mary,mary\n1.5,five\n", encoding="utf-8")
    t = load_metadata_csv(p)

    def who(file):
        return next((t[v]["who"] for v in name_variants(file) if v in t), None)
    assert [who(f) for f in ("a/x.txt", "b/x.txt", "St. Ives", "St. Mary.txt", "sub/1.5.txt")] == ["first", "second", "ives", "mary", "five"]
    assert who("c/x.txt") is None and who("1.7") is None and who("St. John") is None


def test_metadata_table_messages(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("name,who\nx,y\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="`file` column"):
        load_metadata_csv(p)
    p.write_text("file,who\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="no row"):
        load_metadata_csv(p)


# ------------------------------------------------------------------ exports
def test_exports_stay_readable_with_control_characters():
    assert export._attr("a\x0bb") == '"a\ufffdb"'


def test_words_that_look_like_excel_errors_stay_text():
    from io import BytesIO
    from openpyxl import load_workbook
    raw = xlsx.workbook([xlsx.Sheet("S", [xlsx.Column("Word")], [["#N/A"], ["=1+1"], ["#fear"]])])
    cells = [r[0] for r in load_workbook(BytesIO(raw))["S"].iter_rows(min_row=2)]
    assert [(c.value, c.data_type) for c in cells] == [("#N/A", "s"), ("=1+1", "s"), ("#fear", "s")]


# ------------------------------------------------------------------ frequencies by period
def test_ufa_minimum_size_of_a_text(tmp_path):
    docs = [doc(f"{y}{k}", "fear war " * n, year=y) for y in (2001, 2002) for k, n in (("a", 1), ("b", 30))]
    c = Corpus(write_index(tmp_path / "c", docs))
    kw = dict(time_attr="year", min_node=1, min_fab=1)
    every = c.fluctuation('"fear"', **kw)
    long = c.fluctuation('"fear"', min_size=10, **kw)
    n = [sum(p["node"] for p in r["periods"]) for r in (every, long)]
    assert n == [62, 60]


def test_supplementary_column_without_documents(hand):
    r = hand.correspondence(group_attr="speaker", min_freq=1, col_sup=["nobody"])
    assert r["absent_sup"] == ["nobody"] and np.isfinite(r["total_inertia"])


def test_schema_file_that_is_damaged(tmp_path):
    d = write_index(tmp_path / "hand", HAND_DOCS)
    (d / "schema.json").write_text("{", encoding="utf-8")
    assert any("schema.json" in p for p in Corpus(d).info()["problems"])
    assert json.loads((d / "index" / "meta.json").read_text())["n_docs"] == 4


# ------------------------------------------------------------------ what a row and its button give
@pytest.fixture()
def mixed(tmp_path):
    """"may" is a word, a number and a symbol; "x-1" has a part made of letters, "x1" has none."""
    s = "may/may/MD/VERB may/may/CD/NUM may/may/SYM/SYM fear/fear/NN/NOUN x-1/code/NN/NOUN x1/code/NN/NOUN may/may/MD/VERB fear/fear/NN/NOUN"
    return Corpus(write_index(tmp_path / "mixed", [{"file": f"{i}.txt", "meta": {"part": p}, "sents": [T(s), T(s)]}
                                                   for i, p in enumerate("ABB")]))


@pytest.mark.parametrize("unit, may, code", [("tokens", 24, 12), ("words", 18, 12), ("nopunctnum", 12, 12), ("alpha", 24, 6)])
def test_word_list_rows_and_their_concordances_agree(mixed, unit, may, code):
    rows = {r["item"]: r for r in mixed.wordlist(attr="lemma", unit=unit)["rows"]}
    assert rows["may"]["f"] == may and rows["code"]["f"] == code
    for n, skip in ((1, 0), (2, 0), (2, 2), (3, 1)):
        for r in mixed.wordlist(attr="lemma", unit=unit, n=n, skip=skip)["rows"]:
            assert len(set(mixed.hits(r["cql"])[0].tolist())) == r["f"], r
    assert rows["fear"]["cql"] == '[lemma=="fear"]'          # no condition where none is needed


@pytest.mark.parametrize("basis", ["tokens", "texts"])
def test_keyword_rows_and_their_concordances_agree(tmp_path, basis):
    a, b = "may/may/MD/VERB may/may/CD/NUM may/may/MD/VERB fear/fear/NN/NOUN", "may/may/CD/NUM code/code/NN/NOUN"
    c = Corpus(write_index(tmp_path / "kw", [{"file": f"{i}.txt", "meta": {"part": p}, "sents": [T(s)]}
                                             for i, (p, s) in enumerate([("A", a), ("A", a), ("B", b)])]))
    sid = c.save_subcorpus("A", {"part": ["A"]}, {})["id"]
    rows = c.keywords(sid, "rest", attr="lemma", unit="nopunctnum", min_freq=1, direction="both", p_max=1,
                          basis=basis)["rows"]
    assert {r["item"] for r in rows} == {"may", "fear", "code"}
    for r in rows:
        assert len(c.hits(r["cql"], sid)[0]) == r["focus" if basis == "tokens" else "focus_tokens"]


def test_collocations_by_group_apply_the_minimum_value(client):
    q = {"corpus": "hand", "query": "the", "qtype": "simple", "group_attr": "speaker", "min_fab": 1, "min_fb": 1, "sort": "mi"}
    every = client.post("/api/collocations/groups", json=q).json()["rows"]
    scores = sorted({g["score"] for r in every for g in r["groups"] if g["score"] is not None})
    assert len(scores) > 1
    cut = scores[len(scores) // 2]
    got = client.post("/api/collocations/groups", json={**q, "min_stat": cut}).json()
    assert got["min_stat"] == cut
    assert [r["item"] for r in got["rows"]] == [r["item"] for r in every if any((g["score"] or -9e9) >= cut for g in r["groups"])]
    assert 0 < len(got["rows"]) < len(every)
    assert client.post("/api/collocations/groups", json={**q, "min_stat": 1e9}).json()["rows"] == []


def test_one_of_the_documents_of_a_file(tmp_path):
    c = Corpus(write_index(tmp_path / "same", [doc("a.txt", "fear"), doc("a.txt", "fear fear"), doc("b.txt", "fear")]))
    rows = c.frequency('[lemma="fear"]', by="doc")["rows"]
    assert [(r["name"], r["hits"]) for r in rows] == [("a.txt #2", 2), ("a.txt #1", 1), ("b.txt", 1)]
    n = lambda q: len(c.hits('[lemma="fear"] ' + q)[0])  # noqa: E731
    assert n(r'within <doc file="a\.txt #2"/>') == 2 and n(r'within <doc file="a\.txt"/>') == 3
    assert n(r'!within <doc file="a\.txt #2"/>') == 2 and n(r'within <doc file=".*2"/>') == 0


# ------------------------------------------------------------------ lexicon categories
def test_a_category_is_renamed_not_copied(client):
    put = lambda **b: client.put(f"/api/lexicons/{lid}/category", json=b)  # noqa: E731
    lid = client.post("/api/lexicons", json={"name": "emo", "text": "fear\tbad\njoy\tgood\nsad\tlow"}).json()["id"]
    client.post(f"/api/lexicons/{lid}/stop", json={"category": "good", "add": ["joy"]})
    r = put(category="good", name="nice", words=["joy", "ice cream", "glad"])
    assert r.json()["skipped"] == 1
    lex = client.get(f"/api/lexicons/{lid}").json()
    assert list(lex["categories"].items()) == [("bad", ["fear"]), ("nice", ["glad", "joy"]), ("low", ["sad"])]
    assert lex["stop"] == {"nice": ["joy"]}
    r = put(category="nice", name="bad", words=["joy"])
    assert r.status_code == 400 and "already has a category" in r.json()["detail"]
    r = put(category="nice", words=["ice cream"])
    assert r.status_code == 400 and "multi-word" in r.json()["detail"]
    assert client.get(f"/api/lexicons/{lid}").json()["categories"] == lex["categories"]
    put(category="new", words=["calm"])                       # a category that does not exist is added
    assert "new" in client.get(f"/api/lexicons/{lid}").json()["categories"]


def test_typed_multi_word_entries_are_reported(client):
    r = client.post("/api/lexicons", json={"name": "typed", "text": "fear\nice cream\nold age"}).json()
    assert r["skipped"] == 2
