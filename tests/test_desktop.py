# SPDX-License-Identifier: GPL-3.0-or-later
"""The desktop launcher (app/desktop.py), run as the Windows app runs it but without a window
(--server-only): per-user folders, demo corpus copied once, local-only server with corpus
management, Quit, single instance."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from corpus_factory import random_docs, write_index

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


H_JSON = {"X-Corpus-App": "1", "Content-Type": "application/json"}


def get(url, headers=None, data=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers or {},
                                 method=method or ("POST" if data is not None else "GET"))
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def start(cfg, port, *extra):
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "app.desktop", "--server-only", "--config", str(cfg),
                          "--port", str(port), *extra], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8")
    t = time.time()
    while time.time() - t < 60:
        try:
            st = get(f"http://127.0.0.1:{port}/api/manage")
            if Path(st["config_dir"]) == cfg:    # this app, not another one still on the port
                return p, st
            time.sleep(0.2)
        except OSError:
            if p.poll() is not None:
                raise AssertionError(p.stdout.read())
            time.sleep(0.2)
    p.kill()
    raise AssertionError("server did not start")


def test_copy_demo_once(tmp_path, monkeypatch):
    from app import desktop
    demo = tmp_path / "demo"
    write_index(demo / "corpora" / "demo-corpus", random_docs(), "Demo")
    monkeypatch.setattr(desktop, "DEMO", demo)
    cfg, data = tmp_path / "cfg", tmp_path / "data"
    assert desktop.copy_demo(cfg, data) == ["demo-corpus"]
    assert (data / "corpora" / "demo-corpus" / "index" / "meta.json").exists()
    import shutil
    shutil.rmtree(data / "corpora" / "demo-corpus")       # the user deleted it: it does not come back
    assert desktop.copy_demo(cfg, data) == [] and not (data / "corpora" / "demo-corpus").exists()
    assert json.loads((cfg / "settings.json").read_text(encoding="utf-8"))["demo_copied"] is True


def test_server_only_quit_and_single_instance(tmp_path):
    cfg = tmp_path / "cfg"
    port = free_port()
    p, st = start(cfg, port)
    try:
        assert st["desktop"] and st["enabled"]
        assert Path(st["data_dir"]) == (cfg / "data").resolve() and Path(st["config_dir"]) == cfg
        assert get(f"http://127.0.0.1:{port}/api/corpora")["corpora"] == []
        # a second start finds the running app and exits at once
        r = subprocess.run([sys.executable, "-m", "app.desktop", "--server-only", "--config", str(cfg),
                            "--port", str(port)], cwd=ROOT, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0
        # Quit needs the app's header
        with pytest.raises(urllib.error.HTTPError) as e:
            get(f"http://127.0.0.1:{port}/api/manage/quit", data=b"")
        assert e.value.code == 403
        assert get(f"http://127.0.0.1:{port}/api/manage/quit", {"X-Corpus-App": "1"}, b"") == {"quitting": True}
        assert p.wait(30) == 0
    finally:
        if p.poll() is None:
            p.kill()
    logtext = (cfg / "logs" / "app.log").read_text(encoding="utf-8")
    assert "serving http://127.0.0.1:" in logtext and "stopped" in logtext


def test_data_folder_from_settings(tmp_path):
    cfg, data = tmp_path / "cfg", tmp_path / "my data"
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    cfg.mkdir()
    (cfg / "settings.json").write_text(json.dumps({"data_dir": str(data)}), encoding="utf-8")
    port = free_port()
    p, st = start(cfg, port)
    try:
        assert Path(st["data_dir"]) == data.resolve()
        assert [c["id"] for c in get(f"http://127.0.0.1:{port}/api/corpora")["corpora"]] == ["rand"]
    finally:
        try:
            get(f"http://127.0.0.1:{port}/api/manage/quit", {"X-Corpus-App": "1"}, b"")
            p.wait(30)
        finally:
            if p.poll() is None:
                p.kill()
            out = p.stdout.read()
    assert p.returncode == 0, out


def test_changed_data_folder_then_restart(tmp_path):
    """The user's sequence: change the data folder on the Corpora page, quit, move the old data
    folder *into* the new one, start again. The setting is used and the corpus, one level too deep,
    is reported and can be moved into place."""
    cfg, new = tmp_path / "cfg", tmp_path / "new folder"
    write_index(cfg / "data" / "corpora" / "rand", random_docs(n_docs=6), "Random corpus")
    port = free_port()
    p, st = start(cfg, port)
    try:
        assert Path(st["data_dir"]) == (cfg / "data").resolve() and st["misplaced"] == []
        st = get(f"http://127.0.0.1:{port}/api/manage/settings", H_JSON, json.dumps({"data_dir": str(new)}).encode(), "PUT")
        assert st["settings"]["data_dir"] == str(new)
        get(f"http://127.0.0.1:{port}/api/manage/quit", {"X-Corpus-App": "1"}, b"")
        assert p.wait(30) == 0
    finally:
        if p.poll() is None:
            p.kill()
    os.replace(cfg / "data", new / "data")              # the whole folder, not its contents
    port = free_port()
    p, st = start(cfg, port)
    try:
        assert Path(st["data_dir"]) == new.resolve()
        assert get(f"http://127.0.0.1:{port}/api/corpora")["corpora"] == []
        (it,) = st["misplaced"]
        assert Path(it["path"]) == (new / "data" / "corpora" / "rand").resolve()
        assert Path(it["target"]) == (new / "corpora" / "rand").resolve()
        r = get(f"http://127.0.0.1:{port}/api/manage/relocate", H_JSON, b"{}")
        assert r["moved"] == ["Random corpus"] and r["misplaced"] == []
        assert [c["id"] for c in get(f"http://127.0.0.1:{port}/api/corpora")["corpora"]] == ["rand"]
    finally:
        try:
            get(f"http://127.0.0.1:{port}/api/manage/quit", {"X-Corpus-App": "1"}, b"")
            p.wait(30)
        finally:
            if p.poll() is None:
                p.kill()


# ------------------------------------------------------------------- renamed app (1.3.2)
def legacy_folder(base: Path) -> Path:
    """The per-user folder of version <= 1.3.1, with a corpus, TreeTagger and a log."""
    old = base / "CorpusWorkbench"
    write_index(old / "data" / "corpora" / "rand", random_docs(), "Random corpus")
    (old / "tools" / "TreeTagger" / "bin").mkdir(parents=True)
    (old / "logs").mkdir()
    (old / "logs" / "app.log").write_text("old log\n", encoding="utf-8")
    (old / "settings.json").write_text(json.dumps({
        "data_dir": str(old / "data"), "treetagger": str(old / "tools" / "TreeTagger"),
        "unitok": "", "port": 38765, "demo_copied": True}), encoding="utf-8")
    return old


def test_legacy_folder_moved_once(tmp_path):
    from app import desktop
    old = legacy_folder(tmp_path)
    other = tmp_path / "elsewhere"
    s = json.loads((old / "settings.json").read_text("utf-8"))
    s["unitok"] = str(other / "unitok.py")           # a path outside the folder is left as it is
    (old / "settings.json").write_text(json.dumps(s), encoding="utf-8")
    new = desktop.migrate_config(tmp_path)
    assert new == tmp_path / "Lexidion" and not old.exists()
    assert (new / "data" / "corpora" / "rand" / "index" / "meta.json").exists()
    assert (new / "logs" / "app.log").read_text("utf-8") == "old log\n"
    s = json.loads((new / "settings.json").read_text("utf-8"))
    assert s == {"data_dir": str(new / "data"), "treetagger": str(new / "tools" / "TreeTagger"),
                 "unitok": str(other / "unitok.py"), "port": 38765, "demo_copied": True}
    assert desktop.migrate_config(tmp_path) is None               # nothing left to move


def test_legacy_folder_not_moved_over_a_new_one(tmp_path):
    from app import desktop
    old = legacy_folder(tmp_path)
    (tmp_path / "Lexidion").mkdir()
    assert desktop.migrate_config(tmp_path) is None
    assert (old / "settings.json").exists() and list((tmp_path / "Lexidion").iterdir()) == []


def test_legacy_folder_kept_when_it_cannot_move(tmp_path, monkeypatch):
    """A file in use (Windows) makes the move fail: the app keeps using the old folder."""
    from app import desktop
    old = legacy_folder(tmp_path)
    monkeypatch.setattr(desktop, "config_base", lambda: tmp_path)

    def in_use(*a):
        raise PermissionError("in use")
    monkeypatch.setattr(desktop.os, "rename", in_use)
    assert desktop.migrate_config() is None
    assert desktop.config_dir() == old
    monkeypatch.undo()
    monkeypatch.setattr(desktop, "config_base", lambda: tmp_path)
    assert desktop.migrate_config() == tmp_path / "Lexidion" == desktop.config_dir()


@pytest.mark.skipif(os.name == "nt", reason="per-user folder from XDG_DATA_HOME (Linux)")
def test_first_start_after_the_rename(tmp_path):
    """The launcher itself, without --config: the old folder is moved before anything is written,
    the corpus is still there and the data folder setting follows it."""
    old = legacy_folder(tmp_path)
    new = tmp_path / "Lexidion"
    port = free_port()
    env = {**os.environ, "XDG_DATA_HOME": str(tmp_path)}
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "app.desktop", "--server-only", "--port", str(port)],
                         cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    try:
        t, st = time.time(), None
        while time.time() - t < 60 and st is None:
            try:
                st = get(f"http://127.0.0.1:{port}/api/manage")
            except OSError:
                if p.poll() is not None:
                    raise AssertionError(p.stdout.read()) from None
                time.sleep(0.2)
        assert st and Path(st["config_dir"]) == new and Path(st["data_dir"]) == (new / "data").resolve()
        assert [c["id"] for c in get(f"http://127.0.0.1:{port}/api/corpora")["corpora"]] == ["rand"]
        assert not old.exists()
        get(f"http://127.0.0.1:{port}/api/manage/quit", {"X-Corpus-App": "1"}, b"")
        assert p.wait(30) == 0
    finally:
        if p.poll() is None:
            p.kill()
    log = (new / "logs" / "app.log").read_text("utf-8")
    assert log.startswith("old log\n") and "per-user folder moved from" in log


def test_quit_while_the_window_opens_closes_it(tmp_path, monkeypatch):
    """A Quit accepted before the window exists stops the server; the window must not stay open
    without it (the process kept running, and Windows could not remove its files)."""
    import threading
    import types

    from app import desktop
    stop, gone = threading.Event(), threading.Event()
    hook = type("Hook", (), {"__iadd__": lambda self, f: self})
    window = types.SimpleNamespace(events=types.SimpleNamespace(closing=hook(), closed=hook()), destroy=gone.set)
    closed = []

    def start(func, **kw):                        # the loop of the window, until it is closed
        func()
        closed.append(gone.wait(10))
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(settings={}, create_window=lambda *a, **k: window, start=start))
    monkeypatch.setattr(desktop, "enable_context_menu", lambda w: None)
    server_app = types.SimpleNamespace(app=types.SimpleNamespace(state=types.SimpleNamespace()))
    threading.Timer(0.2, stop.set).start()        # stop_server, called by the early Quit
    assert desktop.run_window("http://x/", tmp_path, server_app, stop.set, stop, False) == (0, True)
    assert closed == [True]
