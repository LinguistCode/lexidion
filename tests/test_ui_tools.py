# SPDX-License-Identifier: GPL-3.0-or-later
"""Browser tests of the tools when answers come late or the controls change: a result is shown only
for the last request, says what it was computed on, and is computed again when that changes."""
import pytest

pytest.importorskip("playwright.sync_api")

from corpus_factory import HAND_DOCS, random_docs, write_index  # noqa: E402
from test_ui import _api, _watch, browser, serve  # noqa: E402, F401

# the next request whose address matches SLOW.re is answered SLOW.ms later
SLOW_JS = """(() => { const f = window.fetch; window.SLOW = null; window.HELD = 0; window.fetch = async (u, o) => {
  const s = window.SLOW;
  if (s && new RegExp(s.re).test(String(u))) {
    window.SLOW = null; window.HELD++;
    const r = await f(u, o); await new Promise(x => setTimeout(x, s.ms)); window.HELD--; return r;
  }
  return f(u, o); }; })()"""


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    data = tmp_path_factory.mktemp("tools")
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    write_index(data / "corpora" / "hand", HAND_DOCS, "Hand corpus")
    with serve(data) as url:
        for sp in "AB":
            _api(url, "/api/subcorpora", {"corpus": "rand", "name": f"Speaker {sp}", "filters": {"speaker": [sp]}})
        for name, y in (("Early", 2000), ("Late", 2010)):
            _api(url, "/api/subcorpora", {"corpus": "rand", "name": name, "filters": {"year": [str(y + i) for i in range(10)]}})
        yield url


@pytest.fixture()
def page(site, browser):  # noqa: F811
    ctx = browser.new_context(viewport={"width": 1366, "height": 900})
    ctx.add_init_script(SLOW_JS)
    p = ctx.new_page()
    p.errors = _watch(p)
    p.goto(site + "/#dash")
    p.wait_for_load_state("networkidle")
    if p.input_value("#corpus") != "rand":
        p.select_option("#corpus", "rand")
        p.wait_for_function("S.corpus === 'rand' && S.info?.tokens > 1000")
        p.wait_for_load_state("networkidle")
    p.ids = p.evaluate("Object.fromEntries(S.info.subcorpora.map(s => [s.name, s.id]))")
    yield p
    ctx.close()
    assert p.errors == []


def _query(page, text="fear"):
    page.evaluate("t => { setQuery({ qtype: 'simple', text: t }); }", text)


def _settled(page):
    page.wait_for_function("window.HELD === 0 && busyCount === 0")
    page.wait_for_load_state("networkidle")


TOOLS = [("runFreq()", "/api/frequency", "fr-table"), ("runColl()", "/api/collocations", "c-table"),
         ("runCmp()", "/api/compare", "cmp-pairs"), ("runTime()", "/api/time", "t-table"),
         ("runWl()", "/api/wordlist", "wl-table"), ("runComp()", "/api/patterns", "pt-table")]


@pytest.mark.parametrize("run, url, table", TOOLS, ids=[t[2] for t in TOOLS])
def test_the_answer_to_an_earlier_request_is_not_shown(page, run, url, table):
    """Early (slow), then Late: the page must end with the numbers of Late."""
    _query(page)
    page.evaluate("$('#pt-lemma').value = 'fear'; $('#cmp-by').value = 'attr:speaker'; $('#cmp-boot').selectedIndex = 0")
    a, b = page.ids["Early"], page.ids["Late"]
    page.evaluate("([id, run]) => { setSubc(id); return eval(run); }", [b, run])
    alone = page.text_content("#" + table)
    page.evaluate("([id, run]) => { setSubc(id); return eval(run); }", [a, run])
    assert len(alone) > 50 and page.text_content("#" + table) != alone
    page.evaluate("""([a, b, run, url]) => { setSubc(a); window.SLOW = { re: url + '$', ms: 700 }; eval(run);
                     setSubc(b); eval(run); }""", [a, b, run, url])
    assert page.evaluate("window.HELD") == 1
    _settled(page)
    assert page.text_content("#" + table) == alone


def test_an_answer_for_the_corpus_left_is_not_shown(page):
    _query(page)
    page.evaluate("() => { window.SLOW = { re: '/api/frequency$', ms: 900 }; runFreq(); }")
    page.evaluate("switchCorpus('hand')")
    _settled(page)
    assert page.evaluate("S.corpus") == "hand" and page.text_content("#fr-table") == ""


def test_word_list_pages_and_download_keep_the_request_shown(page):
    page.evaluate("location.hash = '#wl'")
    page.evaluate("id => { setSubc(id); $('#wl-attr').value = 'lemma'; return runWl(); }", page.ids["Speaker A"])
    total = page.evaluate("WL.res.total")
    page.evaluate("() => { setSubc(''); $('#wl-attr').value = 'word'; }")
    page.evaluate("runWl(1, WL.body)")
    assert page.evaluate("[WL.res.total, WL.body.attr, WL.body.subcorpus]") == [total, "lemma", page.ids["Speaker A"]]
    assert page.evaluate("wlKey() !== WL.key")         # going back to the page computes the new settings


def test_a_changed_subcorpus_definition_outdates_the_results(page):
    _query(page)
    page.evaluate("id => { setSubc(id); return runFreq(); }", page.ids["Speaker A"])
    k = page.evaluate("[qKey(), wlKey(), caKey()]")
    page.evaluate("subcUpdated(S.info.subcorpora)")
    assert all(x != y for x, y in zip(k, page.evaluate("[qKey(), wlKey(), caKey()]")))


def test_a_frequency_row_and_its_concordance_agree(page):
    page.evaluate("setQuery({ qtype: 'cql', text: '[lemma=\"fear\"] [pos=\"NOUN|VERB\"]' })")
    page.evaluate("S.filter = { mode: 'pos', attr: 'pos', value: 'DET', left: 3, right: 3 }")
    res = page.evaluate("""async () => (await api('/api/frequency', { ...queryBody(), by: 'node', attr: 'lc' })).rows.slice(0, 3)""")
    for r in res:
        n = page.evaluate("""async v => { const f = S.filter;
            S.filter = filterOf([...filterChain(f), { node: { attr: 'lc', value: v } }]);
            await runKwic(); const n = S.kwic.res.total; const chips = filterChain(S.filter).length; S.filter = f; return [n, chips]; }""", r["value"])
        assert n == [r["hits"], 2]
    _settled(page)


def test_a_double_click_saves_one_subcorpus(site, page):
    page.click("#subc-add")
    page.wait_for_selector("#page-subc.on")
    page.wait_for_function("!document.querySelector('#sc-save').disabled")
    page.fill("#sc-name", "Twice")
    page.click("#sc-fields [data-attr=speaker] label:has-text('C')")
    page.evaluate("() => { window.SLOW = { re: '/api/subcorpora$', ms: 400 }; scSave(false); scSave(false); }")
    page.wait_for_selector('#sc-size .sc-status:has-text("“Twice”")')
    _settled(page)
    names = [s["name"] for s in _api(site, "/api/info?corpus=rand")["subcorpora"]]
    assert names.count("Twice") == 1 and not page.is_visible("#error")
    assert page.is_enabled("#sc-save")


def test_opening_two_subcorpora_in_a_row_shows_the_last(page):
    page.evaluate("location.hash = '#subc'")
    page.wait_for_selector("#page-subc.on")
    page.evaluate("""() => { const [a, b] = ['Speaker A', 'Speaker B'].map(n => S.info.subcorpora.find(s => s.name === n));
                     scOpen(a); return scOpen(b); }""")
    _settled(page)
    assert page.input_value("#sc-name") == "Speaker B"
    assert page.evaluate("scDefinition().filters") == {"speaker": ["B"]}


def test_a_condition_the_fields_cannot_show_is_kept(page):
    """speaker was a number when the subcorpus was made: its range stays until it is removed."""
    page.evaluate("location.hash = '#subc'")
    page.wait_for_selector("#page-subc.on")
    sc = {"id": "zz", "name": "Old", "kind": "text_types", "filters": {}, "ranges": {"speaker": [1, 2], "year": [2003, 2005]}, "dates": {}}
    page.evaluate("async sc => { await scValues(); scBuildFields(sc); }", sc)
    d = page.evaluate("scTextTypes()")
    assert d["ranges"]["speaker"] == [1, 2] and [float(x) for x in d["ranges"].get("year") or d["dates"]["year"]] == [2003, 2005]
    page.click("#sc-kept button")
    assert "speaker" not in page.evaluate("scTextTypes().ranges")
    _settled(page)


def test_lexicon_results_and_edit_form_belong_to_one_category(site, page):
    ids = [_api(site, "/api/lexicons", {"name": n, "text": w}) for n, w in (("One", "fear\nwar"), ("Two", "hope"))]
    assert len(ids) == 2
    page.evaluate("location.hash = '#lex'")
    page.wait_for_selector("#page-lex.on")
    page.wait_for_load_state("networkidle")
    page.evaluate("loadLexicons()")
    page.wait_for_function("LX.list.length === 2")
    one, two = page.evaluate("['One', 'Two'].map(n => LX.list.find(l => l.name === n).id)")
    page.select_option("#lx-lex", one)
    page.click("#lx-run")
    page.wait_for_function("LX.res?.total > 0")
    page.click("#lx-edit")
    page.wait_for_function("document.querySelector('#lx-words').value.includes('war')")
    page.select_option("#lx-lex", two)
    assert not page.is_visible("#lx-form") and page.text_content("#lx-summary") == ""
    page.evaluate("one => { $('#lx-lex').value = one; selectLexicon(one); window.SLOW = { re: '/analyse', ms: 500 }; runLex(); }", one)
    page.select_option("#lx-lex", two)
    _settled(page)
    assert page.evaluate("LX.res") is None


def test_a_job_on_another_corpus_leaves_the_page_alone(page):
    page.click("#subc-add")
    page.wait_for_selector("#page-subc.on")
    page.wait_for_load_state("networkidle")
    page.fill("#sc-name", "Being typed")
    page.evaluate("mgCorporaChanged(['hand'], true)")
    _settled(page)
    assert page.input_value("#sc-name") == "Being typed" and page.evaluate("S.corpus") == "rand"
    gen = page.evaluate("S.gen")
    page.evaluate("mgCorporaChanged(['rand'], true)")            # the open corpus was replaced
    _settled(page)
    assert page.evaluate("S.gen") > gen


def test_every_tool_page_after_a_change_of_corpus(page):
    """Results of one corpus do not stay under another, and no download of them is offered."""
    _query(page)
    page.evaluate("async () => { await runFreq(); await runWl(); PT.comp = null; await runCa(); }")
    page.evaluate("switchCorpus('hand')")
    _settled(page)
    assert page.evaluate("[WL.res, CA.res].every(x => !x)") and page.text_content("#fr-table") == ""
    assert page.is_disabled("#wl-csv")


def test_downloads_say_what_they_hold(page):
    """The first line of a CSV: query, subcorpus and filter of the table shown, not of the controls."""
    import csv
    from pathlib import Path
    _query(page)
    page.evaluate("""id => { setSubc(id); S.filter = { mode: 'neg', attr: 'lc', value: 'war', left: 3, right: 2 };
        $('#c-minab').value = 1; $('#c-minb').value = 1; }""", page.ids["Early"])
    page.evaluate("async () => { await runFreq(); await runColl(); await runTime(); }")
    page.evaluate("() => { setSubc(''); S.filter = null; }")
    for hash_, btn in (("freq", "#fr-csv"), ("coll", "#c-csv"), ("time", "#t-csv")):
        with page.expect_download() as dl:
            page.evaluate("b => $(b).click()", btn)
        raw = Path(dl.value.path()).read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf# Random corpus | query: "), hash_
        note, *rows = raw.decode("utf-8-sig").splitlines()
        assert '"fear' in note and "| subcorpus: Early | filter: not containing lc “war” (3L 2R) |" in note, note
        assert "per million" in note
        rows = list(csv.reader(rows))
        assert len(rows) > 1 and len({len(r) for r in rows}) == 1


def test_files_not_in_utf8_are_listed_in_corpus_info(page):
    page.evaluate("async () => { S.info.encodings = { 'Windows-1252': ['old/a.txt', 'b.txt'] }; $('#info-body').prepend(encodingsCard()); location.hash = '#info'; }")
    page.wait_for_selector("#page-info.on")
    text = page.inner_text(".info-unmatched")
    assert "2 files read as Windows-1252" in text and "old/a.txt" in text


def test_overlapping_subcorpora_are_explained(site, page):
    """Speaker A and Early share documents: pairs without a test, and keywords counted in the focus only."""
    _query(page)
    a, early, b = page.ids["Speaker A"], page.ids["Early"], page.ids["Speaker B"]
    page.evaluate("""async ids => { buildCmpOptions(); $('#cmp-by').value = '__subc'; $('#cmp-boot').selectedIndex = 1;
        $$('#cmp-subcs input').forEach(i => { i.checked = ids.includes(i.value); }); await runCmp(); }""", [a, b, early])
    rows = page.eval_on_selector_all("#cmp-pairs tbody tr", "rs => rs.map(r => r.textContent)")
    assert len(rows) == 3 and sum("not tested" in r for r in rows) == 2
    assert "no test is made" in page.text_content("#cmp-stats") and "3 pairs (Bonferroni ×1)" in page.text_content("#cmp-summary")
    page.evaluate("""async ([f, r]) => { $('#kw-focus').value = f; $('#kw-reftype').value = 'subcorpus'; syncRefType();
        $('#kw-refsub').value = r; await runKw(); }""", [a, early])
    assert "counted in the focus only" in page.text_content("#kw-summary")
    assert "documents of the focus (" in page.evaluate("kwNote(...S.kwRes)")
    page.evaluate("""async ids => { location.hash = '#ca'; $('#cor-by').value = '__subc'; caSyncParts();
        $$('#cor-subcs input').forEach(i => { i.checked = ids.includes(i.value); }); caSyncParts(); $('#cor-min').value = 1; await runCa(); }""", [a, b, early])
    text = page.text_content("#cor-stats")
    assert "Active columns share documents: Speaker A and Early" in text.replace("Early and Speaker A", "Speaker A and Early") and "χ² of the table" not in text


def test_collocations_say_that_the_query_searches_some_documents(page):
    page.evaluate("async () => { setQuery({ qtype: 'cql', text: '[lemma=\"fear\"] within <doc speaker=\"A\"/>' }); await runColl(); }")
    assert "documents that the query searches" in page.text_content("#c-summary")


def test_the_tree_of_many_points_is_drawn_from_its_top(page):
    """1,500 points, two merges at a time: the drawing keeps 60 leaves that hold every point."""
    n = page.evaluate(r"""() => {
      const n = 1500, pts = Array.from({ length: n }, (_, i) => ({ label: 'w' + i, f: n - i }));
      const merges = [], heights = []; let nodes = pts.map((_, i) => i);
      while (nodes.length > 1) { const [a, b, ...rest] = nodes; merges.push([a, b]); heights.push(merges.length); nodes = [...rest, n + merges.length - 1]; }
      const kids = {}; merges.forEach((m, t) => { kids[n + t] = m; });
      const order = [], stack = [2 * n - 2]; while (stack.length) { const x = stack.pop(); if (x < n) order.push(x); else stack.push(kids[x][1], kids[x][0]); }
      const t = caTree(pts, { k: 1, heights, merges, order, clusters: pts.map(() => 1) });
      const sizes = t.pts.map(p => +p.label.match(/\((\d+)\)$/)[1]);
      return [t.n, t.merges.length, t.h.length, new Set(t.order).size, sizes.reduce((a, b) => a + b), Math.max(...t.merges.flat()), t.h.at(-1)];
    }""")
    assert n == [60, 59, 59, 60, 1500, 117, 1499]


# ------------------------------------------------------------------ how the pages behave
BAD = "setQuery({ qtype: 'cql', text: '[lemma=' }, { history: false })"
FAIL = [("runFreq()", BAD, "#fr-table", "#fr-csv"), ("runColl()", BAD, "#c-table", "#c-csv"),
        ("runCollGroups()", BAD, "#cg-table", "#cg-csv"),
        ("runCmp()", BAD, "#cmp-pairs", "#cmp-csv"), ("runTime()", BAD, "#t-table", "#t-csv"),
        ("runWl()", "$('#wl-regex').value = '('", "#wl-table", "#wl-csv"),
        ("runKw()", "$('#kw-regex').value = '('", "#kw-table", "#kw-csv"),
        ("runDiv()", "$('#dv-win').value = 1", "#dv-docs", "#dv-csv"),
        ("runCa()", "$('#cor-min').value = 1e9", "#cor-summary", "#cor-csv"),
        ("runComp()", "$('#pt-lemma').value = 'zzzz'", "#pt-table", "#pt-csv")]


@pytest.mark.parametrize("run, spoil, table, csv", FAIL, ids=[f[0] for f in FAIL])
def test_a_run_that_fails_leaves_no_earlier_result(page, run, spoil, table, csv):
    _query(page)
    page.evaluate("""a => { $('#pt-lemma').value = 'fear'; $('#cmp-by').value = $('#cg-by').value = 'attr:speaker';
        $('#cmp-boot').selectedIndex = 0; $('#kw-focus').value = a; $('#kw-p').value = 1; $('#cor-min').value = 1; }""", page.ids["Speaker A"])
    page.evaluate(run)
    _settled(page)
    assert page.text_content(table) != "" and page.text_content("#error") == ""
    assert not page.is_disabled(csv)
    page.evaluate(spoil)
    page.evaluate(run)
    _settled(page)
    assert page.text_content("#error") != ""
    assert page.text_content(table) == "" and page.is_disabled(csv)
    assert page.errors and all("40" in e or "42" in e for e in page.errors)
    page.errors.clear()                                       # the refusal asked for


def test_lines_of_another_subcorpus_do_not_stay_after_an_error(page):
    _query(page)
    page.evaluate("runKwic(1)")
    assert page.is_visible("#kwic-results-view")
    page.route("**/api/kwic", lambda r: r.fulfill(status=400, content_type="application/json", body='{"detail": "refused"}'))
    page.evaluate("runKwic(1)")                               # the same lines asked again: they stay
    assert page.is_visible("#kwic-results-view") and page.text_content("#error") == "refused"
    page.evaluate("id => { setSubc(id); return runKwic(1); }", page.ids["Early"])
    assert page.is_visible("#kwic-form-view") and page.text_content("#error") == "refused"
    page.errors.clear()


def test_minimum_frequency_comes_back_with_single_items(page):
    size = lambda n: page.evaluate("n => { $('#wl-n').value = n; $('#wl-n').dispatchEvent(new Event('change')); return $('#wl-min').value; }", n)  # noqa: E731
    page.evaluate("setPage('wl')")
    _settled(page)
    page.fill("#wl-min", "1")
    assert [size("2"), size("3"), size("1")] == ["2", "2", "1"]
    size("2")
    page.fill("#wl-min", "2")                                 # typed: kept
    assert size("1") == "2"
    page.fill("#wl-min", "5")
    assert [size("2"), size("1")] == ["5", "5"]


def test_lexicons_similar_words_and_patterns_follow_the_subcorpus(site, page):
    lid = _api(site, "/api/lexicons", {"name": "follow", "text": "fear\nwar"})["id"]
    a = page.ids["Speaker A"]
    page.evaluate("lid => { ownStore.set('lex.cur', lid); setPage('lex'); }", lid)
    _settled(page)
    page.evaluate("$('#lx-by').value = ''; $('#lx-by').dataset.touched = '1'; runLex()")
    whole = page.text_content("#lx-summary")
    page.select_option("#subc", a)
    page.wait_for_function("$('#lx-summary').textContent.includes('Speaker A')")
    assert page.text_content("#lx-summary") != whole
    page.select_option("#unit", "words")
    page.wait_for_function("LX.res.unit === 'words'")
    page.evaluate("setPage('pat'); $('#pt-by').value = $('#ps-by').value = 'year'; $('#pt-lemma').value = 'fear'; $('#ps-nouns').value = 'fear'")
    page.evaluate("Promise.all([runComp(), runShell()])")
    page.evaluate("setPage('thes'); $('#th-lemma').value = 'fear'; $('#th-min').value = 5; $('#th-by').value = ''")
    page.evaluate("runThes()")
    assert page.evaluate("LX.thes._ask.sub") == a
    page.select_option("#subc", "")
    page.wait_for_function("LX.thes._ask.sub === null")
    for p, res in (("pat", "PT.comp"), ("pat", "PT.shell"), ("lex", "LX.res")):   # changed on another page
        page.evaluate("p => setPage(p)", p)
        page.wait_for_function(res + "._ask.sub === null")
    _settled(page)


def test_a_lexicon_category_is_renamed_and_its_multi_word_entries_reported(site, page):
    lid = _api(site, "/api/lexicons", {"name": "names", "text": "fear\tone\nwar\ttwo"})["id"]
    page.evaluate("lid => { ownStore.set('lex.cur', lid); setPage('lex'); }", lid)
    _settled(page)
    page.select_option("#lx-catsel", "one")
    page.click("#lx-edit")
    page.wait_for_function("!$('#lx-save').disabled")
    page.fill("#lx-cat", "first")
    page.fill("#lx-words", "fear\nice cream")
    page.click("#lx-save")
    page.wait_for_function("$('#error').textContent !== ''")
    assert page.text_content("#error") == "1 multi-word entry was left out (only single words are matched)."
    assert page.eval_on_selector_all("#lx-catsel option", "os => os.map(o => o.value)") == ["first", "two"]
    assert page.input_value("#lx-catsel") == "first"
    page.click("#lx-new")
    page.fill("#lx-name", "typed")
    page.fill("#lx-words", "fear, ice cream, old age")
    page.click("#lx-save")
    page.wait_for_function("$('#error').textContent.startsWith('2 multi-word entries')")


def test_two_windows_keep_their_own_corpus(site, page):
    page.evaluate("id => { setSubc(id); }", page.ids["Early"])
    _query(page, "fear")
    other = page.context.new_page()
    other.goto(site + "/#dash")
    other.wait_for_load_state("networkidle")
    assert other.evaluate("S.corpus") == "rand"               # a new window starts with the last one used
    other.select_option("#corpus", "hand")
    other.wait_for_function("S.info?.id === 'hand' || S.info?.name === 'Hand corpus'")
    other.evaluate("setQuery({ qtype: 'simple', text: 'the' })")
    page.reload()
    page.wait_for_load_state("networkidle")
    assert page.evaluate("[S.corpus, $('#subc').value, S.q.text]") == ["rand", page.ids["Early"], "fear"]
    other.reload()
    other.wait_for_load_state("networkidle")
    assert other.evaluate("[S.corpus, S.q.text]") == ["hand", "the"]


@pytest.mark.parametrize("address", ["nothing", "a/b", "%20x", "1.2:3"])
def test_an_unknown_address_opens_the_dashboard(site, page, address):
    p = page.context.new_page()
    p.goto(site + "/#" + address)
    p.wait_for_selector("#page-dash.on")                      # S.page is "dash" before the first page is set
    p.wait_for_function("S.info && location.hash === '#dash'")
    assert p.evaluate("[S.page, location.hash, $('#error').textContent]") == ["dash", "#dash", ""]


# last: serve() replaces the module that the server of `site` runs
def test_the_corpora_page_is_filled_when_its_script_comes_last(browser, tmp_path):  # noqa: F811
    """The list of corpora is answered before manage.js is there: the first-run page stayed empty."""
    import time
    with serve(tmp_path) as url:
        ctx = browser.new_context()
        p = ctx.new_page()

        def late(route):
            time.sleep(0.6)
            route.continue_()
        p.route("**/manage.js*", late)
        p.goto(url + "/#kwic")
        p.wait_for_selector("#mg-first", state="visible", timeout=5000)
        ctx.close()
