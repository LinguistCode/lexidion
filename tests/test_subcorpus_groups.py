# SPDX-License-Identifier: GPL-3.0-or-later
"""Subcorpora as groups in Patterns, Shell nouns, Similar words, Lexicons, Collocations by group,
Lexical diversity and the bands of Over time.

Subcorpora that partition the corpus exactly as the values of an attribute must give the same
results as grouping by that attribute; subcorpora that share documents are reported, and never tested
against each other (tests/test_samples.py)."""
import numpy as np
import pytest

from app.corpus import Corpus
from app.lexicons import LexiconStore
from corpus_factory import random_docs, write_index

SPEAKERS = ["A", "B", "C"]


@pytest.fixture()
def rand(tmp_path):
    c = Corpus(write_index(tmp_path / "rand", random_docs(), "Random corpus"))
    c.ids = [c.save_subcorpus(f"Speaker {s}", {"speaker": [s]}, {})["id"] for s in SPEAKERS]
    # A and B, overlapping "Speaker A"
    c.ab = c.save_subcorpus("A or B", {"speaker": ["A", "B"]}, {})["id"]
    return c


def _strip(rows):
    """Rows without the group labels (which are values for an attribute, names for subcorpora)."""
    return [{k: v for k, v in r.items() if k not in ("label",)} for r in rows]


def test_patterns_partition_equals_attribute(rand):
    a = rand.pattern_profile("fear", group_attr="speaker", min_freq=1)
    s = rand.pattern_profile("fear", group_subcorpora=rand.ids, min_freq=1)
    assert a["rows"] == s["rows"]
    assert a["test"] == s["test"] and a["test"]["chi2"] is not None
    assert [g["label"] for g in s["groups"]] == ["Speaker A", "Speaker B", "Speaker C"]
    assert [_strip([g]) for g in a["groups"]] == [_strip([g]) for g in s["groups"]]
    assert s["grouped_by"] == "subcorpora" and s["group_attr"] is None and s["ungrouped"] == 0


def test_patterns_subset_leaves_other_uses_out_of_the_test(rand):
    s = rand.pattern_profile("fear", group_subcorpora=rand.ids[:2], min_freq=1)
    a = rand.pattern_profile("fear", min_freq=1)
    in_c = int(rand.doc_mask(rand.ids[2])[rand.doc_id[rand.hits('[lemma=="fear"%c]')[0]]].sum())
    assert in_c > 0 and s["ungrouped"] == in_c
    assert s["test"]["n"] == a["total"] - in_c
    assert s["total"] == a["total"]            # the frequencies still cover the whole selection


def test_shell_partition_equals_attribute_and_overlap_counts_in_each(rand):
    a = rand.shell_patterns(["fact", "idea"], group_attr="speaker")
    s = rand.shell_patterns(["fact", "idea"], group_subcorpora=rand.ids)
    assert a["rows"] == s["rows"] and s["overlap_docs"] == 0
    o = rand.shell_patterns(["fact", "idea"], group_subcorpora=[rand.ids[0], rand.ab])
    n_a = sum(1 for d in rand.docs if d["speaker"] == "A")
    assert o["overlap_docs"] == n_a
    for ra, ro in zip(a["rows"], o["rows"]):
        assert ro["groups"][0]["n"] == ra["groups"][0]["n"]                          # Speaker A
        assert ro["groups"][1]["n"] == ra["groups"][0]["n"] + ra["groups"][1]["n"]   # A or B
        assert ro["n"] == ra["n"]


def test_similar_words_partition_equals_attribute(rand):
    a = rand.similar_words("fear", group_attr="speaker", min_freq=2)
    s = rand.similar_words("fear", group_subcorpora=rand.ids, min_freq=2)
    assert _strip(a["groups"]) == _strip(s["groups"]) and s["overlap_docs"] == 0


def test_lexicon_partition_equals_attribute(rand, tmp_path):
    store = LexiconStore(tmp_path / "lex")
    lid = store.create_from_text("emo", "fear\thostile\nwar\thostile\n")["id"]
    a = store.analyse(rand, lid, "hostile", group_attr="speaker")
    s = store.analyse(rand, lid, "hostile", group_subcorpora=rand.ids)
    assert _strip(a["groups"]) == _strip(s["groups"]) and s["overlap_docs"] == 0
    o = store.analyse(rand, lid, "hostile", group_subcorpora=[rand.ids[0], rand.ab])
    assert o["overlap_docs"] > 0 and o["groups"][1]["hits"] == a["groups"][0]["hits"] + a["groups"][1]["hits"]


def test_collocations_by_group_no_key_test_with_overlap(rand):
    a = rand.collocations_by_group('[lemma="fear"]', group_attr="speaker", min_fab=1, min_fb=1)
    s = rand.collocations_by_group('[lemma="fear"]', group_subcorpora=rand.ids, min_fab=1, min_fb=1)
    assert a["rows"] == s["rows"] and s["overlap_docs"] == 0
    o = rand.collocations_by_group('[lemma="fear"]', group_subcorpora=[rand.ids[0], rand.ab], min_fab=1, min_fb=1)
    assert o["overlap_docs"] > 0
    assert all(g["ll"] is None for r in o["rows"] for g in r["groups"]) and not any(r["key_for"] for r in o["rows"])


def test_lexical_diversity_reports_overlap(rand):
    s = rand.lexical_diversity(window=20, group_subcorpora=rand.ids)
    a = rand.lexical_diversity(window=20, group_attr="speaker")
    assert s["overlap_docs"] == 0
    for m in ("mattr", "uber"):
        assert s["tests"][m]["kruskal"] == a["tests"][m]["kruskal"]
        assert [_strip([{**p, "label": 0, "a": 0, "b": 0}]) for p in s["tests"][m]["pairs"]] == \
               [_strip([{**p, "label": 0, "a": 0, "b": 0}]) for p in a["tests"][m]["pairs"]]
    o = rand.lexical_diversity(window=20, group_subcorpora=[rand.ids[0], rand.ab])
    assert o["overlap_docs"] == sum(1 for d in rand.docs if d["speaker"] == "A")


def test_time_bands_from_subcorpora(rand):
    # speaker alternates by document, so each yearly period mixes; bands by a year range are clean
    early = rand.save_subcorpus("Before 2010", None, {"year": [None, 2009]})["id"]
    late = rand.save_subcorpus("From 2010", None, {"year": [2010, None]})["id"]
    r = rand.over_time('[lemma="fear"]', time_attr="year", band_subcorpora=[early, late], n_boot=0)
    for row in r["rows"]:
        assert row["band"] == ("Before 2010" if row["key"] < 2010 else "From 2010") and not row["band_mixed"]
    # the same bands as an attribute with the same partition
    a = rand.over_time('[lemma="fear"]', time_attr="year", band_attr="speaker", n_boot=0)
    s = rand.over_time('[lemma="fear"]', time_attr="year", band_subcorpora=rand.ids, n_boot=0)
    assert [x["band_mixed"] for x in a["rows"]] == [x["band_mixed"] for x in s["rows"]]
    assert [x["pm"] for x in a["rows"]] == [x["pm"] for x in s["rows"]]
    # documents in none of the bands
    p = rand.over_time('[lemma="fear"]', time_attr="year", band_subcorpora=[early], n_boot=0)
    assert {x["band"] for x in p["rows"]} == {"Before 2010", "(none)"}


def test_api_accepts_subcorpus_groups(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as m
    c = Corpus(write_index(tmp_path / "rand", random_docs(), "Random corpus"))
    ids = [c.save_subcorpus(f"S{s}", {"speaker": [s]}, {})["id"] for s in SPEAKERS]
    monkeypatch.setattr(m.registry, "get", lambda name=None: c)
    cl = TestClient(m.app)
    for url, body in [("/api/patterns", {"lemma": "fear"}), ("/api/shell", {"nouns": ["fact"]}),
                      ("/api/similar", {"lemma": "fear", "min_freq": 2})]:
        r = cl.post(url, json={**body, "group_subcorpora": ids})
        assert r.status_code == 200, r.text
        assert [g["label"] for g in r.json()["groups"]] == ["SA", "SB", "SC"]
    r = cl.post("/api/time", json={"query": "fear", "qtype": "simple", "band_subcorpora": ids[:1], "n_boot": 0})
    assert r.status_code == 200, r.text
    assert {x["band"] for x in r.json()["rows"]} <= {"SA", "(none)"}
