# SPDX-License-Identifier: GPL-3.0-or-later
"""The user manual (docs/manual/*.md -> app/static/manual/index.html): the built page is up to date,
every link, anchor, citation and image resolves, every page of the app has its chapter, the CQL
examples run, the numbers quoted from the demo corpus are those the app computes, and the page is
legible (WCAG 2.1 AA contrast) in the light and the dark theme."""
import html
import importlib.util
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs" / "manual"
STATIC = ROOT / "app" / "static"
PAGE = STATIC / "manual" / "index.html"
IMG = STATIC / "manual" / "img"
DEMO = ROOT / "data" / "corpora" / "us-presidents-demo"


def _build_module():
    pytest.importorskip("markdown")
    pytest.importorskip("latex2mathml")
    spec = importlib.util.spec_from_file_location("manual_build", DOCS / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _page() -> str:
    return PAGE.read_text(encoding="utf-8")


def _sources() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(DOCS.glob("*.md"))}


def _outside_code(md: str) -> str:
    """The Markdown without fenced code blocks and code spans."""
    md = re.sub(r"^```.*?^```", "", md, flags=re.S | re.M)
    return re.sub(r"`[^`\n]+`", "", md)


# ---------------------------------------------------------------- the built page
def test_page_is_up_to_date():
    build = _build_module()
    assert PAGE.read_text(encoding="utf-8") == build.build(), "run python docs/manual/build.py"


def test_every_chapter_file_is_built():
    build = _build_module()
    listed = {f for f, _, _ in build.CHAPTERS}
    assert listed == set(_sources()), "a chapter is missing from CHAPTERS, or a listed file is missing"


def test_callouts_are_rendered():
    """Every "> [!KIND]" opens its own call-out, also right after another call-out (Markdown merges
    two blockquotes separated only by a blank line); no marker is left visible."""
    page = _page()
    body = re.sub(r"<(pre|code|script)\b.*?</\1>", "", page, flags=re.S)
    assert not re.search(r"\[!(NOTE|TIP|WARNING|IMPORTANT)\]", body)
    markers = sum(len(re.findall(r"^> \[!(?:NOTE|TIP|WARNING|IMPORTANT)\]", _outside_code(md), re.M))
                  for md in _sources().values())
    assert page.count('<blockquote class="callout ') == markers > 0


def test_formulas_are_converted():
    page = _page()
    body = re.sub(r"<(pre|code|script)\b.*?</\1>", "", page, flags=re.S)
    assert page.count("<math") > 200
    assert "merror" not in page
    # no LaTeX left in the text: no $...$ and no backslash commands outside code and MathML
    text = re.sub(r"<math\b.*?</math>", "", body, flags=re.S)
    assert not re.search(r"\$[^$\s][^$]*\$", text)
    assert not re.search(r"\\(frac|sum|log|sqrt|mathrm|text|left|right|alpha|chi)\b", text)


def test_internal_links_and_ids():
    page = _page()
    ids = re.findall(r'\sid="([^"]+)"', page)
    assert len(ids) == len(set(ids)), "duplicate ids"
    targets = set(re.findall(r'href="#([^"]*)"', page))
    missing = sorted(t for t in targets if t not in set(ids))
    assert not missing, f"links to missing anchors: {missing}"


def test_other_links_and_assets():
    page = _page()
    for href in re.findall(r'(?:href|src)="([^"#][^"]*)"', page):
        href = html.unescape(href)
        if re.match(r"^(https?|mailto):", href):
            continue
        assert (PAGE.parent / href).resolve().is_file(), f"missing file {href}"
    # web links open outside the manual (in the desktop app: in the system browser)
    for a in re.findall(r'<a href="https?://[^>]*>', page):
        assert 'target="_blank"' in a and 'rel="noopener"' in a, a


def test_images_exist_and_are_used():
    page = _page()
    used = set(re.findall(r'src="img/([^"]+)"', page))
    present = {p.name for p in IMG.iterdir() if p.is_file()}
    assert used and used <= present, f"missing images: {sorted(used - present)}"
    assert present <= used, f"unused images: {sorted(present - used)}"
    for tag in re.findall(r"<img\b[^>]*>", page):
        assert re.search(r'alt="[^"]+"', tag), f"image without alt text: {tag}"


def test_markdown_links_resolve_on_github():
    """The sources are also read on GitHub: relative links must point to existing files."""
    for name, md in _sources().items():
        for target in re.findall(r"\]\(([^)\s]+)\)", _outside_code(md)):
            if re.match(r"^(https?|mailto):", target) or target.startswith("#"):
                continue
            path = target.split("#")[0]
            assert (DOCS / path).resolve().exists(), f"{name}: link to missing {target}"


# ---------------------------------------------------------------- citations
def _references() -> dict[str, str]:
    md = (DOCS / "references.md").read_text(encoding="utf-8")
    return {k: v.strip() for k, v in re.findall(r'<a id="([^"]+)"></a>(.*)', md)}


def test_citations_match_the_bibliography():
    refs = _references()
    assert len(refs) > 50
    cited = set()
    for name, md in _sources().items():
        if name == "references.md":
            continue
        for text, key in re.findall(r"\[([^\]]+)\]\(references\.md#([^)]+)\)", _outside_code(md)):
            assert key in refs, f"{name}: no reference {key}"
            cited.add(key)
            entry = refs[key]
            surname = entry.split(",")[0].strip()
            year = re.search(r"\.\s(\d{4}[a-z]?)\.", entry).group(1)
            assert surname in text, f"{name}: [{text}] cites {key}, whose first author is {surname}"
            assert year[:4] in text, f"{name}: [{text}] cites {key}, published in {year}"
    assert not set(refs) - cited, f"references never cited: {sorted(set(refs) - cited)}"


def test_bibliography_is_sorted_and_complete():
    """Unified Style Sheet for Linguistics: alphabetical by first author's surname (particle
    included: de Marneffe under D), then the sole-authored works by year, then the co-authored ones by year;
    every entry has an author, a year and a title."""
    import unicodedata
    fold = lambda t: unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().casefold()
    keys = []
    for e in _references().values():
        m = re.match(r"(.+?)\.\s(\d{4})[a-z]?\.\s\S", e)
        assert m, f"entry without author, year or title: {e[:80]}"
        surname, _, rest = m.group(1).partition(",")
        keys.append((fold(surname), bool(re.search(r"[,&]", rest)), m.group(2)))
    assert keys == sorted(keys)


# ---------------------------------------------------------------- the manual and the app
def test_every_page_of_the_app_has_a_chapter():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    help_of = dict(re.findall(r'(\w+): "([\w-]+)"', re.search(r"const HELP_OF = \{(.*?)\};", js, re.S).group(1)))
    pages = set(re.findall(r'<section class="page" id="page-([\w-]+)"', (STATIC / "index.html").read_text(encoding="utf-8")))
    assert pages - {"help"} == set(help_of), "a page of the app has no chapter in HELP_OF (or the reverse)"
    ids = set(re.findall(r'\sid="([^"]+)"', _page()))
    assert set(help_of.values()) <= ids
    # links from the interface into the manual
    for target in re.findall(r'href="#help/([\w-]+)"', (STATIC / "index.html").read_text(encoding="utf-8")):
        assert target in ids, f"index.html links to a missing section {target}"


def _cql_examples():
    out = []
    for name, md in _sources().items():
        for lang, block in re.findall(r"^```(\w*)\n(.*?)^```", md, re.S | re.M):
            for line in block.splitlines():
                line = line.strip()
                if not lang and re.match(r"^(\[|\(|\d+:|[a-z]+:\[)", line):
                    out.append((name, line))
    return out


@pytest.fixture(scope="module")
def demo():
    from app.corpus import Corpus
    return Corpus(DEMO)


def test_cql_examples_run(demo):
    examples = _cql_examples()
    assert len(examples) >= 12
    for name, q in examples:
        demo.hits(q)   # raises CQLError on a syntax error or an unknown attribute


def test_cql_cheat_sheet_examples_run(demo):
    """The inline examples of the CQL chapter that are whole queries."""
    from app.cql import CQLError
    md = (DOCS / "cql.md").read_text(encoding="utf-8")
    n = 0
    for q in re.findall(r"`([^`\n]+)`", md):
        q = q.replace("\\|", "|")
        if q == "[lemma=fear]":   # the chapter's example of an error
            with pytest.raises(CQLError, match="Unknown attribute 'fear'"):
                demo.hits(q)
        elif re.match(r"^\[[^\]]*=[^\]]*\]( \[.*\])?( within \w+)?$", q) and "..." not in q and "…" not in q:
            demo.hits(q)
            n += 1
    assert n >= 20
    # the other error messages quoted in the chapter
    with pytest.raises(CQLError, match=r"Expected '\]' but found 'end of query' at position 14"):
        demo.hits('[lemma="fear"')
    with pytest.raises(CQLError, match=r"Invalid regular expression '\(a': missing \)"):
        demo.hits('[lemma="(a"]')


def test_numbers_quoted_from_the_demo_corpus(demo):
    """Numbers of the guided tour and the Collocations chapter, as the app computes them."""
    q = demo.build_cql("freedom", "simple")
    s, _ = demo.hits(q)
    assert (len(s), len(set(demo.doc_id[s].tolist())), demo.N) == (276, 38, 222_252)
    tour = (DOCS / "tour.md").read_text(encoding="utf-8")
    assert "276 hits" in tour and "38 of the 83 documents" in tour
    r = demo.collocations(q)
    love = r["rows"][0]
    assert (love["item"], love["f_ab"], love["f_b"], love["left"], love["right"]) == ("love", 26, 196, 24, 2)
    assert (round(love["logdice"], 2), round(love["mi"], 2)) == (10.82, 6.74)
    coll = (DOCS / "collocations.md").read_text(encoding="utf-8")
    assert "logDice 10.82" in coll and "MI 6.74" in coll and "276 hits" in coll
    # Frequency > progression: Bush's speeches end at token 114,978; hits before; bandwidth and peak
    bush = [i for i, d in enumerate(demo.docs) if d.get("president") == "Bush"]
    assert bush == list(range(len(bush))) and int(demo.doc_starts[len(bush)]) == 114_978
    r = demo.progression([q, demo.build_cql("terror", "simple")])
    fr, te = r["series"]
    assert sum(p < 114_978 for p in fr["positions"]) == 237 and (te["hits"], sum(p < 114_978 for p in te["positions"])) == (115, 113)
    assert (round(fr["density"]["bandwidth"]), round(max(fr["density"]["values"])), round(fr["pm"])) == (10_388, 3_744, 1_242)
    freq = (DOCS / "frequency.md").read_text(encoding="utf-8")
    assert all(x in freq for x in ("114,978 (51.7% of the text)", "237 of the 276 hits", "113 of the 115",
                                   "10,388 tokens", "3,744 per million", "1,242"))


# ---------------------------------------------------------------- legibility
@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        except Exception as e:  # browser binary not installed
            pytest.skip(f"Chromium for Playwright not available: {e}")
        yield b
        b.close()


@pytest.mark.parametrize("colours", ["green", "purple", "orange"])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_manual_is_legible_and_works_offline(browser, scheme, colours):
    audit = "\n".join(line for line in (ROOT / "tests" / "ui" / "contrast.js").read_text(encoding="utf-8").splitlines()
                      if not line.startswith("//"))
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
    # the colour scheme chosen in the app's Settings (localStorage, read by app/static/prefs.js)
    ctx.add_init_script(f'localStorage.setItem("corpus.scheme", JSON.stringify("{colours}"))')
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("request", lambda r: errors.append(f"external request {r.url}") if not r.url.startswith("file:") else None)
    page.goto(PAGE.as_uri())
    assert page.evaluate("[document.documentElement.dataset.scheme, document.documentElement.dataset.mode]") == [colours, scheme]
    page.evaluate("document.querySelectorAll('img').forEach(i => i.loading = 'eager')")
    # the lazy images start loading now: wait for them (a broken image never gets a natural width)
    page.wait_for_function("[...document.images].every(i => i.complete)", timeout=30_000)
    broken = page.evaluate("[...document.images].filter(i => !i.naturalWidth).map(i => i.getAttribute('src'))")
    assert not broken, f"images that do not load: {broken}"
    low = [f'{o["sel"]} "{o["text"]}" {o["ratio"]}:1 (needs {o["need"]})' for o in page.evaluate(audit)]
    # search: finds the section, shows it in the results, Enter opens it
    page.fill("#search", "kendall")
    assert page.locator("#results a").count() > 0
    low += [f'search: {o["sel"]} "{o["text"]}" {o["ratio"]}:1' for o in page.evaluate(audit)]
    page.press("#search", "Enter")
    assert page.evaluate("location.hash").startswith("#")
    # the application opens a section without a #fragment (see showManual in app.js)
    page.evaluate("manualGoTo('collocations')")
    assert abs(page.evaluate("document.getElementById('collocations').getBoundingClientRect().top") - 16) < 2
    ctx.close()
    assert not errors, "\n".join(errors)
    assert not low, "low contrast:\n" + "\n".join(low)


def test_print_layout(browser):
    """The PDF is printed from the page (docs/manual/pdf.py): cover and contents only in print,
    every chapter in the printed contents; the project credit at the end, on screen and in print."""
    page = browser.new_page()
    page.goto(PAGE.as_uri())
    assert not page.locator(".cover").is_visible()
    credit = page.locator("main > p.credit")
    assert credit.inner_text() == "© Project by LinguistCode." and credit.is_visible()
    assert page.evaluate("document.querySelector('main').lastElementChild.className") == "credit"
    page.emulate_media(media="print")
    assert credit.is_visible() and not page.locator(".generated").is_visible()
    assert page.locator(".cover").is_visible() and not page.locator("#toc").is_visible()
    chapters = page.eval_on_selector_all("section.chapter > h1[id]", "hs => hs.map(h => h.id)")
    printed = page.eval_on_selector_all(".print-toc a", "as => as.map(a => a.getAttribute('href').slice(1))")
    assert printed == chapters and len(chapters) >= 25
    page.close()
