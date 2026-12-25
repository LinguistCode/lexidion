# SPDX-License-Identifier: GPL-3.0-or-later
"""Coding projects under use: changes that arrive together, copies of a project of another size,
files that cannot be read."""
import importlib
import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.coding import CodingStore, DimensionLibrary
from corpus_factory import random_docs, write_index

DIMS = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "other"}]},
        {"name": "Agent", "categories": [{"name": "human"}, {"name": "other"}]}]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    write_index(tmp_path / "corpora" / "rand", random_docs(), "Random corpus")
    monkeypatch.setenv("CORPUS_DATA", str(tmp_path))
    monkeypatch.delenv("CORPUS_PASSWORD", raising=False)
    import app.main as main
    main = importlib.reload(main)
    with TestClient(main.app) as c:
        yield c


def _project(client, n=20, **kw):
    r = client.post("/api/coding", json={"query": "fear", "qtype": "simple", "name": "p", "sample_size": n, "seed": 3,
                                         "dimensions": DIMS, **kw})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    return pid, client.get(f"/api/coding/{pid}").json()


@pytest.fixture()
def slow_load(monkeypatch):
    """A slow disk: the file is read, then time passes before the change is made."""
    load = CodingStore.load

    def slow(self, pid):
        pr = load(self, pid)
        time.sleep(0.02)
        return pr
    monkeypatch.setattr(CodingStore, "load", slow)


def test_codes_sent_together_are_all_saved(client, slow_load):
    pid, pr = _project(client)
    jobs = [{"coder": "A", "line": i, "dim": d["id"], "cat": d["categories"][i % 2]["id"]}
            for i in range(10) for d in pr["dimensions"]]
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda j: client.post(f"/api/coding/{pid}/code", json=j).status_code, jobs))
    assert set(res) == {200}
    codes = client.get(f"/api/coding/{pid}").json()["codes"]["A"]
    assert {(j["line"], j["dim"]): j["cat"] for j in jobs} == \
        {(int(i), d): c for i, e in codes.items() for d, c in e.items()}


def test_passages_sent_together_are_all_saved(client, slow_load):
    r = client.post("/api/reading", json={"name": "r", "dimensions": DIMS}).json()
    doc = client.get(f"/api/reading/{r['id']}/doc/0", params={"coder": "A"}).json()
    jobs = [{"coder": "A", "doc": doc["doc"], "s": doc["start"] + k, "e": doc["start"] + k + 2} for k in range(10)]
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda j: client.post(f"/api/reading/{r['id']}/mark", json=j), jobs))
    segs = client.get(f"/api/coding/{r['id']}").json()["codes"]["A"]["segments"]
    assert sorted(x["s"] for x in segs) == [j["s"] for j in jobs]


def _import(client, data):
    return client.post("/api/coding/import", files={"file": ("p.json", json.dumps(data).encode())})


def test_import_of_a_copy_made_before_the_sample_was_enlarged(client):
    """The second coder's copy has 20 lines; the project now has 35: their codes are on the first 20."""
    pid, pr = _project(client)
    copy = client.get(f"/api/coding/{pid}/project.json").json()
    d = pr["dimensions"][0]
    copy["codes"] = {"B": {"4": {d["id"]: d["categories"][1]["id"]}}}
    assert client.put(f"/api/coding/{pid}", json={"sample_size": 35}).status_code == 200
    r = _import(client, copy)
    assert r.status_code == 200, r.text
    now = client.get(f"/api/coding/{pid}").json()
    assert len(now["view"]) == 35 and now["codes"]["B"] == copy["codes"]["B"]


def test_import_of_a_larger_copy_keeps_the_lines_removed_here(client):
    pid, _ = _project(client)
    small = client.get(f"/api/coding/{pid}/project.json").json()
    client.put(f"/api/coding/{pid}", json={"sample_size": 35})
    large = client.get(f"/api/coding/{pid}/project.json").json()
    client.delete(f"/api/coding/{pid}")
    assert _import(client, small).status_code == 200
    client.post(f"/api/coding/{pid}/line", json={"line": 2, "removed": True})
    assert _import(client, large).status_code == 200
    now = client.get(f"/api/coding/{pid}").json()
    assert len(now["view"]) == 35 and now["sample_size"] == 35
    assert [v["i"] for v in now["view"] if v["removed"]] == [2]


def test_import_still_refuses_other_lines(client):
    pid, _ = _project(client)
    copy = client.get(f"/api/coding/{pid}/project.json").json()
    copy["lines"] = copy["lines"][::-1]
    assert _import(client, copy).status_code == 400
    for bad in ([1, 2], "x", {**copy, "lines": []}):
        assert _import(client, bad).status_code == 400


def test_context_outside_the_corpus_is_an_error_message(client):
    r = client.post("/api/context", json={"start": 10**9, "end": 10**9 + 1})
    assert r.status_code == 400 and "position" in r.json()["detail"]


def test_saved_dimensions_are_not_replaced_when_they_cannot_be_read(tmp_path):
    lib = DimensionLibrary(tmp_path)
    lib.save("Sense", ["a", "b"])
    good = lib.path.read_text(encoding="utf-8")
    lib.path.write_text(good[:20], encoding="utf-8")       # half written by a sync client
    with pytest.raises(ValueError):
        lib.save("Agent", ["c", "d"])
    assert lib.path.read_text(encoding="utf-8") == good[:20]
