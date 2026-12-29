# SPDX-License-Identifier: GPL-3.0-or-later
"""Smoke test of every API endpoint on the random corpus: status 200 and the expected keys."""
import csv
import importlib
import io
import json
import os

import pytest
from fastapi.testclient import TestClient

from corpus_factory import random_docs, write_index


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    data = tmp_path_factory.mktemp("data")
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    os.environ["CORPUS_DATA"] = str(data)
    os.environ.pop("CORPUS_PASSWORD", None)
    import app.main as main
    main = importlib.reload(main)
    with TestClient(main.app) as c:
        yield c


Q = {"query": "fear", "qtype": "simple"}


def ok(resp):
    assert resp.status_code == 200, resp.text
    return resp.json() if resp.headers["content-type"].startswith("application/json") else resp.text


def test_corpus_info_and_page(client):
    assert ok(client.get("/api/corpora"))["default"] == "rand"
    assert ok(client.get("/api/info"))["tokens"] > 1000
    assert client.get("/").status_code == 200


def test_search_tools(client):
    k = ok(client.post("/api/kwic", json={**Q, "sort": "left1"}))
    assert k["total"] > 0 and k["lines"]
    assert "node" in ok(client.post("/api/kwic.csv", json=Q)).splitlines()[0]
    ok(client.post("/api/kwic", json={**Q, "sample": {"n": 10, "seed": 1, "per_doc": 1}}))
    ok(client.post("/api/context", json={"start": 5, "end": 6}))
    ok(client.post("/api/frequency", json={**Q, "attr": "speaker"}))
    ok(client.post("/api/frequency", json={**Q, "by": "doc"}))
    res = ok(client.post("/api/frequency", json={**Q, "by": "doc", "zero_docs": True, "limit": 5}))
    assert len(res["rows"]) == 5 and res["summary"]["docs_total"] == 61 and res["plot"]["lanes"][0]["hits"] == res["summary"]["total"]
    assert ok(client.post("/api/frequency", json={**Q, "attr": "speaker"}))["plot"]["lanes"]
    ok(client.post("/api/collocations", json={**Q, "min_fab": 1, "min_fb": 1}))
    ok(client.post("/api/collocations/groups", json={**Q, "group_attr": "speaker", "min_fab": 1, "min_fb": 1}))
    ok(client.post("/api/compare", json={**Q, "group_attr": "speaker", "n_boot": 100}))
    ok(client.post("/api/time", json={**Q, "time_attr": "year", "n_boot": 100}))
    ok(client.post("/api/ufa", json={**Q, "time_attr": "year", "bin_size": 4, "min_node": 2, "min_fab": 1}))
    for path, extra in (("/api/collocations", {}), ("/api/collocations/groups", {"group_attr": "speaker"}),
                        ("/api/ufa", {"time_attr": "year", "bin_size": 4, "min_node": 2})):
        res = ok(client.post(path, json={**Q, **extra, "min_fab": 1, "min_fb": 1, "expected": "span"}))
        assert res["expected"] == "span"
    assert client.post("/api/collocations", json={**Q, "expected": "bogus"}).status_code == 422
    res = ok(client.post("/api/collocations", json={**Q, "min_fab": 1, "min_fb": 1, "sort": "delta_p", "min_stat": 0}))
    assert res["cpn"].startswith("13a-Delta P collocate|node(0), L5-R5, C1-NC1;")
    assert all(r["delta_p"] >= 0 for r in res["rows"]) and res["candidates"] == len(res["rows"])
    assert client.post("/api/collocations", json={**Q, "sort": "bogus"}).status_code == 400


def test_cql_error_is_400(client):
    r = client.post("/api/kwic", json={"query": '[lemma="("]', "qtype": "cql"})
    assert r.status_code == 400 and "detail" in r.json()


def test_subcorpora_and_keywords(client):
    subs = ok(client.post("/api/subcorpora/split", json={"attr": "speaker"}))["subcorpora"]
    sid = {s["name"]: s["id"] for s in subs}
    a, b = sid["speaker: A"], sid["speaker: B"]
    ok(client.post("/api/keywords", json={"focus": a, "min_freq": 1}))
    ok(client.post("/api/keywords", json={"focus": a, "ref_type": "subcorpus", "ref_id": b, "min_freq": 1}))
    ok(client.post("/api/keywords", json={"focus": a, "basis": "texts", "min_freq": 1}))
    ok(client.post("/api/kwic", json={**Q, "subcorpus": a}))
    ok(client.delete(f"/api/subcorpora/{b}"))


def test_subcorpus_editor_endpoints(client):
    docs = ok(client.get("/api/documents"))["documents"]
    assert len(docs) == 61 and set(docs[0]) == {"i", "meta", "tokens", "excluded"}
    vals = ok(client.post("/api/doc-values", json={"attr": "date", "q": "2003-", "limit": 2}))
    assert vals["n_matching"] == 3 and len(vals["values"]) == 2
    # live size of a definition that is not saved
    p = ok(client.post("/api/subcorpora/preview", json={"dates": {"date": ["2003", "2004-06"]}, "with_ids": True}))
    want = [d["i"] for d in docs if "2003-01-01" <= d["meta"]["date"] <= "2004-06-30"]
    assert p["doc_ids"] == want and p["docs"] == len(want)
    assert p["tokens"] == sum(d["tokens"] for d in docs if d["i"] in want)
    # a list of documents, saved, renamed, then used by a search
    r = ok(client.post("/api/subcorpora", json={"name": "Ticked", "documents": want}))
    sid = r["id"]
    assert next(s for s in r["subcorpora"] if s["id"] == sid)["kind"] == "documents"
    ok(client.post(f"/api/subcorpora/{sid}/rename", json={"name": "Ticked 2003"}))
    k = ok(client.post("/api/kwic", json={**Q, "subcorpus": sid, "page_size": 500}))
    assert {ln["doc"] for ln in k["lines"]} <= set(want)
    # the documents of a concordance
    h = ok(client.post("/api/subcorpora/from-concordance", json={**Q, "subcorpus": sid}))
    assert h["doc_ids"] == sorted({ln["doc"] for ln in k["lines"]}) and h["lines"] == k["total"]
    # errors are 400 with a message
    for body in ({"name": "Ticked 2003", "filters": {"speaker": ["A"]}},          # name taken
                 {"name": "x", "documents": [10_000]}, {"name": "x"},
                 {"name": "x", "dates": {"date": ["2004", "2003"]}}):
        r = client.post("/api/subcorpora", json=body)
        assert r.status_code == 400 and r.json()["detail"], body
    assert client.post("/api/doc-values", json={"attr": "nope"}).status_code == 400
    ok(client.delete(f"/api/subcorpora/{sid}"))


def test_reference_list(client):
    files = {"file": ("ref.csv", "#total,1000000\nfear,100\nhope,50\nnation,10\n", "text/csv")}
    assert "ref.csv" in ok(client.post("/api/reference", files=files))["reference_lists"]
    ok(client.post("/api/keywords", json={"ref_type": "list", "ref_list": "ref.csv", "min_freq": 1}))


def test_corpus_tools(client):
    ok(client.post("/api/diversity", json={"window": 20, "group_attr": "speaker"}))
    ok(client.post("/api/patterns", json={"lemma": "fear", "group_attr": "speaker"}))
    ok(client.post("/api/shell", json={"nouns": ["fact", "idea"]}))
    d = ok(client.post("/api/duplicates", json={}))
    assert d["clusters"]
    f = d["clusters"][0]["docs"][-1]["file"]
    assert ok(client.post("/api/exclusions", json={"add": {f: "duplicate"}}))["excluded"]
    ok(client.post("/api/exclusions", json={"clear": True}))
    ok(client.get("/api/exclusions"))
    ok(client.post("/api/similar", json={"lemma": "fear", "min_freq": 2}))


def test_lexicons(client):
    lid = ok(client.post("/api/lexicons", json={"name": "emo", "text": "fear\thostile\nhope\tpositive\nwar*\thostile"}))["id"]
    files = {"file": ("nrc.txt", "fear\tfear\t1\nhope\tfear\t0\n", "text/plain")}
    ok(client.post("/api/lexicons/upload", files=files))
    ok(client.get(f"/api/lexicons/{lid}"))
    r = ok(client.post(f"/api/lexicons/{lid}/analyse", json={"category": "hostile", "group_attr": "speaker"}))
    assert r
    ok(client.post(f"/api/lexicons/{lid}/stop", json={"category": "hostile", "add": ["war"]}))
    ok(client.put(f"/api/lexicons/{lid}/category", json={"category": "calm", "words": ["peace"]}))
    ok(client.delete(f"/api/lexicons/{lid}"))
    assert ok(client.get("/api/lexicons"))["lexicons"]


def test_coding_project(client):
    dims = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "other"}]}]
    pr = ok(client.post("/api/coding", json={**Q, "name": "fear", "sample_size": 20, "seed": 3, "dimensions": dims}))
    pid = pr["id"]
    full = ok(client.get(f"/api/coding/{pid}"))
    dim = full["dimensions"][0]
    for line in range(10):
        for coder in ("A", "B"):
            if coder == "B" and line == 0:
                ok(client.put(f"/api/coding/{pid}", json={"add_coder": "B"}))
            cat = dim["categories"][(line + (coder == "B" and line % 3 == 0)) % 2]["id"]
            ok(client.post(f"/api/coding/{pid}/code", json={"coder": coder, "line": line, "dim": dim["id"],
                                                             "cat": cat}))
    ok(client.post(f"/api/coding/{pid}/analysis", json={"coder": "A", "kind": "summary", "dim": dim["id"]}))
    ok(client.post(f"/api/coding/{pid}/analysis", json={"coder": "A", "kind": "crosstab", "dim": dim["id"],
                                                         "by": "attr:speaker", "n_sim": 200}))
    ag = ok(client.post(f"/api/coding/{pid}/analysis", json={"coder": "A", "coder2": "B", "kind": "agreement",
                                                              "dim": dim["id"]}))
    assert ag
    ok(client.put(f"/api/coding/{pid}", json={"sample_size": 30}))
    assert "Sense" in ok(client.get(f"/api/coding/{pid}/export.csv"))
    proj = client.get(f"/api/coding/{pid}/project.json").content
    ok(client.post("/api/coding/import", files={"file": ("p.json", proj, "application/json")}))
    assert json.loads(proj)["id"] == pid
    ok(client.delete(f"/api/coding/{pid}"))


def test_cochran_sample_endpoints(client):
    from app import sampling
    size = ok(client.post("/api/sample-size", json={**Q, "cochran": {"margin": 0.1}}))
    assert size["n"] == sampling.cochran(size["N"], margin=0.1)["n"] and size["eligible"] == size["N"]
    capped = ok(client.post("/api/sample-size", json={**Q, "per_doc": 1, "seed": 4}))
    assert capped["eligible"] <= capped["N"] and capped["margin"] == 0.05
    k = ok(client.post("/api/kwic", json={**Q, "sample": {"seed": 5, "cochran": {"margin": 0.1}}}))
    assert k["total"] == size["n"] and k["sample"]["cochran"]["n"] == size["n"]
    text = ok(client.post("/api/kwic.csv", json={**Q, "sample": {"seed": 5, "cochran": {"margin": 0.1}}}))
    first, header, *rows = list(csv.reader(io.StringIO(text.removeprefix("\ufeff"))))
    first = first[0]
    assert first.startswith("# random sample") and "Cochran (1977)" in first and "seed 5" in first
    assert "node" in header and len(rows) == size["n"]
    assert f"query: {k['cql']}" in first
    assert "#" not in ok(client.post("/api/kwic.csv", json=Q)).splitlines()[0]   # no sample: unchanged
    for bad in ({"margin": 0}, {"confidence": 1.5}, {"bogus": 1}):
        r = client.post("/api/kwic", json={**Q, "sample": {"seed": 1, "cochran": bad}})
        assert r.status_code == 400, bad
        assert client.post("/api/kwic.csv", json={**Q, "sample": {"seed": 1, "cochran": bad}}).status_code == 400
        assert client.post("/api/sample-size", json={**Q, "cochran": bad}).status_code == 400
    dims = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "other"}]}]
    pr = ok(client.post("/api/coding", json={**Q, "name": "c", "seed": 5, "cochran": {"margin": 0.1},
                                             "dimensions": dims}))
    full = ok(client.get(f"/api/coding/{pr['id']}"))
    assert full["cochran"]["n"] == size["n"] == len(full["view"]) == full["sample_size"]
    # the coding project draws the same lines as the concordance sample with the same seed
    assert sorted(v["start"] for v in full["view"]) == sorted(ln["start"] for ln in ok(client.post(
        "/api/kwic", json={**Q, "page_size": 500, "sample": {"seed": 5, "cochran": {"margin": 0.1}}}))["lines"])
    assert f"Cochran (1977) n = {size['n']}" in \
        ok(client.get(f"/api/coding/{pr['id']}/export.csv")).splitlines()[0]
    ok(client.delete(f"/api/coding/{pr['id']}"))


def test_word_list_and_key_ngrams(client):
    r = ok(client.post("/api/wordlist", json={"n": 1, "page_size": 10}))
    assert r["total"] > 10 and len(r["rows"]) == 10 and r["pages"] == -(-r["total"] // 10)
    assert {"item", "f", "pm", "range", "range_pct", "dp", "dp_norm", "arf", "cql"} <= set(r["rows"][0])
    r3 = ok(client.post("/api/wordlist", json={"n": 3, "skip": 1, "sort": "dp", "page": 2, "page_size": 5}))
    assert r3["page"] == 2 and r3["summary"]["n"] == 3 and r3["summary"]["skip"] == 1
    # the CSV holds the whole filtered list, after one line giving the settings
    body = {"n": 2, "min_freq": 3, "item_regex": "the .*"}
    total = ok(client.post("/api/wordlist", json=body))["total"]
    text = ok(client.post("/api/wordlist.csv", json=body))
    lines = list(csv.reader(io.StringIO(text.removeprefix("\ufeff"))))
    assert lines[0][0].startswith("# Random corpus | subcorpus: Whole corpus | 2-grams of lc")
    assert lines[1][:3] == ["item", "frequency", "per_million"] and len(lines) == total + 2
    assert all(row[0].startswith("the ") and int(row[1]) >= 3 for row in lines[2:])
    # errors: out of range -> 422, inconsistent -> 400
    assert client.post("/api/wordlist", json={"n": 7}).status_code == 422
    assert client.post("/api/wordlist", json={"n": 1, "skip": 1}).status_code == 400
    assert client.post("/api/wordlist", json={"item_regex": "("}).status_code == 400
    # key n-grams
    subs = ok(client.get("/api/info"))["subcorpora"]
    a = subs[0]["id"]
    k = ok(client.post("/api/keywords", json={"focus": a, "n": 2, "min_freq": 2, "p_max": 1}))
    assert k["n"] == 2 and k["rows"] and all(" " in x["item"] and x["cql"] for x in k["rows"])
    ok(client.post("/api/keywords", json={"focus": a, "n": 3, "skip": 2, "basis": "texts", "min_freq": 2}))
    assert client.post("/api/keywords", json={"ref_type": "list", "ref_list": "ref.csv", "n": 2}).status_code == 400


def test_interface_is_never_taken_from_an_old_cache(client):
    """After an update, the window (same address, same web view profile) must run the new
    interface: the page and its files are revalidated (no-cache), and the page asks for its
    scripts and style sheets at an address that changes with the version."""
    import re
    from pathlib import Path

    from app import __version__
    page = client.get("/")
    assert page.headers["cache-control"] == "no-cache"
    html = page.text
    assert f'<meta name="app-version" content="{__version__}">' in html
    assets = re.findall(r'(?:src|href)="(/static/[^"]+\.(?:js|css)[^"]*)"', html)
    names = re.findall(r'(?:src|href)="/static/([^"?]+\.(?:js|css))"',
                       (Path(__file__).parent.parent / "app/static/index.html").read_text(encoding="utf-8"))
    assert len(assets) == len(names) >= 10 and all(a.endswith(f"?v={__version__}") for a in assets)
    for a in assets[:3] + ["/static/manual/index.html", "/static/manual/img/coding.webp"]:
        r = client.get(a)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache", a
    # an unchanged file costs a 304
    r = client.get("/static/app.js")
    assert client.get("/static/app.js", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert "cache-control" not in client.get("/api/info").headers
