# SPDX-License-Identifier: GPL-3.0-or-later
"""FastAPI server: JSON API + static single-page interface, several corpora."""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import secrets
import threading
import time
from collections import OrderedDict
from contextlib import asynccontextmanager, nullcontext
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from annotation import textio

from . import reading, reflist, subcorpora
from .coding import CoderClash, CodingStore, DimensionLibrary
from .lexicons import LexiconStore
from .corpus import Corpus
from .patient import Patient
from . import xlsx
from .cql import CQLError

DATA_DIR = Path(os.environ.get("CORPUS_DATA", Path(__file__).resolve().parent.parent / "data"))
PASSWORD = os.environ.get("CORPUS_PASSWORD", "")
MAX_LOADED = int(os.environ.get("CORPUS_MAX_LOADED", "3"))   # corpora kept in memory at once
CONFIG_DIR = Path(os.environ.get("CORPUS_CONFIG") or DATA_DIR)  # settings.json (TreeTagger folders...)
JOBS = os.environ.get("CORPUS_JOBS", "") == "1"                 # corpus management from the interface
DESKTOP = os.environ.get("CORPUS_DESKTOP", "") == "1"           # run by the desktop app (app/desktop.py)
STATIC = Path(__file__).resolve().parent / "static"
REF_DIR = DATA_DIR / "reference"


# ---------------------------------------------------------------- corpus registry
def _subfolders(root: Path) -> list[Path]:
    try:
        return [d for d in root.iterdir() if d.is_dir()]
    except FileNotFoundError:
        return []


def _has_index(d: Path) -> bool:
    """Is there a corpus in folder `d`? OSError when the folder cannot be read (Path.exists alone
    would answer False, and the corpus would vanish without a word)."""
    try:
        os.stat(d / "index" / "meta.json")
        return True
    except (FileNotFoundError, NotADirectoryError):
        try:
            os.scandir(d).close()       # no index, or a folder that cannot be listed?
        except FileNotFoundError:
            pass
        return False


class Registry:
    """Corpora live in data/corpora/<id>/index (plus a legacy data/index, shown as "main").
    Loaded lazily; the least recently used one is unloaded when more than MAX_LOADED are open."""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.loaded: OrderedDict[str, Corpus] = OrderedDict()
        self.lock = threading.Lock()
        self.patient = Patient()             # the data folder may be on a cloud or network drive
        self.reported: set[str] = set()      # unreadable folders already in the log

    def scan(self) -> tuple[dict[str, Path], dict[str, dict]]:
        """(corpora, unreadable): the corpora found, and the folders the drive could not read, as
        {folder name: {id, path, error}} ("" for the corpora folder itself)."""
        root = self.data_dir / "corpora"
        (dirs, err), = self.patient.run({"root": lambda: _subfolders(root)}).values()
        bad = {}
        if err is not None:
            bad[""] = {"id": "", "path": str(root), "error": str(err)}
        found = self.patient.run({d: (lambda d=d: _has_index(d)) for d in dirs or []})
        out = {}
        for d, (ok, err) in found.items():
            if err is not None:
                bad[d.name] = {"id": d.name, "path": str(d), "error": str(err)}
            elif ok:
                out[d.name] = d
        out = dict(sorted(out.items()))
        if (self.data_dir / "index" / "meta.json").exists() and "main" not in out:
            out["main"] = self.data_dir
        self._report(bad)
        return out, bad

    def _report(self, bad: dict[str, dict]):
        for cid, b in bad.items():
            if cid not in self.reported:
                print(f"WARNING: cannot read {b['path']}: {b['error']}", flush=True)
        self.reported = set(bad)

    def available(self) -> dict[str, Path]:
        return self.scan()[0]

    def _row(self, cid: str, d: Path) -> dict:
        idx = d / "index"
        meta = json.loads((idx / "meta.json").read_text(encoding="utf-8"))
        name = meta.get("name", cid)
        if d == self.data_dir:
            name += " (old index)"   # legacy data/index from before multi-corpus support
        return {"id": cid, "name": name, "tokens": meta.get("n_tokens"),
                "docs": meta.get("n_docs"), "built": meta.get("built"),
                "loaded": cid in self.loaded, "model": meta.get("model"),
                "language": meta.get("language"), "legacy": d == self.data_dir,
                "inverted_index": all((idx / f"{a}.inv.npy").exists() for a in meta.get("attrs", [])),
                "semantic_tags": "sem" in meta.get("attrs", []),
                "bytes": sum(f.stat().st_size for f in idx.iterdir() if f.is_file())}

    def overview(self) -> tuple[list[dict], list[dict]]:
        """(rows, unreadable): what the interface shows of each corpus, and the folders that could
        not be read."""
        av, bad = self.scan()
        rows = []
        got = self.patient.run({("row", cid): (lambda c=cid, d=d: self._row(c, d)) for cid, d in av.items()})
        for (_, cid), (row, err) in got.items():
            if err is None:
                rows.append(row)
            else:
                why = f"damaged index/meta.json ({err})" if isinstance(err, ValueError) else str(err)
                bad[cid] = {"id": cid, "path": str(av[cid]), "error": why}
        rows.sort(key=lambda r: r["name"].casefold())
        return rows, sorted(bad.values(), key=lambda b: b["id"])

    def listing(self) -> list[dict]:
        return self.overview()[0]

    @staticmethod
    def first(ids) -> str | None:
        """The corpus opened when none is asked for."""
        return min(ids, key=lambda k: (k != "main", k), default=None)

    def default_id(self):
        av, bad = self.scan()
        if not av and bad:
            b = next(iter(bad.values()))
            raise HTTPException(503, f"{b['path']} cannot be read: {b['error']}")
        if not av:
            raise HTTPException(503, "No corpus yet. Create one on the Corpora page "
                                     "(or with build_corpus.py, see the manual's appendix).")
        return self.first(av)

    def get(self, cid: str | None) -> Corpus:
        cid = cid or self.default_id()
        with self.lock:
            c = self.loaded.get(cid)
            if c is not None:
                self.loaded.move_to_end(cid)
                return c
            av, bad = self.scan()
            if cid in bad:
                raise HTTPException(503, f"Corpus '{cid}' cannot be read: {bad[cid]['error']} ({bad[cid]['path']})")
            if cid not in av:
                raise HTTPException(404, f"Unknown corpus '{cid}'")
            t = time.time()
            try:
                c = Corpus(av[cid], REF_DIR, cid)
            except Exception as ex:  # noqa: BLE001
                raise HTTPException(503, f"Corpus '{cid}' could not be loaded: {ex}") from ex
            print(f"Loaded corpus '{cid}': {c.N:,} tokens, {c.n_docs} docs in {time.time() - t:.1f}s", flush=True)
            self.loaded[cid] = c
            while len(self.loaded) > MAX_LOADED:
                old, _ = self.loaded.popitem(last=False)
                print(f"Unloaded corpus '{old}'", flush=True)
            return c


registry = Registry(DATA_DIR)


def _preload(reg: Registry):
    try:
        reg.get(None)
    except HTTPException as ex:
        print(f"WARNING: {ex.detail}", flush=True)


@asynccontextmanager
async def lifespan(_app):
    # in the background: on a slow drive the interface must not wait for it to open
    threading.Thread(target=_preload, args=(registry,), name="preload", daemon=True).start()
    yield
    if manage_router.jobs is not None:
        manage_router.jobs.shutdown()     # stop running builds with the server


app = FastAPI(title="Corpus app", docs_url=None, redoc_url=None, lifespan=lifespan)
app.state.shutdown = None     # set by the desktop app: closes its window and stops the server
app.state.at_exit = None      # set by the desktop app: a list of functions it runs after stopping

LOCAL_HOSTS = {"127.0.0.1", "localhost"}


@app.middleware("http")
async def desktop_guard(request: Request, call_next):
    """Desktop app only: answer requests addressed to this computer (a web page cannot reach the
    app through DNS rebinding), and refuse changes that do not come from the app's own page (a
    cross-site form cannot send the X-Corpus-App header)."""
    if DESKTOP:
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
        if host not in LOCAL_HOSTS:
            return Response("Forbidden host", 403)
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-corpus-app") != "1":
            return Response("Missing X-Corpus-App header", 403)
    return await call_next(request)



@app.middleware("http")
async def basic_auth(request: Request, call_next):
    if PASSWORD:
        header = request.headers.get("authorization", "")
        ok = False
        if header.lower().startswith("basic "):
            try:
                _, _, pw = base64.b64decode(header[6:]).decode("utf-8").partition(":")
                ok = secrets.compare_digest(pw.encode("utf-8"), PASSWORD.encode("utf-8"))   # str: ASCII only
            except Exception:  # noqa: BLE001
                ok = False
        if not ok:
            return Response("Authentication required", 401, {"WWW-Authenticate": 'Basic realm="corpus"'})
    return await call_next(request)


@app.exception_handler(CQLError)
async def _cql_error(_, ex):
    return JSONResponse({"detail": str(ex)}, 400)


@app.exception_handler(ValueError)
async def _value_error(_, ex):
    return JSONResponse({"detail": str(ex)}, 400)


# ---------------------------------------------------------------- models
class NodeForm(BaseModel):
    attr: str = "lc"
    value: str


class Filter(BaseModel):
    mode: str = "pos"
    attr: str = "lemma"
    value: str = ""
    left: int = 5
    right: int = 5
    icase: bool = False
    node: NodeForm | None = None   # instead of value: only the hits of this form (a row of Frequency by node)
    prev: "Filter | None" = None   # a filter applied before this one

    def active(self) -> bool:
        return bool(self.value or self.node or (self.prev and self.prev.active()))


class Q(BaseModel):
    corpus: str | None = None
    query: str
    qtype: str = "simple"        # simple | lemma | phrase | word | character | cql
    match_case: bool = False
    default_attr: str = "word"   # attribute of a bare "string" in CQL
    subcorpus: str | None = None
    filter: Filter | None = None
    unit: str = "tokens"         # per-million basis: tokens | words | nopunctnum | alpha

    def cql(self) -> str:
        return Corpus.build_cql(self.query, self.qtype, self.match_case)

    def flt(self):
        return self.filter.model_dump() if self.filter and self.filter.active() else None


class KwicReq(Q):
    page: int = 1
    page_size: int = 50
    sort: str = "none"
    sort_attr: str = "lc"
    ctx: int = Field(8, ge=1, le=60)
    view: str = "kwic"           # kwic | sentence
    sample: dict | None = None   # {"n": lines, "seed": int, "per_doc": max lines per document}


class SampleSizeReq(Q):
    cochran: dict = {}           # {confidence, margin, p, deff, fpc}; missing keys take sampling.DEFAULTS
    per_doc: int = Field(0, ge=0)
    seed: int = 0


class ContextReq(BaseModel):
    corpus: str | None = None
    start: int
    end: int
    width: int = Field(120, ge=10, le=2000)


class FreqReq(Q):
    by: str = "doc_attr"
    attr: str | None = None
    zero_docs: bool = False
    limit: int = Field(1000, ge=1, le=20000)


class ProgReq(Q):
    queries: list[str] = Field(default_factory=list, max_length=7)   # more queries, same query type
    bandwidth: float | None = Field(None, gt=0)                       # tokens; None: Silverman's rule


class CollReq(Q):
    attr: str = "lemma"
    left: int = Field(5, ge=0, le=20)
    right: int = Field(5, ge=0, le=20)
    within_s: bool = True
    exclude_punct: bool = True
    min_fab: int = Field(3, ge=0)
    min_fb: int = Field(3, ge=0)
    sort: str = "logdice"
    limit: int = Field(200, le=2000)
    expected: Literal["ske", "span"] = "ske"
    min_stat: float | None = None


class KwReq(BaseModel):
    corpus: str | None = None
    focus: str | None = None
    ref_type: str = "rest"       # rest | subcorpus | corpus | list
    ref_id: str | None = None    # subcorpus (of this corpus, or of ref_corpus)
    ref_corpus: str | None = None
    ref_list: str | None = None
    attr: str = "lc"
    unit: str = "nopunctnum"     # which tokens are counted: tokens | words | nopunctnum | alpha
    min_freq: int = Field(5, ge=0)
    item_regex: str = ""
    sm_n: float = 1.0
    sort: str = "ll"
    direction: Literal["positive", "negative", "both"] = "positive"
    p_max: float = 0.05
    bonferroni: bool = True
    limit: int = Field(500, le=10000)
    basis: str = "tokens"         # tokens | texts (text dispersion keyness)
    n: int = Field(1, ge=1, le=6)          # 1 = keywords; 2-6 = key n-grams
    skip: int = Field(0, ge=0, le=3)       # skip-grams: tokens skipped in total
    within_s: bool = True                  # n-grams do not cross sentence boundaries


class WordlistReq(BaseModel):
    corpus: str | None = None
    subcorpus: str | None = None
    attr: str = "lc"
    unit: str = "words"           # which tokens are listed and counted: tokens | words | nopunctnum | alpha
    n: int = Field(1, ge=1, le=6)
    skip: int = Field(0, ge=0, le=3)
    within_s: bool = True
    min_freq: int = Field(1, ge=1)
    min_range: int = Field(1, ge=1)
    item_regex: str = ""
    sort: str = "freq"            # freq | range | dp | juilland_d | arf | item
    page: int = Field(1, ge=1)
    page_size: int = Field(100, ge=1, le=1000)


class CompareReq(Q):
    group_attr: str | None = None
    group_subcorpora: list[str] | None = None
    min_size: int = Field(0, ge=0)
    n_boot: int = Field(2000, ge=0, le=20000)
    cluster: str | None = "auto"  # unit of observation: auto | documents | an attribute


class DivReq(BaseModel):
    corpus: str | None = None
    subcorpus: str | None = None
    attr: str = "lc"
    unit: str = "words"
    window: int = Field(500, ge=10, le=100000)
    group_attr: str | None = None
    group_subcorpora: list[str] | None = None
    min_size: int = Field(0, ge=0)
    cluster: str | None = "auto"


class CaReq(BaseModel):
    corpus: str | None = None
    subcorpus: str | None = None
    attr: str = "lemma"
    unit: str = "words"
    group_attr: str | None = None
    group_subcorpora: list[str] | None = None
    by_doc: bool = False
    min_freq: int = Field(10, ge=1)
    max_rows: int = Field(200, ge=2, le=5000)
    item_regex: str = ""
    row_sup: list[str] = []
    col_sup: list[str] = []
    cluster: str = "cols"         # cols | rows | none
    cluster_axes: int = Field(0, ge=0)
    k: int = Field(0, ge=0)


class MatrixReq(BaseModel):
    corpus: str | None = None
    subcorpus: str | None = None
    attr: str = "lemma"
    unit: str = "words"
    group_attr: str | None = None
    group_subcorpora: list[str] | None = None
    by_doc: bool = False
    min_freq: int = Field(1, ge=1)
    min_range: int = Field(1, ge=1)
    max_rows: int = Field(0, ge=0)          # 0 = every item that passes the filters
    item_regex: str = ""
    values: str = "raw"                     # raw | relative (the wide table; the long one has both)
    base: int = 1_000_000                   # relative frequencies per million, 100,000, 10,000 or 1
    layout: str = "items_parts"             # items_parts | parts_items
    fmt: str = "csv"                        # csv | tsv


class TimeReq(Q):
    time_attr: str | None = None
    granularity: str = "year"     # year | quarter | month (for a date attribute)
    bin_size: float = Field(1, gt=0, le=100)
    band_attr: str | None = None
    band_subcorpora: list[str] | None = None
    frac: float = Field(0.5, gt=0.05, le=1)
    n_boot: int = Field(1000, ge=0, le=10000)
    min_size: int = Field(0, ge=0)
    cluster: str | None = "auto"


class UfaReq(TimeReq):
    attr: str = "lemma"
    left: int = Field(5, ge=0, le=20)
    right: int = Field(5, ge=0, le=20)
    within_s: bool = True
    exclude_punct: bool = True
    stat: str = "logdice"
    top_n: int = Field(20, ge=3, le=200)
    expected: Literal["ske", "span"] = "ske"
    min_fab: int = Field(3, ge=1)
    min_node: int = Field(10, ge=1)


class SubcDef(BaseModel):
    """A subcorpus definition (see app/subcorpora.py): text types (filters, ranges, dates) or a
    list of documents, given by their positions in the corpus (documents) or their keys (docs)."""
    corpus: str | None = None
    filters: dict[str, list[str]] = {}
    ranges: dict[str, list[float | str | None]] = {}
    dates: dict[str, list[str | int | None]] = {}
    documents: list[int] | None = None
    docs: list[str | dict] | None = None


class SubcReq(SubcDef):
    id: str | None = None
    name: str


class SubcPreviewReq(SubcDef):
    id: str | None = None        # a saved subcorpus (the definition fields are then ignored)
    with_ids: bool = False


class RenameReq(BaseModel):
    corpus: str | None = None
    name: str


class ValuesReq(BaseModel):
    corpus: str | None = None
    attr: str
    q: str = ""
    limit: int = Field(200, ge=1, le=5000)


class SchemaReq(BaseModel):
    corpus: str | None = None
    schema_: dict = Field(alias="schema")


class SplitReq(BaseModel):
    corpus: str | None = None
    attr: str


# ---------------------------------------------------------------- endpoints
@app.get("/api/corpora")
def corpora():
    rows, unreadable = registry.overview()
    return {"corpora": rows, "unreadable": unreadable, "default": registry.first(r["id"] for r in rows),
            # the PDF of the manual is made when the Windows app is built (docs/manual/pdf.py), not tracked
            "manual_pdf": (STATIC / "manual" / "lexidion-manual.pdf").is_file()}


@app.get("/api/info")
def info(corpus: str | None = None):
    return registry.get(corpus).info()


@app.get("/api/semtags")
def semtags(corpus: str | None = None):
    """The meaning of each USAS semantic tag of the corpus (sem attribute), from UCREL's tagset."""
    c = registry.get(corpus)
    if "sem" not in c.attrs:
        return {}
    from annotation.usas import describe, tagset
    table = tagset()
    return {t: describe(t, table) for t in c.lexicon("sem")}


@app.get("/api/schema")
def get_schema(corpus: str | None = None):
    c = registry.get(corpus)
    return {"schema": c.schema, "doc_attrs": c.info()["doc_attrs"]}


@app.put("/api/schema")
def put_schema(r: SchemaReq):
    c = registry.get(r.corpus)
    c.set_schema(r.schema_)
    return {"schema": c.schema, "doc_attrs": c.info()["doc_attrs"]}


@app.post("/api/kwic")
def kwic(r: KwicReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.kwic(r.cql(), r.subcorpus, r.default_attr, r.page, r.page_size, r.sort, r.sort_attr, r.ctx, r.flt(),
                 r.view, r.unit, r.sample)
    res["cql"] = r.cql()
    res["ms"] = round((time.time() - t) * 1000)
    return res


def cochran_note(ch: dict) -> str:
    return (f"Cochran (1977) n = {ch['n']} for N = {ch['N']}: confidence {ch['confidence']:g}, "
            f"margin ±{ch['margin']:g}, p = {ch['p']:g}, deff = {ch['deff']:g}, finite population correction "
            f"{'on' if ch['fpc'] else 'off'} (z = {ch['z']:.4f}, n0 = {ch['n0']:.2f})")


def sample_note(smp: dict) -> str:
    """One line describing a concordance sample, enough to draw it again."""
    out = f"random sample: {smp['drawn']} lines of {smp['N']} hits"
    if smp["cochran"]:
        out += " | " + cochran_note(smp["cochran"])
    out += f" | seed {smp['seed']} | max per document: {smp['per_doc'] or 'no limit'}"
    return out


KWIC_COLUMNS = ["line", "file", "id", "left", "node", "right"]


def kwic_rows(c: Corpus, rows):
    """The rows of a concordance export: line number (1 = first), the document's file name and
    its `id` attribute (empty when the corpus has none), left context, node, right context."""
    for k, (d, _pos, left, node, right) in enumerate(rows, 1):
        m = c.docs[d]
        yield [k, m.get("file", ""), m.get("id", ""), left, node, right]


@app.post("/api/kwic.csv")
def kwic_csv(r: KwicReq):
    c = registry.get(r.corpus)
    # query, filter and sample are checked here, before streaming starts
    smp, rows = c.kwic_all(r.cql(), r.subcorpus, r.default_attr, r.sort, r.sort_attr, r.ctx, r.flt(), sample=r.sample)

    def gen():
        buf = io.StringIO()
        buf.write("\ufeff")             # Excel reads the file as UTF-8
        w = csv.writer(buf)
        if smp:
            query = " ".join(r.cql().splitlines())       # the note stays on one line
            w.writerow([f"# {sample_note(smp)} | query: {query} | subcorpus: {c.subcorpus_name(r.subcorpus)}"])
        w.writerow(KWIC_COLUMNS)
        for row in kwic_rows(c, rows):
            w.writerow(row)
            if buf.tell() > 65536:
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate()
        yield buf.getvalue()

    return StreamingResponse(gen(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="concordance.csv"'})


def sort_note(sort: str, attr: str) -> str:
    if sort in (None, "", "none"):
        return "corpus order"
    if sort == "random":
        return "shuffled (always the same order: permutation with seed 12345)"
    what = {"node": "node"}.get(sort) or (f"{sort[4:] or 1}. token to the left" if sort.startswith("left")
                                          else f"{sort[5:] or 1}. token to the right")
    return f"{what}, by {attr}"


def filter_note(f: dict | None) -> str:
    if not f:
        return "none"
    prev = filter_note(f.get("prev"))
    if prev != "none":
        last = filter_note({**f, "prev": None})
        return prev if last == "none" else f"{prev}; then {last}"
    if f.get("node"):
        return f"keep the hits whose {f['node']['attr']} is “{f['node']['value']}”"
    if not f.get("value"):
        return "none"
    return (f"{'keep' if f.get('mode', 'pos') == 'pos' else 'remove'} lines with {f.get('attr', 'lemma')} matching "
            f"/{f['value']}/{' (ignoring case)' if f.get('icase') else ''} within {f.get('left', 5)} tokens to the "
            f"left and {f.get('right', 5)} to the right of the node")


def corpus_params(c: Corpus, sid: str | None) -> list[tuple[str, object]]:
    i = c.info()
    return [("Corpus", f"{i['name']} ({i['id']})"),
            ("Corpus size", f"{i['docs']:,} documents, {i['tokens']:,} tokens"),
            ("Annotation", ", ".join(str(x) for x in (i.get("model"), i.get("tagset")) if x) or ""),
            ("Index built", i.get("built") or ""),
            ("Subcorpus", c.subcorpus_name(sid))]


def export_stamp() -> list[tuple[str, object]]:
    # datetime's %z, not time.strftime's (a time zone name on Windows)
    return [("Exported", datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S UTC%z")),
            ("Software", f"Lexidion Lab {__version__}")]


def xlsx_response(data: bytes, name: str) -> Response:
    return Response(data, media_type=xlsx.MIME, headers={"Content-Disposition": f'attachment; filename="{name}"'})


def as_number(v):
    """A metadata value of a number attribute as a number for the sheet (text left as it is)."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return v
    return int(x) if x.is_integer() and abs(x) < 2**53 else x


KWIC_LIMIT = 200_000


@app.post("/api/kwic.xlsx")
def kwic_xlsx(r: KwicReq):
    """The concordance as an Excel workbook: sheet Concordance (the CSV's columns and lines), sheet
    Parameters."""
    c = registry.get(r.corpus)
    counts = {}
    smp, rows = c.kwic_all(r.cql(), r.subcorpus, r.default_attr, r.sort, r.sort_attr, r.ctx, r.flt(),
                           limit=KWIC_LIMIT, sample=r.sample, counts=counts)
    cols = [xlsx.Column("line", 7), xlsx.Column("file", 28), xlsx.Column("id", 14),
            xlsx.Column("left", 60, "right"), xlsx.Column("node", 22, "center", True), xlsx.Column("right", 60, "left")]
    par = [("Query", r.query), ("Query type", r.qtype), ("CQL", r.cql()),
           ("Match case", r.match_case), ("Default attribute", r.default_attr),
           *corpus_params(c, r.subcorpus),
           ("Filter", filter_note(r.flt())),
           ("Hits", counts["hits"])]
    if r.flt():
        par.append(("Hits kept by the filter", counts["filtered"]))
    par.append(("Sample", sample_note(smp) if smp else "none (all lines)"))
    par += [("Lines exported", counts["lines"]),
            ("Line limit", f"{KWIC_LIMIT:,} (the first ones in the sort order)"),
            ("Sort", sort_note(r.sort, r.sort_attr)),
            ("Context", f"{r.ctx} tokens on each side, within the document"),
            ("Columns", "line: number in this export (1 = first); file: the document's file name; id: the "
                        "document's id attribute (empty if the corpus has none); left, node, right: left context, "
                        "hit, right context"),
            *export_stamp()]
    data = xlsx.workbook([xlsx.Sheet("Concordance", cols, kwic_rows(c, rows), freeze="A2"), xlsx.parameters_sheet(par)])
    return xlsx_response(data, "concordance.xlsx")


@app.post("/api/sample-size")
def sample_size(r: SampleSizeReq):
    res = registry.get(r.corpus).sample_size(r.cql(), r.subcorpus, r.default_attr, r.flt(), r.cochran,
                                               r.per_doc, r.seed)
    res["cql"] = r.cql()
    return res


@app.post("/api/context")
def context(r: ContextReq):
    return registry.get(r.corpus).context(r.start, r.end, r.width)


@app.post("/api/frequency")
def frequency(r: FreqReq):
    res = registry.get(r.corpus).frequency(r.cql(), r.subcorpus, r.default_attr, r.by, r.attr, r.flt(),
                                                limit=r.limit, unit=r.unit, zero_docs=r.zero_docs)
    res["cql"] = r.cql()
    return res


@app.post("/api/progression")
def progression(r: ProgReq):
    """Cumulative frequency and kernel density of one or more queries along the selection
    (Corpus.progression), for the Frequency page's dispersion plot."""
    extra = [q.strip() for q in r.queries if q.strip()]
    cqls = [r.cql()]
    for k, q in enumerate(extra, 2):
        try:
            cqls.append(Corpus.build_cql(q, r.qtype, r.match_case))
        except CQLError as ex:
            raise CQLError(f"Query {k} ({q}): {ex}") from None
    res = registry.get(r.corpus).progression(cqls, r.subcorpus, r.default_attr, r.flt(), r.unit, r.bandwidth)
    for item, q in zip(res["series"], [r.query, *extra]):
        item["query"] = q
    return res


@app.post("/api/collocations")
def collocations(r: CollReq):
    c = registry.get(r.corpus)
    res = c.collocations(r.cql(), r.subcorpus, r.default_attr, r.attr, r.left, r.right, r.within_s,
                         r.exclude_punct, r.min_fab, r.min_fb, r.sort, r.limit, r.flt(), r.unit, r.expected,
                         r.min_stat)
    res["cql"] = r.cql()
    return res


class CollGroupReq(CollReq):
    group_attr: str | None = None
    group_subcorpora: list[str] | None = None
    top_n: int = Field(30, ge=3, le=300)
    p_max: float = 0.05


@app.post("/api/collocations/groups")
def collocations_groups(r: CollGroupReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.collocations_by_group(r.cql(), r.subcorpus, r.default_attr, r.flt(), r.attr, r.left, r.right, r.within_s,
                                  r.exclude_punct, r.min_fab, r.min_fb, r.sort, r.top_n, r.group_attr,
                                  r.group_subcorpora, r.unit, r.p_max, r.expected, r.min_stat)
    res["cql"] = r.cql()
    res["ms"] = round((time.time() - t) * 1000)
    return res


@app.post("/api/keywords")
def keywords(r: KwReq):
    c = registry.get(r.corpus)
    args = r.model_dump(exclude={"corpus", "ref_corpus"})
    ref = registry.get(r.ref_corpus) if r.ref_type == "corpus" else None
    if ref is not None and ref.cid != c.cid:
        registry.get(c.cid)  # keep the focus corpus as most recently used
    return c.keywords(**args, ref_corpus=ref)


@app.post("/api/wordlist")
def wordlist(r: WordlistReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.wordlist(sid=r.subcorpus, **r.model_dump(exclude={"corpus", "subcorpus"}))
    res["ms"] = round((time.time() - t) * 1000)
    return res


UNIT_NAMES = {"tokens": "all tokens", "words": "words (no punctuation)", "nopunctnum": "words, no numbers",
              "alpha": "letter-only words"}


@app.post("/api/wordlist.csv")
def wordlist_csv(r: WordlistReq):
    c = registry.get(r.corpus)
    n = r.n
    min_freq = max(r.min_freq, 2) if n > 1 else r.min_freq
    t, order = c.wordlist_order(r.subcorpus, r.attr, r.unit, n, r.skip, r.within_s, min_freq, r.min_range,
                                r.item_regex, r.sort)
    what = "items" if n == 1 else (f"{n}-grams" if not r.skip else f"{r.skip}-skip-{n}-grams")
    note = (f"# {c.meta.get('name', c.cid)} | subcorpus: {c.subcorpus_name(r.subcorpus)} | {what} of {r.attr} | "
            f"counted: {UNIT_NAMES.get(r.unit, r.unit)} | N = {t['N']} | documents: {t['parts']} | "
            f"distinct: {t['types']} | occurrences: {t['occurrences']}"
            + (f" | within sentences: {'yes' if t['within_s'] else 'no'}" if n > 1 else "")
            + f" | min. frequency {min_freq} | min. range {r.min_range}"
            + (f" | filter: {r.item_regex}" if r.item_regex else "") + " | relative frequency per million")

    def gen():
        buf = io.StringIO()
        buf.write("\ufeff")             # Excel reads the file as UTF-8
        w = csv.writer(buf)
        w.writerow([note])
        w.writerow(["item", "frequency", "per_million", "range", "range_pct", "dp", "dp_norm", "sd_per_million",
                    "cv", "juilland_d", "arf"])
        for i in order:
            row = c.wl_row(t, int(i))
            w.writerow([row["item"], row["f"], row["pm"], row["range"], row["range_pct"],
                        *["" if row[k] is None else row[k] for k in ("dp", "dp_norm", "sd", "cv", "juilland_d")],
                        row["arf"]])
            if buf.tell() > 65536:
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate()
        yield buf.getvalue()

    name = "wordlist.csv" if n == 1 else "ngrams.csv"
    return StreamingResponse(gen(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/export")
def export_corpus(corpus: str | None = None, subcorpus: str | None = None, format: str = "vert", struct: str = "doc"):
    """The corpus or a subcorpus as a vertical file, or a zip of XML or text files (app/export.py)."""
    from . import export
    c = registry.get(corpus)
    if format not in export.FORMATS:
        raise ValueError(f"Unknown export format {format}: use one of {', '.join(export.FORMATS)}")
    if struct not in ("doc", "text"):
        raise ValueError("struct must be doc or text")
    sid = subcorpus if subcorpus and subcorpus != "all" else None
    sub = c._subc_entry(sid)["name"] if sid else ""   # unknown subcorpus: 400 before the download starts
    base = export.slug(c.meta.get("name") or c.cid) + (f"-{export.slug(sub)}" if sub else "")
    if format == "vert":
        return StreamingResponse(export.iter_vertical(c, sid, struct), media_type="text/plain; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{base}.vert"'})
    tmp = export.zip_tempfile(c, sid, format)

    def gen():
        try:
            while chunk := tmp.read(1 << 20):
                yield chunk
        finally:
            tmp.close()
    return StreamingResponse(gen(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{base}-{format}.zip"'})


@app.get("/api/export/archive")
def export_archive(corpus: str | None = None):
    """The whole corpus as a portable archive (app/archive.py): index, schema, subcorpora, excluded
    documents and coding projects, to import on another computer (Corpora page)."""
    import tempfile
    from . import archive, export
    c = registry.get(corpus)
    tmp = tempfile.TemporaryFile()
    try:
        archive.write_archive(c.data_dir, tmp)      # JSON files are replaced atomically: no lock needed
    except Exception:
        tmp.close()
        raise
    tmp.seek(0)
    name = export.slug(c.meta.get("name") or c.cid) + "-archive.zip"

    def gen():
        try:
            while chunk := tmp.read(1 << 20):
                yield chunk
        finally:
            tmp.close()
    return StreamingResponse(gen(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/export/matrix")
def export_matrix(r: MatrixReq):
    """A lexical matrix (items x parts) as a zip: wide and long tables, parts, parameters (app/matrix.py)."""
    import tempfile
    from . import export, matrix
    c = registry.get(r.corpus)
    sid = r.subcorpus if r.subcorpus and r.subcorpus != "all" else None
    tmp = tempfile.TemporaryFile()
    try:
        matrix.write_zip(c, tmp, sid=sid, **r.model_dump(exclude={"corpus", "subcorpus"}))
    except Exception:
        tmp.close()
        raise
    tmp.seek(0)
    sub = c._subc_entry(sid)["name"] if sid else ""
    name = export.slug(c.meta.get("name") or c.cid) + (f"-{export.slug(sub)}" if sub else "") + f"-{export.slug(r.attr)}-matrix.zip"

    def gen():
        try:
            while chunk := tmp.read(1 << 20):
                yield chunk
        finally:
            tmp.close()
    return StreamingResponse(gen(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/compare")
def compare(r: CompareReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.compare(r.cql(), r.subcorpus, r.default_attr, r.flt(), r.unit, r.group_attr, r.group_subcorpora,
                    r.min_size, r.n_boot, cluster=r.cluster)
    res["cql"] = r.cql()
    res["ms"] = round((time.time() - t) * 1000)
    return res


@app.post("/api/diversity")
def diversity(r: DivReq):
    c = registry.get(r.corpus)
    if r.attr not in c.attrs:
        raise ValueError(f"Unknown attribute {r.attr}")
    t = time.time()
    res = c.lexical_diversity(r.subcorpus, r.attr, r.unit, r.window, r.group_attr, r.group_subcorpora, r.min_size,
                              cluster=r.cluster)
    res["ms"] = round((time.time() - t) * 1000)
    return res


@app.post("/api/ca")
def correspondence(r: CaReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.correspondence(r.subcorpus, **r.model_dump(exclude={"corpus", "subcorpus"}))
    res["ms"] = round((time.time() - t) * 1000)
    return res


@app.post("/api/time")
def over_time(r: TimeReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.over_time(r.cql(), r.subcorpus, r.default_attr, r.flt(), r.unit, r.time_attr, r.granularity,
                      r.bin_size, r.band_attr, r.frac, r.n_boot, r.min_size, cluster=r.cluster,
                      band_subcorpora=r.band_subcorpora)
    res["cql"] = r.cql()
    res["ms"] = round((time.time() - t) * 1000)
    return res


@app.post("/api/ufa")
def ufa(r: UfaReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.fluctuation(r.cql(), r.subcorpus, r.default_attr, r.flt(), r.time_attr, r.granularity, r.bin_size,
                        r.attr, r.left, r.right, r.within_s, r.exclude_punct, r.stat, r.top_n, r.min_fab,
                        r.min_node, r.frac, r.unit, r.expected, r.min_size)
    res["cql"] = r.cql()
    res["ms"] = round((time.time() - t) * 1000)
    return res


@app.post("/api/subcorpora")
def save_subcorpus(r: SubcReq):
    c = registry.get(r.corpus)
    e = c.save_subcorpus(r.name, r.filters, r.ranges, r.id, dates=r.dates, documents=r.documents, docs=r.docs)
    return {"subcorpora": c.list_subcorpora(), "id": e["id"]}


@app.post("/api/subcorpora/preview")
def preview_subcorpus(r: SubcPreviewReq):
    c = registry.get(r.corpus)
    defn = {"filters": r.filters, "ranges": r.ranges, "dates": r.dates}
    if r.documents is not None:
        defn["documents"] = r.documents
    elif r.docs is not None:
        defn["docs"] = r.docs
    return c.preview_subcorpus(defn, sid=r.id, with_ids=r.with_ids)


@app.post("/api/subcorpora/from-concordance")
def subcorpus_from_concordance(r: KwicReq):
    """The documents of a concordance (after its filter and sample), for a list subcorpus."""
    res = registry.get(r.corpus).hit_documents(r.cql(), r.subcorpus, r.default_attr, r.flt(), r.sample)
    res["cql"] = r.cql()
    return res


@app.post("/api/subcorpora/{sid}/rename")
def rename_subcorpus(sid: str, r: RenameReq):
    c = registry.get(r.corpus)
    c.rename_subcorpus(sid, r.name)
    return {"subcorpora": c.list_subcorpora()}


@app.post("/api/subcorpora/split")
def split_subcorpora(r: SplitReq):
    c = registry.get(r.corpus)
    attr = next((a for a in c.info()["doc_attrs"] if a["name"] == r.attr), None)
    if not attr:
        raise ValueError(f"This corpus has no document attribute {r.attr!r}" if r.attr else "Choose an attribute")
    if not attr["values"]:
        raise ValueError(f"{attr['label']} has too many different values (or none) to make one subcorpus of each")
    names = {s["name"].casefold() for s in c.subcorpora}
    done = [s.get("filters") for s in c.subcorpora if not (s.get("ranges") or s.get("dates") or s.get("docs"))]
    skipped = []
    for v in attr["values"]:
        filters = {r.attr: [str(v)]}
        if filters in done:
            continue
        full = " ".join(f"{r.attr}: {v}".split())
        name, k = subcorpora.shorten(full), 1
        while name.casefold() in names:          # values that differ in case, or only at the end
            k += 1
            name = subcorpora.shorten(full, f" ({k})")
        try:
            c.save_subcorpus(name, filters, {})
            names.add(name.casefold())
        except ValueError as ex:                 # e.g. all its documents are excluded (Duplicates page)
            skipped.append({"value": str(v), "reason": str(ex)})
    return {"subcorpora": c.list_subcorpora(), "skipped": skipped}


@app.get("/api/documents")
def documents(corpus: str | None = None):
    return {"documents": registry.get(corpus).documents_table()}


@app.post("/api/doc-values")
def doc_values(r: ValuesReq):
    return registry.get(r.corpus).attr_values(r.attr, r.q, r.limit)


@app.delete("/api/subcorpora/{sid}")
def delete_subcorpus(sid: str, corpus: str | None = None):
    c = registry.get(corpus)
    c.delete_subcorpus(sid)
    return {"subcorpora": c.list_subcorpora()}


@app.post("/api/reference")
async def upload_reference(file: UploadFile = File(...)):
    name = Path(file.filename or "list.csv").name
    if Path(name).suffix.lower() not in (".csv", ".tsv", ".txt"):
        raise ValueError("Upload a .csv, .tsv or .txt frequency list")
    raw = await file.read()
    ref = reflist.parse(raw)
    if not ref["items"]:
        raise ValueError("No frequency found in this file: one item per line, then a tab or a comma, then its frequency")
    REF_DIR.mkdir(parents=True, exist_ok=True)
    tmp = REF_DIR / (name + ".tmp")
    tmp.write_bytes(raw)
    tmp.replace(REF_DIR / name)
    for c in list(registry.loaded.values()):
        c._ref_cache.clear()
    lists = sorted(p.name for p in REF_DIR.iterdir() if p.suffix.lower() in (".csv", ".tsv", ".txt") and p.is_file())
    return {"reference_lists": lists, "read": len(ref["items"]), "skipped": ref["skipped"]}


# ---------------------------------------------------------------- patterns, duplicates
class PatternReq(BaseModel):
    corpus: str | None = None
    subcorpus: str | None = None
    lemma: str
    group_attr: str | None = None
    group_subcorpora: list[str] | None = None
    min_freq: int = Field(2, ge=1)


class ShellReq(BaseModel):
    corpus: str | None = None
    subcorpus: str | None = None
    nouns: list[str]
    group_attr: str | None = None
    group_subcorpora: list[str] | None = None


class DupReq(BaseModel):
    corpus: str | None = None
    k: int = Field(5, ge=2, le=12)
    min_sim: float = Field(0.5, ge=0.05, le=1)
    max_df: int = Field(20, ge=2, le=200)


class ExclReq(BaseModel):
    corpus: str | None = None
    add: dict[str, str] | None = None
    remove: list[str] | None = None
    clear: bool = False


@app.post("/api/patterns")
def patterns(r: PatternReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.pattern_profile(r.lemma, r.subcorpus, r.group_attr, r.min_freq, group_subcorpora=r.group_subcorpora)
    res["ms"] = round((time.time() - t) * 1000)
    return res


@app.post("/api/shell")
def shell(r: ShellReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.shell_patterns(r.nouns, r.subcorpus, r.group_attr, r.group_subcorpora)
    res["ms"] = round((time.time() - t) * 1000)
    return res


@app.post("/api/duplicates")
def duplicates(r: DupReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.find_duplicates(r.k, r.min_sim, r.max_df)
    res = {**res, "clusters": [{**cl, "docs": [{**d, "excluded": bool(c.excluded[d["doc"]])} for d in cl["docs"]]}
                               for cl in res["clusters"]]}
    res["ms"] = round((time.time() - t) * 1000)
    res["excluded"] = c.list_exclusions()
    return res


@app.get("/api/exclusions")
def exclusions(corpus: str | None = None):
    return {"excluded": registry.get(corpus).list_exclusions()}


@app.post("/api/exclusions")
def set_exclusions(r: ExclReq):
    c = registry.get(r.corpus)
    return {"excluded": c.set_exclusions(r.add, r.remove, r.clear), "info": c.info()}


class SimReq(BaseModel):
    corpus: str | None = None
    subcorpus: str | None = None
    lemma: str
    pos: str | None = None
    group_attr: str | None = None
    group_subcorpora: list[str] | None = None
    window: int = Field(4, ge=1, le=10)
    min_freq: int = Field(10, ge=2)
    top: int = Field(30, ge=5, le=200)


@app.post("/api/similar")
def similar(r: SimReq):
    c = registry.get(r.corpus)
    t = time.time()
    res = c.similar_words(r.lemma, r.pos or None, r.subcorpus, r.group_attr, r.window, r.min_freq, r.top,
                          r.group_subcorpora)
    res["ms"] = round((time.time() - t) * 1000)
    return res


# ---------------------------------------------------------------- lexicons
LEX = LexiconStore(DATA_DIR)


class LexText(BaseModel):
    name: str
    text: str


class LexCat(BaseModel):
    category: str
    words: list[str]
    name: str | None = None        # the new name of the category


class LexStop(BaseModel):
    category: str
    add: list[str] | None = None
    remove: list[str] | None = None


class LexAnalyse(BaseModel):
    corpus: str | None = None
    subcorpus: str | None = None
    category: str
    attr: str = "lemma"
    group_attr: str | None = None
    group_subcorpora: list[str] | None = None
    unit: str = "tokens"


@app.get("/api/lexicons")
def lexicons():
    return {"lexicons": LEX.list()}


@app.post("/api/lexicons/upload")
async def lexicon_upload(file: UploadFile = File(...), name: str = ""):
    raw = await file.read()
    text = textio.decode(raw)[0]
    lex = LEX.create_from_text(name, text, Path(file.filename or "lexicon.txt").name)
    return {"id": lex["id"], "lexicons": LEX.list(), "skipped": lex.get("skipped_multiword", 0)}


@app.post("/api/lexicons")
def lexicon_create(r: LexText):
    lex = LEX.create_from_text(r.name, r.text)
    return {"id": lex["id"], "lexicons": LEX.list(), "skipped": lex["skipped_multiword"]}


@app.get("/api/lexicons/{lid}")
def lexicon_get(lid: str):
    return LEX.load(lid)


@app.put("/api/lexicons/{lid}/category")
def lexicon_category(lid: str, r: LexCat):
    _, skipped = LEX.set_category(lid, r.category.strip(), r.words, r.name)
    return {"lexicons": LEX.list(), "skipped": skipped}


@app.post("/api/lexicons/{lid}/stop")
def lexicon_stop(lid: str, r: LexStop):
    lex = LEX.set_stop(lid, r.category, r.add, r.remove)
    return {"stop": lex["stop"].get(r.category, []), "lexicons": LEX.list()}


@app.delete("/api/lexicons/{lid}")
def lexicon_delete(lid: str):
    LEX.delete(lid)
    return {"lexicons": LEX.list()}


@app.post("/api/lexicons/{lid}/analyse")
def lexicon_analyse(lid: str, r: LexAnalyse):
    c = registry.get(r.corpus)
    if r.attr not in ("lemma", "lc"):
        raise ValueError("Match on lemma or lc")
    t = time.time()
    res = LEX.analyse(c, lid, r.category, r.attr, r.subcorpus, r.group_attr, r.unit, group_subcorpora=r.group_subcorpora)
    res["ms"] = round((time.time() - t) * 1000)
    return res


# ---------------------------------------------------------------- coding projects
class CodingCreate(Q):
    name: str = ""
    sample_size: int = Field(300, ge=0, le=100000)   # 0 = every hit
    seed: int | None = None
    max_per_doc: int = Field(0, ge=0)
    cochran: dict | None = None   # Cochran's sample size replaces sample_size (see sampling.from_request)
    dimensions: list[dict] = []
    coder: str = "A"


class CodingUpdate(BaseModel):
    corpus: str | None = None
    name: str | None = None
    dimensions: list[dict] | None = None
    sample_size: int | None = Field(None, ge=0, le=100000)
    add_coder: str | None = None
    copy_from: str | None = None
    rename_coder: list[str] | None = None
    delete_coder: str | None = None


class CodingRequery(Q):
    sample_size: int | None = Field(None, ge=0, le=100000)   # None = as many lines as now; 0 = every hit
    dry_run: bool = False


class LineReq(BaseModel):
    corpus: str | None = None
    line: int
    removed: bool


class SavedDimension(BaseModel):
    name: str
    categories: list[str | dict]


class CodeReq(BaseModel):
    corpus: str | None = None
    coder: str
    line: int
    dim: str | None = None
    cat: str | None = None
    note: str | None = None


class AnalysisReq(BaseModel):
    corpus: str | None = None
    coder: str
    kind: str = "summary"            # summary | crosstab | time | agreement
    dim: str | None = None
    by: str | None = None            # attr:<name> | dim:<id> | time attribute
    coder2: str | None = None
    granularity: str = "year"
    bin_size: float = Field(1, gt=0, le=100)
    n_sim: int = Field(10000, ge=0, le=100000)


def _store(corpus):
    return CodingStore(registry.get(corpus))


def _kwic_only(pr):
    if reading.is_reading(pr):
        raise ValueError("This is a reading project: it has no concordance lines")


@app.get("/api/coding")
def coding_list(corpus: str | None = None):
    return {"projects": _store(corpus).list()}


@app.post("/api/coding")
def coding_create(r: CodingCreate):
    st = _store(r.corpus)
    pr = st.create(r.name, r.cql(), r.subcorpus, r.default_attr, r.flt(), r.sample_size, r.seed, r.max_per_doc,
                   r.dimensions, r.coder, r.query, r.qtype, cochran=r.cochran)
    return st.summary(pr)


@app.get("/api/coding/{pid}")
def coding_get(pid: str, corpus: str | None = None, ctx: int = 10):
    st = _store(corpus)
    pr = st.load(pid)
    if reading.is_reading(pr):
        c = st.c
        meta = [c.docs[x["doc"]] if x["doc"] < c.n_docs else {"file": x.get("file", "")} for x in pr["documents"]]
        return {**pr, "mismatch": reading.check(st, pr), "summary": st.summary(pr), "doc_meta": meta}
    out = {k: v for k, v in pr.items() if k not in ("lines",)}
    out["view"] = st.view(pr, None, max(1, min(ctx, 40)))
    out["mismatch"] = st.check(pr)
    out["summary"] = st.summary(pr)
    return out


@app.put("/api/coding/{pid}")
def coding_update(pid: str, r: CodingUpdate):
    st = _store(r.corpus)
    with st.edit(pid) as pr:
        if r.name is not None and r.name.strip():
            pr["name"] = r.name.strip()
        rd = reading.is_reading(pr)
        if r.dimensions is not None:
            (reading.set_scheme if rd else lambda p, d: st.set_scheme(p, d))(pr, r.dimensions)
        if not rd and r.sample_size is not None and r.sample_size != pr.get("sample_size"):
            if r.sample_size and r.sample_size < len(pr["lines"]):
                raise ValueError("A sample can only be enlarged (the lines already drawn stay)")
            st.extend(pr, r.sample_size)
        if r.add_coder:
            (reading.add_coder if rd else st.add_coder)(pr, r.add_coder, r.copy_from)
        if r.rename_coder:
            old, new = r.rename_coder
            new = new.strip()
            if old not in pr["codes"] or not new or new in pr["codes"]:
                raise ValueError("Cannot rename this coder")
            pr["codes"] = {(new if k == old else k): v for k, v in pr["codes"].items()}
        if r.delete_coder:
            if len(pr["codes"]) <= 1:
                raise ValueError("A project needs at least one coder")
            pr["codes"].pop(r.delete_coder, None)
    return {"ok": True, "summary": st.summary(pr), "dimensions": pr["dimensions"], "coders": list(pr["codes"])}


@app.delete("/api/coding/{pid}")
def coding_delete(pid: str, corpus: str | None = None):
    st = _store(corpus)
    st.delete(pid)
    return {"projects": st.list()}


@app.post("/api/coding/{pid}/requery")
def coding_requery(pid: str, r: CodingRequery):
    """Change the query (and subcorpus, filter) of a project: the lines still drawn keep their codes."""
    st = _store(r.corpus)
    with nullcontext(st.load(pid)) if r.dry_run else st.edit(pid) as pr:
        _kwic_only(pr)
        res = st.requery(pr, r.cql(), r.subcorpus, r.default_attr, r.flt(), r.query, r.qtype, r.sample_size, r.dry_run)
    if not r.dry_run:
        res["summary"] = st.summary(pr)
    return res


@app.post("/api/coding/{pid}/line")
def coding_line(pid: str, r: LineReq):
    st = _store(r.corpus)
    with st.edit(pid) as pr:
        _kwic_only(pr)
        st.set_removed(pr, r.line, r.removed)
    return {"summary": st.summary(pr)}


DIMS = DimensionLibrary(DATA_DIR)


@app.get("/api/coding-dimensions")
def coding_dimensions():
    return {"dimensions": DIMS.list()}


@app.post("/api/coding-dimensions")
def coding_dimension_save(r: SavedDimension):
    return {"dimensions": DIMS.save(r.name, r.categories)}


@app.delete("/api/coding-dimensions")
def coding_dimension_delete(name: str):
    return {"dimensions": DIMS.delete(name)}


@app.post("/api/coding/{pid}/code")
def coding_code(pid: str, r: CodeReq):
    st = _store(r.corpus)
    with st.edit(pid) as pr:
        _kwic_only(pr)
        entry = st.set_code(pr, r.coder, r.line, r.dim, r.cat, r.note)
    return {"entry": entry}


@app.get("/api/coding/{pid}/reading-passages")
def coding_reading_passages(pid: str, corpus: str | None = None):
    """The passages of the corpus's reading projects that contain each line's hit."""
    st = _store(corpus)
    pr = st.load(pid)
    _kwic_only(pr)
    lines = [(i, ln["doc"], ln["s"], ln["e"]) for i, ln in enumerate(pr["lines"])]
    return {"lines": {str(i): v for i, v in reading.passages_over(st, lines).items()}}


@app.post("/api/coding/{pid}/analysis")
def coding_analysis(pid: str, r: AnalysisReq):
    st = _store(r.corpus)
    pr = st.load(pid)
    t = time.time()
    if reading.is_reading(pr):
        res = reading.analyse(st, pr, r.coder, r.kind, r.dim, r.by, r.coder2)
    else:
        res = st.analyse(pr, r.coder, r.kind, r.dim, r.by, r.coder2, r.granularity, r.bin_size, r.n_sim)
    res["ms"] = round((time.time() - t) * 1000)
    return res


def coding_changes(pr):
    """The earlier queries of a coding project and the lines removed by hand, for the exports."""
    out = [f"query until {h.get('until')}: {h['cql']} in {h.get('subcorpus_name') or 'Whole corpus'}"
           + (f", filter {filter_note(h['filter'])}" if h.get("filter") else "")
           + f" ({h.get('total_hits')} hits, {h.get('lines')} lines)" for h in pr.get("history") or []]
    if out:
        out.append("lines still drawn after a change of query kept their codes")
    rem = sum(1 for ln in pr["lines"] if ln.get("removed"))
    if rem:
        out.append(f"{rem} lines removed from the sample by hand (column removed = yes)")
    return out


@app.get("/api/coding/{pid}/export.csv")
def coding_export_csv(pid: str, corpus: str | None = None):
    st = _store(corpus)
    pr = st.load(pid)
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf)
    if reading.is_reading(pr):
        w.writerow([f"# {pr['name']} | reading project | {reading_note(pr)}"])
        w.writerows(reading.export_rows(st, pr))
        fn = re.sub(r"[^A-Za-z0-9_-]+", "_", pr["name"])[:60] or "reading"
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{fn}.csv"'})
    w.writerow([f"# {pr['name']} | query: {pr['cql']} | subcorpus: {pr.get('subcorpus_name')} | "
                f"{len(pr['lines'])} lines sampled from {pr['total_hits']} hits | seed {pr['seed']} | "
                f"max per document: {pr.get('max_per_doc') or 'no limit'}"
                + (f" | {cochran_note(pr['cochran'])}" if pr.get("cochran") else "")
                + "".join(f" | {x}" for x in coding_changes(pr))])
    w.writerows(st.export_rows(pr))
    fn = re.sub(r"[^A-Za-z0-9_-]+", "_", pr["name"])[:60] or "coding"
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{fn}.csv"'})


@app.get("/api/coding/{pid}/export.xlsx")
def coding_export_xlsx(pid: str, corpus: str | None = None):
    """The coding project as an Excel workbook: sheet Coding (the rows of the CSV), sheet Parameters."""
    st = _store(corpus)
    pr = st.load(pid)
    if reading.is_reading(pr):
        return reading_xlsx(st, pr)
    head, *rows = st.export_rows(pr)
    numeric = {a["name"] for a in st.c.info()["doc_attrs"] if a["type"] == "number"}
    num = {i for i in range(head.index("file") + 1, head.index("position")) if head[i] in numeric}
    rows = ([as_number(v) if i in num and v not in (None, "") else v for i, v in enumerate(row)] for row in rows)
    look = {"line": (7,), "removed": (9,), "file": (28,), "position": (11,), "left": (60, "right"), "node": (22, "center", True),
            "right": (60, "left")}
    cols = [xlsx.Column(h, *look.get(h, (14,))) for h in head]
    coders = list(pr["codes"])
    par = [("Project", pr["name"]), ("Query", pr.get("query_text") or pr["cql"]), ("Query type", pr.get("qtype") or ""),
           ("CQL", pr["cql"]), ("Default attribute", pr.get("default_attr", "word")),
           *corpus_params(st.c, pr.get("subcorpus")),
           ("Filter", filter_note(pr.get("filter"))),
           ("Hits", pr["total_hits"]),
           ("Sample", f"{len(pr['lines'])} lines drawn from {pr['total_hits']} hits | seed {pr['seed']} | "
                      f"max per document: {pr.get('max_per_doc') or 'no limit'}"
                      + (f" | {cochran_note(pr['cochran'])}" if pr.get("cochran") else "")),
           *(("Changes", x) for x in coding_changes(pr)),
           ("Context", "10 tokens on each side, within the document"),
           ("Coding scheme", " | ".join(f"{d['name']}: " + ", ".join(x["name"] for x in d["categories"])
                                        for d in pr["dimensions"])),
           ("Coders", ", ".join(coders)),
           ("Columns", "line: number in the sample (1 = first drawn); file and document attributes: metadata; "
                       "position: the hit's first token in the corpus, counted from 0; left, node, right: left "
                       "context, hit, right context; <coder>:<dimension>: the category chosen (empty if not "
                       "coded); <coder>:note: the coder's note"),
           ("Project created", pr.get("created") or ""), *export_stamp()]
    data = xlsx.workbook([xlsx.Sheet("Coding", cols, rows), xlsx.parameters_sheet(par)])
    fn = re.sub(r"[^A-Za-z0-9_-]+", "_", pr["name"])[:60] or "coding"
    return xlsx_response(data, f"{fn}.xlsx")


def reading_note(pr):
    sel = (f"{len(pr['documents'])} documents drawn at random (seed {pr['seed']}) from {pr.get('n_eligible')}"
           if pr.get("selection") == "random" else f"all {len(pr['documents'])} documents")
    return f"{sel} of {pr.get('subcorpus_name') or 'Whole corpus'}"


def reading_xlsx(st, pr):
    head, *rows = reading.export_rows(st, pr)
    numeric = {a["name"] for a in st.c.info()["doc_attrs"] if a["type"] == "number"}
    num = {i for i in range(head.index("file") + 1, head.index("start")) if head[i] in numeric}
    rows = ([as_number(v) if i in num and v not in (None, "") else v for i, v in enumerate(row)] for row in rows)
    look = {"coder": (10,), "type": (10,), "file": (28,), "start": (8,), "end": (8,), "tokens": (8,), "text": (70, "left"),
            "note": (40, "left")}
    cols = [xlsx.Column(h, *look.get(h, (14,))) for h in head]
    par = [("Project", pr["name"]), ("Kind", "reading: segments marked in whole documents"),
           *corpus_params(st.c, pr.get("subcorpus")), ("Documents", reading_note(pr)),
           ("Coding scheme", " | ".join(f"{d['name']}: " + ", ".join(x["name"] for x in d["categories"])
                                        for d in pr["dimensions"])),
           ("Coders", ", ".join(pr["codes"])),
           ("Columns", "coder; type: segment (coded) or highlight (a reminder, never analysed); file and document "
                       "attributes: metadata; start, end: positions of the first token and after the last token, "
                       "counted from 0 at the start of the document; tokens: length; text: the words; one column "
                       "per dimension: the category (empty if not coded); colour: of a highlight; note; document "
                       "read: the coder marked the document as read"),
           ("Project created", pr.get("created") or ""), *export_stamp()]
    data = xlsx.workbook([xlsx.Sheet("Segments", cols, rows), xlsx.parameters_sheet(par)])
    fn = re.sub(r"[^A-Za-z0-9_-]+", "_", pr["name"])[:60] or "reading"
    return xlsx_response(data, f"{fn}.xlsx")


# ---------------------------------------------------------------- reading projects (coding whole documents)
class ReadingCreate(BaseModel):
    corpus: str | None = None
    subcorpus: str | None = None
    name: str = ""
    mode: str = "all"               # all | random
    n: int | None = Field(None, ge=1, le=reading.MAX_DOCS)
    seed: int | None = None
    dimensions: list[dict] = []
    coder: str = "A"


class MarkReq(BaseModel):
    corpus: str | None = None
    coder: str
    what: str = "segment"           # segment | highlight
    doc: int | None = None
    s: int | None = None
    e: int | None = None
    codes: dict[str, str | None] | None = None
    note: str | None = None
    color: str | None = None
    to_segment: bool = False


class DoneReq(BaseModel):
    corpus: str | None = None
    coder: str
    doc: int
    done: bool = True


@app.post("/api/reading")
def reading_create(r: ReadingCreate):
    st = _store(r.corpus)
    pr = reading.create(st, r.name, r.subcorpus, r.mode, r.n, r.seed, r.dimensions, r.coder)
    return st.summary(pr)


@app.get("/api/reading/{pid}/doc/{k}")
def reading_doc(pid: str, k: int, coder: str, corpus: str | None = None):
    st = _store(corpus)
    return reading.document(st, st.load(pid), k, coder)


@app.post("/api/reading/{pid}/mark")
def reading_add(pid: str, r: MarkReq):
    st = _store(r.corpus)
    if r.doc is None or r.s is None or r.e is None:
        raise ValueError("A segment needs a document, a start and an end")
    with st.edit(pid) as pr:
        item = reading.add(st, pr, r.coder, r.what, r.doc, r.s, r.e, r.codes, r.note, r.color)
    return item


@app.put("/api/reading/{pid}/mark/{mid}")
def reading_update(pid: str, mid: str, r: MarkReq):
    st = _store(r.corpus)
    with st.edit(pid) as pr:
        item = reading.update(st, pr, r.coder, mid, r.codes, r.note, r.color, r.s, r.e, r.to_segment)
    return item


@app.delete("/api/reading/{pid}/mark/{mid}")
def reading_delete(pid: str, mid: str, coder: str, corpus: str | None = None):
    st = _store(corpus)
    with st.edit(pid) as pr:
        reading.delete(pr, coder, mid)
    return {"ok": True}


@app.post("/api/reading/{pid}/done")
def reading_done(pid: str, r: DoneReq):
    st = _store(r.corpus)
    with st.edit(pid) as pr:
        reading.set_done(pr, r.coder, r.doc, r.done)
    return {"summary": st.summary(pr)}


@app.get("/api/coding/{pid}/project.json")
def coding_export_json(pid: str, corpus: str | None = None):
    pr = _store(corpus).load(pid)
    fn = re.sub(r"[^A-Za-z0-9_-]+", "_", pr["name"])[:60] or "coding"
    return Response(json.dumps(pr, ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{fn}.coding.json"'})


@app.post("/api/coding/import")
async def coding_import(corpus: str | None = None, coders: str | None = None, file: UploadFile = File(...)):
    """coders: a JSON object, for the coders who already have other codes in the project (answer 409):
    {coder: another name, the same name to replace the codes here, or "" to leave theirs out}."""
    st = _store(corpus)
    try:
        choice = json.loads(coders) if coders else {}
    except json.JSONDecodeError:
        choice = None
    if not isinstance(choice, dict):
        raise ValueError("Bad choice of coders")
    try:
        data = json.loads((await file.read()).decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Not a JSON project file") from None
    try:
        pr, how, bad = st.merge_import(data, choice)
    except CoderClash as ex:
        raise HTTPException(409, {"message": str(ex), "coders": ex.coders}) from None
    return {"how": how, "id": pr["id"], "name": pr["name"], "mismatch": bad, "projects": st.list()}


from .manage import make_router  # noqa: E402

manage_router = make_router(registry, DATA_DIR, CONFIG_DIR, enabled=JOBS, desktop=DESKTOP)
app.include_router(manage_router)


@app.post("/api/manage/quit")
def quit_app(request: Request):
    """Desktop app: stop the app (the Quit button, needed when it runs in a browser tab)."""
    if not DESKTOP or app.state.shutdown is None:
        raise HTTPException(403, "Only in the desktop app")
    if request.headers.get("x-corpus-app") != "1":
        raise HTTPException(403, "Missing X-Corpus-App header")
    threading.Timer(0.3, app.state.shutdown).start()
    return {"quitting": True}


# ---------------------------------------------------------------- updates (app/updater.py)
from . import __version__  # noqa: E402
from .updater import Updater, installed_app  # noqa: E402

updater = Updater(CONFIG_DIR, __version__, can_install=DESKTOP and installed_app())


@app.get("/api/update")
def update_status(auto: bool = False, force: bool = False):
    """The latest release compared with this version, asked of GitHub at most once per 6 hours
    unless force=1. auto=1 (sent when the page loads): only in the desktop app, and only if the
    setting allows it."""
    if auto and not (DESKTOP and manage_router.settings.load().get("check_updates", True)):
        return {**updater.status(), "skipped": True}
    return updater.check(force=force)


def _update_guard(request: Request):
    if not DESKTOP:
        raise HTTPException(403, "Only in the desktop app")
    if request.headers.get("x-corpus-app") != "1":
        raise HTTPException(403, "Missing X-Corpus-App header")


@app.post("/api/update/download")
def update_download(request: Request):
    _update_guard(request)
    return updater.download()


@app.post("/api/update/cancel")
def update_cancel(request: Request):
    _update_guard(request)
    return updater.cancel()


@app.post("/api/update/install")
def update_install(request: Request):
    """Start the downloaded installer, then close the app (the installer restarts it)."""
    _update_guard(request)
    jobs = manage_router.jobs
    if jobs is not None and any(j.status in ("queued", "running") for j in jobs.jobs.values()):
        raise HTTPException(409, "A task is still running (building or importing a corpus): wait for it to "
                                 "finish, or cancel it, before updating")
    # the desktop app (app/desktop.py) starts the installer once its server has stopped
    updater.install(CONFIG_DIR / "logs" / "update-install.log", at_exit=app.state.at_exit)
    if app.state.shutdown is not None:
        threading.Timer(1.0, app.state.shutdown).start()
    return {**updater.status(), "installing": True}


# The interface must never come from the web view's cache after an update: the desktop window keeps
# its cache between versions on the same address (http://127.0.0.1:38765/). Without a
# Cache-Control header, Chromium/WebView2 reuses a file without asking for 10% of its age
# (heuristic freshness, RFC 9111 4.2.2), so after an update the window could run the old
# interface on the new server. Hence: no-cache (ask each time; unchanged files cost a 304), and the
# page asks for its scripts and style sheets with ?v=<version>, a new address for each version.
NO_CACHE = {"Cache-Control": "no-cache"}
ASSET_RX = re.compile(r'((?:src|href)="/static/[^"?]+\.(?:js|css))"')


@app.middleware("http")
async def revalidate_interface(request: Request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


@app.get("/")
def index():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    html = ASSET_RX.sub(rf'\1?v={__version__}"', html)
    html = html.replace("<head>", f'<head>\n<meta name="app-version" content="{__version__}">', 1)
    return Response(html, media_type="text/html; charset=utf-8", headers=NO_CACHE)


app.mount("/static", StaticFiles(directory=STATIC), name="static")
