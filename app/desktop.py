# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop app: start the server on this computer and show the interface in its own window.

Started by the Windows Start-menu shortcut (`pythonw.exe -E -s -X utf8 Lexidion.pyw`), or with
`python -m app.desktop` from a source checkout. Nothing is typed at any point:

- data (corpora, subcorpora, lexicons, coding projects) lives in a per-user folder,
  %LOCALAPPDATA%\\Lexidion\\data on Windows, changeable on the Corpora page (moved there from
  %LOCALAPPDATA%\\CorpusWorkbench, the folder of versions <= 1.3.1, on the first start);
- on the first start the demo corpus shipped with the app is copied there;
- the server listens on 127.0.0.1 only, on a fixed port when it is free (the window's saved
  preferences are tied to it), with corpus management (CORPUS_JOBS) on;
- the window uses the system's web view (WebView2 on Windows 10/11, through pywebview); closing it
  stops the server and any running task. Without a usable web view, the default browser opens the
  app instead and the Quit button on the Corpora page stops it.

Options (for tests and troubleshooting): --browser, --server-only, --self-test, --port, --data.
Log: <config folder>/logs/app.log.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import socket
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

from app.jsonfile import read_json

APP_NAME = "Lexidion Lab"
APP_ID = "LinguistCode.Lexidion"          # Windows AppUserModelID (taskbar grouping, icon)
DEFAULT_PORT = 38765
ROOT = Path(__file__).resolve().parent.parent     # install folder (Windows app) or checkout
DEMO = ROOT / "demo"                              # demo/corpora/<id>, copied on first start
ICON = ROOT / "packaging" / "windows" / "lexidion.ico"
log = logging.getLogger("desktop")


CONFIG_NAME = "Lexidion"
LEGACY_CONFIG_NAME = "CorpusWorkbench"            # per-user folder of versions <= 1.3.1 (before the rename)


def config_base() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def config_dir() -> Path:
    base = config_base()
    new, old = base / CONFIG_NAME, base / LEGACY_CONFIG_NAME
    if not new.exists() and old.is_dir():
        return old                                # not moved (migrate_config failed): keep using it
    return new


def _inside(path: str, folder: Path) -> bool:
    p, f = os.path.normcase(os.path.normpath(path)), os.path.normcase(os.path.normpath(str(folder)))
    return p == f or p.startswith(f.rstrip(os.sep) + os.sep)


def migrate_config(base: Path | None = None) -> Path | None:
    """Move the per-user folder of versions <= 1.3.1 (<base>/CorpusWorkbench) to <base>/Lexidion,
    once: data, settings, logs, tools, the window's profile. Settings that hold a path inside the
    old folder (the data folder, TreeTagger, unitok) are rewritten; a data folder chosen elsewhere is
    left as it is. Returns the new folder when it moved; None when there was nothing to move, or
    when the move failed (a file in use): config_dir() then keeps using the old folder."""
    base = base or config_base()
    new, old = base / CONFIG_NAME, base / LEGACY_CONFIG_NAME
    if new.exists() or not old.is_dir():
        return None
    try:
        os.rename(old, new)                       # same volume: all or nothing
    except OSError:
        return None
    s = read_settings(new)
    changes = {k: str(new) + os.path.normpath(v)[len(os.path.normpath(str(old))):]
               for k, v in s.items() if isinstance(v, str) and v and _inside(v, old)}
    if changes:
        write_settings(new, changes)
    return new


def read_settings(cfg: Path) -> dict:
    try:
        return read_json(cfg / "settings.json")[0] or {}
    except OSError:
        return {}


def write_settings(cfg: Path, changes: dict):
    s = {**(read_json(cfg / "settings.json")[0] or {}), **changes}     # OSError: do not write over it
    cfg.mkdir(parents=True, exist_ok=True)
    tmp = cfg / "settings.tmp"
    tmp.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, cfg / "settings.json")


def setup_logging(cfg: Path):
    """pythonw.exe has no console: sys.stdout and sys.stderr are None. Send everything (the
    server's messages, uncaught errors) to a log file instead."""
    logs = cfg / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / "app.log"
    if path.exists() and path.stat().st_size > 5_000_000:
        os.replace(path, logs / "app.old.log")
    f = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - open for the whole run
    if sys.stdout is None:
        sys.stdout = f
    if sys.stderr is None:
        sys.stderr = f
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(f)], force=True)
    log.info("---- %s starting (Python %s, %s)", APP_NAME, sys.version.split()[0], sys.executable)
    return path


def message_box(text: str, title: str = APP_NAME, error: bool = False):
    """A message the user sees even when there is no window (pythonw)."""
    log.info("message: %s", text)
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10 if error else 0x40)
    else:
        print(text, file=sys.__stderr__ or sys.stderr)


def copy_demo(cfg: Path, data: Path) -> list[str]:
    """Copy the bundled demo corpus into the data folder, once (a deleted demo does not return)."""
    if read_settings(cfg).get("demo_copied") or not (DEMO / "corpora").is_dir():
        return []
    copied = []
    for src in sorted((DEMO / "corpora").iterdir()):
        dst = data / "corpora" / src.name
        if src.is_dir() and not dst.exists():
            try:
                shutil.copytree(src, dst)
            except OSError:
                shutil.rmtree(dst, ignore_errors=True)     # not half a corpus
                raise
            copied.append(src.name)
    write_settings(cfg, {"demo_copied": True})
    return copied


def port_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def running_instance(port: int, data: Path) -> bool:
    """Is this app (same data folder) already serving on `port`?"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/manage", timeout=2) as r:
            st = json.loads(r.read().decode("utf-8"))
        return bool(st.get("desktop")) and Path(st.get("data_dir", "")) == data
    except (OSError, ValueError):
        return False


class Bridge:
    """Functions the page can call (window.pywebview.api): native file and folder dialogs.
    Attributes starting with _ are not exposed to the page."""

    FILE_TYPES = {
        "vertical": ("Vertical files (*.vert;*.vrt;*.vertical;*.txt;*.tsv)", "All files (*.*)"),
        "vertical-file": ("Vertical files (*.vert;*.vrt;*.vertical;*.txt;*.tsv)", "All files (*.*)"),
        "csv": ("CSV files (*.csv;*.tsv;*.txt)", "All files (*.*)"),
        "archive": ("Corpus archives (*.zip)", "All files (*.*)"),
    }

    def __init__(self):
        self._window = None

    def pick(self, kind: str, current: str = ""):
        import webview
        start = ""
        if current:
            p = Path(current)
            start = str(p if p.is_dir() else p.parent) if (p.exists() or p.parent.exists()) else ""
        if kind == "folder":
            res = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=start)
        else:
            res = self._window.create_file_dialog(webview.FileDialog.OPEN, directory=start,
                                                  file_types=self.FILE_TYPES.get(kind, ("All files (*.*)",)))
        if not res:
            return None
        return res[0] if isinstance(res, (list, tuple)) else res


def enable_context_menu(window):
    """pywebview turns WebView2's right-click menu off outside debug mode; linguists copy lines
    from concordances, so turn it back on (best effort: pywebview internals)."""
    if os.name != "nt":
        return
    try:
        from System import Func, Type  # pythonnet, loaded by pywebview

        form = window.native

        def _on():
            form.browser.webview.CoreWebView2.Settings.AreDefaultContextMenusEnabled = True

        form.Invoke(Func[Type](_on))
    except Exception:  # noqa: BLE001
        log.warning("could not enable the context menu:\n%s", traceback.format_exc())


def main(argv=None):
    p = argparse.ArgumentParser(description=f"Start {APP_NAME}.")
    p.add_argument("--browser", action="store_true", help="open in the default browser instead of a window")
    p.add_argument("--server-only", action="store_true", help="no window, no browser: serve until stopped")
    p.add_argument("--self-test", action="store_true",
                   help="open the window, check that the interface loads, close it; exit code 0 if it did")
    p.add_argument("--port", type=int, help=f"port (default: {DEFAULT_PORT}, or a free one)")
    p.add_argument("--data", type=Path, help="data folder (default: from settings, else <config>/data)")
    p.add_argument("--config", type=Path, help="configuration folder (default: per-user app data)")
    a = p.parse_args(argv)

    moved = None if a.config else migrate_config()
    cfg = a.config or config_dir()
    cfg.mkdir(parents=True, exist_ok=True)
    logfile = setup_logging(cfg)
    if moved:
        log.info("per-user folder moved from %s to %s (app renamed)", moved.parent / LEGACY_CONFIG_NAME, moved)
    elif not a.config and cfg.name == LEGACY_CONFIG_NAME:
        log.warning("could not move %s to %s (a file in use?): still using it", cfg, cfg.parent / CONFIG_NAME)
    settings = read_settings(cfg)
    data = (a.data or Path(settings.get("data_dir") or cfg / "data")).resolve()
    try:
        data.mkdir(parents=True, exist_ok=True)
    except OSError as ex:
        # the setting is kept: the drive (cloud, network, USB) may only be missing for now
        message_box(f"The data folder {data} cannot be opened ({ex}).\n\nUsing {cfg / 'data'} this time. "
                    f"If the folder is on a cloud, network or removable drive, connect it and restart {APP_NAME}.",
                    error=True)
        data = (cfg / "data").resolve()
        data.mkdir(parents=True, exist_ok=True)

    port = a.port or int(settings.get("port") or DEFAULT_PORT)
    if not a.self_test and running_instance(port, data):
        # already running (perhaps in a browser tab the user closed): show it rather than refuse
        log.info("already running on port %s", port)
        if not a.server_only:
            import webbrowser
            webbrowser.open(f"http://127.0.0.1:{port}/")
        return 0
    if not port_free(port):
        port = free_port()
    try:
        copied = copy_demo(cfg, data)
        if copied:
            log.info("demo corpus copied: %s", ", ".join(copied))
    except OSError:                       # tried again at the next start
        log.error("demo corpus not copied:\n%s", traceback.format_exc())

    os.environ.update(CORPUS_DATA=str(data), CORPUS_CONFIG=str(cfg), CORPUS_JOBS="1", CORPUS_DESKTOP="1")
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass
    import uvicorn

    from app import main as server_app

    server_app.app.state.at_exit = at_exit = []       # e.g. start an update's installer (app/updater.py)
    server = uvicorn.Server(uvicorn.Config(server_app.app, host="127.0.0.1", port=port, log_config=None,
                                           log_level="info", access_log=False))
    stop = threading.Event()

    def stop_server():
        jobs = server_app.manage_router.jobs
        if jobs is not None:
            jobs.shutdown()
        server.should_exit = True
        stop.set()

    # before the server answers: a Quit sent as soon as it does must not be refused (the window,
    # once shown, replaces this with closing itself)
    server_app.app.state.shutdown = stop_server
    th = threading.Thread(target=server.run, name="server", daemon=True)
    th.start()
    t0 = time.time()
    while not server.started:
        if not th.is_alive():
            message_box(f"{APP_NAME} could not start its server on port {port}.\n\nSee {logfile}", error=True)
            return 1
        if time.time() - t0 > 60:
            message_box(f"{APP_NAME} did not start in time.\n\nSee {logfile}", error=True)
            return 1
        time.sleep(0.05)
    # a new address for each version: the window never shows a page cached by an earlier version
    url = f"http://127.0.0.1:{port}/?v={server_app.__version__}"
    log.info("serving %s (data: %s)", url, data)

    if a.server_only:
        print(f"Serving on {url}", flush=True)
        try:
            while th.is_alive() and not stop.is_set():
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass
        stop_server()
        th.join(15)
        log.info("stopped")
        return run_at_exit(at_exit)

    code = 0
    shown = stop.is_set()                 # quit before the window opened: open nothing
    if not a.browser and not shown:
        try:
            code, shown = run_window(url, cfg, server_app, stop_server, stop, a.self_test)
        except Exception:  # noqa: BLE001 - no usable web view: fall back to the browser
            log.error("window failed, falling back to the browser:\n%s", traceback.format_exc())
            if a.self_test:
                stop_server()
                th.join(15)
                return 2
    if not shown and not a.self_test:
        import webbrowser
        server_app.app.state.shutdown = stop_server
        webbrowser.open(url + "#corpora" if not any((data / "corpora").glob("*/index/meta.json")) else url)
        while th.is_alive() and not stop.is_set():
            time.sleep(0.2)
    stop_server()
    th.join(15)
    log.info("stopped")
    return run_at_exit(at_exit) or code


def run_at_exit(funcs) -> int:
    """After the server has stopped: start an update's installer, if one was asked for."""
    for f in funcs:
        try:
            f()
            log.info("started at exit: %s", f)
        except Exception as ex:  # noqa: BLE001
            log.error("at exit:\n%s", traceback.format_exc())
            message_box(f"The update could not be started: {ex}\n\nDownload the installer from "
                        "https://github.com/LinguistCode/corpus-workbench/releases instead.", error=True)
            return 1
    return 0


def run_window(url: str, cfg: Path, server_app, stop_server, stop, self_test: bool):
    """Show the app in a pywebview window until it is closed. Returns (exit code, shown).
    stop: set when the server is told to stop."""
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True                 # CSV exports: a Save dialog
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True  # links to TreeTagger etc.
    bridge = Bridge()
    window = webview.create_window(APP_NAME, url, js_api=bridge, width=1380, height=900, min_size=(900, 600),
                                   text_select=True, zoomable=True, background_color="#f9f9f9")
    bridge._window = window
    result = {"code": 0, "shown": False}

    def closing():
        jobs = server_app.manage_router.jobs
        if jobs is not None and any(j.status in ("queued", "running") for j in jobs.jobs.values()) and not self_test:
            ok = window.create_confirmation_dialog(
                APP_NAME, "A task is still running (building or importing a corpus). Quit anyway and cancel it?")
            if not ok:
                return False
        return True

    def closed():
        stop_server()

    window.events.closing += closing
    window.events.closed += closed
    server_app.app.state.shutdown = window.destroy

    def on_start():
        result["shown"] = True
        # a Quit received while the window was being opened has stopped the server only: close the
        # window too, or it would stay open on a dead server (nothing to do once it is closed)
        threading.Thread(target=lambda: (stop.wait(), window.destroy()), name="quit", daemon=True).start()
        enable_context_menu(window)
        if self_test:
            result["code"] = check_window(window)
            window.destroy()

    webview.start(on_start, private_mode=False, storage_path=str(cfg / "webview"),
                  icon=str(ICON) if ICON.exists() else None)
    return result["code"], result["shown"]


# State read by --self-test in the window (also run in a browser by tests/test_ui.py).
# S is a top-level const of app.js: in the global scope but not a property of window.
SELF_TEST_JS = (
    "JSON.stringify({page: (document.querySelector('.page.on') || {}).id || null, "
    "corpora: (typeof S !== 'undefined' && S.corpora) ? S.corpora.length : -1, "
    "fonts: document.fonts.status, manrope: document.fonts.check('16px Manrope'), "
    "bridge: !!(window.pywebview && window.pywebview.api && window.pywebview.api.pick)})")


def check_window(window, timeout: float = 90) -> int:
    """--self-test: the interface loaded in the window, ran its start-up code and reached the
    server (the corpus list or the Corpora page is shown), with the fonts served locally."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            state = window.evaluate_js(SELF_TEST_JS)
            st = json.loads(state) if state else {}
            log.info("self-test: %s", st)
            if st.get("page") and st.get("corpora", -1) >= 0 and st.get("fonts") == "loaded" and st.get("bridge"):
                print(f"SELF-TEST OK {state}", flush=True)
                return 0
        except Exception:  # noqa: BLE001
            log.info("self-test: page not ready:\n%s", traceback.format_exc())
        time.sleep(1)
    print("SELF-TEST FAILED", flush=True)
    return 3


def run(argv=None) -> int:
    try:
        return main(argv)
    except Exception:  # noqa: BLE001 - last resort: tell the user where the details are
        logging.getLogger("desktop").error("fatal:\n%s", traceback.format_exc())
        message_box(f"{APP_NAME} stopped because of an error.\n\nDetails: {config_dir() / 'logs' / 'app.log'}",
                    error=True)
        return 1


if __name__ == "__main__":
    sys.exit(run())
