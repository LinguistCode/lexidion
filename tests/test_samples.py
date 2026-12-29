# SPDX-License-Identifier: GPL-3.0-or-later
"""What the statistics are computed on: independent samples when subcorpora overlap, the documents that the
query searches, imported lists and case, periods smaller than 1, clustering of many rows."""
import numpy as np
import pytest

from app import ca
from app.corpus import Corpus
from corpus_factory import random_docs, write_index


@pytest.fixture()
def rand(tmp_path):
    docs = random_docs()
    for i, d in enumerate(docs):
        d["meta"]["score"] = str(round(0.05 * (i % 20), 2))
        d["meta"]["many"] = f"g{i % 14:02d}"
        if i % 5:
            d["meta"]["place"] = "XYZW"[i % 4]
    c = Corpus(write_index(tmp_path / "rand", docs, "Random corpus"))
    save = lambda name, *v: c.save_subcorpus(name, {"speaker": list(v)}, {})["id"]
    c.A, c.B, c.C, c.AB, c.BC = save("A", "A"), save("B", "B"), save("C", "C"), save("AB", "A", "B"), save("BC", "B", "C")
    return c


# ------------------------------------------------------------------ keywords
KW = {"min_freq": 1, "p_max": 1.0, "bonferroni": False, "direction": "both", "attr": "lemma"}


def _nums(r):
    return r["rows"], r["focus_size"], r["ref_size"], r["n_tests"]


@pytest.mark.parametrize("opts", [{}, {"basis": "texts"}, {"n": 2}, {"n": 2, "skip": 1, "basis": "texts"}])
def test_keywords_shared_documents_count_in_the_focus_only(rand, opts):
    n_a, n_b = (int(rand.doc_mask(s).sum()) for s in (rand.A, rand.B))
    rest = rand.keywords(rand.A, "rest", **KW, **opts)
    whole = rand.keywords(rand.A, "subcorpus", "all", **KW, **opts)       # the whole corpus holds the focus
    assert _nums(whole) == _nums(rest) and whole["shared_docs"] == n_a and rest["shared_docs"] == 0
    part = rand.keywords(rand.AB, "subcorpus", rand.BC, **KW, **opts)     # partial overlap: C is left
    alone = rand.keywords(rand.AB, "subcorpus", rand.C, **KW, **opts)
    assert _nums(part) == _nums(alone) and part["shared_docs"] == n_b and alone["shared_docs"] == 0
    same = rand.keywords(rand.AB, "corpus", rand.BC, ref_corpus=rand, **KW, **opts)   # "another corpus": this one
    assert _nums(same) == _nums(alone) and same["shared_docs"] == n_b
    with pytest.raises(ValueError, match="Every document of the reference"):
        rand.keywords(rand.AB, "subcorpus", rand.A, **KW, **opts)


# ------------------------------------------------------------------ groups
def test_compare_tests_only_pairs_without_shared_documents(rand):
    q = '[lemma="fear"]'
    r = rand.compare(q, group_subcorpora=[rand.A, rand.AB, rand.C], n_boot=200)
    ref = rand.compare(q, group_subcorpora=[rand.A, rand.C], n_boot=200)
    p = {(x["a"], x["b"]): x for x in r["pairs"]}
    bad = p["A", "AB"]
    assert bad["shared_docs"] == int(rand.doc_mask(rand.A).sum()) and r["kruskal"] is None and r["n_pairs"] == 2
    assert all(bad.get(k) is None for k in ("ll", "ll_p", "ll_p_adj", "lr_lo", "mw_p", "welch_p", "boot_p", "perm_p"))
    assert bad["lr"] is not None and bad["r_rb"] is not None and bad["cohen_d"] is not None
    good, alone = p["A", "C"], ref["pairs"][0]
    assert good["shared_docs"] == 0
    for k in ("ll", "ll_p", "lr_lo", "mw_p", "welch_p"):
        assert good[k] == alone[k]
    assert good["ll_p_adj"] == min(1, 2 * good["ll_p"])       # corrected for the two tests made
    assert rand.compare(q, group_attr="speaker", n_boot=0)["kruskal"] is not None


def test_lexical_diversity_with_overlap_and_with_many_groups(rand):
    r = rand.lexical_diversity(window=20, group_subcorpora=[rand.A, rand.AB, rand.C])
    for t in r["tests"].values():
        adj = {(x["a"], x["b"]): x["mw_p_adj"] for x in t["pairs"]}
        assert t["kruskal"] is None and adj["A", "AB"] is None and adj["A", "C"] is not None
        raw = {(x["a"], x["b"]): x["mw_p"] for x in t["pairs"]}
        assert adj["A", "C"] == min(1, 2 * raw["A", "C"])
    ten = rand.lexical_diversity(window=20, group_attr="year")        # was hidden above 8 groups
    n = sum(g["units_mattr"] > 0 for g in ten["groups"])
    assert len(ten["tests"]["mattr"]["pairs"]) == (n * (n - 1) // 2 if n <= 12 else 0)
    many = rand.lexical_diversity(window=20, group_attr="many")
    assert many["tests"]["mattr"]["pairs"] == [] and many["tests"]["mattr"]["kruskal"] is not None


def test_patterns_with_overlap_counts_in_each_group_without_a_test(rand):
    o = rand.pattern_profile("fear", group_subcorpora=[rand.A, rand.AB], min_freq=1)
    s = rand.pattern_profile("fear", group_subcorpora=[rand.A, rand.B], min_freq=1)
    assert o["overlap_docs"] == int(rand.doc_mask(rand.A).sum()) and s["overlap_docs"] == 0
    assert o["test"]["chi2"] is None and o["test"]["p"] is None and s["test"]["chi2"] is not None
    assert o["ungrouped"] == s["ungrouped"] > 0
    for x, y in zip(o["rows"], s["rows"]):
        a, ab = x["groups"]
        assert a["n"] == y["groups"][0]["n"] and ab["n"] == y["groups"][0]["n"] + y["groups"][1]["n"]
        assert a["res"] is None and ab["pct"] == pytest.approx(ab["n"] / o["groups"][1]["n"])


def test_correspondence_overlap_concerns_active_columns(rand):
    kw = {"attr": "lemma", "min_freq": 1, "cluster": "none", "group_subcorpora": [rand.A, rand.B, rand.C, rand.AB]}
    r = rand.correspondence(**kw)
    assert r["overlap"] and r["overlap_pairs"] == [("A", "AB"), ("B", "AB")] and r["chi2"] is None
    s = rand.correspondence(**kw, col_sup=["AB"])
    assert not s["overlap"] and s["chi2"] == pytest.approx(s["total_inertia"] * s["n"])
    # a supplementary A or B is the barycentre of A and B
    p = {x["label"]: x for x in s["cols"] + s["cols_sup"]}
    want = (p["A"]["f"] * np.array(p["A"]["coord"]) + p["B"]["f"] * np.array(p["B"]["coord"])) / p["AB"]["f"]
    assert np.allclose(p["AB"]["coord"], want)


def test_correspondence_without_a_value_as_supplementary_column(rand):
    r = rand.correspondence(attr="lemma", min_freq=1, group_attr="place", col_sup=["(none)"], cluster="none")
    assert [x["label"] for x in r["cols_sup"]] == ["(none)"] and r["J"] == 4 and r["absent_sup"] == []


# ------------------------------------------------------------------ collocations
@pytest.mark.parametrize("expected", ["ske", "span"])
@pytest.mark.parametrize("unit", ["tokens", "words"])
def test_collocations_within_doc_equal_those_of_the_subcorpus(rand, expected, unit):
    kw = {"expected": expected, "unit": unit, "min_fab": 1, "min_fb": 1, "within_s": False}
    sub = rand.collocations('[lemma="fear"]', rand.A, **kw)
    q = rand.collocations('[lemma="fear"] within <doc speaker="A"/>', **kw)
    assert sub["docs_searched"] is None and q["docs_searched"] == int(rand.doc_mask(rand.A).sum())
    assert sub["rows"] and {**q, "docs_searched": None} == sub
    neg = rand.collocations('[lemma="fear"] !within <doc speaker="A"/>', **kw)
    assert {**neg, "docs_searched": None} == rand.collocations('[lemma="fear"]', rand.BC, **kw)
    # and those of By group
    g = rand.collocations_by_group('[lemma="fear"]', group_attr="speaker", **{k: v for k, v in kw.items()})
    by = {r["item"]: r["groups"][0]["logdice"] for r in g["rows"]}
    assert all(by[r["item"]] == pytest.approx(r["logdice"]) for r in q["rows"] if r["item"] in by)


# ------------------------------------------------------------------ imported lists
def test_imported_list_and_case(rand):
    rand.ref_dir.mkdir(parents=True, exist_ok=True)
    (rand.ref_dir / "caps.csv").write_text("item,freq\nAmerica,40\nfear,5\nFear,3\nNN,7\n", encoding="utf-8")
    (rand.ref_dir / "low.csv").write_text("item,freq\namerica,40\nfear,8\n", encoding="utf-8")
    f = lambda name, attr: {r["item"]: r["ref"] for r in rand.keywords(None, "list", ref_list=name, **{**KW, "attr": attr})["rows"]}
    assert (f("caps.csv", "word")["America"], f("caps.csv", "word")["fear"], f("caps.csv", "word")["Fear"]) == (40, 5, 3)
    assert f("caps.csv", "lemma")["America"] == 40 and f("caps.csv", "tag")["NN"] == 7
    assert f("caps.csv", "lc")["america"] == 40 and f("caps.csv", "lc")["fear"] == 8
    note = lambda name, attr: rand.keywords(None, "list", ref_list=name, **{**KW, "attr": attr}).get("ref_note")
    assert "no capital letter" in note("low.csv", "lemma") and "no capital letter" in note("low.csv", "word")
    assert note("low.csv", "lc") is None and note("caps.csv", "word") is None


# ------------------------------------------------------------------ periods
def test_periods_smaller_than_one(rand):
    r = rand.over_time('[lemma="fear"]', time_attr="score", bin_size=0.1, n_boot=0)
    assert [x["label"] for x in r["rows"]][:4] == ["[0, 0.1)", "[0.1, 0.2)", "[0.2, 0.3)", "[0.3, 0.4)"] and len(r["rows"]) == 10
    for k, x in enumerate(r["rows"]):          # 0.3 is in [0.3, 0.4) although 0.3 / 0.1 < 3 in binary
        docs = [i for i, d in enumerate(rand.docs) if round(float(d["score"]) * 100) // 10 == k]
        assert x["docs"] == len(docs) and x["size"] == int(rand.doc_len[docs].sum())
    fine = rand.over_time('[lemma="fear"]', time_attr="score", bin_size=0.05, n_boot=0)
    assert [x["key"] for x in fine["rows"]] == [round(0.05 * k, 2) for k in range(20)]
    a = rand.attr_meta("score")
    assert a["decimals"] and a["range"] == [0, 0.95]
    year = rand.over_time('[lemma="fear"]', time_attr="year", bin_size=2.0, n_boot=0)
    assert "–" in year["rows"][0]["label"] and "." not in year["rows"][0]["label"]
    for bad in (0, -1, float("nan")):
        with pytest.raises(ValueError, match="positive"):
            rand.over_time('[lemma="fear"]', time_attr="score", bin_size=bad)


# ------------------------------------------------------------------ Ward on many points
def _ward_by_definition(X, w):
    """Merges the two clusters whose union adds the least within-cluster inertia, from the centroids."""
    C = {i: (w[i], X[i]) for i in range(len(X))}
    merges, heights = [], []
    for t in range(len(X) - 1):
        d, a, b = min((wa * wb / (wa + wb) * ((ga - gb) ** 2).sum(), a, b) for a, (wa, ga) in C.items()
                      for b, (wb, gb) in C.items() if a < b)
        (wa, ga), (wb, gb) = C.pop(a), C.pop(b)
        C[len(X) + t] = (wa + wb, (wa * ga + wb * gb) / (wa + wb))
        merges.append({a, b})
        heights.append(d)
    return merges, heights


def test_ward_follows_its_definition():
    rng = np.random.default_rng(3)
    for n in (2, 3, 17, 40):
        X, w = rng.normal(size=(n, 3)), rng.random(n) + 0.01
        m, h = ca.ward(X, w)
        m0, h0 = _ward_by_definition(X, w)
        assert [set(p) for p in m.tolist()] == m0 and np.allclose(h, h0)


def test_ward_on_thousands_of_points():
    from scipy.cluster.hierarchy import linkage
    X = np.random.default_rng(4).normal(size=(2500, 4))
    m, h = ca.ward(X, np.ones(len(X)))
    Z = linkage(X, "ward")
    assert np.allclose(h, Z[:, 2] ** 2 / 2) and (np.sort(m, axis=1) == np.sort(Z[:, :2], axis=1)).all()
