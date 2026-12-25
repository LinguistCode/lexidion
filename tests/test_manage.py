# SPDX-License-Identifier: GPL-3.0-or-later
"""Corpus management from the interface (app/manage.py): jobs that build, import, index and
compare corpora through the real scripts, settings, rename, delete, and the desktop guard."""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from corpus_factory import random_docs, write_index

FAKE = Path(__file__).resolve().parent / "fake_tools"
H = {"X-Corpus-App": "1"}
HAS_EN = importlib.util.find_spec("spacy") is not None and importlib.util.find_spec("en_core_web_sm") is not None
HAS_FR = importlib.util.find_spec("spacy") is not None and importlib.util.find_spec("fr_core_news_sm") is not None

VERT = """<doc filename="Bush/2001/a.txt">
<s>
We\tPP\twe-d
fear\tVVP\tfear-v
nothing\tNN\tnothing-n
<g/>
.\tSENT\t.-x
</s>
</doc>
<doc filename="Obama/2009/b.txt">
<s>
Fear\tNN\tfear-n
is\tVBZ\tbe-v
here\tRB\there-a
<g/>
.\tSENT\t.-x
</s>
</doc>
"""


def _env(**kw):
    for k in ("CORPUS_JOBS", "CORPUS_DESKTOP", "CORPUS_CONFIG", "CORPUS_PASSWORD"):
        os.environ.pop(k, None)
    os.environ.update(kw)
    import app.main as main
    return importlib.reload(main)


@pytest.fixture()
def env(tmp_path):
    data, cfg = tmp_path / "data", tmp_path / "config"
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    main = _env(CORPUS_DATA=str(data), CORPUS_CONFIG=str(cfg), CORPUS_JOBS="1")
    with TestClient(main.app) as c:
        yield c, data, tmp_path
    _env()


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def wait(c, job, timeout=300):
    t = time.time()
    while time.time() - t < timeout:
        j = ok(c.get(f"/api/manage/jobs/{job['id']}"))
        if j["status"] in ("done", "failed", "cancelled"):
            return j
        time.sleep(0.1)
    raise AssertionError(f"job {job['id']} did not finish: {j}")


def corpora(c):
    return {r["id"]: r for r in ok(c.get("/api/corpora"))["corpora"]}


def vert(tmp_path, text=VERT, name="ske.vert"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def text_folder(tmp_path, docs):
    root = tmp_path / "texts"
    for rel, txt in docs.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(txt, encoding="utf-8")
    return root


# ------------------------------------------------------------------------------------ guards
def test_disabled_by_default(tmp_path):
    data = tmp_path / "data"
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    main = _env(CORPUS_DATA=str(data))
    with TestClient(main.app) as c:
        st = ok(c.get("/api/manage"))
        assert st["enabled"] is False and st["desktop"] is False
        r = c.post("/api/manage/build", json={"source": "vertical", "input": "x", "name": "x"}, headers=H)
        assert r.status_code == 403
        assert c.delete("/api/manage/corpora/rand", headers=H).status_code == 403
        assert ok(c.get("/api/manage/jobs")) == {"jobs": []}
        assert c.post("/api/manage/quit", headers=H).status_code == 403
    _env()


def test_header_required(env):
    c, data, tmp = env
    assert c.delete("/api/manage/corpora/rand").status_code == 403
    assert (data / "corpora" / "rand" / "index" / "meta.json").exists()


def test_desktop_guard(tmp_path):
    data = tmp_path / "data"
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    main = _env(CORPUS_DATA=str(data), CORPUS_JOBS="1", CORPUS_DESKTOP="1")
    with TestClient(main.app, base_url="http://127.0.0.1:8765") as c:
        assert c.get("/api/corpora").status_code == 200
        assert c.get("/api/corpora", headers={"host": "evil.example:8765"}).status_code == 403
        q = {"query": "fear", "qtype": "simple"}
        assert c.post("/api/kwic", json=q).status_code == 403          # no header: refused
        assert c.post("/api/kwic", json=q, headers=H).status_code == 200
    with TestClient(main.app, base_url="http://localhost:8765") as c:
        assert c.get("/api/info").status_code == 200
    _env()


# ------------------------------------------------------------------------------------ inspect, settings
def test_inspect(env):
    c, data, tmp = env
    root = text_folder(tmp, {"Bush/2001/2001-01-20_a.txt": "Hi.", "Obama/b.txt": "Yo.", "c.txt": "x"})
    r = ok(c.post("/api/manage/inspect", json={"kind": "text", "path": str(root)}, headers=H))
    assert r["files"] == 3 and r["depth"] == 2 and r["dated"] == 1
    r = ok(c.post("/api/manage/inspect", json={"kind": "vertical", "path": str(vert(tmp))}, headers=H))
    assert r["columns"] == ["word", "tag", "lempos"] and r["tagset"] == "tt-en" and r["language"] == "en"
    csvp = tmp / "m.csv"
    csvp.write_text("file,author\na.txt,Hugo\nb.txt,Sand\n", encoding="utf-8")
    r = ok(c.post("/api/manage/inspect", json={"kind": "csv", "path": str(csvp)}, headers=H))
    assert r == {"columns": ["file", "author"], "rows": 2, "has_file": True, "encoding": "UTF-8", "delimiter": "comma"}
    bad = c.post("/api/manage/inspect", json={"kind": "text", "path": str(tmp / "nope")}, headers=H)
    assert bad.status_code == 400 and "not found" in bad.json()["detail"]


def test_settings(env):
    c, data, tmp = env
    st = ok(c.get("/api/manage"))
    assert st["enabled"] and st["treetagger"]["ok"] is False and st["auto_processes"] >= 1
    assert c.put("/api/manage/settings", json={"treetagger": str(tmp / "nope")}, headers=H).status_code == 400
    assert c.put("/api/manage/settings", json={"data_dir": str(tmp)}, headers=H).status_code == 400  # not desktop
    st = ok(c.put("/api/manage/settings", json={"treetagger": str(FAKE / "treetagger"), "unitok": str(FAKE / "unitok"),
                                                "n_process": 2}, headers=H))
    assert st["treetagger"] == {"ok": True, "languages": ["en", "fr"], "message": "Ready for English and French"}
    assert st["unitok"]["ok"] and st["settings"]["n_process"] == 2
    saved = json.loads((tmp / "config" / "settings.json").read_text(encoding="utf-8"))
    assert saved["treetagger"] == str(FAKE / "treetagger")


# ------------------------------------------------------------------------------------ jobs
def test_import_vertical_job(env):
    c, data, tmp = env
    meta = tmp / "meta.csv"
    meta.write_text("file,party\na.txt,R\nb.txt,D\n", encoding="utf-8")
    job = ok(c.post("/api/manage/build", json={"source": "vertical", "input": str(vert(tmp)), "name": "SkE éx",
                                               "metadata": str(meta), "folder_attr": "president,year"}, headers=H))
    assert job["status"] in ("queued", "running") and job["corpus"] == "ske-ex"
    j = wait(c, job)
    assert j["status"] == "done", j
    assert any("Done: 2 documents, 8 tokens" in ln for ln in j["log"])
    row = corpora(c)["ske-ex"]
    assert row["name"] == "SkE éx" and row["tokens"] == 8 and row["inverted_index"] is True
    assert not (data / "corpora" / "ske-ex" / "index.partial").exists()
    info = ok(c.get("/api/info?corpus=ske-ex"))
    assert info["tokens"] == 8 and {a["name"] for a in info["doc_attrs"]} >= {"president", "year", "party"}
    k = ok(c.post("/api/kwic", json={"corpus": "ske-ex", "query": "fear", "qtype": "simple"}))
    assert k["total"] == 2
    # the same name again: refused unless replacing
    r = c.post("/api/manage/build", json={"source": "vertical", "input": str(vert(tmp)), "name": "SkE éx"}, headers=H)
    assert r.status_code == 409 and r.json()["detail"]["exists"] == "ske-ex"


def test_failed_rebuild_keeps_old_index(env):
    c, data, tmp = env
    j = wait(c, ok(c.post("/api/manage/build", json={"source": "vertical", "input": str(vert(tmp)), "name": "V",
                                                     "folder_attr": "president"}, headers=H)))
    assert j["status"] == "done"
    ok(c.post("/api/subcorpora", json={"corpus": "v", "name": "Bush", "filters": {"president": ["Bush"]}}))
    assert ok(c.post("/api/kwic", json={"corpus": "v", "query": "fear"}))["total"] == 2    # loaded in memory
    empty = vert(tmp, "<doc>\n</doc>\n", "empty.vert")
    j = wait(c, ok(c.post("/api/manage/build", json={"source": "vertical", "input": str(empty), "name": "V",
                                                     "replace": "v"}, headers=H)))
    assert j["status"] == "failed" and j["error"] == "No tokens found"
    assert corpora(c)["v"]["tokens"] == 8 and not (data / "corpora" / "v" / "index.partial").exists()
    # a successful rebuild replaces the index, keeps the subcorpora and reloads the corpus
    two = vert(tmp, VERT + VERT.replace("a.txt", "c.txt").replace("b.txt", "d.txt"), "two.vert")
    j = wait(c, ok(c.post("/api/manage/build", json={"source": "vertical", "input": str(two), "name": "V2",
                                                      "replace": "v"}, headers=H)))
    assert j["status"] == "done", j
    assert corpora(c)["v"]["tokens"] == 16 and corpora(c)["v"]["name"] == "V2"
    assert ok(c.post("/api/kwic", json={"corpus": "v", "query": "fear"}))["total"] == 4
    assert [s["name"] for s in ok(c.get("/api/info?corpus=v"))["subcorpora"]] == ["Bush"]
    assert sorted(p.name for p in (data / "corpora" / "v").iterdir()) == ["index", "subcorpora.json"]


def test_failed_new_corpus_leaves_nothing(env):
    c, data, tmp = env
    empty = vert(tmp, "<doc>\n</doc>\n", "empty.vert")
    j = wait(c, ok(c.post("/api/manage/build", json={"source": "vertical", "input": str(empty), "name": "Nope"},
                          headers=H)))
    assert j["status"] == "failed" and not (data / "corpora" / "nope").exists()


def test_validation_errors(env):
    c, data, tmp = env
    r = c.post("/api/manage/build", json={"source": "text", "input": str(tmp / "nope"), "name": "x"}, headers=H)
    assert r.status_code == 400 and "Folder not found" in r.json()["detail"]
    (tmp / "empty").mkdir()
    r = c.post("/api/manage/build", json={"source": "text", "input": str(tmp / "empty"), "name": "x"}, headers=H)
    assert r.status_code == 400 and "No documents" in r.json()["detail"]
    root = text_folder(tmp, {"a.txt": "Hello."})
    r = c.post("/api/manage/build", json={"source": "text", "input": str(root), "name": "x",
                                          "annotation": "treetagger"}, headers=H)
    assert r.status_code == 400 and "TreeTagger is not set up" in r.json()["detail"]
    bad = tmp / "bad.csv"
    bad.write_text("name,author\na,b\n", encoding="utf-8")
    r = c.post("/api/manage/build", json={"source": "vertical", "input": str(vert(tmp)), "name": "x",
                                          "metadata": str(bad)}, headers=H)
    assert r.status_code == 400 and "no `file` column" in r.json()["detail"]
    r = c.post("/api/manage/build", json={"source": "vertical", "input": str(vert(tmp)), "name": "x",
                                          "replace": "unknown"}, headers=H)
    assert r.status_code == 404


@pytest.mark.skipif(os.name == "nt", reason="the TreeTagger stand-in is a script with a shebang")
def test_treetagger_job_with_stand_in_tools(env):
    c, data, tmp = env
    ok(c.put("/api/manage/settings", json={"treetagger": str(FAKE / "treetagger"), "unitok": str(FAKE / "unitok")},
             headers=H))
    root = text_folder(tmp, {"Bush/2001-01-20_a.txt": "We fear nothing.", "Obama/b.txt": "Fear is here."})
    j = wait(c, ok(c.post("/api/manage/build", json={"source": "text", "input": str(root), "name": "TT",
                                                     "annotation": "treetagger", "language": "en",
                                                     "folder_attr": "president"}, headers=H)))
    assert j["status"] == "done", j["log"]
    info = ok(c.get("/api/info?corpus=tt"))
    assert info["tagset"] == "tt-en" and info["language"] == "en" and info["docs"] == 2


@pytest.mark.skipif(not HAS_EN, reason="spaCy or en_core_web_sm not installed")
def test_spacy_en_job(env):
    c, data, tmp = env
    root = text_folder(tmp, {f"Bush/{2001 + i}_s{i}.txt": "The God-fearing people fear nothing. We will win.\n"
                             for i in range(3)})
    j = wait(c, ok(c.post("/api/manage/build", json={"source": "text", "input": str(root), "name": "EN",
                                                     "folder_attr": "president"}, headers=H)))
    assert j["status"] == "done", j["log"]
    assert j["progress"] == 1.0 and any("3/3 docs" in ln for ln in j["log"])
    info = ok(c.get("/api/info?corpus=en"))
    assert info["language"] == "en" and info["docs"] == 3 and info["sentences"] == 6
    k = ok(c.post("/api/kwic", json={"corpus": "en", "query": "God-fearing", "qtype": "word"}))
    assert k["total"] == 3


@pytest.mark.skipif(not HAS_FR, reason="spaCy or fr_core_news_sm not installed")
def test_spacy_fr_job(env):
    c, data, tmp = env
    root = text_folder(tmp, {"a.txt": "Le président a-t-il peur ? C'est l'homme du Nord-Est.\n"})
    j = wait(c, ok(c.post("/api/manage/build", json={"source": "text", "input": str(root), "name": "FR",
                                                     "language": "fr"}, headers=H)))
    assert j["status"] == "done", j["log"]
    info = ok(c.get("/api/info?corpus=fr"))
    assert info["language"] == "fr" and info["model"] == "fr_core_news_sm" and info["sentences"] == 2
    k = ok(c.post("/api/kwic", json={"corpus": "fr", "query": "Nord-Est", "qtype": "word"}))
    assert k["total"] == 1


def test_invindex_compare_rename_delete(env):
    c, data, tmp = env
    v = vert(tmp)
    j = wait(c, ok(c.post("/api/manage/build", json={"source": "vertical", "input": str(v), "name": "Plain",
                                                     "inverted_index": False}, headers=H)))
    assert j["status"] == "done" and corpora(c)["plain"]["inverted_index"] is False
    j = wait(c, ok(c.post("/api/manage/invindex", json={"corpus": "plain"}, headers=H)))
    assert j["status"] == "done", j["log"]
    assert corpora(c)["plain"]["inverted_index"] is True
    j = wait(c, ok(c.post("/api/manage/compare", json={"corpus": "plain", "reference": str(v)}, headers=H)))
    assert j["status"] == "done", j["log"]
    assert any("100.00%" in ln for ln in j["log"]), j["log"]
    ok(c.put("/api/manage/corpora/plain", json={"name": "Renamed ü"}, headers=H))
    assert corpora(c)["plain"]["name"] == "Renamed ü"
    assert ok(c.get("/api/info?corpus=plain"))["name"] == "Renamed ü"
    ok(c.delete("/api/manage/corpora/plain", headers=H))
    assert "plain" not in corpora(c) and not (data / "corpora" / "plain").exists()
    assert c.delete("/api/manage/corpora/plain", headers=H).status_code == 404


def test_job_log_paging(env):
    c, data, tmp = env
    j = wait(c, ok(c.post("/api/manage/build", json={"source": "vertical", "input": str(vert(tmp)), "name": "P"},
                          headers=H)))
    full = ok(c.get(f"/api/manage/jobs/{j['id']}"))
    assert full["log"][0].startswith("$ ") and full["log_from"] == 0
    tail = ok(c.get(f"/api/manage/jobs/{j['id']}?since=2"))
    assert tail["log"] == full["log"][2:] and tail["log_from"] == 2
    assert ok(c.get("/api/manage/jobs"))["jobs"][0]["id"] == j["id"]


# ------------------------------------------------------------------------------------ job manager
def test_cancel_kills_the_process_tree(tmp_path):
    from app.manage import JobManager
    changed = []
    jm = JobManager(tmp_path, changed.append)
    pidfile = tmp_path / "child.pid"
    code = ("import subprocess, sys, time; "
            "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
            f"open(r'{pidfile}', 'w').write(str(p.pid)); print('started', flush=True); time.sleep(60)")
    job = jm.submit("test", "sleep", [sys.executable, "-c", code], corpus="x")
    queued = jm.submit("test", "queued", [sys.executable, "-c", "print(1)"])
    t = time.time()
    while not pidfile.exists() or not pidfile.read_text():
        assert time.time() - t < 30
        time.sleep(0.05)
    assert jm.cancel(queued.id).status == "cancelled"
    jm.cancel(job.id)
    while job.status == "running":
        assert time.time() - t < 30
        time.sleep(0.05)
    assert job.status == "cancelled" and changed == []
    child = int(pidfile.read_text())
    time.sleep(0.5)
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {child}"], capture_output=True, text=True).stdout
        assert str(child) not in out
    else:   # gone, or a zombie left for init to reap (the container's init may not reap it)
        stat = Path(f"/proc/{child}/stat")
        assert not stat.exists() or stat.read_text().split(")")[-1].split()[0] == "Z"
    jm.shutdown()


def test_job_failure_message_and_progress(tmp_path):
    from app.manage import JobManager, error_message
    jm = JobManager(tmp_path, lambda cid: None)
    code = ("import sys\n"
            "for i in range(1, 5): print(f'  {i}/4 docs, 10 tokens', flush=True)\n"
            "print('Writing the index ...', flush=True)\n"
            "raise ValueError('bad thing')\n")
    job = jm.submit("test", "fail", [sys.executable, "-c", code])
    t = time.time()
    while job.status in ("queued", "running"):
        assert time.time() - t < 30
        time.sleep(0.05)
    assert job.status == "failed" and job.error == "ValueError: bad thing"
    assert job.progress == 1.0 and job.stage == "ValueError: bad thing"
    assert error_message(["$ x", "a", "No .txt files found under x"], 1) == "No .txt files found under x"
    assert error_message([], 3) == "The process stopped with exit code 3"
    jm.shutdown()


def test_cleanup_of_leftovers(tmp_path):
    from app.manage import JobManager
    for p in ("corpora/a/index.partial/x", "corpora/a/index.old-1/x", "corpora/b/index.partial/x", ".trash/c/x"):
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_text("")
    (tmp_path / "corpora" / "a" / "index").mkdir()
    JobManager(tmp_path, lambda cid: None).cleanup.join(10)
    assert sorted(p.name for p in (tmp_path / "corpora").iterdir()) == ["a"]
    assert [p.name for p in (tmp_path / "corpora" / "a").iterdir()] == ["index"]
    assert not (tmp_path / ".trash").exists()


def test_install_tools_from_downloaded_files(env, tmp_path):
    """The files as downloaded (package archives, .par.gz) are unpacked and the settings set."""
    import gzip
    import io
    import shutil
    import tarfile
    import zipfile
    c, data, tmp = env
    pkg = tmp_path / "pkg"
    shutil.copytree(FAKE / "treetagger", pkg / "TreeTagger", ignore=shutil.ignore_patterns("*.par"))
    tt_tar = io.BytesIO()
    with tarfile.open(fileobj=tt_tar, mode="w:gz") as t:
        t.add(pkg / "TreeTagger", arcname="TreeTagger")
    ut_zip = io.BytesIO()
    with zipfile.ZipFile(ut_zip, "w") as z:
        for f in (FAKE / "unitok").rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, "unitok-4.0/" + f.relative_to(FAKE / "unitok").as_posix())
    par = gzip.compress((FAKE / "treetagger" / "lib" / "english.par").read_bytes())
    files = [("files", ("english.par.gz", par)), ("files", ("tree-tagger-linux-3.2.5.tar.gz", tt_tar.getvalue())),
             ("files", ("unitok-4.0.zip", ut_zip.getvalue()))]
    r = ok(c.post("/api/manage/tools", files=files, headers=H))
    assert len(r["messages"]) == 3
    tools = tmp / "config" / "tools"
    assert r["settings"]["treetagger"] == str(tools / "TreeTagger") and r["settings"]["unitok"] == str(tools / "unitok")
    assert r["treetagger"]["languages"] == ["en"] and r["unitok"]["ok"]
    assert (tools / "TreeTagger" / "lib" / "english.par").read_bytes() == (FAKE / "treetagger" / "lib" / "english.par").read_bytes()
    # a new package keeps the parameter files already installed
    r = ok(c.post("/api/manage/tools", files=[("files", ("tt.tar.gz", tt_tar.getvalue()))], headers=H))
    assert r["treetagger"]["languages"] == ["en"]
    if os.name != "nt":   # the TreeTagger stand-in is a script with a shebang
        root = text_folder(tmp, {"a.txt": "We fear nothing."})
        j = wait(c, ok(c.post("/api/manage/build", json={"source": "text", "input": str(root), "name": "T",
                                                         "annotation": "treetagger"}, headers=H)))
        assert j["status"] == "done", j["log"]
    # refused: unknown file type, archive with neither tool, unsafe archive
    assert c.post("/api/manage/tools", files=[("files", ("x.exe", b"MZ"))], headers=H).status_code == 400
    empty = io.BytesIO()
    with zipfile.ZipFile(empty, "w") as z:
        z.writestr("readme.txt", "hi")
    r = c.post("/api/manage/tools", files=[("files", ("x.zip", empty.getvalue()))], headers=H)
    assert r.status_code == 400 and "neither TreeTagger" in r.json()["detail"]
    evil = io.BytesIO()
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../../evil/unitok.py", "x")
    r = c.post("/api/manage/tools", files=[("files", ("evil.zip", evil.getvalue()))], headers=H)
    assert r.status_code == 400 and "unsafe path" in r.json()["detail"]
    assert not (tmp / "evil").exists() and not (tmp / "config" / "evil").exists()
