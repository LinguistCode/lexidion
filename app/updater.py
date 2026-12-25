# SPDX-License-Identifier: GPL-3.0-or-later
"""Updating the Windows app from the app itself.

1. check(): ask GitHub for the latest published release (drafts and pre-releases are never
   offered) and compare its tag (v<major>.<minor>.<patch>) with the running version.
2. Updater.download(): download that release's installer, Lexidion-Setup-<version>.exe,
   into <config>/updates, checking its size and the SHA-256 digest that GitHub publishes for every
   release asset. A file that does not match is deleted, never run.
3. Updater.install(): check the digest again and start the installer without questions
   (/SILENT: only its progress window) once the app has closed (the desktop app starts it after
   stopping its server). The installer closes
   anything still using the program files (Restart Manager), replaces the program and, given
   /RELAUNCH=1 (installer.iss), starts the new version. The data folder and settings are outside
   the program folder and are not touched.

Only the installed Windows app (a folder with the uninstaller next to the program) installs
updates; elsewhere (source checkout, server) check() still says whether a newer version exists.
CORPUS_UPDATE_API replaces the GitHub address (tests).
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = "LinguistCode/lexidion"
# the repository's name before the app was renamed (1.3.2): asked when REPO does not exist (yet)
LEGACY_REPO = "LinguistCode/corpus-workbench"
REPOS = (REPO, LEGACY_REPO)
DOWNLOAD_PREFIXES = tuple(f"https://github.com/{r}/releases/download/" for r in REPOS)
ASSET_PREFIX = "Lexidion-Setup-"
LEGACY_ASSET_PREFIX = "CorpusWorkbench-Setup-"   # installers downloaded by versions <= 1.3.1
ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 20
RETRY_SECONDS = 15 * 60            # after a failed check
CACHE_SECONDS = 6 * 3600          # automatic checks: at most one request to GitHub per 6 hours
VERSION_RE = re.compile(r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?$")


def api_urls() -> list[str]:
    test = os.environ.get("CORPUS_UPDATE_API")
    return [test] if test else [f"https://api.github.com/repos/{r}/releases/latest" for r in REPOS]


def parse_version(s: str) -> tuple[int, int, int] | None:
    """'v1.2.0' or '1.2' -> (1, 2, 0); anything else (1.2.0-rc1, nightly) -> None."""
    m = VERSION_RE.match((s or "").strip())
    return tuple(int(g or 0) for g in m.groups()) if m else None


def asset_name(version: str) -> str:
    return f"{ASSET_PREFIX}{version}.exe"


def installed_app(root: Path = ROOT) -> bool:
    """Running from the Windows installation (Inno Setup puts unins000.exe in the program folder)."""
    return os.name == "nt" and (root / "unins000.exe").exists()


class UpdateError(ValueError):
    """Shown to the user as it is (a ValueError: the server answers 400 with this message)."""


class NotFound(UpdateError):
    pass


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "Lexidion-updater"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as ex:
        if ex.code == 404:
            raise NotFound("No release has been published yet") from None
        if ex.code in (403, 429):
            raise UpdateError("GitHub refused the request for now (too many requests); try again in an hour") from None
        raise UpdateError(f"GitHub answered {ex.code} {ex.reason}") from None
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as ex:
        reason = getattr(ex, "reason", ex)
        raise UpdateError(f"Could not reach GitHub ({reason}). Check the internet connection.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise UpdateError("GitHub's answer could not be read") from None


def check(current: str) -> dict:
    """What the latest release offers, compared with `current`."""
    urls = api_urls()
    for i, url in enumerate(urls):
        try:
            rel = _get_json(url)
            break
        except NotFound:
            if i == len(urls) - 1:
                raise
    if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
        raise UpdateError("GitHub's answer is not a published release")
    tag = str(rel.get("tag_name") or "")
    latest_t, current_t = parse_version(tag), parse_version(current)
    if latest_t is None:
        raise UpdateError(f"The latest release has an unexpected tag: {tag!r}")
    latest = ".".join(map(str, latest_t))
    out = {"current": current, "latest": latest, "newer": current_t is not None and latest_t > current_t,
           "name": rel.get("name") or f"Lexidion Lab {latest}", "notes": (rel.get("body") or "").replace("\r\n", "\n"),
           "url": rel.get("html_url") or f"https://github.com/{REPO}/releases", "published": rel.get("published_at"),
           "asset": None}
    for a in rel.get("assets") or []:
        if a.get("name") == asset_name(latest) and a.get("state", "uploaded") == "uploaded":
            digest = str(a.get("digest") or "")
            out["asset"] = {"name": a["name"], "size": int(a.get("size") or 0), "url": a.get("browser_download_url"),
                            "sha256": digest[7:].lower() if digest.startswith("sha256:") else None}
            break
    return out


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class Updater:
    """One per server: the last check, and the state of the download."""

    def __init__(self, config_dir: Path, current: str, can_install: bool):
        self.dir = config_dir / "updates"
        self.current = current
        self.can_install = can_install
        self.lock = threading.Lock()
        self.info: dict | None = None        # last successful check()
        self.checked = 0.0
        self.error: str | None = None        # last check's error
        self.dl = {"state": "idle", "done": 0, "total": 0, "error": None, "version": None}
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self.path: Path | None = None        # verified installer, once downloaded

    # ------------------------------------------------------------------ check
    def check(self, force: bool = False) -> dict:
        with self.lock:
            if force or time.time() - self.checked > (RETRY_SECONDS if self.error else CACHE_SECONDS):
                try:
                    self.info = check(self.current)
                    self.error = None
                except UpdateError as ex:
                    self.error = str(ex)
                self.checked = time.time()
                self.cleanup()
        return self.status()

    def status(self) -> dict:
        return {"current": self.current, "can_install": self.can_install, "checked": self.checked or None,
                "error": self.error, "release": self.info, "download": dict(self.dl)}

    def cleanup(self):
        """Remove installers of versions not newer than the running one (left by an earlier update)."""
        cur = parse_version(self.current)
        for p in self.dir.glob("*-Setup-*.exe*") if self.dir.is_dir() else []:
            prefix = next((x for x in (ASSET_PREFIX, LEGACY_ASSET_PREFIX) if p.name.startswith(x)), None)
            if prefix is None:
                continue
            v = parse_version(p.name.removeprefix(prefix).split(".exe")[0])
            if v is None or cur is None or v <= cur:
                try:
                    p.unlink()
                except OSError:
                    pass

    # ------------------------------------------------------------------ download
    def _target(self) -> dict:
        info = self.info
        if not self.can_install:
            raise UpdateError("Updates are installed from the app only in the Windows app")
        if not info or not info["newer"]:
            raise UpdateError("No newer version to download")
        a = info["asset"]
        if not a:
            raise UpdateError(f"The installer of version {info['latest']} is not on GitHub yet; try again in an hour")
        if not a["sha256"]:
            raise UpdateError("GitHub gives no checksum for this installer, so it cannot be verified")
        if not str(a["url"]).startswith(DOWNLOAD_PREFIXES) and not os.environ.get("CORPUS_UPDATE_API"):
            raise UpdateError(f"Unexpected download address: {a['url']}")
        return a

    def download(self):
        with self.lock:
            if self.dl["state"] == "downloading":
                return self.status()
            a = self._target()
            version = self.info["latest"]
            done = self.dir / a["name"]
            if self.path == done and done.exists():
                return self.status()
            self._cancel.clear()
            self.path = None
            self.dl = {"state": "downloading", "done": 0, "total": a["size"], "error": None, "version": version}
            self._thread = threading.Thread(target=self._download, args=(a, done), name="update-download", daemon=True)
            self._thread.start()
        return self.status()

    def _download(self, a: dict, done: Path):
        part = done.with_name(done.name + ".part")
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            h = hashlib.sha256()
            req = urllib.request.Request(a["url"], headers={"User-Agent": "Lexidion-updater"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r, open(part, "wb") as f:
                while True:
                    if self._cancel.is_set():
                        raise UpdateError("Download cancelled")
                    block = r.read(1 << 18)
                    if not block:
                        break
                    f.write(block)
                    h.update(block)
                    self.dl["done"] += len(block)
            if a["size"] and self.dl["done"] != a["size"]:
                raise UpdateError(f"Incomplete download ({self.dl['done']:,} of {a['size']:,} bytes); try again")
            if h.hexdigest() != a["sha256"]:
                raise UpdateError("The downloaded installer does not match GitHub's checksum; it was deleted")
            os.replace(part, done)
            with self.lock:
                self.path = done
                self.dl["state"] = "ready"
        except Exception as ex:  # noqa: BLE001 - any failure is shown to the user
            msg = str(ex) if isinstance(ex, UpdateError) else f"Download failed: {getattr(ex, 'reason', ex)}"
            with self.lock:
                self.dl.update(state="cancelled" if self._cancel.is_set() else "error", error=msg)
            try:
                part.unlink()
            except OSError:
                pass

    def cancel(self):
        self._cancel.set()
        t = self._thread
        if t is not None:
            t.join(TIMEOUT + 5)
        return self.status()

    # ------------------------------------------------------------------ install
    def command(self, log_path: Path) -> list[str]:
        """The installer's command line: no questions, progress window only, close what uses the
        program files, reuse the folder, language and options of the installed version, restart the app."""
        return [str(self.path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/CLOSEAPPLICATIONS",
                "/RELAUNCH=1", f"/LOG={log_path}"]

    def install(self, log_path: Path, popen=None, at_exit: list | None = None) -> list[str]:
        """Check the downloaded installer again and start it, detached from this process (which
        the caller then stops). With `at_exit` (the desktop app's list of things to do once its
        server has stopped), the start is appended there instead: the installer then never finds
        the app still running."""
        with self.lock:
            if self.dl["state"] != "ready" or self.path is None or not self.path.exists():
                raise UpdateError("Download the update first")
            a = self._target()
            if sha256(self.path) != a["sha256"]:
                self.path.unlink(missing_ok=True)
                self.path = None
                self.dl.update(state="error", error="The downloaded installer has changed since it was checked; download it again")
                raise UpdateError(self.dl["error"])
            cmd = self.command(log_path)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            if at_exit is not None:
                at_exit.append(lambda: launch(cmd, self.dir, popen))
            else:
                launch(cmd, self.dir, popen)
            self.dl["state"] = "installing"
            return cmd


def launch(cmd: list[str], cwd: Path, popen=None):
    """Start the installer detached from this process: it outlives the app."""
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        (popen or subprocess.Popen)(cmd, creationflags=flags, close_fds=True, cwd=str(cwd),
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as ex:
        raise UpdateError(f"The installer could not be started: {ex}") from None
