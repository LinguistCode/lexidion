# SPDX-License-Identifier: GPL-3.0-or-later
"""Corpus management from the interface: create or import corpora, add the inverted index,
compare two annotations, rename and delete corpora, and the settings these need (TreeTagger and
unitok folders). This is what the command-line scripts do, for users who never open a terminal.

Long tasks run as *jobs*: the same scripts (build_corpus.py, import_vertical.py,
`python -m app.invindex`, compare_indexes.py) started as child processes, one at a time, whose
output is shown in the interface. A child process keeps spaCy's memory out of the server, can be
cancelled, and cannot take the server down if it fails.

An index is written to `<corpus>/index.partial` and only replaces `<corpus>/index` once the job
has succeeded, so a failed or cancelled rebuild leaves the previous index untouched.

The endpoints that start processes or change files are off unless CORPUS_JOBS=1 (set by the
desktop app); a NAS deployment keeps its read-only behaviour. They also require the header
`X-Corpus-App: 1`, which a cross-site form or image request cannot send.
"""
from __future__ import annotations

import collections
import importlib.util
import itertools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from .jsonfile import read_json
from .relocate import find_misplaced, move_item

ROOT = Path(__file__).resolve().parent.parent          # folder holding build_corpus.py etc.
if str(ROOT) not in sys.path:                           # build_corpus and annotation, for inspect
    sys.path.append(str(ROOT))
SPACY_MODELS = {"en": "en_core_web_sm", "fr": "fr_core_news_sm"}
TEXT_LANGS = {"en": "English", "fr": "French"}
VERT_SUFFIXES = {".vert", ".vrt", ".vertical", ".txt", ".tsv"}
PARTIAL = "index.partial"
ARCHIVE_EXTRAS = "_corpus"             # an archive's schema, subcorpora... while it is imported
TRASH = ".trash"                                        # deleted corpora, in the data folder
LOG_LINES = 4000
WINDOWS = os.name == "nt"


def slugify(name: str) -> str:
    """Same rule as build_corpus.py and import_vertical.py."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s or "corpus"


def python_exe() -> str:
    """The interpreter for child processes: python.exe rather than pythonw.exe (the windowless
    interpreter that starts the desktop app has no standard output to read)."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").is_file():
        return str(exe.with_name("python.exe"))
    return str(exe)


def python_cmd() -> list[str]:
    """Interpreter and options for child processes: those of this process that keep it apart from
    other Python installations (-E: ignore PYTHON* variables, -s: no user site-packages; the
    Windows app starts with both), and UTF-8 mode (-X utf8) whatever the Windows code page."""
    flags = (["-E"] if sys.flags.ignore_environment else []) + (["-s"] if sys.flags.no_user_site else [])
    return [python_exe(), *flags, "-X", "utf8", "-u"]


def auto_processes() -> int:
    """spaCy worker processes when the setting is 0 (auto): half the logical CPUs, 1 to 4.
    Each worker loads its own copy of the model (about 0.3–0.5 GB of RAM for the small models)."""
    return max(1, min(4, (os.cpu_count() or 2) // 2))


# ---------------------------------------------------------------------------------- settings
class Settings:
    """settings.json in the configuration folder (CORPUS_CONFIG; by default the data folder)."""
    DEFAULTS = {"treetagger": "", "unitok": "", "n_process": 0, "data_dir": "", "check_updates": True}

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()

    def load(self) -> dict:
        try:
            raw = read_json(self.path)[0]
        except OSError:                          # the drive cannot read it now
            raw = None
        return {**self.DEFAULTS, **(raw or {})}         # other keys (port, demo_copied) belong to the desktop app

    def update(self, changes: dict) -> dict:
        with self.lock:
            try:
                cur = read_json(self.path)[0]
            except OSError as ex:                # what cannot be read must not be written over
                raise ValueError(f"The settings cannot be read at the moment, so nothing was changed "
                                 f"({self.path}: {ex})") from None
            cur = {**self.DEFAULTS, **(cur or {}), **changes}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(cur, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
            return cur


def check_treetagger(folder: str) -> dict:
    """Which languages the TreeTagger folder can tag, or why it cannot be used."""
    if not folder:
        return {"ok": False, "languages": [], "message": "Not set"}
    from annotation.treetagger import find_treetagger
    root = Path(folder)
    if not root.is_dir():
        return {"ok": False, "languages": [], "message": f"Folder not found: {folder}"}
    langs, msgs = [], []
    for lang in TEXT_LANGS:
        try:
            find_treetagger(root, lang)
            langs.append(lang)
        except SystemExit as ex:
            msgs.append(str(ex))
    if langs:
        return {"ok": True, "languages": langs,
                "message": "Ready for " + " and ".join(TEXT_LANGS[x] for x in langs)}
    return {"ok": False, "languages": [], "message": msgs[0] if msgs else "Not usable"}


def check_unitok(folder: str) -> dict:
    if not folder:
        return {"ok": False, "message": "Not set"}
    root = Path(folder)
    if not (root / "unitok.py").is_file():
        return {"ok": False, "message": f"unitok.py not found in {folder}"}
    cfgs = [lang for lang in TEXT_LANGS if (root / "configs" / {"en": "english.py", "fr": "french.py"}[lang]).is_file()]
    if not cfgs:
        return {"ok": False, "message": f"No configs/english.py or configs/french.py in {folder}"}
    return {"ok": True, "message": "Ready for " + " and ".join(TEXT_LANGS[x] for x in cfgs)}


def installed_models() -> dict:
    out = {"spacy": importlib.util.find_spec("spacy") is not None}
    for lang, model in SPACY_MODELS.items():
        out[lang] = out["spacy"] and importlib.util.find_spec(model) is not None
    from annotation.usas import model_status
    out["usas"] = {lang: ok for lang, (ok, _) in model_status().items()}
    return out


# ---------------------------------------------------------------------------------- jobs
PROGRESS_RES = [
    re.compile(r"^\s*(\d+)/(\d+) docs\b"),       # build_corpus.py
    re.compile(r"^PROGRESS (\d+)/(\d+)"),          # generic
    re.compile(r"^\s*([\d,]+)/([\d,]+) tokens\b"),  # annotation/usas.py
]


@dataclass
class Job:
    id: str
    kind: str
    title: str
    cmd: list[str]
    corpus: str | None = None              # corpus id the job writes (build, import, invindex)
    partial: Path | None = None            # index.partial to promote on success
    source: str | None = None              # corpus id the job reads (reannotate): not deletable meanwhile
    after: Callable[["Job"], None] | None = None   # run after a successful job (and promotion)
    result: dict | None = None             # set by `after`, shown in the interface
    status: str = "queued"                 # queued | running | done | failed | cancelled
    log: collections.deque = field(default_factory=lambda: collections.deque(maxlen=LOG_LINES))
    n_lines: int = 0                       # lines received in all (log keeps the last LOG_LINES)
    progress: float | None = None
    stage: str = ""
    error: str = ""
    created: float = field(default_factory=time.time)
    started: float | None = None
    ended: float | None = None
    returncode: int | None = None
    proc: subprocess.Popen | None = None
    cancel_requested: bool = False

    def summary(self) -> dict:
        now = time.time()
        return {"id": self.id, "kind": self.kind, "title": self.title, "corpus": self.corpus,
                "status": self.status, "progress": self.progress, "stage": self.stage, "error": self.error,
                "created": self.created, "started": self.started, "ended": self.ended,
                "elapsed": round(((self.ended or now) - self.started), 1) if self.started else None,
                "n_lines": self.n_lines, "source": self.source, "result": self.result}


class JobManager:
    """Runs jobs one after the other in a worker thread."""

    def __init__(self, data_dir: Path, on_corpus_changed: Callable[[str], None]):
        self.data_dir = data_dir
        self.on_corpus_changed = on_corpus_changed
        self.jobs: dict[str, Job] = {}
        self.queue: collections.deque[Job] = collections.deque()
        self.cv = threading.Condition()
        self.counter = itertools.count(1)
        self.worker: threading.Thread | None = None
        self.closed = False
        # in the background: a folder on a cloud or network drive can block for minutes
        self.cleanup = threading.Thread(target=self.cleanup_leftovers, name="cleanup", daemon=True)
        self.cleanup.start()

    # -- housekeeping
    def corpora_dir(self) -> Path:
        return self.data_dir / "corpora"

    def cleanup_leftovers(self):
        """Remove index.partial / index.old-* folders and deleted corpora left by a crash or a
        locked file."""
        shutil.rmtree(self.data_dir / TRASH, ignore_errors=True)
        try:
            dirs = [d for d in self.corpora_dir().iterdir() if d.is_dir()]
        except OSError:                 # no corpora yet, or a drive that does not answer
            return
        for d in dirs:
            try:
                for sub in d.iterdir():
                    if sub.is_dir() and (sub.name == PARTIAL or sub.name.startswith("index.old-")):
                        shutil.rmtree(sub, ignore_errors=True)
                if not any(d.iterdir()):
                    d.rmdir()
            except OSError as ex:       # unreadable: leave it alone, the Corpora page reports it
                print(f"WARNING: leftovers not cleaned in {d}: {ex}", flush=True)

    def clear_partial(self, partial: Path):
        """Before a new job writes in `partial`: remove what an earlier one left there, once the
        start-up cleaning, which would remove the new files too, is over."""
        self.cleanup.join(10)
        if self.cleanup.is_alive():
            raise HTTPException(503, "The app is still checking the data folder, whose drive answers slowly. "
                                     "Try again in a few minutes.")
        if partial.exists():
            shutil.rmtree(partial)

    # -- API
    def submit(self, kind: str, title: str, cmd: list[str], corpus: str | None = None,
               partial: Path | None = None, source: str | None = None,
               after: Callable[[Job], None] | None = None) -> Job:
        with self.cv:
            if self.closed:
                raise HTTPException(503, "The app is shutting down")
            busy = {j.corpus for j in self.jobs.values() if j.status in ("queued", "running") and j.corpus}
            if corpus and corpus in busy:
                raise HTTPException(409, f"A job for corpus '{corpus}' is already queued or running")
            job = Job(id=str(next(self.counter)), kind=kind, title=title, cmd=cmd, corpus=corpus, partial=partial,
                      source=source, after=after)
            self.jobs[job.id] = job
            self.queue.append(job)
            if self.worker is None or not self.worker.is_alive():
                self.worker = threading.Thread(target=self._run_all, name="corpus-jobs", daemon=True)
                self.worker.start()
            self.cv.notify_all()
            return job

    def get(self, jid: str) -> Job:
        job = self.jobs.get(jid)
        if job is None:
            raise HTTPException(404, f"Unknown job {jid}")
        return job

    def busy_corpora(self) -> set[str]:
        """Corpora that a queued or running job writes or reads."""
        active = [j for j in self.jobs.values() if j.status in ("queued", "running")]
        return {c for j in active for c in (j.corpus, j.source) if c}

    def cancel(self, jid: str) -> Job:
        job = self.get(jid)
        with self.cv:
            if job.status == "queued":
                self.queue.remove(job)
                job.status, job.ended = "cancelled", time.time()
                return job
            if job.status == "running":
                job.cancel_requested = True
                proc = job.proc
            else:
                return job
        if proc is not None:
            kill_tree(proc)
        return job

    def shutdown(self, timeout: float = 10):
        """Cancel everything (the desktop app calls this when its window closes)."""
        with self.cv:
            self.closed = True
            for job in list(self.queue):
                job.status, job.ended = "cancelled", time.time()
            self.queue.clear()
            running = [j for j in self.jobs.values() if j.status == "running"]
            self.cv.notify_all()
        for job in running:
            job.cancel_requested = True
            if job.proc is not None:
                kill_tree(job.proc)
        if self.worker is not None:
            self.worker.join(timeout)

    # -- worker
    def _run_all(self):
        while True:
            with self.cv:
                while not self.queue and not self.closed:
                    if not self.cv.wait(timeout=60):
                        if not self.queue:          # idle for a minute: let the thread end
                            self.worker = None
                            return
                if self.closed:
                    self.worker = None
                    return
                job = self.queue.popleft()
                job.status, job.started = "running", time.time()
            try:
                self._run(job)
            except Exception as ex:  # noqa: BLE001 - a job must never kill the worker
                job.status, job.error = "failed", f"{type(ex).__name__}: {ex}"
            finally:
                job.ended = time.time()
                job.proc = None
                if job.partial is not None and job.partial.exists():
                    shutil.rmtree(job.partial, ignore_errors=True)
                if job.partial is not None:
                    parent = job.partial.parent
                    try:
                        if parent.is_dir() and not any(parent.iterdir()):
                            parent.rmdir()         # new corpus that failed: leave nothing behind
                    except OSError:
                        pass

    def _run(self, job: Job):
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        kw = {}
        if WINDOWS:
            kw["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kw["start_new_session"] = True
        job.log.append("$ " + " ".join(_quote(c) for c in job.cmd))
        with self.cv:
            if job.cancel_requested:
                job.status = "cancelled"
                return
            job.proc = subprocess.Popen(job.cmd, cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        encoding="utf-8", errors="replace", bufsize=1, **kw)
        for line in job.proc.stdout:
            self._line(job, line.rstrip("\r\n"))
        job.returncode = job.proc.wait()
        job.proc.stdout.close()
        if job.cancel_requested:
            job.status = "cancelled"
            job.stage = "Cancelled"
            return
        if job.returncode != 0:
            job.status = "failed"
            job.error = error_message(list(job.log), job.returncode)
            return
        if job.partial is not None:
            self._promote(job)
        if job.after is not None:
            job.after(job)
        if job.corpus:
            self.on_corpus_changed(job.corpus)
        job.status, job.progress, job.stage = "done", 1.0, "Done"

    def _line(self, job: Job, line: str):
        job.log.append(line)
        job.n_lines += 1
        for rx in PROGRESS_RES:
            m = rx.match(line)
            if m and int(m.group(2).replace(",", "")):
                job.progress = min(1.0, int(m.group(1).replace(",", "")) / int(m.group(2).replace(",", "")))
                return
        s = line.strip()
        if s and not line.startswith(" ") and not s.startswith(("warning", "$")):
            job.stage = s[:200]

    def _promote(self, job: Job):
        """index.partial -> index, keeping the old index until the swap has succeeded."""
        part = job.partial
        if not (part / "meta.json").exists():
            raise RuntimeError("The job finished but wrote no index")
        target = part.parent / "index"
        old = None
        if target.exists():
            old = part.parent / f"index.old-{int(time.time() * 1000)}"
            _retry(lambda: os.replace(target, old))
        _retry(lambda: os.replace(part, target))
        self.on_corpus_changed(job.corpus)       # unload before deleting the old files
        if old is not None:
            shutil.rmtree(old, ignore_errors=True)   # leftovers are removed at the next start


def _retry(fn, tries: int = 20, wait: float = 0.25):
    """Windows refuses to rename a folder while another process (an antivirus scan, the search
    indexer) has a file in it open; such locks are brief, so retry for a few seconds."""
    for k in range(tries):
        try:
            return fn()
        except PermissionError:
            if k == tries - 1:
                raise
            time.sleep(wait)


def _quote(s: str) -> str:
    return f'"{s}"' if (" " in s or not s) else s


def kill_tree(proc: subprocess.Popen):
    """Stop a job and the processes it started (spaCy workers, unitok, TreeTagger)."""
    if proc.poll() is not None:
        return
    try:
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        proc.kill()


def error_message(lines: list[str], code: int) -> str:
    """The message to show for a failed job: the exception line of a traceback, else the last
    non-empty line (sys.exit messages), else the exit code."""
    lines = [ln for ln in lines if ln.strip() and not ln.startswith("$ ")]
    if any(ln.startswith("Traceback") for ln in lines):
        for ln in reversed(lines):
            if not ln.startswith(" ") and re.match(r"^[\w.]+(Error|Exception|Exit|Interrupt)\b", ln):
                return ln.strip()
    if lines:
        return lines[-1].strip()
    return f"The process stopped with exit code {code}"


# ---------------------------------------------------------------------------------- tool installer
ARCHIVE_SUFFIXES = (".zip", ".tar.gz", ".tgz", ".tar")


def _extract(archive: Path, dest: Path):
    """Unpack a zip or tar archive into dest, refusing members that would land outside it."""
    import tarfile
    import zipfile
    dest = dest.resolve()
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for m in z.infolist():
                target = (dest / m.filename).resolve()
                if dest not in target.parents and target != dest:
                    raise ValueError(f"{archive.name}: unsafe path {m.filename!r} in the archive")
            z.extractall(dest)
        return
    try:
        with tarfile.open(archive) as t:
            t.extractall(dest, filter="data")    # refuses absolute paths, .., links outside dest
    except tarfile.TarError as ex:
        raise ValueError(f"{archive.name} is not a zip or tar archive ({ex})") from None


def _find_root(base: Path, test) -> Path | None:
    for d in [base, *sorted((p for p in base.rglob("*") if p.is_dir()), key=lambda p: len(p.parts))]:
        if test(d):
            return d
    return None


def _is_treetagger(d: Path) -> bool:
    return (d / "bin" / "tree-tagger.exe").is_file() or (d / "bin" / "tree-tagger").is_file()


def _is_unitok(d: Path) -> bool:
    return (d / "unitok.py").is_file()


def install_tools(files: list[tuple[str, bytes]], tools_dir: Path, settings: "Settings") -> list[str]:
    """Set up TreeTagger and unitok from the files as downloaded: the TreeTagger package (zip or
    tar.gz), parameter files (english.par.gz, french.par.gz, or already unpacked .par) and the
    unitok archive (unitok-4.0.tar.gz). Packages are unpacked into tools_dir and the settings point
    to them; parameter files go into TreeTagger's lib/ folder. Returns one message per file."""
    import gzip
    import tempfile
    tools_dir.mkdir(parents=True, exist_ok=True)
    msgs = []
    # packages first, so that parameter files sent together land in the new TreeTagger folder
    order = sorted(files, key=lambda f: f[0].lower().endswith((".par", ".par.gz")))
    for name, data in order:
        low = name.lower()
        if low.endswith((".par", ".par.gz")):
            cur = settings.load()["treetagger"]
            if not cur or not Path(cur).is_dir():
                raise ValueError(f"{name}: add the TreeTagger package first (or with it)")
            lib = Path(cur) / "lib"
            lib.mkdir(exist_ok=True)
            out = lib / Path(name).name.removesuffix(".gz").removesuffix(".GZ")
            try:
                payload = gzip.decompress(data) if low.endswith(".gz") else data
            except (OSError, EOFError) as ex:
                raise ValueError(f"{name} could not be decompressed ({ex})") from None
            out.write_bytes(payload)
            msgs.append(f"{name}: parameter file installed as {out}")
            continue
        if not low.endswith(ARCHIVE_SUFFIXES):
            raise ValueError(f"{name}: expected the TreeTagger package (.zip or .tar.gz), a parameter file "
                             "(.par.gz) or the unitok archive (.tar.gz)")
        with tempfile.TemporaryDirectory(dir=tools_dir, prefix=".unpack-") as tmp:
            tmp = Path(tmp)
            arc = tmp / Path(name).name
            arc.write_bytes(data)
            out = tmp / "x"
            _extract(arc, out)
            tt, ut = _find_root(out, _is_treetagger), _find_root(out, _is_unitok)
            if tt is None and ut is None:
                raise ValueError(f"{name}: neither TreeTagger (bin/tree-tagger) nor unitok (unitok.py) found inside")
            for root, key, folder in ((tt, "treetagger", "TreeTagger"), (ut, "unitok", "unitok")):
                if root is None:
                    continue
                target = tools_dir / folder
                if target.exists():
                    if key == "treetagger" and (target / "lib").is_dir():   # keep installed parameter files
                        (root / "lib").mkdir(exist_ok=True)
                        for par in (target / "lib").glob("*.par"):
                            if not (root / "lib" / par.name).exists():
                                shutil.copy2(par, root / "lib" / par.name)
                    shutil.rmtree(target)
                shutil.move(str(root), str(target))
                if key == "treetagger" and not WINDOWS:
                    for exe in (target / "bin").iterdir():
                        exe.chmod(exe.stat().st_mode | 0o111)
                settings.update({key: str(target)})
                msgs.append(f"{name}: {folder} installed in {target}")
    return msgs


# ---------------------------------------------------------------------------------- inspection
def inspect_text_folder(path: Path) -> dict:
    from build_corpus import filename_date
    if not path.is_dir():
        raise ValueError(f"Folder not found: {path}")
    from annotation.documents import document_files
    files = document_files(path)
    depth = max((len(p.relative_to(path).parts) - 1 for p in files), default=0)
    dated = sum(1 for p in files if any(filename_date(p.stem)))
    size = sum(p.stat().st_size for p in files)
    types: dict[str, int] = {}
    for p in files:
        ext = p.suffix.lower().lstrip(".")
        ext = "html" if ext == "htm" else ext
        types[ext] = types.get(ext, 0) + 1
    return {"files": len(files), "depth": depth, "dated": dated, "bytes": size, "types": types,
            "examples": [str(p.relative_to(path)) for p in files[:3]]}


def vertical_paths(path: Path) -> list[Path]:
    if path.is_dir():
        return sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in VERT_SUFFIXES)
    return [path] if path.is_file() else []


def inspect_vertical(path: Path) -> dict:
    from annotation.textio import LABELS, file_encoding
    from annotation.vertical import language_of, parse_columns, sniff
    paths = vertical_paths(path)
    if not paths:
        raise ValueError(f"No vertical file found at {path}")
    sn = sniff(paths, n_lines=50_000)
    top = sorted(sn["tags"], key=sn["tags"].get, reverse=True)[:12]
    return {"files": len(paths), "bytes": sum(p.stat().st_size for p in paths),
            "columns": parse_columns(None, sn), "tagset": sn["tagset"], "language": language_of(sn["tagset"]),
            "top_tags": top, "escaped": sn["escaped"], "doc_struct": sn["doc_struct"], "structs": sn["structs"],
            "encodings": sorted({LABELS[file_encoding(p)] for p in paths} - {"UTF-8"})}


def inspect_csv(path: Path) -> dict:
    if not path.is_file():
        raise ValueError(f"File not found: {path}")
    from annotation.textio import LABELS, read_metadata_rows
    t = read_metadata_rows(path)
    return {"columns": t["columns"], "rows": len(t["rows"]), "has_file": "file" in t["columns"],
            "encoding": LABELS[t["encoding"]], "delimiter": {"\t": "tab", ";": "semicolon", ",": "comma"}[t["delimiter"]]}


# ---------------------------------------------------------------------------------- models
Annotation = Literal["spacy", "treetagger"]


class BuildReq(BaseModel):
    source: Literal["text", "vertical", "web", "table"]
    input: str = ""                        # web: the addresses, one per line
    name: str = Field(min_length=1, max_length=200)
    replace: str | None = None             # id of an existing corpus to replace
    metadata: str | None = None
    folder_attr: str = ""                  # names of the folder levels (text files: default "folder")
    filename_dates: bool = True
    # text files only
    annotation: Annotation = "spacy"
    language: Literal["en", "fr"] = "en"
    split_hyphens: bool = False
    semantic_tags: bool = False            # USAS tags (sem) after the build
    # table only: None = guessed; id_column "" = the row numbers
    text_column: str | None = None
    id_column: str | None = None
    # web only
    depth: int = Field(0, ge=0, le=1)
    max_pages: int = Field(200, ge=1, le=5000)
    # vertical only
    doc_struct: str | None = None
    inverted_index: bool = True


class InspectReq(BaseModel):
    kind: Literal["text", "vertical", "csv", "table", "archive"]
    path: str


class ImportArchiveReq(BaseModel):
    path: str
    name: str = Field(min_length=1, max_length=200)
    inverted_index: bool = True


class SettingsReq(BaseModel):
    treetagger: str | None = None
    unitok: str | None = None
    n_process: int | None = Field(None, ge=0, le=64)
    data_dir: str | None = None
    check_updates: bool | None = None


class RenameReq(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class CorpusJobReq(BaseModel):
    corpus: str


class RelocateReq(BaseModel):
    path: str | None = None                # one item of status()["misplaced"]; None: all of them


class ReannotateReq(BaseModel):
    corpus: str                            # the source corpus (not changed)
    name: str = Field(min_length=1, max_length=200)
    annotation: Annotation
    language: Literal["en", "fr"] | None = None     # default: the source corpus's language
    split_hyphens: bool = False
    inverted_index: bool = True


class CompareReq(BaseModel):
    corpus: str
    reference: str                         # vertical file, or another corpus id


# ---------------------------------------------------------------------------------- router
def make_router(registry, data_dir: Path, config_dir: Path, enabled: bool, desktop: bool):
    """The /api/manage endpoints. `registry` is app.main.Registry."""
    router = APIRouter()
    settings = Settings(config_dir / "settings.json")

    def unload(cid: str):
        with registry.lock:
            registry.loaded.pop(cid, None)

    jobs = JobManager(data_dir, unload) if enabled else None
    router.jobs = jobs                      # for the desktop app's shutdown and for tests
    router.settings = settings

    def guard(request: Request):
        if not enabled:
            raise HTTPException(403, "Corpus management is turned off on this server "
                                     "(set CORPUS_JOBS=1 to turn it on)")
        if request.method != "GET" and request.headers.get("x-corpus-app") != "1":
            raise HTTPException(403, "Missing X-Corpus-App header")

    def corpus_dir(cid: str) -> Path:
        av = registry.available()
        if cid not in av:
            raise HTTPException(404, f"Unknown corpus '{cid}'")
        d = av[cid]
        if d.parent.resolve() != (data_dir / "corpora").resolve():
            raise HTTPException(400, "This corpus is in the old data/index location and cannot be changed here")
        return d

    def misplaced() -> list[dict]:
        # the desktop app's default data folder (app/desktop.py) is <config>/data
        unreadable = [Path(b["path"]) for b in registry.scan()[1].values()]
        return find_misplaced(data_dir, config_dir / "data" if desktop else None, skip=unreadable)

    def status() -> dict:
        s = settings.load()
        from . import __version__
        return {"version": __version__, "enabled": enabled, "desktop": desktop, "data_dir": str(data_dir),
                "config_dir": str(config_dir), "settings": s, "misplaced": misplaced() if enabled else [],
                "treetagger": check_treetagger(s["treetagger"]), "unitok": check_unitok(s["unitok"]),
                "models": installed_models(), "auto_processes": auto_processes(),
                "busy": sorted(jobs.busy_corpora()) if jobs else []}

    @router.get("/api/manage")
    def manage_status():
        return status()

    @router.put("/api/manage/settings")
    def put_settings(r: SettingsReq, request: Request):
        guard(request)
        changes = {}
        for key in ("treetagger", "unitok"):
            v = getattr(r, key)
            if v is not None:
                v = v.strip().strip('"')
                if v and not Path(v).is_dir():
                    raise ValueError(f"Folder not found: {v}")
                changes[key] = v
        if r.n_process is not None:
            changes["n_process"] = r.n_process
        if r.check_updates is not None:
            changes["check_updates"] = r.check_updates
        if r.data_dir is not None:
            if not desktop:
                raise ValueError("The data folder is set by CORPUS_DATA on this server")
            v = r.data_dir.strip().strip('"')
            if v:
                p = Path(v)
                try:
                    p.mkdir(parents=True, exist_ok=True)
                    probe = p / ".write-test"
                    probe.write_text("", encoding="utf-8")
                    probe.unlink()
                except OSError as ex:
                    raise ValueError(f"Cannot write to {v}: {ex}") from None
            changes["data_dir"] = v
        settings.update(changes)
        return status()

    @router.post("/api/manage/tools")
    async def tools_upload(request: Request, files: list[UploadFile] = File(...)):
        guard(request)
        got = [(Path(f.filename or "file").name, await f.read()) for f in files]
        msgs = install_tools(got, config_dir / "tools", settings)
        return {**status(), "messages": msgs}

    @router.post("/api/manage/inspect")
    def inspect(r: InspectReq, request: Request):
        guard(request)
        p = Path(r.path.strip().strip('"'))
        if r.kind == "text":
            return inspect_text_folder(p)
        if r.kind == "vertical":
            return inspect_vertical(p)
        if r.kind == "table":
            from annotation.documents import inspect_table
            return inspect_table(p)
        if r.kind == "archive":
            from .archive import inspect_archive
            return inspect_archive(p)
        return inspect_csv(p)

    def pipeline_check(annotation: str, language: str, split_hyphens: bool = False) -> tuple[list[str], str]:
        """Command-line options of build_corpus.py / reannotate.py for an annotation pipeline, and
        its description; ValueError when the pipeline cannot run here."""
        s = settings.load()
        if annotation == "spacy":
            if not installed_models()[language]:
                raise ValueError(f"The spaCy model {SPACY_MODELS[language]} is not installed")
            opts = ["--model", SPACY_MODELS[language], "--n-process", str(s["n_process"] or auto_processes())]
            if split_hyphens:
                opts.append("--split-hyphens")
            return opts, f"spaCy {SPACY_MODELS[language]}"
        tt, ut = check_treetagger(s["treetagger"]), check_unitok(s["unitok"])
        if not tt["ok"] or language not in tt["languages"]:
            raise ValueError(f"TreeTagger is not set up for {TEXT_LANGS[language]}: "
                             f"{tt['message']}. See Settings on the Corpora page.")
        if not ut["ok"]:
            raise ValueError(f"unitok is not set up: {ut['message']}. See Settings on the Corpora page.")
        return (["--pipeline", "treetagger", "--language", language, "--treetagger", s["treetagger"],
                 "--unitok", s["unitok"]], f"unitok + TreeTagger ({TEXT_LANGS[language]})")

    def check_readable(cid: str):
        b = registry.scan()[1].get(cid)
        if b:                               # perhaps a corpus: never write over it
            raise HTTPException(409, f"The folder {b['path']} exists but cannot be read ({b['error']}). "
                                     "Choose another name.")

    def new_corpus_id(name: str) -> str:
        cid = slugify(name)
        check_readable(cid)
        if (data_dir / "corpora" / cid / "index" / "meta.json").exists():
            raise HTTPException(409, {"message": f"A corpus with the folder name '{cid}' already exists. "
                                                 "Choose another name.", "exists": cid})
        if cid in jobs.busy_corpora():
            raise HTTPException(409, f"A job for corpus '{cid}' is already queued or running")
        return cid

    @router.post("/api/manage/build")
    def build(r: BuildReq, request: Request):
        guard(request)
        inp = Path(r.input.strip().strip('"'))
        name = r.name.strip()
        if not name:
            raise ValueError("Give the corpus a name")
        cid = r.replace or slugify(name)
        if r.replace:
            corpus_dir(cid)                 # must exist and be changeable
        else:
            check_readable(cid)
        if not r.replace and (data_dir / "corpora" / cid / "index" / "meta.json").exists():
            raise HTTPException(409, {"message": f"A corpus with the folder name '{cid}' already exists. "
                                                 "Replace it, or choose another name.", "exists": cid})
        if cid in (jobs.busy_corpora()):
            raise HTTPException(409, f"A job for corpus '{cid}' is already queued or running")
        partial = data_dir / "corpora" / cid / PARTIAL
        urls = []
        if r.source == "web":
            from annotation.web import normalise_url
            lines = [x.strip() for x in r.input.splitlines() if x.strip()]
            bad = [x for x in lines if not normalise_url(x)]
            if bad:
                raise ValueError(f"Not a web address: {bad[0]}")
            urls = list(dict.fromkeys(normalise_url(x) for x in lines))
            if not urls:
                raise ValueError("Give the addresses of the web pages, one per line")
            if r.metadata and r.metadata.strip():
                raise ValueError("A metadata table cannot be used with web pages: their metadata come from the web")
        if r.source == "table" and r.metadata and r.metadata.strip():
            raise ValueError("A metadata table cannot be used with a table of documents: its columns are the metadata")
        if r.source in ("text", "web", "table"):
            if r.source == "text":
                info = inspect_text_folder(inp)
                if not info["files"]:
                    raise ValueError(f"No documents (.txt, .docx, .pptx, .xlsx, .pdf, .html) in {inp} or its sub-folders")
            if r.source == "table":
                from annotation.documents import read_table
                tab = read_table(inp, r.text_column or None, r.id_column)    # ValueError: 400 before the job
            opts, how = pipeline_check(r.annotation, r.language, r.split_hyphens)
            cmd = [*python_cmd(), str(ROOT / "build_corpus.py")]
            if r.source == "text":
                cmd += ["--input", str(inp), "--folder-attr", r.folder_attr.strip() or "folder"]
                title = f"Build “{name}” from {info['files']:,} files ({how})"
            elif r.source == "table":
                cmd += ["--table", str(inp), "--text-column", tab["text_column"], "--id-column", tab["id_column"] or ""]
                title = f"Build “{name}” from {len(tab['docs']):,} rows of {inp.name} ({how})"
            else:
                cmd += ["--urls", str(partial / "sources" / "urls.txt"), "--depth", str(r.depth),
                        "--max-pages", str(r.max_pages)]
                title = (f"Build “{name}” from {len(urls):,} web page{'s' if len(urls) > 1 else ''}"
                         + (" and the pages they link to" if r.depth else "") + f" ({how})")
            cmd += ["--output", str(partial), "--name", name, *opts]
        else:
            if not vertical_paths(inp):
                raise ValueError(f"No vertical file found at {inp}")
            cmd = [*python_cmd(), str(ROOT / "import_vertical.py"), "--input", str(inp),
                   "--output", str(partial), "--name", name]
            if r.folder_attr.strip():
                cmd += ["--folder-attr", r.folder_attr.strip()]
            if r.doc_struct and r.doc_struct.strip():
                cmd += ["--doc-struct", r.doc_struct.strip()]
            title = f"Import “{name}” from {inp.name}"
        if r.metadata and r.metadata.strip():
            meta = Path(r.metadata.strip().strip('"'))
            if not inspect_csv(meta)["has_file"]:
                raise ValueError(f"{meta.name} has no `file` column: the first row must name the columns, "
                                 "one of them `file`")
            cmd += ["--metadata", str(meta)]
        if not r.filename_dates and r.source != "table":
            cmd.append("--no-filename-dates")
        if not r.inverted_index:
            cmd.append("--no-inverted-index")
        if r.semantic_tags:
            from annotation.usas import model_status
            st = model_status()
            lang = r.language if r.source != "vertical" else None
            if lang is not None and not st[lang][0]:
                raise ValueError(f"Cannot add semantic tags: {st[lang][1]}")
            cmd.append("--semantic-tags")
            if "--n-process" not in cmd:
                cmd += ["--n-process", str(settings.load()["n_process"] or auto_processes())]
        jobs.clear_partial(partial)
        if urls:
            (partial / "sources").mkdir(parents=True)
            (partial / "sources" / "urls.txt").write_text("\n".join(urls) + "\n", encoding="utf-8")
        job = jobs.submit("import" if r.source == "vertical" else "build", title, cmd, corpus=cid, partial=partial)
        return job.summary()

    @router.post("/api/manage/import-archive")
    def import_archive(r: ImportArchiveReq, request: Request):
        """Import a corpus archive (app/archive.py, corpus_archive.py) as a new corpus: the job checks
        and extracts it into index.partial (the schema, subcorpora, excluded documents and coding
        projects into index.partial/_corpus, moved beside the index once it is in place)."""
        guard(request)
        from .archive import inspect_archive
        src = Path(r.path.strip().strip('"'))
        info = inspect_archive(src)                  # ArchiveError (a ValueError): 400 before the job
        name = r.name.strip()
        if not name:
            raise ValueError("Give the corpus a name")
        cid = new_corpus_id(name)
        partial = data_dir / "corpora" / cid / PARTIAL
        jobs.clear_partial(partial)
        cmd = [*python_cmd(), str(ROOT / "corpus_archive.py"), "import", str(src), "--output", str(partial),
               "--corpus-files", str(partial / ARCHIVE_EXTRAS), "--name", name]
        if not r.inverted_index:
            cmd.append("--no-inverted-index")

        def after(job: Job):
            d = data_dir / "corpora" / cid
            extras = d / "index" / ARCHIVE_EXTRAS
            moved = []
            if extras.is_dir():
                for p in sorted(extras.iterdir()):
                    target = d / p.name
                    if target.is_dir():
                        shutil.rmtree(target)
                    elif target.exists():
                        target.unlink()
                    _retry(lambda: os.replace(p, target))
                    moved.append(p.name)
                shutil.rmtree(extras, ignore_errors=True)
            job.result = {"corpus": cid, "files": moved}

        job = jobs.submit("import", f"Import “{name}” from the archive {src.name} "
                                    f"({info['n_docs']:,} documents, {info['n_tokens']:,} tokens)",
                          cmd, corpus=cid, partial=partial, after=after)
        return job.summary()

    @router.get("/api/manage/reannotate")
    def reannotate_preview(corpus: str):
        """What re-annotating a corpus involves: its current annotation, whether its text can be
        rebuilt exactly, the start of the rebuilt text, and the suggested pipeline and name."""
        from annotation.reconstruct import preview
        d = corpus_dir(corpus)
        meta = json.loads((d / "index" / "meta.json").read_text(encoding="utf-8"))
        current = meta.get("annotation") or ("spacy" if "spacy_version" in meta else "other")
        target = "treetagger" if current == "spacy" else "spacy"
        p = preview(d / "index")
        name = meta.get("name", corpus)
        return {**p, "corpus": corpus, "name": name, "model": meta.get("model"), "current": current,
                "n_tokens": meta.get("n_tokens"), "n_docs": meta.get("n_docs"),
                "n_sentences": meta.get("n_sentences"), "suggested": target,
                "suggested_name": f"{name} ({'TreeTagger' if target == 'treetagger' else 'spaCy'})",
                "coding_projects": len(list((d / "coding").glob("*.json"))) if (d / "coding").is_dir() else 0}

    @router.post("/api/manage/reannotate")
    def reannotate(r: ReannotateReq, request: Request):
        """Annotate a corpus again (reannotate.py) as a new corpus; on success, copy the source's
        schema, subcorpora and excluded documents to it."""
        guard(request)
        src = corpus_dir(r.corpus)
        meta = json.loads((src / "index" / "meta.json").read_text(encoding="utf-8"))
        lang = r.language or meta.get("language")
        if lang not in TEXT_LANGS:
            raise ValueError("The corpus's language is not known: choose English or French")
        name = r.name.strip()
        if not name:
            raise ValueError("Give the new corpus a name")
        cid = new_corpus_id(name)
        if cid == r.corpus:
            raise HTTPException(409, "Choose a name different from the corpus's own")
        opts, how = pipeline_check(r.annotation, lang, r.split_hyphens)
        if r.annotation == "spacy":
            opts = ["--pipeline", "spacy", "--language", lang, *opts]
        partial = data_dir / "corpora" / cid / PARTIAL
        jobs.clear_partial(partial)
        cmd = [*python_cmd(), str(ROOT / "reannotate.py"), "--source", str(src), "--output", str(partial),
               "--name", name, *opts]
        if not r.inverted_index:
            cmd.append("--no-inverted-index")

        def after(job: Job):
            from reannotate import copy_corpus_files
            new_dir = data_dir / "corpora" / cid
            try:
                copied = copy_corpus_files(src, new_dir)
            except OSError as ex:
                copied = []
                job.log.append(f"warning: could not copy the schema and subcorpora: {ex}")
            new = json.loads((new_dir / "index" / "meta.json").read_text(encoding="utf-8"))
            keys = ("n_tokens", "n_sentences", "n_docs")
            job.result = {"old": {k: meta.get(k) for k in keys}, "new": {k: new.get(k) for k in keys},
                          "copied": copied, "text": new.get("reannotated_from", {}).get("text")}

        job = jobs.submit("reannotate", f"Re-annotate “{_name(src, r.corpus)}” as “{name}” ({how})", cmd,
                          corpus=cid, partial=partial, source=r.corpus, after=after)
        return job.summary()

    @router.post("/api/manage/invindex")
    def invindex(r: CorpusJobReq, request: Request):
        guard(request)
        d = corpus_dir(r.corpus)
        job = jobs.submit("invindex", f"Inverted index for “{_name(d, r.corpus)}”",
                          [*python_cmd(), "-m", "app.invindex", str(d)], corpus=r.corpus)
        return job.summary()

    @router.post("/api/manage/semtags")
    def semtags(r: CorpusJobReq, request: Request):
        """Add USAS semantic tags (the sem attribute) to a corpus (annotation/usas.py)."""
        guard(request)
        d = corpus_dir(r.corpus)
        meta = json.loads((d / "index" / "meta.json").read_text(encoding="utf-8"))
        from annotation.usas import MODELS, model_status
        lang = meta.get("language")
        if lang not in MODELS:
            raise ValueError("Semantic tags exist for English and French corpora only"
                             + ("" if lang else ": this corpus's language is not known"))
        ok, msg = model_status()[lang]
        if not ok:
            raise ValueError(f"Cannot add semantic tags: {msg}")
        n = settings.load()["n_process"] or auto_processes()
        job = jobs.submit("semtags", f"Semantic tags (USAS) for “{_name(d, r.corpus)}”",
                          [*python_cmd(), "-m", "annotation.usas", str(d / "index"), "--n-process", str(n)],
                          corpus=r.corpus)
        return job.summary()

    @router.post("/api/manage/compare")
    def compare(r: CompareReq, request: Request):
        guard(request)
        d = corpus_dir(r.corpus)
        ref = r.reference.strip().strip('"')
        av = registry.available()
        if ref in av:
            ref_path, ref_name = av[ref], _name(av[ref], ref)
        else:
            if not vertical_paths(Path(ref)) or Path(ref).is_dir():
                raise ValueError(f"Not a corpus or a vertical file: {ref}")
            ref_path, ref_name = Path(ref), Path(ref).name
        job = jobs.submit("compare", f"Compare “{_name(d, r.corpus)}” with {ref_name}",
                          [*python_cmd(), str(ROOT / "compare_indexes.py"), str(d), str(ref_path)])
        return job.summary()

    @router.get("/api/manage/jobs")
    def list_jobs():
        if not jobs:
            return {"jobs": []}
        return {"jobs": [j.summary() for j in sorted(jobs.jobs.values(), key=lambda j: -j.created)]}

    @router.get("/api/manage/jobs/{jid}")
    def get_job(jid: str, since: int = 0):
        if not jobs:
            raise HTTPException(404, "No jobs on this server")
        j = jobs.get(jid)
        # the log is numbered from 0 (the "$ command" line); `since` = the first line wanted
        lines = list(j.log)
        first = j.n_lines + 1 - len(lines)       # number of lines[0] (older lines were dropped)
        return {**j.summary(), "log": lines[max(0, since - first):], "log_from": max(since, first)}

    @router.post("/api/manage/jobs/{jid}/cancel")
    def cancel_job(jid: str, request: Request):
        guard(request)
        return jobs.cancel(jid).summary()

    @router.put("/api/manage/corpora/{cid}")
    def rename(cid: str, r: RenameReq, request: Request):
        guard(request)
        d = corpus_dir(cid)
        p = d / "index" / "meta.json"
        meta = json.loads(p.read_text(encoding="utf-8"))
        if not r.name.strip():
            raise ValueError("A corpus needs a name")
        meta["name"] = r.name.strip()
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        os.replace(tmp, p)
        c = registry.loaded.get(cid)
        if c is not None:
            c.meta["name"] = meta["name"]
        return {"corpora": registry.listing()}

    @router.delete("/api/manage/corpora/{cid}")
    def delete(cid: str, request: Request):
        guard(request)
        d = corpus_dir(cid)
        if cid in jobs.busy_corpora():
            raise HTTPException(409, "Wait for the corpus's job to finish, or cancel it")
        unload(cid)
        trash = data_dir / TRASH / f"{cid}-{int(time.time() * 1000)}"
        trash.parent.mkdir(exist_ok=True)
        _retry(lambda: os.replace(d, trash))      # the corpus disappears at once, even if a file is locked
        shutil.rmtree(trash, ignore_errors=True)  # whatever stays is removed at the next start
        return {"corpora": registry.listing()}

    @router.post("/api/manage/relocate")
    def relocate(r: RelocateReq, request: Request):
        """Move corpora (and lexicons, reference lists) found in the wrong place into the data folder.
        Only items that find_misplaced lists can be moved; nothing is overwritten."""
        guard(request)
        items = misplaced()
        if r.path is not None:
            items = [it for it in items if it["path"] == r.path]
            if not items:
                raise HTTPException(404, "This folder is no longer in the list: refresh the page")
        moved, kept, errors = [], [], []
        for it in items:
            if it["kind"] == "corpus" and it["blocked"]:
                errors.append(f"{it['name']}: {it['blocked']}")
                continue
            try:
                res = move_item(it, data_dir)
            except OSError as ex:
                errors.append(f"{it['name']} ({it['path']}): {ex}")
                continue
            if it["kind"] == "corpus":
                moved += res["moved"]
            elif res["moved"]:
                moved.append(f"{len(res['moved'])} {'lexicon' if it['kind'] == 'lexicons' else 'reference-list'} file(s)")
            kept += res["kept"]
        return {**status(), "corpora": registry.listing(), "moved": moved, "kept": kept, "errors": errors}

    @router.post("/api/manage/open")
    def open_folder(request: Request, corpus: str | None = None):
        """Open the data folder (or a corpus folder) in the file manager: desktop app only."""
        guard(request)
        if not desktop:
            raise HTTPException(403, "Only in the desktop app")
        target = corpus_dir(corpus) if corpus else data_dir
        target.mkdir(parents=True, exist_ok=True)
        if WINDOWS:
            os.startfile(str(target))  # noqa: S606 - a folder we own
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(target)])
        return {"opened": str(target)}

    return router


def _name(d: Path, cid: str) -> str:
    try:
        return json.loads((d / "index" / "meta.json").read_text(encoding="utf-8")).get("name", cid)
    except (OSError, json.JSONDecodeError):
        return cid
