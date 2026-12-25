# SPDX-License-Identifier: GPL-3.0-or-later
"""A data folder on a cloud or network drive: a corpus folder that fails (WinError 1450 on a Google
Drive folder, 2026-12-22, which stopped the app at start) or hangs must not stop the app or hide
the other corpora."""
import errno
import importlib
import json
import os
import threading
import time

import pytest
from fastapi.testclient import TestClient

from corpus_factory import random_docs, write_index

H = {"X-Corpus-App": "1"}


def break_folder(monkeypatch, folder, action):
    """Every listing or stat of `folder` or of what is in it runs `action` (raise, or block first)."""
    bad = os.path.normcase(str(folder))

    def wrap(real):
        def f(path=".", *a, **kw):
            p = os.path.normcase(os.fspath(path)) if isinstance(path, (str, os.PathLike)) else ""
            if p == bad or p.startswith(bad + os.sep):
                action()
            return real(path, *a, **kw)
        return f
    for name in ("scandir", "listdir", "stat"):
        monkeypatch.setattr(os, name, wrap(getattr(os, name)))
    # pathlib's is_dir() must still say that the folder itself is one, as on the user's drive
    real_is_dir = type(folder).is_dir
    monkeypatch.setattr(type(folder), "is_dir",
                        lambda self, **kw: True if os.path.normcase(str(self)) == bad else real_is_dir(self, **kw))


def fail():
    raise OSError(errno.EIO, "Insufficient system resources exist to complete the requested service")


@pytest.fixture()
def app(tmp_path, monkeypatch):
    data = tmp_path / "data"
    write_index(data / "corpora" / "good", random_docs(n_docs=6), "Good corpus")
    write_index(data / "corpora" / "bad", random_docs(n_docs=6), "Bad corpus")
    monkeypatch.setenv("CORPUS_DATA", str(data))
    monkeypatch.setenv("CORPUS_CONFIG", str(tmp_path / "cfg"))
    monkeypatch.setenv("CORPUS_JOBS", "1")
    import app.main as main

    def load(timeout=8):
        m = importlib.reload(main)
        m.registry.patient.timeout = timeout
        return m
    return data, load


def test_unreadable_corpus_is_reported_and_the_rest_works(app, monkeypatch):
    data, load = app
    with monkeypatch.context() as mp:
        break_folder(mp, data / "corpora" / "bad", fail)
        main = load()                        # the import itself failed in v1.5.2
        with TestClient(main.app, headers=H) as c:
            r = c.get("/api/corpora").json()
            assert [x["id"] for x in r["corpora"]] == ["good"] and r["default"] == "good"
            (u,) = r["unreadable"]
            assert u["id"] == "bad" and u["path"] == str(data / "corpora" / "bad") and "Insufficient" in u["error"]
            assert c.get("/api/info?corpus=good").status_code == 200
            e = c.get("/api/info?corpus=bad")
            assert e.status_code == 503 and "cannot be read" in e.json()["detail"]
            assert c.get("/api/manage").json()["misplaced"] == []
            # a new corpus never takes the folder of one that cannot be read
            src = data.parent / "txt"
            src.mkdir()
            (src / "a.txt").write_text("Fear.", encoding="utf-8")
            e = c.post("/api/manage/build", json={"input": str(src), "name": "Bad", "source": "text"})
            assert e.status_code == 409 and "cannot be read" in str(e.json()["detail"])
            mp.undo()                        # the drive is back: no restart needed
            r = c.get("/api/corpora").json()
            assert [x["id"] for x in r["corpora"]] == ["bad", "good"] and r["unreadable"] == []


def test_blocked_folder_does_not_block_the_app(app, monkeypatch):
    data, load = app
    gate = threading.Event()

    def block():
        gate.wait(60)
        fail()
    try:
        with monkeypatch.context() as mp:
            break_folder(mp, data / "corpora" / "bad", block)
            t = time.monotonic()
            main = load(timeout=1)
            with TestClient(main.app, headers=H) as c:
                r = c.get("/api/corpora").json()
                assert [x["id"] for x in r["corpora"]] == ["good"]
                assert [(u["id"], "no answer" in u["error"]) for u in r["unreadable"]] == [("bad", True)]
                assert c.get("/api/manage").json()["misplaced"] == []
                n = threading.active_count()
                for _ in range(5):           # known to be blocked: answers at once, no new threads
                    c.get("/api/corpora")
                assert threading.active_count() <= n + 1
            assert time.monotonic() - t < 20
    finally:
        gate.set()


def test_unreadable_corpora_folder(app, monkeypatch):
    data, load = app
    with monkeypatch.context() as mp:
        break_folder(mp, data / "corpora", fail)
        with TestClient(load().app, headers=H) as c:
            r = c.get("/api/corpora").json()
            assert r["corpora"] == [] and r["default"] is None
            assert [(u["id"], u["path"]) for u in r["unreadable"]] == [("", str(data / "corpora"))]


def test_damaged_meta_is_reported(app):
    data, load = app
    (data / "corpora" / "bad" / "index" / "meta.json").write_bytes(b"\0" * 20)
    with TestClient(load().app, headers=H) as c:
        r = c.get("/api/corpora").json()
        assert [x["id"] for x in r["corpora"]] == ["good"] and r["default"] == "good"
        assert "damaged index" in r["unreadable"][0]["error"]


def test_new_job_waits_for_the_start_up_cleaning(tmp_path, monkeypatch):
    from fastapi import HTTPException

    from app.manage import JobManager
    jm = JobManager(tmp_path, lambda cid: None)
    jm.cleanup.join(10)
    part = tmp_path / "corpora" / "x" / "index.partial"
    part.mkdir(parents=True)
    jm.clear_partial(part)
    assert not part.exists()
    gate = threading.Event()
    jm.cleanup = threading.Thread(target=gate.wait, daemon=True)
    jm.cleanup.start()
    monkeypatch.setattr(jm.cleanup, "join", lambda t: None)
    with pytest.raises(HTTPException) as e:
        jm.clear_partial(part)
    gate.set()
    assert e.value.status_code == 503


def test_missing_data_drive_keeps_the_setting(tmp_path, monkeypatch):
    """The drive of the data folder is not there at start: the default folder is used, this time only."""
    from app import desktop
    blocker = tmp_path / "file"
    blocker.write_text("")
    cfg = tmp_path / "cfg"
    desktop.write_settings(cfg, {"data_dir": str(blocker / "data")})
    said = []
    monkeypatch.setattr(desktop, "message_box", lambda t, *a, **k: said.append(t))
    monkeypatch.setattr(desktop, "running_instance", lambda port, data: said.append(data) or True)
    monkeypatch.setattr(desktop, "setup_logging", lambda c: None)
    assert desktop.main(["--config", str(cfg), "--server-only"]) == 0
    assert "cannot be opened" in said[0] and said[1] == (cfg / "data").resolve()
    assert desktop.read_settings(cfg)["data_dir"] == str(blocker / "data")


def test_failed_demo_copy_is_tried_again(tmp_path, monkeypatch):
    from app import desktop
    monkeypatch.setattr(desktop, "DEMO", tmp_path / "demo")
    write_index(tmp_path / "demo" / "corpora" / "d", random_docs(n_docs=6), "Demo")
    real = desktop.shutil.copytree

    def half(src, dst):
        dst.mkdir(parents=True)
        fail()
    monkeypatch.setattr(desktop.shutil, "copytree", half)
    with pytest.raises(OSError):
        desktop.copy_demo(tmp_path / "cfg", tmp_path / "data")
    assert not (tmp_path / "data" / "corpora" / "d").exists()
    monkeypatch.setattr(desktop.shutil, "copytree", real)
    assert desktop.copy_demo(tmp_path / "cfg", tmp_path / "data") == ["d"]


def test_coding_save_survives_a_brief_lock(tmp_path, monkeypatch):
    """Windows, 2026-12-16: PermissionError (WinError 5) on the rename that ends a save."""
    from pathlib import Path
    from types import SimpleNamespace

    from app.coding import CodingStore
    st, real, calls = CodingStore(SimpleNamespace(data_dir=tmp_path)), Path.replace, []

    def locked_once(self, target):
        calls.append(1)
        if len(calls) == 1:
            raise PermissionError(13, "Access is denied")
        return real(self, target)
    monkeypatch.setattr(Path, "replace", locked_once)
    st.save({"id": "abcdef12", "name": "p"})
    assert json.loads((tmp_path / "coding" / "abcdef12.json").read_text(encoding="utf-8"))["name"] == "p"
    assert len(calls) == 2
