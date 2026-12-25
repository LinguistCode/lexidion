# SPDX-License-Identifier: GPL-3.0-or-later
"""Correspondence analysis and Ward clustering (app/ca.py, Corpus.contingency/correspondence).

Reference values: tests/fixtures/ca_reference.json, written by tests/fixtures/ca_reference.R with
FactoMineR 2.9 (CA, HCPC) and ca 0.71.1 on two published tables: smoke (Greenacre 1984) and
children (Lebart, Morineau & Warwick 1984; FactoMineR's example of CA with supplementary rows and
columns). The signs of the axes are arbitrary, so coordinates are compared after aligning each axis.
"""
import json
from pathlib import Path

import numpy as np
import pytest
from scipy.cluster.hierarchy import linkage
from scipy.stats import chi2_contingency

from app import ca

REF = json.loads((Path(__file__).parent / "fixtures" / "ca_reference.json").read_text(encoding="utf-8"))
TOL = 1e-10


def _align(mine, ref):
    """mine with each column's sign flipped to match ref (axes are defined up to their sign)."""
    mine, ref = np.asarray(mine, float), np.asarray(ref, float)
    s = np.sign((mine * ref).sum(axis=0))
    s[s == 0] = 1
    return mine * s, s


def _run(name):
    d = REF[name]
    if name == "children":
        return d, ca.correspondence(d["table"], d["row_sup_table"], d["col_sup_table"])
    return d, ca.correspondence(d["table"])


# ---------------------------------------------------------------- against FactoMineR and ca
@pytest.mark.parametrize("name", ["smoke", "children"])
def test_ca_matches_factominer(name):
    d, r = _run(name)
    assert np.allclose(r["eig"], d["eig"], rtol=0, atol=TOL)
    assert r["total"] == pytest.approx(sum(d["eig"]), abs=TOL)
    for side in ("row", "col"):
        F, _ = _align(r[side]["principal"], d[side]["coord"])
        assert np.allclose(F, d[side]["coord"], atol=TOL)
        assert np.allclose(r[side]["ctr"] * 100, d[side]["contrib"], atol=1e-9)    # FactoMineR: in %
        assert np.allclose(r[side]["cos2"], d[side]["cos2"], atol=TOL)
        assert np.allclose(r[side]["inertia"], d[side]["inertia"], atol=TOL)


def test_ca_matches_ca_package_smoke():
    """Singular values and standard coordinates (Nenadić & Greenacre 2007)."""
    d, r = _run("smoke")
    ref = d["ca_package"]
    assert np.allclose(r["sv"], ref["sv"], atol=TOL)
    for side, key in (("row", "rowcoord"), ("col", "colcoord")):
        A, _ = _align(r[side]["standard"], ref[key])
        assert np.allclose(A, ref[key], atol=1e-9)
    # Greenacre's published principal inertias of the smoke table (87.8%, 11.8%, 0.5%)
    pct = r["eig"] / r["total"] * 100
    assert np.round(pct, 1).tolist() == [87.8, 11.8, 0.5]


def test_supplementary_points_match_factominer():
    d, r = _run("children")
    _, srow = _align(r["row"]["principal"], d["row"]["coord"])
    _, scol = _align(r["col"]["principal"], d["col"]["coord"])
    assert np.allclose(r["row_sup"]["principal"] * srow, d["row_sup"]["coord"], atol=TOL)
    assert np.allclose(r["row_sup"]["cos2"], d["row_sup"]["cos2"], atol=TOL)
    assert np.allclose(r["col_sup"]["principal"] * scol, d["col_sup"]["coord"], atol=TOL)
    assert np.allclose(r["col_sup"]["cos2"], d["col_sup"]["cos2"], atol=TOL)


@pytest.mark.parametrize("which,side", [("hcpc_rows", "row"), ("hcpc_cols", "col")])
def test_ward_matches_hcpc(which, side):
    """Ward on all the principal coordinates weighted by the masses = HCPC without consolidation:
    same inertia gains, within-cluster inertias, partition and suggested number of clusters."""
    d, r = _run("children")
    ref = d[which]
    merges, h = ca.ward(r[side]["principal"], r["r" if side == "row" else "c"])
    gains = np.sort(h)[::-1]
    assert np.allclose(gains[:len(ref["inert_gain"])], ref["inert_gain"], atol=TOL)
    W = ca.within(h)
    assert np.allclose(W[:len(ref["within"])], ref["within"], atol=TOL)
    names = d["rows"] if side == "row" else d["cols"]
    k = len(set(ref["clusters"].values()))
    lab = ca.cut(merges, len(names), k)
    mine = {frozenset(n for n, c in zip(names, lab) if c == g) for g in set(lab.tolist())}
    theirs = {frozenset(n for n, c in ref["clusters"].items() if c == g) for g in set(ref["clusters"].values())}
    assert mine == theirs
    if "nb_clust" in ref:
        assert ca.suggest_k(h) == ref["nb_clust"]


# ---------------------------------------------------------------- properties
def _tables():
    rng = np.random.default_rng(7)
    for shape in ((6, 4), (4, 9), (12, 12), (30, 5)):
        yield rng.poisson(rng.uniform(1, 30, size=shape)) + (rng.random(shape) < 0.5)


@pytest.mark.parametrize("N", list(_tables()))
def test_ca_identities(N):
    r = ca.correspondence(N)
    n = N.sum()
    # total inertia = chi2 / n = sum of the eigenvalues
    assert r["total"] == pytest.approx(chi2_contingency(N, correction=False)[0] / n, rel=1e-12)
    assert r["eig"].sum() == pytest.approx(r["total"], rel=1e-12)
    assert len(r["eig"]) <= min(N.shape) - 1
    for side, m in (("row", r["r"]), ("col", r["c"])):
        F = r[side]["principal"]
        assert np.allclose(m @ F, 0, atol=1e-12)                      # centred at the origin
        assert np.allclose(m @ F ** 2, r["eig"], rtol=1e-10)           # inertia of axis k = lambda_k
        assert np.allclose(r[side]["ctr"].sum(axis=0), 1)              # contributions sum to 100%
        assert np.allclose(r[side]["cos2"].sum(axis=1), 1)             # cos2 over all the axes
        assert np.allclose(r[side]["inertia"].sum(), r["total"])
    # transition formulas: rows are at the weighted mean of the columns' standard coordinates
    P = N / n
    assert np.allclose((P / r["r"][:, None]) @ r["col"]["standard"], r["row"]["principal"])
    assert np.allclose((P / r["c"][None, :]).T @ r["row"]["standard"], r["col"]["principal"])
    # reconstitution of the data (Greenacre 2017: appendix A)
    rec = np.outer(r["r"], r["c"]) * (1 + r["row"]["standard"] @ np.diag(r["sv"]) @ r["col"]["standard"].T)
    assert np.allclose(rec, P, atol=1e-12)
    # an active row projected as supplementary lands on itself
    s = ca.correspondence(N, row_sup=N[:2], col_sup=N[:, :1])
    assert np.allclose(s["row_sup"]["principal"], r["row"]["principal"][:2])
    assert np.allclose(s["col_sup"]["principal"], r["col"]["principal"][:1])
    assert np.allclose(s["row_sup"]["cos2"], r["row"]["cos2"][:2])


def test_ca_invariant_to_scaling_and_permutation():
    N = next(_tables())
    a = ca.correspondence(N)
    b = ca.correspondence(N * 7)
    assert np.allclose(a["eig"], b["eig"])
    perm = [3, 0, 2, 1]
    c = ca.correspondence(N[:, perm])
    assert np.allclose(a["eig"], c["eig"])
    F, _ = _align(c["row"]["principal"], a["row"]["principal"])
    assert np.allclose(F, a["row"]["principal"])


def test_ca_degenerate_tables():
    with pytest.raises(ValueError):
        ca.correspondence([[1, 2, 3]])
    with pytest.raises(ValueError):
        ca.correspondence([[1, 0], [2, 0]])            # empty column
    r = ca.correspondence([[1, 2], [2, 4]])            # independence: no inertia, no axis
    assert len(r["eig"]) == 0 and r["total"] == pytest.approx(0)
    r = ca.correspondence([[3, 1], [1, 3], [2, 2]])    # two columns: one axis
    assert len(r["eig"]) == 1
    s = ca.correspondence([[3, 1], [1, 3]], row_sup=[[0, 0]])
    assert np.isnan(s["row_sup"]["principal"]).all()   # a supplementary row without counts


def test_signs_are_deterministic():
    N = next(_tables())
    r = ca.correspondence(N)
    V = r["col"]["standard"] * np.sqrt(r["c"])[:, None]
    j = np.argmax(np.abs(V), axis=0)
    assert (V[j, np.arange(V.shape[1])] > 0).all()


# ---------------------------------------------------------------- Ward
def test_ward_equal_weights_matches_scipy():
    """With equal masses 1/n, Delta = d^2 / (2n) where d is scipy's Ward linkage distance."""
    rng = np.random.default_rng(3)
    X = rng.normal(size=(25, 3))
    merges, h = ca.ward(X, np.full(25, 1 / 25))
    Z = linkage(X, "ward")
    assert np.allclose(h, Z[:, 2] ** 2 / (2 * 25))
    # total = inertia of the points around their centroid
    assert h.sum() == pytest.approx(((X - X.mean(0)) ** 2).sum() / 25)


def test_ward_weights_are_replications():
    """A point of integer weight w clusters like w copies of it (merged first, at height 0)."""
    rng = np.random.default_rng(5)
    X = rng.normal(size=(8, 2))
    w = rng.integers(1, 4, size=8)
    _, h = ca.ward(X, w)
    _, h_rep = ca.ward(np.repeat(X, w, axis=0), np.ones(w.sum()))
    h_rep = h_rep[h_rep > 1e-12]
    assert np.allclose(np.sort(h), np.sort(h_rep))
    assert np.all(np.diff(h) >= -1e-15)          # Ward is monotone


def test_cut_within_and_suggest():
    X = np.array([[0.0], [0.1], [5.0], [5.1], [10.0], [10.2]])
    merges, h = ca.ward(X, np.ones(6))
    assert ca.cut(merges, 6, 3).tolist() == [1, 1, 2, 2, 3, 3]
    assert ca.cut(merges, 6, 1).tolist() == [1] * 6
    assert sorted(ca.cut(merges, 6, 6).tolist()) == [1, 2, 3, 4, 5, 6]
    W = ca.within(h)
    assert W[0] == pytest.approx(h.sum()) and W[-1] == 0
    assert ca.suggest_k(h) == 3
    assert sorted(ca.leaf_order(merges, 6)) == list(range(6))
    with pytest.raises(ValueError):
        ca.ward(np.zeros((ca.MAX_CLUSTER_POINTS + 1, 1)), np.ones(ca.MAX_CLUSTER_POINTS + 1))


# ---------------------------------------------------------------- the corpus
def test_contingency_counts_by_hand(hand_corpus):
    c = hand_corpus
    ct = c.contingency(attr="lemma", unit="words", group_attr="speaker")
    assert ct["labels"] == ["A", "B", "C"] and not ct["overlap"]
    M = ct["matrix"].toarray()
    idx = c.lex_index("lemma")
    # fear: A 3 (fear x3 in doc 1), B 1 + 2 (docs 2 and 3), C 1
    assert M[idx["fear"]].tolist() == [3, 3, 1]
    assert M[idx["."]].sum() == 0                  # punctuation is not a word
    assert M.sum(axis=0).tolist() == ct["sizes"]   # every word counted once
    tok = c.contingency(attr="pos", unit="tokens", by_doc=True)
    assert tok["matrix"].sum() == c.N and tok["labels"] == ["2001_one", "2005_two", "2009_three", "2013_four"]


def test_contingency_brute_force_and_overlap(random_corpus):
    c = random_corpus
    ct = c.contingency(attr="lc", unit="nopunctnum", group_attr="speaker")
    M = ct["matrix"].toarray()
    col, lc = c.attr("lc"), c.lexicon("lc")
    spk = [d["speaker"] for d in c.docs]
    for j, lab in enumerate(ct["labels"]):
        ref = np.zeros(len(lc), np.int64)
        for t in range(c.N):
            if spk[c.doc_id[t]] == lab and not (c.is_punct[t] or c.is_num[t]):
                ref[col[t]] += 1
        assert (M[:, j] == ref).all()
    sids = [c.save_subcorpus("sp-A", filters={"speaker": ["A"]})["id"],
            c.save_subcorpus("A-or-B", filters={"speaker": ["A", "B"]})["id"]]
    try:
        ov = c.contingency(attr="lc", unit="nopunctnum", group_subcorpora=sids)
        assert ov["overlap"]
        assert (ov["matrix"].toarray()[:, 0] == M[:, ct["labels"].index("A")]).all()
        assert (ov["matrix"].toarray()[:, 1] == M[:, [ct["labels"].index("A"), ct["labels"].index("B")]].sum(1)).all()
    finally:
        for s in sids:
            c.delete_subcorpus(s)


def test_correspondence_on_corpus(random_corpus):
    c = random_corpus
    r = c.correspondence(attr="lemma", unit="words", group_attr="year", min_freq=5, max_rows=8,
                         row_sup=["fact", "nope"], col_sup=["2019"])
    assert r["I"] == 8 and r["J"] == 19 and r["unknown_items"] == ["nope"]
    assert [p["label"] for p in r["cols_sup"]] == ["2019"]
    assert [p["label"] for p in r["rows_sup"]] == ["fact"]
    assert "fact" not in [p["label"] for p in r["rows"]]
    f = [p["f"] for p in r["rows"]]
    assert f == sorted(f, reverse=True) and min(f) >= 5
    # the same numbers as ca.correspondence on the table built by hand
    ct = c.contingency(attr="lemma", unit="words", group_attr="year")
    idx = c.lex_index("lemma")
    act = [j for j, l in enumerate(ct["labels"]) if l != "2019"]
    T = ct["matrix"].toarray()[[idx[p["label"]] for p in r["rows"]]][:, act]
    ref = ca.correspondence(T)
    assert np.allclose([e["eigenvalue"] for e in r["eig"]], ref["eig"])
    assert r["n"] == T.sum() and r["chi2"] == pytest.approx(chi2_contingency(T, correction=False)[0])
    assert sum(p["ctr"][0] for p in r["cols"]) == pytest.approx(100)
    assert sum(p["inertia_pct"] for p in r["rows"]) == pytest.approx(100)
    cl = r["clustering"]
    assert cl["of"] == "cols" and len(cl["clusters"]) == 19 and cl["k"] == cl["suggested"]
    assert sum(cl["heights"]) == pytest.approx(r["total_inertia"])    # all axes: chi-square distances
    r2 = c.correspondence(attr="lemma", group_attr="year", min_freq=5, max_rows=8, cluster="rows", k=2, cluster_axes=2)
    assert r2["clustering"]["k"] == 2 and r2["clustering"]["axes"] == 2 and len(r2["clustering"]["clusters"]) == 8
    assert sum(r2["clustering"]["heights"]) < r2["total_inertia"]
    assert "clustering" not in c.correspondence(attr="lemma", group_attr="year", min_freq=5, cluster="none")


def test_correspondence_filters_and_errors(random_corpus):
    c = random_corpus
    r = c.correspondence(attr="lc", group_attr="speaker", min_freq=1, item_regex="[a-z]+s")
    assert {p["label"] for p in r["rows"]} <= {"nations", "fears", "is", "was"} and r["K"] == 2
    r = c.correspondence(group_attr="speaker", min_freq=1, col_sup=["Z"])     # a value this selection lacks
    assert r["absent_sup"] == ["Z"] and r["cols_sup"] == []
    with pytest.raises(ValueError, match="two active parts"):
        c.correspondence(group_attr="speaker", col_sup=["A", "B"])
    with pytest.raises(ValueError, match="lower the threshold"):
        c.correspondence(group_attr="speaker", min_freq=10 ** 9)
    with pytest.raises(ValueError, match="Unknown clustering"):
        c.correspondence(group_attr="speaker", cluster="both")
    with pytest.raises(ValueError, match="Unknown attribute"):
        c.contingency(attr="nope", group_attr="speaker")
    docs = c.correspondence(attr="lemma", by_doc=True, min_freq=20)
    assert docs["J"] == c.n_docs and len(set(p["label"] for p in docs["cols"])) == c.n_docs


def test_api_ca(tmp_path, monkeypatch):
    from corpus_factory import random_docs, write_index
    write_index(tmp_path / "corpora" / "rand", random_docs(), "Random corpus")
    monkeypatch.setenv("CORPUS_DATA", str(tmp_path))
    import importlib
    import app.main as main
    main = importlib.reload(main)
    from fastapi.testclient import TestClient
    with TestClient(main.app) as cl:
        r = cl.post("/api/ca", json={"group_attr": "year", "min_freq": 5, "row_sup": ["fact"]})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["J"] == 20 and j["rows_sup"][0]["label"] == "fact" and "ms" in j
        assert cl.post("/api/ca", json={"group_attr": "speaker", "col_sup": ["nope"]}).json()["absent_sup"] == ["nope"]
        assert cl.post("/api/ca", json={"group_attr": "speaker", "max_rows": 1}).status_code == 422


def test_numbers_quoted_in_the_manual():
    """docs/manual/correspondence-analysis.md quotes these figures (demo corpus, default settings,
    lemmas x years)."""
    from app.corpus import Corpus
    c = Corpus(Path(__file__).resolve().parent.parent / "data" / "corpora" / "us-presidents-demo")
    r = c.correspondence(group_attr="year")
    assert [round(e["pct"], 1) for e in r["eig"][:2]] == [29.0, 16.1] and round(r["eig"][1]["cum"], 1) == 45.1
    cols = {p["label"]: p for p in r["cols"]}
    assert round(cols["2005"]["ctr"][0]) == 34 and cols["2005"]["coord"][0] > 0
    assert cols["2014"]["coord"][0] < 0 and cols["2012"]["coord"][0] < 0
    top = sorted(r["cols"], key=lambda p: -p["ctr"][0])
    assert [p["label"] for p in top[:3]] == ["2005", "2014", "2012"]
    rows = {p["label"]: p for p in r["rows"]}
    assert all(rows[w]["coord"][0] > 0 for w in ("freedom", "must", "free", "Iraq", "democracy"))
    top_rows = [p["label"] for p in sorted(r["rows"], key=lambda p: -p["ctr"][0])[:5]]
    assert {"the", "that", "of"} <= set(top_rows)
    assert round(cols["2017"]["cos2"][0] + cols["2017"]["cos2"][1], 2) == 0.10 and cols["2017"]["docs"] == 3
    cl = r["clustering"]
    assert cl["suggested"] == cl["k"] == 3 and round(cl["between_pct"], 1) == 35.1
    groups = {}
    for p, g in zip(r["cols"], cl["clusters"]):
        groups.setdefault(g, []).append(p["label"])
    assert sorted(groups.values()) == [["2001", "2002", "2003", "2004", "2006", "2007", "2008"], ["2005"],
                                       [str(y) for y in range(2009, 2018)]]


def test_interface_ids_are_unique():
    """Every id of the interface is unique (the coding page's analysis panel already used ca-*,
    and $("#ca-by") would have picked the wrong select)."""
    import re
    from collections import Counter
    html = (Path(__file__).resolve().parent.parent / "app" / "static" / "index.html").read_text(encoding="utf-8")
    dup = [i for i, n in Counter(re.findall(r'\sid="([^"]+)"', html)).items() if n > 1]
    assert dup == []
