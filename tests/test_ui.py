# SPDX-License-Identifier: GPL-3.0-or-later
"""Browser test of the interface: every page and main view, in the light and the dark theme,
must load and run without a JavaScript error, and every visible text must reach the WCAG 2.1 AA
contrast ratio (SC 1.4.3: 4.5:1, or 3:1 for large text). Runs the real app on the random test
corpus in headless Chromium. Skipped when Playwright or its Chromium is not installed
(pip install playwright && python -m playwright install chromium)."""
import contextlib
import csv
import importlib
import io
import json
import os
import re
import socket
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from corpus_factory import random_docs, write_index  # noqa: E402

AUDIT = "\n".join(line for line in (Path(__file__).parent / "ui" / "contrast.js").read_text(encoding="utf-8").splitlines()
                  if not line.startswith("//"))

# page -> buttons clicked in order (each runs an analysis); the query is "fear"
PAGES = [
    ("dash", []), ("kwic", []), ("freq", ["#fr-run"]), ("wl", ["#wl-run"]), ("coll", ["#c-run"]), ("pat", ["#pt-run"]),
    ("code", []), ("kw", []), ("cmp", ["#cmp-run"]), ("ca", ["#cor-run"]), ("time", ["#t-run", "#u-run"]), ("div", ["#dv-run"]),
    ("lex", []), ("thes", ["#th-run"]), ("subc", []), ("dup", ["#du-run"]), ("info", []), ("corpora", []), ("settings", []), ("help", []),
]


@contextlib.contextmanager
def serve(data: Path):
    """The app on a free local port, with corpus management on (as in the desktop app)."""
    import uvicorn
    os.environ.update(CORPUS_DATA=str(data), CORPUS_CONFIG=str(data / "config"), CORPUS_JOBS="1")
    os.environ.pop("CORPUS_PASSWORD", None)
    import app.main as main
    main = importlib.reload(main)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        srv.should_exit = True
        th.join(10)
        for k in ("CORPUS_CONFIG", "CORPUS_JOBS"):
            os.environ.pop(k, None)


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    data = tmp_path_factory.mktemp("uidata")
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    with serve(data) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            # CHROMIUM_PATH: a Chromium binary to use instead of Playwright's own download
            b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        except Exception as e:  # browser binary not installed
            pytest.skip(f"Chromium for Playwright not available: {e}")
        yield b
        b.close()


APPBAR_JS = """() => {
  const bar = document.querySelector('.appbar').getBoundingClientRect();
  return [...document.querySelectorAll('.appbar > *')].filter(e => e.offsetParent).map(e => [e, e.getBoundingClientRect()])
    .filter(([, r]) => r.top < bar.top - 0.5 || r.bottom > bar.bottom + 0.5)
    .map(([e, r]) => `${e.id || e.className}: ${Math.round(r.top)}-${Math.round(r.bottom)} (bar ${bar.top}-${bar.bottom})`);
}"""


def _outside_appbar(page):
    """Top-bar items that stick out of the bar (the "no corpus yet" pill once took the 30px padding
    of the empty-table cell style and overflowed onto the page)."""
    return page.evaluate(APPBAR_JS)


@pytest.mark.parametrize("colours", ["green", "purple", "orange"])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_pages_run_and_are_legible(server, browser, scheme, colours):
    """Every page, after running its analyses, in each colour scheme (Settings), light and dark."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
    ctx.add_init_script(f'localStorage.setItem("corpus.scheme", JSON.stringify("{colours}"))')
    page = ctx.new_page()
    errors, low = [], {}
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("response", lambda r: errors.append(f"HTTP {r.status} {r.url}") if r.status >= 400 else None)
    # everything (fonts included) is served by the app itself: it works offline
    page.on("request", lambda r: errors.append(f"external request {r.url}") if not r.url.startswith(server) else None)

    def audit(where):
        page.mouse.move(5, 895)   # no hover state
        for o in page.evaluate(AUDIT):
            low.setdefault(f'{o["sel"]} "{o["text"]}" {o["ratio"]}:1 (needs {o["need"]})', []).append(where)

    page.goto(server + "/#kwic")
    page.wait_for_load_state("networkidle")
    assert page.evaluate("[document.documentElement.dataset.scheme, document.documentElement.dataset.mode]") == [colours, scheme]
    assert _outside_appbar(page) == []
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("table.kwic td.node")
    audit("kwic results")
    for name, buttons in PAGES:
        page.evaluate("p => { location.hash = p; }", name)
        page.wait_for_selector(f"#page-{name}.on")
        for sel in buttons:
            page.click(sel)
            page.wait_for_load_state("networkidle")
        page.wait_for_timeout(150)
        audit(name)
        if name == "coll":
            for v in ("network", "groups"):
                page.click(f"#c-view button[data-v={v}]")
                if v == "groups":
                    page.click("#cg-run")
                page.wait_for_load_state("networkidle")
                audit(f"coll {v}")
            page.click("#c-view button[data-v=table]")
        if name == "ca":
            page.select_option("#cor-maptype", "rowp")
            page.select_option("#cor-cluster", "rows")
            page.click("#cor-run")
            page.wait_for_load_state("networkidle")
            audit("ca rows clustered, asymmetric map")
            fills = page.eval_on_selector_all("#cor-map svg text, #cor-dendro svg text, #cor-scree svg text",
                                              "ts => ts.map(t => getComputedStyle(t).fill)")
            assert fills and "rgb(0, 0, 0)" not in fills
        if name == "div":
            page.click("#dv-metric button[data-m=uber]")
            audit("div Über")
            # every label of the box plot must have an explicit fill (black-on-black regression)
            fills = page.eval_on_selector_all("#dv-plot svg text", "ts => ts.map(t => getComputedStyle(t).fill)")
            assert fills and "rgb(0, 0, 0)" not in fills
    # the Help page fits a narrow window without horizontal scrolling
    page.set_viewport_size({"width": 900, "height": 900})
    page.evaluate("location.hash = 'help'")
    page.wait_for_selector("#page-help.on")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    ctx.close()
    assert not errors, "\n".join(errors)
    assert not low, "low contrast:\n" + "\n".join(f"{k} on {', '.join(sorted(set(v)))}" for k, v in low.items())



# ---------------------------------------------------------------- relative-frequency base
# The server returns relative frequencies per million; the base chosen in the top bar (per million,
# 100,000 or 10,000) only rescales what is displayed and exported. Checked on the real interface:
# every relative frequency is the per-million value divided by exactly 10^6 / base, every other
# figure (tests, p-values, scores) is unchanged, and switching the base sends no request.
def _csv(page, table):
    text = page.evaluate("t => csvOf(S.tables[t].cols, S.tables[t].rows)", table)
    return list(csv.reader(io.StringIO(text)))


def _num(v):
    return float(v.replace(",", "")) if v not in ("", "–") else None


def _cells(page, table_sel):
    return page.eval_on_selector_all(f"{table_sel} tbody tr", "rs => rs.map(r => [...r.cells].map(c => c.textContent.trim()))")


def _set_base(page, base):
    page.select_option("#rf-base", str(base))
    page.wait_for_timeout(100)


def _check_scaled(before, after, scaled, div, header_from=None):
    """before/after: CSV rows (header first). Columns whose header is in `scaled` must be divided by
    `div` exactly (correctly rounded quotient of the per-million value); all other columns must be
    byte-identical."""
    hb, ha = before[0], after[0]
    assert len(before) == len(after) and len(hb) == len(ha)
    idx = [i for i, h in enumerate(hb) if h in scaled]
    assert idx, f"no relative-frequency column among {hb}"
    for i, h in enumerate(hb):
        if i in idx:
            assert ha[i] == header_from(h) if header_from else True
        else:
            assert ha[i] == h
    for rb, ra in zip(before[1:], after[1:]):
        for i, (vb, va) in enumerate(zip(rb, ra)):
            if i in idx and vb != "":
                assert float(va) == float(vb) / div, (hb[i], vb, va)
            else:
                assert va == vb, (hb[i], vb, va)


def test_word_list_page(server, browser, tmp_path):
    """Word list: runs when the page opens; n-gram options; pages; whole-list CSV; the P button
    shows as many concordance lines as the frequency; n-gram size on the Keywords page."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.goto(server + "/#wl")
    page.wait_for_selector("#wl-table tbody tr td.num")
    assert page.is_hidden("#wl-skip-l") and page.is_hidden("#wl-sent-l")
    assert "distinct word forms" in page.text_content("#wl-summary")
    page.select_option("#wl-n", "2")
    assert page.is_visible("#wl-skip-l") and page.input_value("#wl-min") == "2"
    page.select_option("#wl-skip", "1")
    page.click("#wl-run")
    page.wait_for_function("() => document.querySelector('#wl-summary').textContent.includes('1-skip-2-grams')")
    cells = page.locator("#wl-table tbody tr").first.locator("td")
    item, freq = cells.nth(2).text_content(), int(cells.nth(3).text_content().replace(",", ""))
    assert " " in item and freq >= 2
    # next page: ranks go on from 101
    page.click("#wl-pager button:has-text('Next')")
    page.wait_for_function("r => document.querySelector('#wl-table tbody tr td:nth-child(2)')?.textContent === r", arg="101")
    # CSV: the whole list
    total = int(re.search(r"([\d,]+) listed", page.text_content("#wl-summary")).group(1).replace(",", ""))
    with page.expect_download() as dl:
        page.click("#wl-csv")
    rows = list(csv.reader(io.StringIO(Path(dl.value.path()).read_text(encoding="utf-8-sig"))))
    assert rows[0][0].startswith("# ") and len(rows) == total + 2
    assert rows[2][0] == item and int(rows[2][1]) == freq
    # concordance of the first n-gram
    page.click("#wl-pager button:has-text('«')")
    page.wait_for_function("r => document.querySelector('#wl-table tbody tr td:nth-child(2)')?.textContent === r", arg="1")
    page.locator("#wl-table tbody tr").first.locator(".pn-btn").click()
    page.wait_for_selector("#page-kwic.on table.kwic td.node")
    hits = int(re.search(r"([\d,]+) hits?", page.text_content("#k-hits")).group(1).replace(",", ""))
    assert hits == freq
    # keywords: n-gram size and skipped tokens
    page.evaluate("location.hash = 'kw'")
    page.wait_for_selector("#page-kw.on")
    assert page.is_hidden("#kw-skip-l")
    page.select_option("#kw-n", "3")
    assert page.is_visible("#kw-skip-l")
    assert errors == []
    ctx.close()


def test_collocation_measures_cut_off_and_cpn(server, browser):
    """Collocations: a measure of Brezina et al. (2015) as sort adds its column, the cut-off keeps the
    rows at or above it, the CPN is shown and goes into the CSV, the network and its SVG."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.goto(server + "/#kwic")
    page.wait_for_load_state("networkidle")
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node")
    page.evaluate("location.hash = 'coll'")
    page.wait_for_selector("#page-coll.on")
    page.fill("#c-minab", "1")
    page.fill("#c-minb", "1")
    heads = lambda: page.eval_on_selector_all("#c-table thead th", "ts => ts.map(t => t.textContent.replace(/ [▾▴]$/, ''))")
    page.wait_for_function("() => document.querySelector('#c-summary').textContent.includes('CPN')")   # runs on entry
    page.click("#c-run")
    page.wait_for_function("() => document.querySelector('#c-summary').textContent.includes('9a-LogDice(no cut-off), L5-R5, C1-NC1')")
    assert "MI2" not in heads() and "logDice" in heads()
    page.select_option("#c-sort", "mi2")
    page.fill("#c-minstat", "4")
    page.click("#c-run")
    page.wait_for_function("() => document.querySelector('#c-summary').textContent.includes('4a-MI2(4)')")
    h = heads()
    assert "MI2" in h and "Dice" not in h
    col = h.index("MI2")
    vals = [float(t.replace(",", "")) for t in page.eval_on_selector_all(
        f"#c-table tbody tr td:nth-child({col + 1})", "ts => ts.map(t => t.textContent)")]
    assert vals and min(vals) >= 4 and vals == sorted(vals, reverse=True)
    with page.expect_download() as dl:
        page.click("#c-csv")
    text = Path(dl.value.path()).read_text(encoding="utf-8-sig")
    first, header = text.splitlines()[:2]
    assert "CPN (Brezina, McEnery & Wattam 2015): 4a-MI2(4), L5-R5, C1-NC1" in first
    for k in ("MU", "MI2", "z-score", "Dice", "Log Ratio", "MS", "ΔP coll.|node", "ΔP node|coll."):
        assert k in header.split(","), k
    page.click("#c-view button[data-v=network]")
    page.wait_for_selector("#net svg .nd")
    page.locator("#net svg .nd").nth(1).click()
    assert "MI2" in page.text_content("#net-side")
    with page.expect_download() as dl:
        page.click("#n-svg")
    assert "CPN: 4a-MI2(4)" in Path(dl.value.path()).read_text(encoding="utf-8-sig")
    assert errors == []
    ctx.close()


def test_frequency_dispersion_plot_and_documents(server, browser):
    """Frequency: dispersion plot lanes, one small plot per document, documents without hits."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.goto(server + "/#kwic")
    page.wait_for_load_state("networkidle")
    page.fill("#q-basic", "idea")             # in 39 of the 61 documents
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node")
    page.evaluate("location.hash = 'freq'")
    page.wait_for_selector("#fr-plot svg text.lab")
    lanes = page.eval_on_selector_all("#fr-plot svg text.lab", "ts => ts.map(t => t.firstChild.textContent)")
    rows = page.eval_on_selector_all("#fr-table tbody tr td:nth-child(2)", "ts => ts.map(t => t.textContent)")
    assert [re.sub(r" \([\d,]+\)$", "", x) for x in lanes] == rows
    assert page.is_hidden("#fr-zero-l")
    page.select_option("#fr-by", "doc")
    page.wait_for_selector("#fr-table svg.mini-disp")
    assert page.is_visible("#fr-zero-l")
    n_hits = page.locator("#fr-table tbody tr").count()
    assert page.locator("#fr-table svg.mini-disp").count() == n_hits
    assert page.eval_on_selector_all("#fr-plot svg text.lab", "ts => ts.length") == 1
    page.check("#fr-zero")
    docs = page.evaluate("() => S.info.docs")
    page.wait_for_function("n => document.querySelectorAll('#fr-table tbody tr').length === n", arg=docs)
    assert n_hits < docs
    assert page.locator("#fr-table svg.mini-disp").count() == n_hits         # no plot for a document without hits
    assert errors == []
    ctx.close()


def test_frequency_progression_views(server, browser):
    """Frequency > dispersion plot: cumulative and density views of several queries, their scale,
    bandwidth, legend and CSV."""
    import json as _json
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    errors, sent = [], []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("request", lambda r: sent.append(_json.loads(r.post_data)) if r.url.endswith("/api/progression") else None)
    page.goto(server + "/#kwic")
    page.wait_for_load_state("networkidle")
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node")
    page.evaluate("location.hash = 'freq'")
    page.wait_for_selector("#fr-plot svg text.lab")
    assert page.is_hidden("#fr-pq") and page.is_hidden("#fr-bw") and page.is_hidden("#fr-pcsv")
    assert "1,000 equal parts" in page.text_content("#fr-plot-hint")
    page.select_option("#fr-pview", "cumulative")
    page.wait_for_selector("svg.prog-plot path")
    assert page.text_content("#fr-plot-title") == "Progression: cumulative frequency"
    assert page.locator("svg.prog-plot path").count() == 1 and page.is_visible("#fr-pq")
    page.fill("#fr-pq", "hope\nwar")
    page.click("#fr-pgo")
    page.wait_for_function("document.querySelectorAll('svg.prog-plot path').length === 3")
    assert sent[-1]["queries"] == ["hope", "war"] and sent[-1]["bandwidth"] is None and sent[-1]["query"] == "fear"
    keys = page.eval_on_selector_all(".prog-key b", "bs => bs.map(b => b.textContent)")
    assert keys == ["fear", "hope", "war"]
    page.select_option("#fr-pscale", "share")          # redrawn without a new request
    assert len(sent) == 2 and page.locator("svg.prog-plot line[stroke-dasharray]").count() == 1
    with page.expect_download() as dl:
        page.click("#fr-pcsv")
    lines = Path(dl.value.path()).read_text(encoding="utf-8-sig").splitlines()
    assert lines[3] == 'position,"fear","hope","war"' and lines[4].startswith("0.0,0,0,0") and len(lines) == 4 + 1001
    page.select_option("#fr-pview", "density")
    page.wait_for_selector(".prog-key")
    assert "Silverman's rule of thumb" in page.text_content(".prog-legend") and page.is_visible("#fr-bw")
    page.fill("#fr-bw", "200")
    page.press("#fr-bw", "Enter")
    page.wait_for_function("document.querySelector('.prog-legend').textContent.includes('h = 200 tokens (given)')")
    assert sent[-1]["bandwidth"] == 200
    assert page.locator("svg.prog-plot line[stroke-dasharray]").count() == 3     # each query's mean rate
    page.select_option("#fr-pview", "barcode")
    page.wait_for_selector("#fr-plot svg text.lab")
    assert errors == []
    ctx.close()


def test_info_page_layout(server, browser):
    """Corpus info: one attribute at a time (first 20 values, Show all, find a value), wrapped values
    and no box that scrolls sideways; then Metadata, then the exports."""
    ctx = browser.new_context(viewport={"width": 1024, "height": 800})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.goto(server + "/#info")
    page.wait_for_selector("#page-info.on .info-sizes-card")
    sizes = page.evaluate("S.info.sizes")
    tabs = page.locator(".info-attrs button")
    assert tabs.count() == len(sizes) >= 2
    assert page.locator(".info-attrs button[aria-selected=true]").count() == 1
    for i, attr in enumerate(sizes):
        tabs.nth(i).click()
        n = len(sizes[attr])
        assert page.locator(".info-size-table tbody tr").count() == min(n, 20), attr
        assert page.locator(".info-filter").count() == (1 if n > 20 else 0)
        if n > 20:
            page.click(".info-sizes .row button")
            assert page.locator(".info-size-table tbody tr").count() == n
            page.click(".info-sizes .row button")
            assert page.locator(".info-size-table tbody tr").count() == 20
            v = sizes[attr][-1]["value"]
            page.fill(".info-filter", v)
            vals = page.eval_on_selector_all(".info-size-table td.val", "tds => tds.map(t => t.textContent)")
            assert vals and v in vals and all(v.lower() in x.lower() for x in vals)
            assert page.is_hidden(".info-sizes .row button")
            page.fill(".info-filter", "zzz-no-such-value")
            assert "No value" in page.inner_text(".info-size-table tbody")
    # order of the cards, and nothing that scrolls sideways inside the page
    order = page.evaluate("[...document.querySelectorAll('#page-info .card h2')].map(h => h.textContent)")
    assert order.index("Documents and tokens by attribute") < order.index("Metadata") < order.index("Export the corpus")
    sideways = page.evaluate("""() => [...document.querySelectorAll('#page-info *')].filter(e => e.scrollWidth > e.clientWidth + 1
        && ['auto', 'scroll'].includes(getComputedStyle(e).overflowX)).map(e => e.id || e.className)""")
    assert sideways == []
    assert errors == []
    ctx.close()


def test_export_card(server, browser):
    """Corpus info > Export: the link follows the choices; the files downloaded are the exports."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.goto(server + "/#info")
    page.wait_for_selector("#ex-go")
    assert page.get_attribute("#ex-go", "href") == "/api/export?corpus=rand&format=vert&struct=doc"
    assert page.is_visible("#ex-struct") and "Sketch Engine" in page.text_content("#ex-help")
    with page.expect_download() as dl:
        page.click("#ex-go")
    assert dl.value.suggested_filename == "random-corpus.vert"
    v = Path(dl.value.path()).read_text(encoding="utf-8-sig")
    assert v.startswith('<doc id="d1" file="A/2000_000.txt"') and v.count("<doc ") == 61
    page.select_option("#ex-format", "xml")
    assert page.is_hidden("#ex-struct") and "LancsBox" in page.text_content("#ex-help")
    with page.expect_download() as dl:
        page.click("#ex-go")
    assert dl.value.suggested_filename == "random-corpus-xml.zip"
    assert len(zipfile.ZipFile(dl.value.path()).namelist()) == 61
    assert errors == []
    ctx.close()


def test_structure_and_meet_queries_from_the_basic_field(server, browser):
    """<doc/> containing, <s/> containing and MU queries typed in the Basic field run as CQL; a match
    longer than the KWIC shows (a whole document) ends with the number of tokens left."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)

    def run(q):
        page.goto(server + "/#kwic")
        page.reload()                            # the form again, not the results of the last query
        page.wait_for_load_state("networkidle")
        if page.is_hidden("#q-basic"):            # a CQL query leaves the form on its Advanced tab
            page.click("[data-ftab=basic]")
        page.fill("#q-basic", q)
        with page.expect_response(lambda r: r.url.endswith("/api/kwic") and r.request.method == "POST") as resp:
            page.press("#q-basic", "Enter")
        assert resp.value.ok and resp.value.request.post_data_json["qtype"] == "cql", q
        total = resp.value.json()["total"]
        page.wait_for_function("n => (document.querySelector('#k-hits').textContent.match(/([\\d,]+) hits?/) || [])[1]"
                               "?.replace(/,/g, '') === String(n)", arg=total)
        assert page.is_hidden("#error")
        return total

    def api(q):
        req = urllib.request.Request(server + "/api/kwic", method="POST", headers={
            "Content-Type": "application/json", "X-Corpus-App": "1"}, data=json.dumps({"query": q, "qtype": "cql"}).encode())
        return json.loads(urllib.request.urlopen(req).read())

    for q in ['<doc/> containing [lemma="fear"]', '<s/> containing [lemma="fear"] !containing [lc="the"]',
              '(meet [lemma="fear"] [pos="NOUN|ADJ"] -2 2)', 'MU(union "fear" "hope")']:
        assert run(q) == api(q)["total"] > 0, q
        if q.startswith("<doc"):
            more = page.locator("table.kwic td.node .node-more")
            assert more.count() > 0 and re.fullmatch(r" … \(\+[\d,]+ tokens\)", more.first.text_content())
    assert errors == []
    ctx.close()


def test_concordance_and_coding_excel_downloads(server, browser):
    """Concordance > Download: a menu with CSV and Excel; the workbook holds the same lines as the
    CSV, then the parameters. Coding > Excel downloads the project's workbook."""
    from openpyxl import load_workbook
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.goto(server + "/#kwic")
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node")
    hits = int(re.search(r"([\d,]+) hits?", page.text_content("#k-hits")).group(1).replace(",", ""))
    assert page.is_hidden("#menu-download")
    page.click("[data-menu=download]")
    assert page.is_visible("#menu-download [data-dl=xlsx]")
    with page.expect_download() as dl:
        page.click("#menu-download [data-dl=csv]")
    assert dl.value.suggested_filename == "concordance.csv" and page.is_hidden("#menu-download")
    rows = list(csv.reader(io.StringIO(Path(dl.value.path()).read_text(encoding="utf-8-sig"))))
    page.click("[data-menu=download]")
    with page.expect_download() as dl:
        page.click("#menu-download [data-dl=xlsx]")
    assert dl.value.suggested_filename == "concordance.xlsx" and page.is_hidden("#menu-download")
    wb = load_workbook(io.BytesIO(Path(dl.value.path()).read_bytes()))
    assert wb.sheetnames == ["Concordance", "Parameters"]
    sheet = [list(r) for r in wb["Concordance"].iter_rows(values_only=True)]
    assert len(sheet) == len(rows) == hits + 1 and sheet[0] == rows[0] == ["line", "file", "id", "left", "node", "right"]
    assert [[v or "" for v in r[-3:]] for r in sheet[1:]] == [r[-3:] for r in rows[1:]]
    par = dict(list(wb["Parameters"].iter_rows(values_only=True))[1:])
    assert par["Query"] == "fear" and par["Hits"] == hits
    # coding project: the Excel button
    req = urllib.request.Request(server + "/api/coding", method="POST", headers={"Content-Type": "application/json",
                                 "X-Corpus-App": "1"}, data=json.dumps({"query": "fear", "qtype": "simple",
                                 "name": "Excel test", "sample_size": 5, "seed": 1,
                                 "dimensions": [{"name": "Sense", "categories": [{"name": "x"}]}]}).encode())
    pid = json.loads(urllib.request.urlopen(req).read())["id"]
    page.evaluate("location.hash = 'code'")
    page.wait_for_selector("#page-code.on")
    page.select_option("#cd-proj", pid)
    page.wait_for_function("() => !document.querySelector('#cd-xlsx').disabled")
    with page.expect_download() as dl:
        page.click("#cd-xlsx")
    assert dl.value.suggested_filename == "Excel_test.xlsx"
    wb = load_workbook(io.BytesIO(Path(dl.value.path()).read_bytes()))
    assert wb.sheetnames == ["Coding", "Parameters"] and wb["Coding"].max_row == 6
    urllib.request.urlopen(urllib.request.Request(server + f"/api/coding/{pid}", method="DELETE",
                                                  headers={"X-Corpus-App": "1"}))
    assert errors == []
    ctx.close()


def _api(server, path, body=None, method=None):
    req = urllib.request.Request(server + path, method=method or ("POST" if body is not None else "GET"),
                                 headers={"Content-Type": "application/json", "X-Corpus-App": "1"},
                                 data=json.dumps(body).encode() if body is not None else None)
    return json.loads(urllib.request.urlopen(req).read())


def _watch(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("response", lambda r: errors.append(f"HTTP {r.status} {r.url}") if r.status >= 400 else None)
    return errors


def test_sidebar_collapses_off_the_dashboard(server, browser):
    """The menu shows its labels on the dashboard only; elsewhere its icons, and the menu button
    opens it over the page until a click elsewhere or a change of page."""
    ctx = browser.new_context(viewport={"width": 1366, "height": 900})
    page = ctx.new_page()
    errors = _watch(page)
    width = "() => Math.round(document.querySelector('#sidebar').getBoundingClientRect().width)"
    label = "() => getComputedStyle(document.querySelector('#sidebar a[data-page=kwic] span')).display"
    margin = "() => parseFloat(getComputedStyle(document.querySelector('main')).marginLeft)"
    page.goto(server + "/#dash")
    page.wait_for_selector("#page-dash.on")
    assert page.evaluate(width) == 224 and page.evaluate(label) != "none"
    # the app icon is the menu button: no separate menu icon in the top bar
    assert page.eval_on_selector("#menu-btn", "b => b.classList.contains('logo-mark')")
    assert page.query_selector(".appbar .menu-btn") is None
    page.click("#menu-btn")                        # full menu: stays as it is
    assert page.evaluate(width) == 224 and page.get_attribute("#menu-btn", "aria-expanded") == "false"
    page.click("#sidebar a[data-page=kwic]")
    page.wait_for_selector("#page-kwic.on")
    page.wait_for_timeout(250)
    assert page.evaluate(width) == 84 and page.evaluate(label) == "none" and page.evaluate(margin) == 84
    assert page.get_attribute("#sidebar a[data-page=kwic]", "title") == "Concordance"
    page.click("#menu-btn")
    assert page.evaluate(width) == 224 and page.evaluate(label) != "none"
    assert page.get_attribute("#menu-btn", "aria-expanded") == "true" and page.evaluate(margin) == 84   # over the page
    assert _outside_appbar(page) == []
    page.mouse.click(900, 130)                     # elsewhere: closes
    assert page.evaluate(width) == 84 and page.get_attribute("#menu-btn", "aria-expanded") == "false"
    page.click("#menu-btn")
    page.click("#sidebar a[data-page=freq]")       # a page from the opened menu: closes it
    page.wait_for_selector("#page-freq.on")
    assert page.evaluate(width) == 84
    page.click("#menu-btn")
    page.click("#sidebar a[data-page=dash]")
    page.wait_for_selector("#page-dash.on")
    assert page.evaluate(width) == 224
    # wide screens: the page uses the whole width (no maximum width)
    page.set_viewport_size({"width": 2560, "height": 1200})
    page.goto(server + "/#cmp")
    page.wait_for_selector("#page-cmp.on")
    right = page.evaluate("() => document.querySelector('#page-cmp .opts-card').getBoundingClientRect().right")
    assert right > 2560 - 60, right
    assert errors == []
    ctx.close()


# Rows whose left context's last character is cut off (it must end next to the node).
LEFT_END_VISIBLE_JS = """() => [...document.querySelectorAll('table.kwic tbody td.left .kx')].filter(kx => {
  const w = document.createTreeWalker(kx, NodeFilter.SHOW_TEXT, { acceptNode: n => n.data.trim() ? 1 : 2 });
  let t = null; for (let x = w.nextNode(); x; x = w.nextNode()) t = x;
  if (!t) return false;
  const i = t.data.trimEnd().length - 1, r = document.createRange(); r.setStart(t, i); r.setEnd(t, i + 1);
  const c = r.getBoundingClientRect(), b = kx.getBoundingClientRect();
  return c.right > b.right + 1 || c.left < b.left - 1;
}).length ? ['cut'] : []"""


# The left context ends, and the node and the right context begin, on the same line of the row.
ALIGN_JS = """sel => [...document.querySelectorAll(sel + ' tbody tr')].filter(tr => tr.querySelector('td.left .kx')).map(tr => {
  const edge = (box, last) => {
    const w = document.createTreeWalker(box, NodeFilter.SHOW_TEXT, { acceptNode: n => n.data.trim() && !n.parentElement.closest('sub') ? 1 : 2 });
    let t = w.nextNode(); if (!t) return null;
    if (last) for (let x = w.nextNode(); x; x = w.nextNode()) t = x;
    const i = last ? t.data.trimEnd().length - 1 : t.data.length - t.data.trimStart().length;
    const r = document.createRange(); r.setStart(t, i); r.setEnd(t, i + 1); return r.getBoundingClientRect();
  };
  const [l, n, r] = ['left', 'node', 'right'].map(k => tr.querySelector(`td.${k} .kx`));
  const lh = parseFloat(getComputedStyle(l).lineHeight);
  return { left: edge(l, true)?.bottom, node: edge(n, false)?.bottom, right: edge(r, false)?.bottom,
           lines: Math.round(l.getBoundingClientRect().height / lh), rlines: Math.round(r.getBoundingClientRect().height / lh) };
})"""


# left contexts of the one-line KWIC: the words shown that start before the cell's left edge (cut)
LEFT_WHOLE_WORDS_JS = """() => [...document.querySelectorAll('table.kwic td.left .kx')].flatMap(kx => {
  const left = kx.getBoundingClientRect().left;
  return [...kx.firstElementChild.children].filter(t => !t.hidden && t.getBoundingClientRect().left < left - 0.5).map(t => t.textContent);
})"""


def _check_aligned(rows):
    assert rows
    for r in rows:
        ys = [y for y in (r["left"], r["node"], r["right"]) if y is not None]
        assert max(ys) - min(ys) < 1.5, r


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_kwic_columns_resize_and_contexts_wrap(server, browser, scheme):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
    page = ctx.new_page()
    errors = _watch(page)
    page.goto(server + "/#kwic")
    page.evaluate("localStorage.removeItem('corpus.cols.kwic'); localStorage.removeItem('corpus.view');"
                  "localStorage.setItem('corpus.details', JSON.stringify({place: 'column'}))")   # the Source column
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node .kx")
    assert page.eval_on_selector_all("table.kwic thead th", "ths => ths.map(t => t.textContent)") == \
        ["#", "Source", "Left context", "Node", "Right context"]
    page.click("[data-menu=view]")
    page.fill("#ctx", "40")
    page.dispatch_event("#ctx", "change")
    page.wait_for_load_state("networkidle")
    page.mouse.click(1200, 100)
    page.wait_for_timeout(300)
    rows = page.evaluate(ALIGN_JS, "table.kwic")
    assert all(r["lines"] <= 1 and r["rlines"] <= 1 for r in rows), rows    # one line per hit, however long the context…
    _check_aligned(rows)
    # …the left context is cut at its start, so its end (next to the node) stays visible
    assert page.evaluate(LEFT_END_VISIBLE_JS) == []
    # it is cut before a whole word (an ellipsis shows the cut): no word is half visible
    assert page.evaluate("() => [...document.querySelectorAll('table.kwic td.left .kx')].some(kx => kx.classList.contains('cut'))")
    assert page.evaluate(LEFT_WHOLE_WORDS_JS) == []
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    for o in page.evaluate(AUDIT):
        raise AssertionError(f"low contrast: {o}")
    # drag the right edge of the left context's header 120 px to the right
    col = "() => Math.round(document.querySelector('table.kwic thead th.left').getBoundingClientRect().width)"
    w0 = page.evaluate(col)
    grip = page.locator("table.kwic thead th.left .col-grip").bounding_box()
    x, y = grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 60, y)
    page.mouse.move(x + 120, y)
    page.mouse.up()
    page.wait_for_timeout(100)
    assert abs(page.evaluate(col) - (w0 + 120)) <= 2
    saved = page.evaluate("JSON.parse(localStorage.getItem('corpus.cols.kwic'))")
    assert set(saved) == {"n", "ref", "left", "node", "right"} and abs(saved["left"] - (w0 + 120)) <= 2
    _check_aligned(page.evaluate(ALIGN_JS, "table.kwic"))
    # the widths are kept for the next results; a double-click restores the defaults
    page.click("#k-pager button:has-text('Next')")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)
    assert abs(page.evaluate(col) - (w0 + 120)) <= 2
    page.dblclick("table.kwic thead th.left .col-grip")
    assert page.evaluate("localStorage.getItem('corpus.cols.kwic')") == "null" and abs(page.evaluate(col) - w0) <= 2
    # shade alternate lines: a setting kept between pages and sessions
    page.click("[data-menu=view]")
    page.check("#menu-view .zebra-opt")
    bg = "n => getComputedStyle(document.querySelector(`table.kwic tbody tr:nth-child(${n})`)).backgroundColor"
    assert page.evaluate(bg, 2) != page.evaluate(bg, 1)
    assert page.evaluate("localStorage.getItem('corpus.zebra')") == "true"
    page.uncheck("#menu-view .zebra-opt")
    assert page.evaluate(bg, 2) == page.evaluate(bg, 1)
    page.click("[data-menu=view]")
    # paragraph lines: one cell per line, the contexts run on as wrapped text, no column header
    page.click("[data-menu=view]")
    page.select_option("#kwic-layout", "para")
    page.wait_for_selector("table.kwic.sentence td.sent")
    assert page.query_selector("table.kwic thead") is None
    assert page.evaluate("() => Math.max(...[...document.querySelectorAll('table.kwic td.sent')].map(td => td.getBoundingClientRect().height))") > 40
    page.select_option("#kwic-layout", "line")
    page.wait_for_selector("table.kwic thead")
    # the sentence view has no column header either
    page.click("#view-mode button[data-v=sentence]")
    page.wait_for_selector("table.kwic.sentence td.sent")
    assert page.query_selector("table.kwic thead") is None
    page.click("[data-menu=view]")
    page.click("#view-mode button[data-v=kwic]")
    page.wait_for_selector("table.kwic thead")
    page.evaluate("localStorage.removeItem('corpus.view'); localStorage.removeItem('corpus.details')")
    assert errors == []
    ctx.close()


# the source of each line (document number, file, metadata), shown above it in small type
DETAILS_JS = """sel => [...document.querySelectorAll(sel + ' tbody tr.kmeta')].map(tr => ({
  text: tr.textContent, next: tr.nextElementSibling?.matches('tr:not(.kmeta)') && !!tr.nextElementSibling.querySelector('td.node'),
  h: tr.getBoundingClientRect().height, size: parseFloat(getComputedStyle(tr.cells[0]).fontSize),
  lineSize: parseFloat(getComputedStyle(tr.nextElementSibling.querySelector('td.node')).fontSize),
  span: tr.cells[0].colSpan, cols: tr.nextElementSibling.cells.length }))"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_line_details_above_kwic_and_coding_lines(server, browser, scheme):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
    page = ctx.new_page()
    errors = _watch(page)
    page.goto(server + "/#kwic")
    page.evaluate("localStorage.removeItem('corpus.details'); localStorage.removeItem('corpus.view'); localStorage.removeItem('corpus.zebra')")
    page.reload()
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node .kx")
    # default: above each line, no Source column; one small row per hit, over the whole width
    assert page.eval_on_selector_all("table.kwic thead th", "ths => ths.map(t => t.textContent)") == \
        ["#", "Left context", "Node", "Right context"]
    rows = page.evaluate(DETAILS_JS, "table.kwic")
    n_hits = page.locator("table.kwic tbody td.node").count()
    assert len(rows) == n_hits > 1
    first = _api(server, "/api/kwic", {"query": "fear", "qtype": "simple", "page": 1, "page_size": 50})["lines"][0]
    assert rows[0]["text"].startswith(f"doc #{first['doc'] + 1} • {first['meta']['file']}")
    for r in rows:
        assert r["next"] and r["span"] == r["cols"] and r["size"] < r["lineSize"] and r["h"] < 30, r
    _check_aligned(page.evaluate(ALIGN_JS, "table.kwic"))
    for o in page.evaluate(AUDIT):
        raise AssertionError(f"low contrast: {o}")
    # View menu: choose the details; position in the document; a metadata attribute with its label
    page.click("[data-menu=view]")
    keys = page.eval_on_selector_all("#menu-view .det-keys input", "is => is.map(i => [i.value, i.checked])")
    assert keys[:3] == [["doc", True], ["file", True], ["dpos", False]]
    page.uncheck("#menu-view .det-keys input[value=file]")
    page.check("#menu-view .det-keys input[value=dpos]")
    attr = next(k for k, on in keys[3:] if not on and first["meta"].get(k))
    page.check(f"#menu-view .det-keys input[value='{attr}']")
    text = page.evaluate(DETAILS_JS, "table.kwic")[0]["text"]
    assert first["meta"]["file"] not in text and f"token {first['dpos']:,}" in text
    label = page.evaluate("n => attrLabel(n)", attr)
    assert f"{label}: {first['meta'][attr]}" in text
    assert page.evaluate("JSON.parse(localStorage.getItem('corpus.details')).keys").count("dpos") == 1
    # the coding toolbar shows the same settings
    assert page.evaluate("[...document.querySelectorAll('#cd-code .det-keys input')].filter(i => i.checked).map(i => i.value)") == \
        page.evaluate("[...document.querySelectorAll('#menu-view .det-keys input')].filter(i => i.checked).map(i => i.value)")
    # shading: the two rows of a hit share a colour, the next hit differs
    page.check("#menu-view .zebra-opt")
    bg = "n => getComputedStyle(document.querySelector(`table.kwic tbody tr:nth-child(${n})`)).backgroundColor"
    assert page.evaluate(bg, 1) == page.evaluate(bg, 2) != page.evaluate(bg, 3) == page.evaluate(bg, 4)
    page.uncheck("#menu-view .zebra-opt")
    # sentence view: also above
    page.click("#view-mode button[data-v=sentence]")
    page.wait_for_selector("table.kwic.sentence td.sent")
    assert page.locator("table.kwic tbody tr.kmeta").count() == n_hits
    if not page.is_visible("#menu-view"):
        page.click("[data-menu=view]")
    page.click("#view-mode button[data-v=kwic]")
    page.wait_for_selector("table.kwic thead")
    # in a column: the Source column, with the same details
    if not page.is_visible("#menu-view"):
        page.click("[data-menu=view]")
    page.select_option("#menu-view .det-place", "column")
    page.wait_for_selector("table.kwic thead th:has-text('Source')")
    assert page.locator("table.kwic tbody tr.kmeta").count() == 0
    assert f"token {first['dpos']:,}" in page.text_content("table.kwic tbody td.ref")
    page.select_option("#menu-view .det-place", "above")
    page.wait_for_selector("table.kwic tbody tr.kmeta")
    # clicking the details opens the document around the hit
    if page.is_visible("#menu-view"):
        page.click("[data-menu=view]")
    page.click("table.kwic tbody tr.kmeta td >> nth=0")
    page.wait_for_selector("#drawer:not([hidden]) .hit")
    page.click("#drawer-close")

    # coding table: one details row above each line, kept out of the line's own row
    pid = _api(server, "/api/coding", {"query": "fear", "qtype": "simple", "name": f"Details {scheme}", "sample_size": 6,
                                       "seed": 2, "dimensions": [{"name": "Sense", "categories": [{"name": "a"}, {"name": "b"}]}]})["id"]
    page.goto(server + "/#code")
    page.wait_for_selector("#page-code.on")
    page.wait_for_load_state("networkidle")
    page.select_option("#cd-proj", pid)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("id => CD.proj?.id === id", arg=pid)
    page.wait_for_selector("#cd-lines tr.kmeta")
    view = _api(server, f"/api/coding/{pid}")["view"]
    metas = page.eval_on_selector_all("#cd-lines tbody tr.kmeta", "ts => ts.map(t => [t.textContent, t.nextElementSibling.dataset.i])")
    assert len(metas) == 6
    for text, i in metas:
        v = view[int(i)]
        assert text.startswith(f"doc #{v['doc'] + 1}") and f"token {v['dpos']:,}" in text
    assert page.eval_on_selector_all("#cd-lines thead th", "ths => ths.map(t => t.textContent)")[0] == "#"
    # the active line's details are marked with it
    page.keyboard.press("ArrowDown")
    act = page.get_attribute("#cd-lines tr.active", "data-i")
    assert page.evaluate("i => getComputedStyle(document.querySelector(`#cd-lines tr[data-i='${i}']`).previousElementSibling).boxShadow", act) != "none"
    for o in page.evaluate(AUDIT):
        raise AssertionError(f"low contrast: {o}")
    # the toolbar's menu: in a column
    page.click("#cd-code details.det-menu > summary")
    page.select_option("#cd-code .det-place", "column")
    page.wait_for_function("() => !document.querySelector('#cd-lines tr.kmeta')")
    assert page.eval_on_selector_all("#cd-lines thead th", "ths => ths.map(t => t.textContent)")[0] == "# and source"
    page.evaluate("localStorage.removeItem('corpus.details')")
    assert errors == []
    ctx.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_coding_menu_of_categories_removed_lines_and_saved_dimensions(server, browser, scheme):
    dims = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "concern"}, {"name": "other"}]},
            {"name": "Animacy", "categories": [{"name": "human"}, {"name": "non-human"}]}]
    pid = _api(server, "/api/coding", {"query": "fear", "qtype": "simple", "name": f"Menu {scheme}", "sample_size": 12,
                                       "seed": 4, "dimensions": dims})["id"]
    ctx = browser.new_context(viewport={"width": 1366, "height": 900}, color_scheme=scheme)
    page = ctx.new_page()
    errors = _watch(page)
    page.goto(server + "/#code")
    page.wait_for_selector("#page-code.on")
    page.wait_for_load_state("networkidle")       # the first project shown, then the one selected
    page.select_option("#cd-proj", pid)
    page.wait_for_load_state("networkidle")
    page.wait_for_function("id => CD.proj?.id === id", arg=pid)    # not the project shown first
    page.wait_for_selector("#cd-lines td.cats .cat-pick")
    # one button per dimension and line; the categories open on click
    assert page.eval_on_selector_all("#cd-lines tbody tr:nth-child(1 of [data-i]) .cat-pick", "bs => bs.map(b => b.textContent)") == ["choose▾"] * 2
    assert page.query_selector("#cd-lines button.cat") is None
    page.click("#cd-lines tbody tr:nth-child(1 of [data-i]) td.cats[data-d='0'] .cat-pick")
    assert page.eval_on_selector_all("#cat-menu .cat-opt", "os => os.map(o => o.textContent)") == ["emotion1", "concern2", "other3"]
    for o in page.evaluate(AUDIT):
        raise AssertionError(f"low contrast: {o}")
    with page.expect_response(lambda r: r.url.endswith("/code") and r.ok):
        page.click("#cat-menu .cat-opt:nth-child(2)")
    assert page.query_selector("#cat-menu") is None
    first = page.get_attribute("#cd-lines tbody tr:nth-child(1 of [data-i])", "data-i")
    pr = _api(server, f"/api/coding/{pid}")
    sense = pr["dimensions"][0]
    assert pr["codes"]["A"][first][sense["id"]] == sense["categories"][1]["id"]
    assert page.text_content(f"#cd-lines tr[data-i='{first}'] td.cats[data-d='0'] .cat-pick") == "concern▾"
    # keyboard: Space opens the menu of the active cell, a digit chooses; Escape closes without a change
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Space")
    page.wait_for_selector("#cat-menu")
    page.keyboard.press("Escape")
    assert page.query_selector("#cat-menu") is None
    page.keyboard.press("Space")
    with page.expect_response(lambda r: r.url.endswith("/code") and r.ok):
        page.keyboard.press("2")
    assert _api(server, f"/api/coding/{pid}")["codes"]["A"][first][pr["dimensions"][1]["id"]] == \
        pr["dimensions"][1]["categories"][1]["id"]
    for o in page.evaluate(AUDIT):
        raise AssertionError(f"low contrast: {o}")
    # contexts wrap and stay aligned in the coding table too
    page.select_option("#cd-ctx", "40")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    rows = page.evaluate(ALIGN_JS, "#cd-lines")
    assert max(r["lines"] for r in rows) >= 2
    _check_aligned(rows)
    page.select_option("#cd-ctx", "10")
    page.wait_for_load_state("networkidle")
    # X removes the active line from the sample; "removed from the sample" lists it; ↺ puts it back
    page.click(f"#cd-lines tr[data-i='{first}'] td.src")
    page.keyboard.press("x")
    page.wait_for_function("() => /11 lines sampled/.test(document.querySelector('#cd-info').textContent)")
    assert page.query_selector(f"#cd-lines tr[data-i='{first}']") is None
    assert _api(server, f"/api/coding/{pid}")["summary"]["n_removed"] == 1
    page.select_option("#cd-filter", "removed")
    page.click(f"#cd-lines tr[data-i='{first}'] .rm-btn")
    page.wait_for_function("() => /12 lines sampled/.test(document.querySelector('#cd-info').textContent)")
    page.select_option("#cd-filter", "all")
    # saved dimensions: Save on a card, then Add in another project's scheme
    page.click("#cd-edit")
    page.wait_for_selector("#cd-form:not([hidden])")
    page.click("#cd-dims .cd-dim:nth-child(2) button:has-text('Save')")
    page.wait_for_function("() => [...document.querySelectorAll('#cd-lib option')].some(o => o.value === 'Animacy')")
    assert any(d["name"] == "Animacy" and d["categories"] == ["human", "non-human"]
               for d in _api(server, "/api/coding-dimensions")["dimensions"])
    page.click("#cd-form-cancel")
    page.click("#cd-new")
    page.select_option("#cd-lib", "Animacy")
    page.click("#cd-lib-add")
    assert page.eval_on_selector_all("#cd-dims .cd-dim .dname", "is => is.map(i => i.value)") == ["Animacy", ""]
    assert page.input_value("#cd-dims .cd-dim:first-child textarea") == "human\nnon-human"
    page.click("#cd-form-cancel")
    page.once("dialog", lambda d: d.accept())
    page.click("#cd-edit")
    page.select_option("#cd-lib", "Animacy")
    page.click("#cd-lib-del")
    page.wait_for_function("() => ![...document.querySelectorAll('#cd-lib option')].some(o => o.value === 'Animacy')")
    page.click("#cd-form-cancel")
    _api(server, f"/api/coding/{pid}", method="DELETE")
    assert errors == []
    ctx.close()


def test_coding_project_takes_a_new_query(server, browser):
    """Scheme & sample > Use the current Concordance search: the counts are shown before saving;
    the lines still drawn keep their codes."""
    dims = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "other"}]}]
    pid = _api(server, "/api/coding", {"query": '"fear|hope"', "qtype": "cql", "default_attr": "lc",
                                       "name": "Requery", "sample_size": 20, "seed": 9, "dimensions": dims})["id"]
    pr = _api(server, f"/api/coding/{pid}")
    d = pr["dimensions"][0]
    for v in pr["view"]:
        _api(server, f"/api/coding/{pid}/code", {"coder": "A", "line": v["i"], "dim": d["id"], "cat": d["categories"][0]["id"]})
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    errors = _watch(page)
    page.goto(server + "/#kwic")
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node")
    page.evaluate("location.hash = 'code'")
    page.wait_for_selector("#page-code.on")
    page.wait_for_load_state("networkidle")
    page.select_option("#cd-proj", pid)
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("#cd-lines .cat-pick")
    page.click("#cd-edit")
    assert "fear" in page.text_content("#cd-rq-use")
    page.click("#cd-rq-use")
    page.wait_for_selector("#cd-rq-preview p")
    dry = _api(server, f"/api/coding/{pid}/requery", {"query": "fear", "qtype": "simple", "sample_size": 20, "dry_run": True})
    text = " ".join(page.text_content("#cd-rq-preview").split())
    assert f"{dry['kept']} stay" in text and f"{dry['dropped']} leave" in text and f"{dry['added']} new lines" in text
    assert _api(server, f"/api/coding/{pid}")["cql"] == pr["cql"]          # nothing changes before Save
    page.click("#cd-form-save")
    page.wait_for_selector("#cd-form[hidden]", state="attached")
    page.wait_for_function("() => /query changed once/.test(document.querySelector('#cd-info').textContent)")
    after = _api(server, f"/api/coding/{pid}")
    assert after["query_text"] == "fear" and len(after["view"]) == 20 and len(after["codes"]["A"]) == dry["kept_coded"]
    assert page.text_content("#cd-prog").startswith(f"{dry['kept_coded']} / 20")
    _api(server, f"/api/coding/{pid}", method="DELETE")
    assert errors == []
    ctx.close()


def test_web_pages_tab(server, browser):
    """Corpora > From web pages: its fields, and the request it sends (answered here by a stub)."""
    import json as _json
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    errors, sent = [], []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))

    def stub(route):
        sent.append(_json.loads(route.request.post_data))
        route.fulfill(status=400, content_type="application/json", body='{"detail": "stub"}')
    page.route("**/api/manage/build", stub)
    page.goto(server + "/#corpora")
    page.wait_for_selector("[data-mgtab=web]")
    assert page.text_content("[data-mgtab=text]") == "From files"
    page.click("[data-mgtab=web]")
    assert page.is_visible("#mg-in-web") and page.is_hidden("#mg-in-text") and page.is_hidden("#mg-meta")
    assert page.is_hidden("#mg-dates") and page.is_visible("input[name=mg-lang]") and page.is_hidden("#mg-web-max")
    page.check("#mg-web-depth")
    assert page.is_visible("#mg-web-max")
    page.fill("#mg-in-web", "https://example.org/a\nexample.org/b")
    page.fill("#mg-web-max", "30")
    page.fill("#mg-name", "Web test")
    page.click("#mg-go")
    page.wait_for_function("() => document.body.textContent.includes('stub')")
    assert sent == [{"source": "web", "input": "https://example.org/a\nexample.org/b", "name": "Web test",
                     "metadata": None, "folder_attr": "", "filename_dates": False, "depth": 1, "max_pages": 30, "semantic_tags": False,
                     "language": "en", "annotation": "spacy", "split_hyphens": False, "corpus": "rand"}]
    page.click("[data-mgtab=text]")
    assert page.is_visible("#mg-meta") and page.is_visible("#mg-dates") and page.is_hidden("#mg-in-web")
    assert errors == []
    ctx.close()


def test_relative_frequency_base(server, browser):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("request", lambda r: requests.append(r.url) if "/api/" in r.url else None)
    # two subcorpora, as focus and reference of the keywords
    page.request.post(server + "/api/subcorpora/split", data={"attr": "speaker"})
    page.goto(server + "/#kwic")
    page.wait_for_load_state("networkidle")
    assert page.input_value("#rf-base") == "1000000"   # default

    # helpers: exact division by 1, 10 or 100; decimals keep the per-million resolution
    for base, div in ((1000000, 1), (100000, 10), (10000, 100)):
        _set_base(page, base)
        got = page.evaluate("xs => xs.map(x => [rf(x), rfDiv(), rfDec(2)])", [0, 1, 12.5, 1234.5678, 1e6 / 3, 987654.321])
        for x, (v, d, dec) in zip([0, 1, 12.5, 1234.5678, 1e6 / 3, 987654.321], got):
            assert d == div and v == x / div and dec == 2 + {1: 0, 10: 1, 100: 2}[div]
    assert page.evaluate("[rf(null), rf(undefined)]") == [None, None]
    assert page.evaluate("fmtRf(1250, 2)") == "12.5000"
    assert page.evaluate("[0.25, 0.5, 1, 2.5, 25, 0.025, 0.1, 200].map(tickDec)") == [2, 1, 0, 1, 0, 3, 1, 0]
    _set_base(page, 1000000)

    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node")
    assert " per million tokens; " in page.text_content("#k-hits")

    # frequency by speaker
    page.evaluate("location.hash = 'freq'")
    page.wait_for_selector("#page-freq.on")
    page.select_option("#fr-by", "doc_attr:speaker")
    page.click("#fr-run")
    page.wait_for_load_state("networkidle")
    # compare groups (with bootstrap and permutation tests)
    page.evaluate("location.hash = 'cmp'")
    page.wait_for_selector("#page-cmp.on")
    page.click("#cmp-run")
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("#cmp-pairs tbody tr")
    # over time
    page.evaluate("location.hash = 'time'")
    page.wait_for_selector("#page-time.on")
    page.click("#t-run")
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("#t-table tbody tr")
    # keywords: first speaker vs the rest
    page.evaluate("location.hash = 'kw'")
    page.wait_for_selector("#page-kw.on")
    page.select_option("#kw-focus", index=1)
    page.click("#kw-run")
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("#kw-table tbody tr")

    before = {t: _csv(page, t) for t in ("fr-table", "cmp-groups", "t-table", "kw-table")}
    pairs_before = _cells(page, "#cmp-pairs")
    theil_before = page.text_content("#t-stats")
    n_req = len(requests)

    for base, div, short in ((10000, 100, "per 10k"), (100000, 10, "per 100k")):
        _set_base(page, base)
        assert page.evaluate("JSON.parse(localStorage.getItem('corpus.rfBase'))") == base
        rel = lambda h: h.replace("pm", short)  # noqa: E731
        after = {t: _csv(page, t) for t in before}
        _check_scaled(before["fr-table"], after["fr-table"], {"Rel. freq (pm)"}, div, rel)
        _check_scaled(before["cmp-groups"], after["cmp-groups"],
                      {"pm (pooled)", "Mean pm / document", "Median pm / document", "SD (pm)"}, div, rel)
        # over time: the CI column holds "lo;hi"
        tb, ta = before["t-table"], after["t-table"]
        ci = tb[0].index("95% CI (pm)")
        tb2 = [r[:ci] + (r[ci].split(";") if i else [r[ci] + " lo", r[ci] + " hi"]) + r[ci + 1:] for i, r in enumerate(tb)]
        ta2 = [r[:ci] + (r[ci].split(";") if i else [r[ci] + " lo", r[ci] + " hi"]) + r[ci + 1:] for i, r in enumerate(ta)]
        _check_scaled(tb2, ta2, {"pm", "95% CI (pm) lo", "95% CI (pm) hi", "Trend (pm)"}, div,
                      lambda h: short if h == "pm" else h.replace("(pm)", f"({short})"))
        _check_scaled(before["kw-table"], after["kw-table"], {"pm focus", "pm ref."}, div, rel)
        # compare pairs: only the relative frequencies (pm A, pm B, Δ mean) change, to the display precision
        pa = _cells(page, "#cmp-pairs")
        heads = page.eval_on_selector_all("#cmp-pairs thead tr:last-child th", "hs => hs.map(h => h.textContent.trim())")
        assert heads[1:3] == [f"{short} A", f"{short} B"] and heads[11] == f"Δ mean ({short})"
        for rb, ra in zip(pairs_before, pa):
            for i, (vb, va) in enumerate(zip(rb, ra)):
                if i in (1, 2, 11):
                    # 1 decimal per million = 1 + log10(div) decimals: same absolute resolution
                    assert abs(_num(va) * div - _num(vb)) <= 0.05 + 1e-9, (heads[i], vb, va)
                else:
                    assert va == vb, (heads[i], vb, va)
        assert f"{short} per" in page.text_content("#t-stats")
        long = {100: "per 10,000", 10: "per 100,000"}[div]
        assert f"{long} tokens, per document" in page.text_content("#cmp-plot svg")
        assert f" {long} tokens; " in page.text_content("#k-hits")
        assert long in page.text_content("#cmp-plot-card .hint")
    assert len(requests) == n_req, "changing the base must not query the server"

    # back to per million: everything is exactly as before; the choice survives a reload
    _set_base(page, 1000000)
    assert {t: _csv(page, t) for t in before} == before
    assert _cells(page, "#cmp-pairs") == pairs_before and page.text_content("#t-stats") == theil_before
    _set_base(page, 10000)
    page.reload()
    page.wait_for_load_state("networkidle")
    assert page.input_value("#rf-base") == "10000"
    assert page.text_content("#ps-show-pm") == "per 10,000 tokens"
    page.evaluate("localStorage.setItem('corpus.rfBase', '12345')")   # invalid stored value -> default
    page.reload()
    page.wait_for_load_state("networkidle")
    assert page.input_value("#rf-base") == "1000000"
    ctx.close()
    assert not errors, "\n".join(errors)


# ---------------------------------------------------------------- subcorpus editor
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_subcorpus_editor(server, browser, scheme):
    """Subcorpora made by hand in the interface: by text types (values and a date range), by
    ticking documents, from the documents of a concordance; the size shown before saving is the
    size of what is saved; renaming keeps the definition; deleting asks first. Legible throughout."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
    page = ctx.new_page()
    errors, low = [], {}
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("dialog", lambda d: d.accept())

    def audit(where):
        page.mouse.move(5, 895)
        for o in page.evaluate(AUDIT):
            low.setdefault(f'{o["sel"]} "{o["text"]}" {o["ratio"]}:1 (needs {o["need"]})', []).append(where)

    def subcorpora():
        return {s["name"]: s for s in page.request.get(server + "/api/info").json()["subcorpora"]}

    def size_shown():
        page.wait_for_function("() => /Selection: [\\d,]+ document/.test(document.querySelector('#sc-size').textContent)")
        page.wait_for_load_state("networkidle")
        t = page.text_content("#sc-size")
        return [int(x.replace(",", "")) for x in re.findall(r"([\d,]+) (?:documents?|tokens)", t)]

    def saved(n):
        """Wait for the message of this save (not one left from an earlier save)."""
        page.wait_for_selector(f'#sc-size .sc-status:has-text("“{n}”")')

    # "+" in the top bar opens an empty editor
    page.goto(server + "/#dash")
    page.wait_for_load_state("networkidle")
    page.click("#subc-add")
    page.wait_for_selector("#page-subc.on")
    assert page.text_content("#sc-form-title") == "New subcorpus"

    # 1. text types: speaker A, dates from 2004 to June 2011
    name = f"A 2004-2011 {scheme}"
    page.fill("#sc-name", name)
    page.click("#sc-fields [data-attr=speaker] label:has-text('A')")
    page.fill("#sc-fields [data-attr=date] .lo", "2004")
    page.fill("#sc-fields [data-attr=date] .hi", "2011-06")
    docs, tokens = size_shown()
    want = page.request.post(server + "/api/subcorpora/preview",
                             data={"filters": {"speaker": ["A"]}, "dates": {"date": ["2004", "2011-06"]}}).json()
    assert (docs, tokens) == (want["docs"], want["tokens"]) and docs > 0
    audit("subcorpus text types")
    page.click("#sc-save")
    saved(name)
    sc = subcorpora()[name]
    assert (sc["kind"], sc["docs"], sc["tokens"], sc["dates"]) == ("text_types", docs, tokens, {"date": ["2004", "2011-06"]})
    audit("subcorpus saved")

    # 2. documents ticked one by one: search, tick all shown, untick one
    page.click("#sc-new")
    page.click("#sc-mode button[data-m=documents]")
    page.wait_for_selector("#sc-doc-list table")
    page.fill("#sc-doc-q", "B/2001")
    page.wait_for_function("() => document.querySelectorAll('#sc-doc-list tbody input').length === 1")
    page.fill("#sc-doc-q", "B/")
    page.wait_for_function("() => document.querySelectorAll('#sc-doc-list tbody input').length === 20")
    page.click("#sc-doc-all")
    page.locator("#sc-doc-list tbody input").first.uncheck()
    docs, tokens = size_shown()
    assert docs == 19
    audit("subcorpus documents")
    lname = f"B ticked {scheme}"
    page.fill("#sc-name", lname)
    page.click("#sc-save")
    saved(lname)
    sc = subcorpora()[lname]
    assert (sc["kind"], sc["docs"], sc["tokens"]) == ("documents", 19, tokens)

    # 3. from a concordance: the documents with hits, ticked in the editor
    page.goto(server + "/#kwic")
    page.wait_for_load_state("networkidle")
    page.fill("#q-basic", "hope")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node")
    page.wait_for_load_state("networkidle")
    n_docs = page.evaluate("S.kwic.res.docs_with_hits")
    page.click("[data-act=subc]")
    page.wait_for_selector("#page-subc.on")
    page.wait_for_selector("#sc-doc-list table")
    assert page.is_visible("#sc-from-note") and f"The {n_docs} documents" in page.text_content("#sc-from-note")
    docs, _ = size_shown()
    assert docs == n_docs
    audit("subcorpus from concordance")
    cname = f"hope {scheme}"
    page.fill("#sc-name", cname)
    page.click("#sc-save")
    saved(cname)
    assert subcorpora()[cname]["docs"] == n_docs

    # 4. edit: a new name only keeps the definition; "Use" selects it; Delete asks, then deletes
    page.click(f"#sc-table td.link:has-text('{name}')")
    page.wait_for_function("t => document.querySelector('#sc-form-title').textContent.includes(t)", arg=name)
    assert page.query_selector("#sc-size .sc-status") is None   # the message of the last save is not left over
    assert page.input_value("#sc-fields [data-attr=date] .hi") == "2011-06"
    assert page.is_checked("#sc-fields [data-attr=speaker] input[value=A]")
    page.fill("#sc-name", name + " renamed")
    page.click("#sc-save")
    saved(name + " renamed")
    sc = subcorpora()[name + " renamed"]
    assert sc["dates"] == {"date": ["2004", "2011-06"]} and sc["filters"] == {"speaker": ["A"]}
    page.click("#sc-size .sc-status button")          # Use it now
    assert page.input_value("#subc") == sc["id"]
    row = page.locator("#sc-table tbody tr", has_text=name + " renamed")
    assert row.locator(".sc-inuse").count() == 1
    page.locator("#sc-table tbody tr", has_text=cname).locator("button.sc-use").click()
    assert page.input_value("#subc") == subcorpora()[cname]["id"]
    page.select_option("#subc", sc["id"])
    row.locator("td.link").click()
    page.click("#sc-delete")
    page.wait_for_function("() => document.querySelector('#sc-form-title').textContent === 'New subcorpus'")
    assert name + " renamed" not in subcorpora() and page.input_value("#subc") == ""
    assert "deleted" in page.text_content("#sc-size")
    ctx.close()
    assert not errors, "\n".join(errors)
    assert not low, "low contrast:\n" + "\n".join(f"{k} on {', '.join(sorted(set(v)))}" for k, v in low.items())


VERT = """<doc filename="Bush/2001/a.txt">
<s>
We\tPP\twe-d
fear\tVVP\tfear-v
nothing\tNN\tnothing-n
<g/>
.\tSENT\t.-x
</s>
</doc>
"""


def _update_status(state="idle", done=0, newer=True, asset=True, can_install=True, error=None):
    size = 101_000_000
    rel = {"current": "1.1.0", "latest": "9.1.0" if newer else "1.1.0", "newer": newer, "name": "Lexidion Lab 9.1.0",
           "notes": "Changes since 1.1.0:\n\n- semantic tags (#12)\n- updates from the app", "published": "2026-12-20T10:00:00Z",
           "url": "https://github.com/LinguistCode/corpus-workbench/releases/tag/v9.1.0",
           "asset": {"name": "Lexidion-Setup-9.1.0.exe", "size": size, "url": "x", "sha256": "0" * 64} if asset else None}
    return {"current": "1.1.0", "can_install": can_install, "checked": 1, "error": error, "release": rel,
            "download": {"state": state, "done": done, "total": size, "error": None, "version": "9.1.0"}}


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_update_box(server, browser, scheme):
    """Updates (Corpora page): a newer release shows the top-bar pill, the notes and a Download
    button; the download shows its progress, then Install and restart, after which the page says
    that the app is being updated. Other states (up to date, installer not attached yet, no network,
    not the Windows app) are explained. The server is stubbed (tests/test_updater.py tests it)."""
    import json as _json
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
    page = ctx.new_page()
    errors, low = [], {}
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    state = {"get": _update_status(), "posts": []}

    def get(route):
        route.fulfill(status=200, content_type="application/json", body=_json.dumps(state["get"]))

    def post(route):
        path = route.request.url.split("/api/update/")[1]
        state["posts"].append(path)
        if path == "download":
            state["get"] = _update_status("downloading", 40_000_000)
            body = state["get"]
        else:
            body = {**_update_status("installing"), "installing": True}
        route.fulfill(status=200, content_type="application/json", body=_json.dumps(body))

    page.route(re.compile(r".*/api/update(\?.*)?$"), get)
    page.route(re.compile(r".*/api/update/(download|install|cancel)$"), post)

    def audit(where):
        page.mouse.move(5, 895)
        for o in page.evaluate(AUDIT):
            low.setdefault(f'{o["sel"]} "{o["text"]}" {o["ratio"]}:1 (needs {o["need"]})', []).append(where)

    page.goto(server + "/#dash")
    page.wait_for_selector("#update-pill:not([hidden])")
    assert page.inner_text("#update-pill") == "Update: 9.1.0"
    assert _outside_appbar(page) == []
    audit("pill")
    page.click("#update-pill")
    page.wait_for_selector("#page-settings.on")
    page.wait_for_selector("#up-get:not([hidden])")
    assert page.inner_text("#up-title") == "Version 9.1.0 is available"
    assert "you have 1.1.0" in page.inner_text("#up-date")
    assert page.inner_text("#up-get") == "Download the update (96 MB)"
    assert page.get_attribute("#up-page", "href").endswith("/v9.1.0")
    page.click("#up-notes-box summary")
    assert "updates from the app" in page.inner_text("#up-notes")
    page.locator("#mg-update").scroll_into_view_if_needed()
    audit("update available")
    page.click("#up-get")
    page.wait_for_selector("#up-progress:not([hidden])")
    assert page.inner_text("#up-pct") == "38 MB of 96 MB"
    assert page.is_visible("#up-cancel") and page.is_hidden("#up-get")
    audit("downloading")
    state["get"] = _update_status("ready")                     # the next poll sees the verified file
    page.wait_for_selector("#up-install:not([hidden])")
    assert "checksum" in page.inner_text("#up-msg") and "kept" in page.inner_text("#up-how")
    audit("downloaded")
    for st, words in [(_update_status(newer=False), "is the latest version"),
                      (_update_status(asset=False), "still being prepared"),
                      ({**_update_status(), "release": None, "error": "Could not reach GitHub (timed out)."}, "Could not check"),
                      (_update_status(can_install=False), "rebuild the Docker image")]:
        state["get"] = st
        page.click("#up-check")
        page.wait_for_function("w => (document.querySelector('#up-msg').textContent + document.querySelector('#up-how').textContent).includes(w)", arg=words)
        assert page.is_hidden("#up-get") and page.is_hidden("#up-install")
        assert page.is_hidden("#update-pill") == (st["release"] is None or not st["release"]["newer"])
        audit(words)
    state["get"] = _update_status("ready")
    page.click("#up-check")
    page.click("#up-install")
    page.wait_for_selector("text=Installing Lexidion Lab 9.1.0")
    audit("installing")
    assert state["posts"] == ["download", "install"]
    ctx.close()
    assert not errors, "\n".join(errors)
    assert not low, "low contrast:\n" + "\n".join(f"{k} on {', '.join(sorted(set(v)))}" for k, v in low.items())


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_first_run_create_corpus(browser, tmp_path, scheme):
    """No corpus yet: the app opens on the Corpora page; importing a vertical file from the form
    runs a task, shows its progress and log, and opens the new corpus. A failed task shows its
    error. Everything stays legible."""
    data = tmp_path / "data"
    data.mkdir()
    vert = tmp_path / "speeches.vert"
    vert.write_text(VERT, encoding="utf-8")
    bad = tmp_path / "empty.vert"
    bad.write_text("<doc>\n</doc>\n", encoding="utf-8")
    with serve(data) as server:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
        page = ctx.new_page()
        errors, low = [], {}
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)

        def audit(where):
            page.mouse.move(5, 895)
            for o in page.evaluate(AUDIT):
                low.setdefault(f'{o["sel"]} "{o["text"]}" {o["ratio"]}:1 (needs {o["need"]})', []).append(where)

        page.goto(server + "/#kwic")
        page.wait_for_selector("#page-corpora.on")          # redirected: there is no corpus
        page.wait_for_selector("#mg-first", state="visible")   # shown once the page has the server's status
        audit("first run")
        page.click("[data-mgtab=vertical]")
        page.fill("#mg-in-vert", str(bad))
        page.fill("#mg-name", "Broken")
        page.click("#mg-go")
        page.wait_for_selector(".mg-job.failed .mg-error")
        assert page.inner_text(".mg-job.failed .mg-error") == "No tokens found"
        page.fill("#mg-in-vert", str(vert))
        page.wait_for_function("document.querySelector('#mg-inspect-vert').textContent.includes('tt-en')")
        page.fill("#mg-name", "Speeches")
        page.click("#mg-go")
        page.wait_for_selector(".mg-job.done")
        page.wait_for_function("document.querySelector('#corpus').value === 'speeches'")
        page.click(".mg-job.done button:has-text('Details')")
        page.wait_for_selector(".mg-job.done .mg-log")
        assert "Done: 1 documents, 4 tokens" in page.inner_text(".mg-job.done .mg-log")
        audit("tasks")
        assert page.is_hidden("#mg-first")
        # rename, then the corpus is usable on the other pages
        page.click("#mg-table button:has-text('Rename')")
        page.fill(".mg-rename", "My speeches")
        page.click("#mg-table button:has-text('Save')")
        page.wait_for_selector("#mg-table td:has-text('My speeches')")
        page.evaluate("location.hash = 'dash'")
        page.wait_for_selector("#page-dash.on")
        assert "My speeches" in page.inner_text("#dash-corpus")
        # delete asks first, then leaves no corpus
        page.evaluate("location.hash = 'corpora'")
        page.wait_for_selector("#page-corpora.on")
        page.click("#mg-table button:has-text('Delete')")
        audit("delete confirmation")
        page.click("#mg-table .mg-danger-solid")
        page.wait_for_selector("#mg-table td.empty")
        assert not (data / "corpora" / "speeches").exists()
        ctx.close()
    assert not errors, "\n".join(errors)
    assert not low, "low contrast:\n" + "\n".join(f"{k} on {', '.join(sorted(set(v)))}" for k, v in low.items())


def _self_test_state(page):
    import json

    from app.desktop import SELF_TEST_JS
    return json.loads(page.evaluate(SELF_TEST_JS))


def test_window_self_test_check(browser, tmp_path):
    """The state read by the Windows app's --self-test (app.desktop.SELF_TEST_JS) is reachable from
    the page: corpus count, shown page and local fonts, with and without a corpus. (S is a top-level
    const of app.js, not a property of window: a check through window.S always read -1.)"""
    def wait_state(url, n):
        ctx = browser.new_context()
        page = ctx.new_page()
        page.goto(url)
        deadline = time.time() + 30
        while True:
            st = _self_test_state(page)
            if st["page"] and st["corpora"] == n and st["fonts"] == "loaded" or time.time() > deadline:
                break
            time.sleep(0.2)
        ctx.close()
        return st

    # own servers: serve() reloads app.main, whose module globals the module-wide server shares
    one = tmp_path / "one"
    write_index(one / "corpora" / "rand", random_docs(), "Random corpus")
    with serve(one) as url:
        st = wait_state(url + "/", 1)
    assert st["page"] and st["corpora"] == 1
    assert st["fonts"] == "loaded" and st["manrope"] is True
    assert st["bridge"] is False                            # no pywebview in a plain browser
    empty = tmp_path / "empty"
    empty.mkdir()
    with serve(empty) as url:
        st = wait_state(url + "/", 0)
    assert st["page"] == "page-corpora" and st["corpora"] == 0 and st["fonts"] == "loaded"


def _wait_corpora_page(page, server, selector, errors, timeout=30000):
    """Wait for `selector` on the Corpora page; on a timeout, fail with what the page and the
    server show (the page's error line, its copy of /api/manage, the server's answer now, page
    errors), so that a failure seen once in CI can be understood from its log."""
    try:
        page.wait_for_selector(selector, timeout=timeout)
    except sync_api.TimeoutError:
        seen = page.evaluate("""() => ({page: S.page, corpora: S.corpora && S.corpora.length,
            error: document.querySelector('#error').textContent,
            status: MG.status && {enabled: MG.status.enabled, data_dir: MG.status.data_dir,
                                  misplaced: (MG.status.misplaced || []).length}})""")
        try:
            r = page.request.get(server + "/api/manage", timeout=10000)
            now = {"http": r.status, "misplaced": len(r.json().get("misplaced", [])) if r.ok else r.text()[:300]}
        except Exception as e:                         # the server itself does not answer
            now = repr(e)
        raise AssertionError(f"{selector} not shown after {timeout} ms; page: {seen}; server now: {now}; "
                             f"page errors: {errors}") from None


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_misplaced_corpus_is_explained_and_moved(browser, tmp_path, scheme):
    """The old data folder moved *inside* the new one (<data>/data/corpora/<id>): the app shows no
    corpus, the top-bar pill stays inside the bar, the Corpora page says where the corpus is and
    moves it into place, after which it opens. Everything stays legible."""
    data = tmp_path / "data"
    write_index(data / "data" / "corpora" / "speeches", random_docs(n_docs=6), "My speeches")
    with serve(data) as server:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
        page.goto(server + "/")
        page.wait_for_selector("#page-corpora.on")
        _wait_corpora_page(page, server, "#mg-misplaced:not([hidden])", errors)
        assert page.inner_text("#corpus-size") == "no corpus yet"
        assert _outside_appbar(page) == []
        assert page.is_hidden("#mg-first")
        txt = page.inner_text("#mg-misplaced")
        assert "My speeches" in txt and str(data / "data" / "corpora" / "speeches") in txt
        assert str(data / "corpora" / "speeches") in txt
        page.mouse.move(5, 895)
        low = page.evaluate(AUDIT)
        assert not low, low
        page.click("#mg-misplaced-table button:has-text('Move')")
        page.wait_for_function("document.querySelector('#corpus').value === 'speeches'")
        page.wait_for_selector("#mg-misplaced", state="hidden")
        page.wait_for_function("document.querySelector('#mg-misplaced-msg').textContent.includes('Moved: My speeches')")
        assert "tokens" in page.inner_text("#corpus-size")
        assert _outside_appbar(page) == []
        assert (data / "corpora" / "speeches" / "index" / "meta.json").exists()
        assert not (data / "data").exists()
        ctx.close()
    assert not errors, "\n".join(errors)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_unreadable_corpus_is_explained(browser, tmp_path, scheme):
    """A corpus folder that the drive cannot read, here a damaged index: the app opens on another corpus,
    says which one is missing, and Try again brings it back."""
    data = tmp_path / "data"
    write_index(data / "corpora" / "good", random_docs(n_docs=6), "Good corpus")
    write_index(data / "corpora" / "lost", random_docs(n_docs=6), "Lost corpus")
    meta = data / "corpora" / "lost" / "index" / "meta.json"
    saved = meta.read_bytes()
    meta.write_bytes(b"")
    with serve(data) as server:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
        ctx.add_init_script("localStorage.setItem('corpus.corpus', JSON.stringify('lost'))")
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
        page.goto(server + "/")
        page.wait_for_selector("#error:not([hidden])")
        assert "“lost” cannot be read" in page.inner_text("#error")
        assert page.input_value("#corpus") == "good"
        page.goto(server + "/#corpora")
        _wait_corpora_page(page, server, "#mg-unreadable:not([hidden])", errors)
        assert str(data / "corpora" / "lost") in page.inner_text("#mg-unreadable")
        page.mouse.move(5, 895)
        low = page.evaluate(AUDIT)
        assert not low, low
        meta.write_bytes(saved)
        page.click("#mg-unreadable-retry")
        page.wait_for_selector("#mg-unreadable", state="hidden")
        page.wait_for_function("document.querySelector('#corpus').value === 'lost'")
        page.wait_for_function("S.info && S.info.name === 'Lost corpus'")
        ctx.close()
    assert not errors, "\n".join(errors)


REANN_VERT = """<doc filename="Bush/2001/a.txt">
<p>
<s>
We\tPP\twe-d
fear\tVVP\tfear-v
nothing\tNN\tnothing-n
<g/>
,\t,\t,-x
it\tPP\tit-d
<g/>
's\tVBZ\tbe-v
true\tJJ\ttrue-j
<g/>
.\tSENT\t.-x
</s>
</p>
</doc>
"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_reannotate_corpus(browser, tmp_path, scheme):
    """Corpora page: "Re-annotate…" opens a form with the rebuilt text, runs the task, shows the
    token and sentence counts before and after, and the new corpus says where it comes from in
    Corpus info. A corpus without spacing information gets a warning. Everything stays legible."""
    import importlib.util
    import subprocess
    import sys
    root = Path(__file__).resolve().parent.parent
    has_spacy = importlib.util.find_spec("spacy") is not None and importlib.util.find_spec("en_core_web_sm") is not None
    data = tmp_path / "data"
    for name, text in (("ske", REANN_VERT), ("plain", REANN_VERT.replace("<g/>\n", ""))):
        v = tmp_path / f"{name}.vert"
        v.write_text(text, encoding="utf-8")
        r = subprocess.run([sys.executable, str(root / "import_vertical.py"), "--input", str(v), "--data", str(data),
                            "--name", name, "--no-inverted-index"], capture_output=True, text=True, cwd=root)
        assert r.returncode == 0, r.stderr
    (data / "config").mkdir(parents=True)
    if os.name != "nt":      # the TreeTagger stand-in is a script with a shebang
        fake = Path(__file__).resolve().parent / "fake_tools"
        (data / "config" / "settings.json").write_text(
            f'{{"treetagger": "{fake / "treetagger"}", "unitok": "{fake / "unitok"}"}}', encoding="utf-8")
    elif not has_spacy:
        pytest.skip("no annotation pipeline available")
    with serve(data) as server:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
        page = ctx.new_page()
        errors, low = [], {}
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)

        def audit(where):
            page.mouse.move(5, 895)
            for o in page.evaluate(AUDIT):
                low.setdefault(f'{o["sel"]} "{o["text"]}" {o["ratio"]}:1 (needs {o["need"]})', []).append(where)

        page.goto(server + "/#corpora")
        page.wait_for_selector("#page-corpora.on")
        page.wait_for_selector("#mg-table td:has-text('plain')")
        # no spacing in the source: a warning
        page.click("#mg-table tr:has-text('plain') button:has-text('Re-annotate')")
        page.wait_for_selector("#mg-reann:not([hidden])")
        assert page.is_visible("#mg-reann-approx") and page.is_visible("#mg-reann-nopara")
        page.click("#mg-reann summary")
        assert page.inner_text("#mg-reann-text") == "We fear nothing, it's true."
        audit("re-annotate form, approximate text")
        page.click("#mg-reann-cancel")
        assert page.is_hidden("#mg-reann")
        # with glue: exact text, then the task
        page.click("#mg-table tr:has-text('ske') button:has-text('Re-annotate')")
        page.wait_for_selector("#mg-reann:not([hidden])")
        assert page.is_hidden("#mg-reann-approx")
        assert "Now annotated with vertical import (tt-en): 8 tokens" in page.inner_text("#mg-reann-lead")
        ann = "spacy" if has_spacy else "treetagger"
        page.check(f"input[name=mg-reann-ann][value={ann}]")
        label = "spaCy" if ann == "spacy" else "TreeTagger"
        assert page.input_value("#mg-reann-name") == f"ske ({label})"
        assert page.is_visible("#mg-reann-hyph-row") == (ann == "spacy")
        audit("re-annotate form")
        page.click("#mg-reann-go")
        page.wait_for_selector(".mg-job.done .mg-result", timeout=120_000)
        res = page.inner_text(".mg-job.done .mg-result")
        assert res.startswith("Done. Tokens: 8 → ") and "documents: 1." in res and "copied" not in res
        assert page.is_hidden("#mg-reann")
        audit("re-annotation done")
        new_id = f"ske-{label.lower()}"
        page.wait_for_selector(f"#mg-table td:has-text('ske ({label})')")
        page.click(f".mg-job.done button:has-text('Open the corpus')")
        page.wait_for_function(f"document.querySelector('#corpus').value === '{new_id}'")
        page.wait_for_selector("#page-dash.on")          # the switch has finished
        page.evaluate("location.hash = 'info'")
        page.wait_for_selector("#page-info.on .info-about")
        assert "Re-annotated from" in page.inner_text("#page-info .info-about")
        assert "ske (vertical import (tt-en); 8 tokens)" in page.inner_text("#page-info .info-about")
        audit("corpus info")
        ctx.close()
    assert not errors, "\n".join(errors)
    assert not low, "low contrast:\n" + "\n".join(f"{k} on {', '.join(sorted(set(v)))}" for k, v in low.items())


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_info_lists_unmatched_metadata_names(browser, tmp_path, scheme):
    """Corpus info: documents without a row of the metadata table and rows without a document
    (meta.json metadata_table, written at the build) are listed, legibly; none when all matched."""
    data = tmp_path / "data"
    write_index(data / "corpora" / "lov", random_docs(), "Lovecraft")
    idx = data / "corpora" / "lov" / "index"
    meta = json.loads((idx / "meta.json").read_text(encoding="utf-8"))
    meta["metadata_table"] = {"name": "metadata.csv", "rows": 105, "rows_without_document": ["pm_pickman_s_model"],
                              "documents_without_row": ["pm_pickmans_model.txt", "mc_medusas_coil.txt"]}
    (idx / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    write_index(data / "corpora" / "ok", random_docs(seed=3), "Matched")
    with serve(data) as url:
        ctx = browser.new_context(viewport={"width": 1024, "height": 800}, color_scheme=scheme)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.goto(url + "/#info")
        page.wait_for_selector("#corpus option[value=lov]", state="attached")
        if page.input_value("#corpus") != "lov":
            page.select_option("#corpus", "lov")
        page.wait_for_selector("#page-info.on .info-unmatched")
        text = page.inner_text(".info-unmatched")
        assert "metadata.csv" in text and "2 documents have no row" in text and "1 row matches no document" in text
        assert page.locator(".info-unmatched li").all_inner_texts() == ["pm_pickmans_model.txt", "mc_medusas_coil.txt",
                                                                        "pm_pickman_s_model"]
        page.mouse.move(5, 795)
        for o in page.evaluate(AUDIT):
            raise AssertionError(f"low contrast: {o}")
        page.select_option("#corpus", "ok")
        page.wait_for_function("() => S.info && S.info.id === 'ok'")
        assert page.locator(".info-unmatched").count() == 0
        assert errors == []
        ctx.close()


def test_semantic_tags_in_the_interface(browser, tmp_path):
    """A corpus with a sem attribute: the sem options, the Meaning column, the token tooltip and
    the Corpora table's Semantic tags column."""
    from test_usas import sem_of, with_sem
    data = tmp_path / "data"
    with_sem(write_index(data / "corpora" / "rand", random_docs(), "Random corpus"), sem_of)
    write_index(data / "corpora" / "plain", random_docs(seed=3), "Plain corpus")
    with serve(data) as url:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.goto(url + "/#wl")
        page.wait_for_selector("#corpus option[value=rand]", state="attached")
        if page.input_value("#corpus") != "rand":
            page.select_option("#corpus", "rand")
        page.wait_for_selector("#wl-attr option[value=sem]", state="attached")
        page.select_option("#wl-attr", "sem")
        page.click("#wl-run")
        page.wait_for_function("() => [...document.querySelectorAll('#wl-table th')].some(t => t.textContent === 'Meaning')")
        row = page.locator("#wl-table tbody tr:has-text('E5-')").first
        assert "Fear/shock" in row.inner_text()
        assert "semantic tags" in page.text_content("#wl-summary")
        for sel in ("#kw-attr", "#c-attr", "#sort-attr", "#f-attr"):
            assert page.locator(f"{sel} option[value=sem]").count() == 1, sel
        assert page.locator("#fr-by option[value='node:sem']").count() == 1
        # concordance: the semantic tag in the tooltip and under the word
        page.evaluate("location.hash = 'kwic'")
        page.fill("#q-basic", "fear")
        page.keyboard.press("Enter")
        page.wait_for_selector("table.kwic td.node .tok")
        assert page.get_attribute("table.kwic td.node .tok", "title").endswith("/ E5- Fear/shock")
        page.click("[data-menu=view]")
        page.select_option("#show-attr", "word/sem")
        page.wait_for_selector("table.kwic td.node .tok sub")
        assert page.text_content("table.kwic td.node .tok sub") == "E5-"
        # Corpus info
        page.evaluate("location.hash = 'info'")
        page.wait_for_selector("#page-info.on .info-about")
        assert "Semantic tags (sem)" in page.inner_text("#page-info .info-about")
        # another corpus without sem: the options go away
        page.select_option("#corpus", "plain")
        page.wait_for_function("() => !document.querySelector('#wl-attr option[value=sem]')")
        assert page.locator("#fr-by option[value='node:sem']").count() == 0
        page.evaluate("location.hash = 'corpora'")
        page.wait_for_selector("#mg-table th:has-text('Semantic tags')")
        assert page.locator("#mg-table tr:has-text('Random corpus') td:has-text('yes')").count() >= 1
        assert errors == []
        ctx.close()


# ---------------------------------------------------------------- correspondence analysis
def test_correspondence_analysis_page(server, browser):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(server + "/#ca")
    page.wait_for_selector("#cor-map svg")                       # runs on entry
    # default columns: an attribute with at least three values (speaker has 3, year 20)
    assert page.eval_on_selector("#cor-by", "s => s.value") in ("attr:speaker", "attr:year")
    page.select_option("#cor-by", "attr:year")
    page.fill("#cor-min", "5")
    page.fill("#cor-rowsup", "fact, nope")
    page.click("#cor-colsup label:has-text('2019')")
    page.click("#cor-run")
    page.wait_for_load_state("networkidle")
    page.wait_for_function("() => document.querySelector('#cor-summary').textContent.includes('× 19 columns')")
    assert "nope" in page.text_content("#cor-stats")
    cols = page.eval_on_selector_all("#cor-cols tbody tr", "rs => rs.map(r => r.cells[0].textContent)")
    assert len(cols) == 20 and cols[-1].startswith("2019") and "sup." in cols[-1]
    rows = page.eval_on_selector_all("#cor-rows tbody tr", "rs => rs.map(r => r.cells[0].textContent)")
    assert any(r.startswith("fact") and "sup." in r for r in rows)
    # map: columns drawn as squares (one hollow: the supplementary column), equal units on both axes
    assert page.eval_on_selector_all("#cor-map svg rect", "rs => rs.length") == 20
    assert page.eval_on_selector_all("#cor-map svg rect[fill=none]", "rs => rs.length") == 1
    # the dendrogram has one label per column, coloured by cluster
    assert page.eval_on_selector_all("#cor-dendro svg text.pt", "ts => ts.length") == 19
    page.select_option("#cor-x", "1")
    page.select_option("#cor-y", "2")
    assert "Axis 2" in page.text_content("#cor-map svg")
    with page.expect_download() as dl:
        page.click("#cor-csv")
    text = Path(dl.value.path()).read_text(encoding="utf-8-sig")
    assert "# eigenvalues" in text and "# columns" in text and "# rows" in text
    assert "2019,1," in text and "fact,1," in text
    # two columns: a single axis, drawn as a line
    page.select_option("#cor-by", "attr:speaker")
    page.click("#cor-colsup label:has-text('C')")
    page.click("#cor-run")
    page.wait_for_load_state("networkidle")
    page.wait_for_function("() => document.querySelector('#cor-map-note').textContent.includes('One axis only')")
    assert page.eval_on_selector("#cor-y", "s => s.disabled")
    page.close()
    assert not errors, errors


def test_matrix_export_card(server, browser):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(server + "/#info")
    page.wait_for_selector("#mx-card")
    page.select_option("#mx-by", "attr:speaker")
    page.select_option("#mx-attr", "lc")
    page.fill("#mx-max", "5")
    page.select_option("#mx-values", "relative")
    page.select_option("#mx-base", "10000")
    page.select_option("#mx-layout", "parts_items")
    page.select_option("#mx-fmt", "tsv")
    with page.expect_download() as dl:
        page.click("#mx-go")
    z = zipfile.ZipFile(dl.value.path())
    p = __import__("json").loads(z.read("parameters.json"))
    assert (p["rows"], p["columns"], p["n_items"], p["relative_base"], p["layout"], p["format"]) == \
        ("lc", "values of speaker", 5, 10000, "parts_items", "tsv")
    wide = list(csv.reader(io.StringIO(z.read("matrix.tsv").decode()), delimiter="\t"))
    assert [r[0] for r in wide[1:]] == ["A", "B", "C"] and len(wide[0]) == 6
    # two subcorpora are needed; one ticked = an error message, no request
    page.select_option("#mx-by", "__subc")
    assert page.is_visible("#mx-subcs")
    page.click("#mx-go")
    page.wait_for_selector("#error:not([hidden])")
    ctx.close()
    assert not errors, errors


def test_corpus_archive_and_table_tabs(browser, tmp_path):
    """Corpora: the Archive button downloads the corpus; From an archive imports it (a task) as a
    new corpus; From a table shows the table's columns and sends the chosen ones. Corpus info >
    Export offers the archive too."""
    import json as _json
    data = tmp_path / "data"
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    table = tmp_path / "articles.csv"
    table.write_text("id;year;text\na1;2001;First text.\na2;2002;Second text.\n", encoding="utf-8")
    with serve(data) as server:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
        page = ctx.new_page()
        errors, sent = [], []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.goto(server + "/#corpora")
        page.wait_for_selector("#mg-table a:has-text('Archive')")
        with page.expect_download() as dl:
            page.click("#mg-table a:has-text('Archive')")
        assert dl.value.suggested_filename == "random-corpus-archive.zip"
        z = tmp_path / "rand.zip"
        dl.value.save_as(z)
        assert "lexidion.json" in zipfile.ZipFile(z).namelist()
        # From an archive
        page.click("[data-mgtab=archive]")
        assert page.is_visible("#mg-in-archive") and page.is_hidden("#mg-meta") and page.is_hidden("input[name=mg-lang]")
        assert page.is_hidden("#mg-sem") and page.text_content("#mg-go") == "Import the corpus"
        page.fill("#mg-in-archive", str(z))
        page.wait_for_function("document.querySelector('#mg-inspect-archive').textContent.includes('61 documents')")
        assert page.input_value("#mg-name") == "Random corpus"
        page.fill("#mg-name", "Imported copy")
        page.click("#mg-go")
        page.wait_for_selector(".mg-job.done")
        page.wait_for_selector("#mg-table td:has-text('Imported copy')")
        assert (data / "corpora" / "imported-copy" / "index" / "meta.json").is_file()
        # From a table (the build request is answered by a stub)
        page.route("**/api/manage/build", lambda route: (sent.append(_json.loads(route.request.post_data)),
                                                         route.fulfill(status=400, content_type="application/json",
                                                                       body='{"detail": "stub"}')))
        page.click("[data-mgtab=table]")
        assert page.is_visible("#mg-in-table") and page.is_hidden("#mg-meta") and page.is_hidden("#mg-dates")
        assert page.is_visible("input[name=mg-lang]") and page.text_content("#mg-go") == "Create the corpus"
        page.fill("#mg-name", "")
        page.fill("#mg-in-table", str(table))
        page.wait_for_function("document.querySelector('#mg-inspect-table').textContent.includes('2 rows')")
        assert "semicolon-separated" in page.text_content("#mg-inspect-table")
        assert page.input_value("#mg-text-col") == "text" and page.input_value("#mg-id-col") == "id"
        assert page.input_value("#mg-name") == "articles"
        page.select_option("#mg-id-col", "")
        page.click("#mg-go")
        page.wait_for_function("() => document.body.textContent.includes('stub')")
        assert sent[0]["source"] == "table" and sent[0]["input"] == str(table)
        assert (sent[0]["text_column"], sent[0]["id_column"], sent[0]["metadata"], sent[0]["filename_dates"]) == \
            ("text", "", None, False)
        # Corpus info > Export
        page.evaluate("location.hash = 'info'")
        page.wait_for_selector("#ex-go")
        page.select_option("#ex-format", "archive")
        assert page.is_hidden("#ex-subc") and page.is_hidden("#ex-struct")
        assert page.get_attribute("#ex-go", "href").startswith("/api/export/archive?corpus=")
        ctx.close()
    assert not errors, "\n".join(errors)


def test_subcorpora_as_groups(browser, tmp_path):
    """Patterns, Similar words, Lexicons and Over time bands offer "chosen subcorpora…"; Patterns
    refuses subcorpora that share documents."""
    data = tmp_path / "data"
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    with serve(data) as url:
        ids = [_api(url, "/api/subcorpora", {"name": f"Speaker {s}", "filters": {"speaker": [s]}})["id"] for s in "ABC"]
        _api(url, "/api/subcorpora", {"name": "A or B", "filters": {"speaker": ["A", "B"]}})
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        errors = _watch(page)
        page.goto(url + "/#pat")
        page.wait_for_selector("#pt-by option[value=__subc]", state="attached")
        assert page.is_hidden("#pt-by-subcs")
        page.fill("#pt-lemma", "fear")
        page.select_option("#pt-by", "__subc")
        assert page.is_visible("#pt-by-subcs")
        page.click("#pt-by-subcs label:has-text('Speaker A')")
        page.click("#pt-run")
        assert "Tick at least 2 subcorpora" in page.text_content("#error")
        page.click("#pt-by-subcs label:has-text('Speaker B')")
        page.click("#pt-run")
        page.wait_for_function("() => document.querySelector('#pt-stats').textContent.includes('Patterns × subcorpora')")
        heads = page.eval_on_selector_all("#pt-table thead th", "ts => ts.map(t => t.textContent)")
        assert "Speaker A" in heads and "Speaker B" in heads and "Speaker C" not in heads
        assert "Outside the subcorpora" in page.text_content("#pt-stats")
        # overlapping subcorpora: percentages without a test, with the reason
        page.click("#pt-by-subcs label:has-text('A or B')")
        page.click("#pt-run")
        page.wait_for_function("() => document.querySelector('#pt-stats').textContent.includes('no test is made between groups that share documents')")
        assert "χ²" not in page.text_content("#pt-stats")
        # the choice survives leaving and coming back
        page.goto(url + "/#thes")
        page.goto(url + "/#pat")
        page.wait_for_timeout(300)
        assert page.eval_on_selector("#pt-by", "s => s.value") == "__subc"
        # similar words: one column per ticked subcorpus
        page.goto(url + "/#thes")
        page.wait_for_selector("#th-by option[value=__subc]", state="attached")
        page.fill("#th-lemma", "fear")
        page.fill("#th-min", "2")
        page.select_option("#th-by", "__subc")
        for n in ("Speaker A", "Speaker C"):
            page.click(f"#th-by-subcs label:has-text('{n}')")
        page.click("#th-run")
        page.wait_for_function("() => document.querySelectorAll('#th-out .th-col').length === 2")
        assert page.eval_on_selector_all("#th-out h3", "hs => hs.map(h => h.textContent)") == ["Speaker A", "Speaker C"]
        # over time: bands from subcorpora
        page.goto(url + "/#time")
        page.wait_for_selector("#t-band option[value=__subc]", state="attached")
        page.select_option("#t-band", "__subc")
        page.click("#t-band-subcs label:has-text('Speaker A')")
        page.fill("#page-time .qbar input", "fear")
        page.press("#page-time .qbar input", "Enter")
        page.wait_for_selector("#t-chart svg .band", state="attached")
        labels = set(page.eval_on_selector_all("#t-chart svg .band-label", "ts => ts.map(t => t.textContent)"))
        assert labels <= {"Speaker A", "(none)"} and labels
        page.close()
        assert not errors, errors


READ_DIMS = [{"name": "Stance", "categories": [{"name": "fear"}, {"name": "hope"}]},
             {"name": "Agent", "categories": [{"name": "self"}, {"name": "other"}]}]


# every request that changes a passage answers 600 ms late, as on a slow disk
SLOW_MARKS_JS = """(() => { const f = window.fetch; window.fetch = async (u, o) => {
  if (/\\/api\\/reading\\/[^/]+\\/mark/.test(String(u))) await new Promise(r => setTimeout(r, 600));
  return f(u, o); }; })()"""


def test_reading_clicks_while_saving(server, browser):
    """Clicks on categories made before the previous one is saved all apply, to the same passage."""
    pid = _api(server, "/api/reading", {"name": "Slow clicks", "mode": "all", "dimensions": READ_DIMS})["id"]
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    ctx.add_init_script(SLOW_MARKS_JS)
    page = ctx.new_page()
    errors = _watch(page)
    page.goto(server + "/#code")
    page.wait_for_selector("#page-code.on")
    page.wait_for_load_state("networkidle")
    page.select_option("#cd-proj", pid)
    page.wait_for_function("id => RD.proj?.id === id", arg=pid)
    page.wait_for_selector("#rd-text span[data-i='20']")
    page.click("#rd-text span[data-i='3']")
    page.click("#rd-text span[data-i='9']", modifiers=["Shift"])
    page.wait_for_selector("#rd-edit .rd-cat")
    # Stance: hope, then at once the Agent's name and other, while the first click is being saved
    page.click("#rd-edit .rd-dim:nth-of-type(1) .rd-cat:nth-child(2)")
    page.click("#rd-edit .rd-dim:nth-of-type(2) .rd-dim-name")
    page.click("#rd-edit .rd-dim:nth-of-type(2) .rd-cat:nth-child(2)")
    page.wait_for_function("() => document.querySelectorAll('#rd-edit .rd-cat.on').length === 2", timeout=10000)
    page.wait_for_load_state("networkidle")
    segs = _api(server, f"/api/coding/{pid}")["codes"]["A"]["segments"]
    assert len(segs) == 1, segs
    dims = _api(server, f"/api/coding/{pid}")["dimensions"]
    assert segs[0]["codes"] == {dims[0]["id"]: dims[0]["categories"][1]["id"], dims[1]["id"]: dims[1]["categories"][1]["id"]}
    # a second click on the same category, quickly, removes it again
    page.click("#rd-edit .rd-dim:nth-of-type(2) .rd-cat:nth-child(1)")
    page.click("#rd-edit .rd-dim:nth-of-type(2) .rd-cat:nth-child(1)")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    segs = _api(server, f"/api/coding/{pid}")["codes"]["A"]["segments"]
    assert len(segs) == 1 and segs[0]["codes"].get(dims[1]["id"]) is None, segs
    assert not errors, errors
    ctx.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_reading_project(server, browser, scheme):
    """Whole documents: create from the form, select words (drag, Shift+click, double-click, [ ]),
    code on two dimensions, overlap, highlight, mark as read, analyse; legible, no JS error."""
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme=scheme)
    page = ctx.new_page()
    errors = _watch(page)
    page.goto(server + "/#code")
    page.wait_for_selector("#page-code.on")
    page.wait_for_load_state("networkidle")
    page.click("#cd-new")
    page.click("#cd-type button[data-t='reading']")
    assert page.is_hidden("#cd-new-kwic") and page.is_visible("#cd-new-reading")
    page.fill("#rd-name", f"Read {scheme}")
    page.select_option("#rd-mode", "random")
    page.fill("#rd-n", "3")
    page.fill("#rd-seed", "5")
    page.click("#cd-dim-add")
    page.fill("#cd-dims .cd-dim:last-child .dname", "Stance")
    page.fill("#cd-dims .cd-dim:last-child textarea", "fear\nhope")
    page.click("#cd-dim-add")
    page.fill("#cd-dims .cd-dim:last-child .dname", "Agent")
    page.fill("#cd-dims .cd-dim:last-child textarea", "self\nother")
    page.click("#cd-form-save")
    page.wait_for_function(f"document.querySelector('#cd-proj').selectedOptions[0]?.textContent.startsWith('Read {scheme}') && RD.proj?.name === 'Read {scheme}'")
    page.wait_for_selector("#rd-text span[data-i='40']")
    pid = page.input_value("#cd-proj")
    pr = _api(server, f"/api/coding/{pid}")
    assert pr["kind"] == "reading" and len(pr["documents"]) == 3 and [d["name"] for d in pr["dimensions"]] == ["Stance", "Agent"]
    D = pr["dimensions"]
    assert page.eval_on_selector_all("#rd-docs .rd-doc-item", "x => x.length") == 3
    start = _api(server, f"/api/reading/{pid}/doc/0?coder=A")["start"]

    def segs():
        return sorted(_api(server, f"/api/coding/{pid}")["codes"]["A"]["segments"], key=lambda x: x["s"])

    # click + Shift+click selects words 5..12; key 1 codes the Stance, Tab then 2 the Agent
    page.click("#rd-text span[data-i='5']")
    page.click("#rd-text span[data-i='12']", modifiers=["Shift"])
    assert page.eval_on_selector_all("#rd-text span.sel", "x => x.map(s => +s.dataset.i)") == list(range(5, 13))
    with page.expect_response(lambda r: r.url.endswith("/mark") and r.ok):
        page.keyboard.press("1")
    # the passage is created once the page has handled the answer (the selection is then cleared):
    # pressing the next key before that would create a second passage (flaky on slow runners)
    page.wait_for_function("() => !document.querySelector('#rd-text span.sel')")
    page.keyboard.press("Tab")
    with page.expect_response(lambda r: "/mark/" in r.url and r.ok):
        page.keyboard.press("2")
    s1 = segs()[0]
    assert (s1["s"] - start, s1["e"] - start) == (5, 13)
    assert s1["codes"] == {D[0]["id"]: D[0]["categories"][0]["id"], D[1]["id"]: D[1]["categories"][1]["id"]}
    assert "Stance: fear; Agent: other" in page.text_content("#rd-list")
    # an overlapping passage with [ and ] (keys at the last word clicked), kept with no category
    page.keyboard.press("Escape")
    page.click("#rd-text span[data-i='10']")
    page.keyboard.press("[")
    page.click("#rd-text span[data-i='20']")
    page.keyboard.press("]")
    assert page.eval_on_selector_all("#rd-text span.sel", "x => x.length") == 11
    with page.expect_response(lambda r: r.url.endswith("/mark") and r.ok):
        page.click("#rd-edit button:has-text('Keep as passage')")
    assert [(x["s"] - start, x["e"] - start, x["codes"]) for x in segs()][1] == (10, 21, {})
    assert page.eval_on_selector_all("#rd-gutter .rd-bar", "x => new Set(x.map(b => b.style.left)).size") == 2   # two lanes
    # a drag selection, then H: a highlight (not a passage)
    page.keyboard.press("Escape")
    a, b = page.locator("#rd-text span[data-i='30']").bounding_box(), page.locator("#rd-text span[data-i='34']").bounding_box()
    page.mouse.move(a["x"] + 1, a["y"] + a["height"] / 2)
    page.mouse.down()
    page.mouse.move(b["x"] + b["width"] - 1, b["y"] + b["height"] / 2, steps=5)
    page.mouse.up()
    assert page.eval_on_selector_all("#rd-text span.sel", "x => x.map(s => +s.dataset.i)") == list(range(30, 35))
    with page.expect_response(lambda r: r.url.endswith("/mark") and r.ok):
        page.keyboard.press("h")
    hl = _api(server, f"/api/coding/{pid}")["codes"]["A"]["highlights"]
    assert [(x["s"] - start, x["e"] - start, x["color"]) for x in hl] == [(30, 35, "yellow")]
    assert page.eval_on_selector_all("#rd-text span.hl-yellow", "x => x.length") == 5
    # a double-click selects the sentence; the passage is then deleted with Del
    page.keyboard.press("Escape")
    page.dblclick("#rd-text span[data-i='60']")
    sel = page.eval_on_selector_all("#rd-text span.sel", "x => x.map(s => +s.dataset.i)")
    assert 60 in sel and sel == list(range(sel[0], sel[-1] + 1))
    with page.expect_response(lambda r: r.url.endswith("/mark") and r.ok):
        page.keyboard.press("2")
    assert len(segs()) == 3
    with page.expect_response(lambda r: "/mark/" in r.url and r.request.method == "DELETE" and r.ok):
        page.keyboard.press("Delete")
    assert len(segs()) == 2
    # mark as read; Alt+Down opens the next document
    with page.expect_response(lambda r: r.url.endswith("/done") and r.ok):
        page.check("#rd-done")
    assert "1 / 3" in page.text_content("#rd-prog")
    with page.expect_response(lambda r: "/doc/1" in r.url and r.ok):
        page.keyboard.press("Alt+ArrowDown")
    assert page.text_content("#rd-title").startswith("2.")
    # find a document by part of its file name (case ignored); Enter opens it, Escape shows all again
    third = pr["documents"][2]["file"]
    needle = third.rsplit(".", 1)[0][-6:].upper()
    page.fill("#rd-find", needle)
    found = page.eval_on_selector_all("#rd-docs .rd-doc-item", "x => x.map(b => b.title)")
    assert third in found and all(needle.lower() in f.lower() for f in found), found
    with page.expect_response(lambda r: "/doc/2" in r.url and r.ok):
        page.press("#rd-find", "Enter")
    assert page.text_content("#rd-title").startswith("3.")
    page.fill("#rd-find", "zzz-no-such-document")
    assert page.eval_on_selector_all("#rd-docs .rd-doc-item", "x => x.length") == 0 and page.is_visible(".rd-nofind")
    page.press("#rd-find", "Escape")
    assert page.eval_on_selector_all("#rd-docs .rd-doc-item", "x => x.length") == 3
    for o in page.evaluate(AUDIT):
        raise AssertionError(f"low contrast: {o}")
    # analyses: overview counts the document read
    page.click("#rd-tabs button[data-t='analyse']")
    page.wait_for_selector("#ra-out table")
    assert page.text_content("#ra-stats .stat:first-child .v").strip() == "1"
    page.select_option("#ra-kind", "groups")
    page.wait_for_selector("#ra-out table")
    for o in page.evaluate(AUDIT):
        raise AssertionError(f"low contrast: {o}")
    assert not errors, errors
    ctx.close()


def test_kwic_lines_show_reading_passages(server, browser):
    """A concordance-line project shows the reading passages that contain a hit; with the option on,
    their categories on a dimension of the same name are proposed, and accepted with a click."""
    kp = _api(server, "/api/coding", {"query": "fear", "qtype": "simple", "name": "With passages", "sample_size": 10, "seed": 2,
                                      "dimensions": [{"name": "stance", "categories": [{"name": "Hope"}, {"name": "Fear"}]}]})["id"]
    kv = _api(server, f"/api/coding/{kp}")
    line = kv["view"][0]
    rp = _api(server, "/api/reading", {"name": "Passages", "mode": "all", "dimensions": READ_DIMS, "coder": "B"})
    D = _api(server, f"/api/coding/{rp['id']}")["dimensions"]
    _api(server, f"/api/reading/{rp['id']}/mark", {"coder": "B", "doc": line["doc"], "s": line["start"], "e": line["end"] + 1,
                                                   "codes": {D[0]["id"]: D[0]["categories"][0]["id"]}})
    ctx = browser.new_context(viewport={"width": 1366, "height": 900})
    page = ctx.new_page()
    errors = _watch(page)
    page.goto(server + "/#code")
    page.wait_for_selector("#page-code.on")
    page.wait_for_load_state("networkidle")
    page.select_option("#cd-proj", kp)
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("#cd-lines .cat-pick")
    row = "#cd-lines tr[data-i='0']"
    assert "Stance: fear (Passages, coder B)" in page.text_content(f"{row} .rd-in")
    assert page.query_selector(".cat-sugg") is None                       # off by default
    page.check("#cd-sugg")
    assert page.text_content(f"{row} .cat-sugg") == "Fear ✓"
    with page.expect_response(lambda r: r.url.endswith("/code") and r.ok):
        page.click(f"{row} .cat-sugg")
    dim = kv["dimensions"][0]
    assert _api(server, f"/api/coding/{kp}")["codes"]["A"]["0"][dim["id"]] == dim["categories"][1]["id"]
    assert page.query_selector(f"{row} .cat-sugg") is None                # accepted: no longer proposed
    assert page.text_content(f"{row} .cat-pick .cat-name") == "Fear"
    page.uncheck("#cd-sugg")
    assert not errors, errors
    ctx.close()


# ---------------------------------------------------------------- UI pass of 2026-12-18
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_header_rows_top_bar_menu_and_empty_pages(server, browser, scheme):
    ctx = browser.new_context(viewport={"width": 1280, "height": 420}, color_scheme=scheme)
    page = ctx.new_page()
    errors = _watch(page)
    page.goto(server + "/#kw")
    page.wait_for_selector("#page-kw.on")
    page.wait_for_load_state("networkidle")
    # before a first run, the page says what to do
    for p, sel in [("kw", "#kw-summary"), ("freq", "#fr-summary"), ("coll", "#c-summary"), ("cmp", "#cmp-summary"), ("time", "#t-summary")]:
        page.evaluate("p => { location.hash = p; }", p)
        page.wait_for_selector(f"#page-{p}.on")
        hint = page.eval_on_selector(sel, "e => getComputedStyle(e, '::before').content")
        assert len(hint) > 40 and hint == '"' + page.get_attribute(sel, "data-empty") + '"', (p, hint)
    assert not page.is_visible("#page-cmp h2.section-title")   # no "Pairwise comparisons" title before a run
    # the menu as icons: a short name under each icon; Settings stays visible in a short window
    page.evaluate("location.hash = 'kwic'")
    page.wait_for_selector("#page-kwic.on")
    page.wait_for_timeout(250)
    assert page.eval_on_selector("#sidebar a[data-page=kwic]", "a => getComputedStyle(a, '::after').content") == '"Concordance"'
    assert page.evaluate("() => { const s = document.querySelector('#sidebar'); return s.scrollHeight > s.clientHeight; }")
    assert page.evaluate("""() => { const a = document.querySelector('#sidebar a[data-page=settings]'), r = a.getBoundingClientRect();
        return r.bottom <= innerHeight + 1 && a.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); }""")
    # unavailable buttons look unavailable: dashed outline, grey text
    page.evaluate("location.hash = 'code'")
    page.wait_for_selector("#page-code.on")
    styles = page.eval_on_selector_all("#page-code .btn:disabled", "bs => bs.map(b => getComputedStyle(b).borderStyle)")
    assert styles and set(styles) == {"dashed"}
    # long tables: the header row stays at the top of its card while the rows scroll
    page.evaluate("location.hash = 'wl'")
    page.wait_for_selector("#page-wl.on")
    page.click("#wl-run")
    page.wait_for_selector("#wl-table tbody tr")
    card = "#wl-table"
    assert page.eval_on_selector(card, "t => t.parentElement.scrollHeight > t.parentElement.clientHeight")
    page.eval_on_selector(card, "t => { t.parentElement.scrollTop = 300; }")
    page.wait_for_timeout(100)
    assert page.eval_on_selector(card, "t => Math.abs(t.tHead.getBoundingClientRect().top - t.parentElement.getBoundingClientRect().top)") < 2
    # the top bar fits narrow windows; the corpus name is shown whole on hover
    for w in (1366, 1100, 1024, 900, 800):
        page.set_viewport_size({"width": w, "height": 420})
        page.wait_for_timeout(100)
        assert _outside_appbar(page) == [], w
    assert page.get_attribute("#corpus", "title") == "Random corpus"
    # box plots: no "-0" tick
    page.set_viewport_size({"width": 1280, "height": 900})
    page.evaluate("location.hash = 'kwic'")
    page.wait_for_selector("#page-kwic.on")
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node")
    for p, run, plot in [("cmp", "#cmp-run", "#cmp-plot"), ("div", "#dv-run", "#dv-plot")]:
        page.evaluate("p => { location.hash = p; }", p)
        page.wait_for_selector(f"#page-{p}.on")
        page.click(run)
        page.wait_for_selector(f"{plot} svg text")
        texts = page.eval_on_selector_all(f"{plot} svg text", "ts => ts.map(t => t.textContent.trim())")
        assert not [t for t in texts if re.fullmatch(r"[-−]0(\.0+)?", t)], texts
    assert not errors, errors
    ctx.close()


# ---------------------------------------------------------------- Settings page
def test_settings_page(server, browser):
    """Settings: colour scheme, theme and text size (prefs.js, also in the manual); number format and
    decimals of what is shown (exports unchanged); default analysis options; reset of the display
    preferences; Help at the right of the top bar; Updates and tools cards moved from Corpora."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme="light")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    root = "[document.documentElement.dataset.scheme, document.documentElement.dataset.mode, getComputedStyle(document.documentElement).fontSize]"
    page.goto(server + "/#dash")
    page.wait_for_load_state("networkidle")
    assert page.evaluate(root) == ["green", "light", "15px"]          # defaults

    # Help is in the top bar, right of the relative-frequency selectors, and no longer in the menu;
    # Settings is in the menu; the cards moved from the Corpora page
    assert page.locator(".sidebar a[data-page=help]").count() == 0
    assert page.locator(".sidebar a[data-page=settings]").count() == 1
    order = page.evaluate("[...document.querySelectorAll('.appbar > *')].filter(e => e.offsetParent).map(e => e.id || e.className)")
    assert order[-1] == "help-btn" and order[-2].startswith("subc-chip")
    page.click("#help-btn")
    page.wait_for_selector("#page-help.on")
    assert "on" in page.get_attribute("#help-btn", "class")
    assert page.get_attribute("#update-pill", "href") == "#settings"
    assert page.locator("#page-corpora #mg-update, #page-corpora #mg-save").count() == 0
    page.click(".sidebar a[data-page=settings]")
    page.wait_for_selector("#page-settings.on")
    page.wait_for_selector("#st-server:not([hidden]) #mg-save")
    assert page.is_visible("#up-check")
    # About: version, copyright, GPL (version 3 or later) and the manual's licence
    about = page.inner_text("#st-about")
    version = page.get_attribute("meta[name=app-version]", "content")
    assert f"Lexidion Lab {version}" in about and "Copyright © 2026 Aurélien Amet" in about and "ABSOLUTELY NO WARRANTY" in about
    assert "version 3 or (at your option) any later version" in about
    links = page.eval_on_selector_all("#st-about a", "as => as.map(a => a.href)")
    assert "https://www.gnu.org/licenses/gpl-3.0.html" in links and "https://creativecommons.org/licenses/by/4.0/" in links
    # the cards flow in columns: none overlaps another, and each column is filled from the top
    boxes = page.eval_on_selector_all("#page-settings .card", "cs => cs.filter(c => c.offsetParent).map(c => { const r = c.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })")
    assert len(boxes) == 7
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a[2] <= b[0] + 1 or b[2] <= a[0] + 1 or a[3] <= b[1] + 1 or b[3] <= a[1] + 1, (a, b)
    tops = {}
    for left, top, _, _ in boxes:
        tops.setdefault(round(left), []).append(top)
    assert len(tops) >= 2 and len({round(min(v)) for v in tops.values()}) == 1
    assert page.is_checked("input[name=st-scheme][value=green]") and page.is_checked("input[name=st-mode][value=system]")

    # appearance: applied at once, kept after a reload, followed by the manual
    page.check("input[name=st-scheme][value=purple]")
    page.check("input[name=st-mode][value=dark]")
    page.select_option("#st-text", "1.3")
    assert page.evaluate(root) == ["purple", "dark", "19.5px"]
    assert page.evaluate("getComputedStyle(document.querySelector('.appbar')).backgroundColor") == "rgb(34, 22, 58)"
    page.reload()
    page.wait_for_selector("#page-settings.on")
    assert page.evaluate(root) == ["purple", "dark", "19.5px"]
    assert _outside_appbar(page) == []
    page.evaluate("location.hash = 'help'")
    page.wait_for_selector("#page-help.on")
    frame = page.frame_locator("#help-frame")
    frame.locator(".content").first.wait_for()
    assert page.frames[1].evaluate(root) == ["purple", "dark", "20.8px"]   # manual: 16px × 1.3
    page.evaluate("location.hash = 'settings'")
    page.wait_for_selector("#page-settings.on")
    page.check("input[name=st-scheme][value=orange]")                      # the open manual follows
    page.wait_for_function("() => document.querySelector('#help-frame').contentDocument.documentElement.dataset.scheme === 'orange'")
    page.check("input[name=st-mode][value=system]")
    page.select_option("#st-text", "1")
    assert page.evaluate(root) == ["orange", "light", "15px"]

    # numbers: French format and more decimals on screen; the CSV export is unchanged
    page.evaluate("location.hash = 'kwic'")
    page.wait_for_selector("#page-kwic.on")
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node")
    page.evaluate("location.hash = 'coll'")
    page.wait_for_selector("#page-coll.on")
    page.click("#c-run")
    page.wait_for_selector("#c-table tbody tr")
    csv_before = _csv(page, "c-table")
    cells_en = _cells(page, "#c-table")
    page.evaluate("location.hash = 'settings'")
    page.wait_for_selector("#page-settings.on")
    page.check("input[name=st-num][value=fr]")
    page.select_option("#st-dec", "4")
    page.select_option("#st-pdec", "2")
    assert page.evaluate("[fmtInt(1234567), fmtNum(1234.5), fmtNum(0.5, 1), fmtNum(0.12345, 3), fmtP(0.0312), fmtP(0.004), ivl('1', '2')]") == [
        "1\u202f234\u202f567", "1\u202f234,5000", "0,5", "0,12345", "0,03", "4,0e-3", "[1 ; 2]"]
    assert "12\u202f345 hits" in page.inner_text("#st-num-example")
    page.evaluate("location.hash = 'coll'")
    page.wait_for_selector("#page-coll.on")
    cells_fr = _cells(page, "#c-table")                      # redrawn without a new request
    assert _csv(page, "c-table") == csv_before
    head = page.eval_on_selector_all("#c-table thead th", "ts => ts.map(t => t.textContent.trim())")
    k = next(i for i, h in enumerate(head) if h.startswith("logDice"))
    assert all("," in r[k] and len(r[k].split(",")[1]) == 4 for r in cells_fr)
    assert all(float(f[k].replace(",", ".")) == pytest.approx(float(e[k]), abs=0.006) for e, f in zip(cells_en, cells_fr))
    page.evaluate("location.hash = 'settings'")
    page.wait_for_selector("#page-settings.on")
    page.check("input[name=st-num][value=en]")
    page.select_option("#st-dec", "2")
    page.select_option("#st-pdec", "4")
    assert page.evaluate("[fmtNum(1234.5), fmtP(0.0312), fmtP(0.00001)]") == ["1,234.50", "0.0312", "1.0e-5"]

    # default analysis options: set on the pages now and when the app opens
    page.select_option("#st-exp", "span")
    page.select_option("#st-measure", "ll")
    page.fill("#st-ctx", "7")
    page.press("#st-ctx", "Tab")
    assert page.evaluate("[$('#c-exp').value, $('#u-exp').value, $('#c-sort').value, $('#u-stat').value, S.view.ctx]") == ["span", "span", "ll", "ll", 7]
    page.evaluate("$('#c-sort').value = 'mi'")           # changed on the page for one analysis
    page.reload()
    page.wait_for_selector("#page-settings.on")
    assert page.evaluate("[$('#c-exp').value, $('#c-sort').value, S.view.ctx]") == ["span", "ll", 7]
    page.select_option("#st-exp", "ske")
    page.select_option("#st-measure", "logdice")
    page.fill("#st-ctx", "10")
    page.press("#st-ctx", "Tab")

    # reset of the display preferences: column widths, zebra, line details, concordance view
    page.evaluate("""() => { store.set('cols.kwic', {left: '300px'}); store.set('zebra', true); store.set('details', {place: 'column'});
                            store.set('view', Object.assign({}, S.view, {pageSize: 20})); store.set('history', [{q: 'kept'}]); }""")
    page.click("#st-reset")
    page.wait_for_load_state("load")
    page.wait_for_selector("#page-settings.on")
    left = page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('corpus.')).sort()")
    assert not [k for k in left if k.startswith("corpus.cols.") or k == "corpus.details"]
    assert page.evaluate("store.get('zebra', false)") is False   # the app writes back the default
    assert "corpus.history" in left and "corpus.scheme" in left
    assert page.evaluate("[S.view.pageSize, S.view.ctx, document.body.classList.contains('zebra')]") == [50, 10, False]
    ctx.close()
    assert not errors, "\n".join(errors)


def test_house_style(server, browser):
    """The dashboard lists every page of the menu once; no label is set in capitals (names such as
    logDice keep their case); the corpus text and the headings use the bundled Gentium."""
    page = browser.new_page(viewport={"width": 1280, "height": 820})
    page.goto(server + "/#dash")
    page.wait_for_function("typeof S !== 'undefined' && S.info")
    page.wait_for_selector("#page-dash.on .tool")
    pages = lambda sel: page.eval_on_selector_all(sel, "as => as.map(a => a.getAttribute('href'))")
    menu = [h for h in pages("#sidebar a") if h != "#dash"]
    assert sorted(pages(".tools .tool")) == sorted(menu + ["#help"])
    assert page.evaluate("""[...document.querySelectorAll('body *')]
        .filter(e => getComputedStyle(e).textTransform === 'uppercase').length""") == 0
    page.evaluate("setQuery({qtype: 'simple', text: 'fear'}); setPage('kwic'); runKwic(1)")
    page.wait_for_selector("#k-table td.node")
    page.evaluate("document.fonts.ready")
    for sel in ("#page-kwic h1", "#k-table td.left", "#k-table td.right", "#k-table td.node"):
        assert page.eval_on_selector(sel, "e => getComputedStyle(e).fontFamily").startswith('"Gentium Book Plus"')
    loaded = page.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replaceAll('\"', '') + f.weight)")
    assert {"Gentium Book Plus400", "Gentium Book Plus700"} <= set(loaded)
    # the node column fits the node once the font is there: nothing cut off
    page.wait_for_function("[...document.querySelectorAll('#k-table td.node > .kx')].every(x => x.scrollWidth <= x.clientWidth + 1)")
    page.close()
