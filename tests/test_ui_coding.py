# SPDX-License-Identifier: GPL-3.0-or-later
"""Browser tests of the concordance and the coding page under real use: keys typed faster than the
disk saves, filters while lines are being coded, switching projects, late answers of the server."""
import json

import pytest

pytest.importorskip("playwright.sync_api")

from test_ui import _api, _watch, browser, serve, server  # noqa: E402, F401

DIMS = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "concern"}, {"name": "other"}]},
        {"name": "Agent", "categories": [{"name": "human"}, {"name": "non-human"}]}]
# saving a code takes 400 ms, as on a slow or synchronised disk
SLOW_CODES_JS = """(() => { const f = window.fetch; window.fetch = async (u, o) => {
  if (/\\/api\\/coding\\/[^/]+\\/(code|line)$/.test(String(u))) await new Promise(r => setTimeout(r, 400));
  return f(u, o); }; })()"""


@pytest.fixture()
def opened(server, browser):  # noqa: F811
    """opened(name, n, dims, slow) -> (page, project id, errors) on the coding page of a new project."""
    done = []

    def go(name, n=12, dims=DIMS, slow=False, **kw):
        pid = _api(server, "/api/coding", {"query": "fear", "qtype": "simple", "name": name, "sample_size": n, "seed": 4,
                                           "dimensions": dims, **kw})["id"]
        ctx = browser.new_context(viewport={"width": 1366, "height": 900})
        if slow:
            ctx.add_init_script(SLOW_CODES_JS)
        page = ctx.new_page()
        errors = _watch(page)
        page.goto(server + "/#code")
        page.wait_for_selector("#page-code.on")
        page.wait_for_load_state("networkidle")
        _open(page, pid)
        done.append((ctx, pid))
        return page, pid, errors
    yield go
    for ctx, pid in done:
        ctx.close()
        _api(server, f"/api/coding/{pid}", method="DELETE")


def _open(page, pid):
    """Open a project of the list and wait until it is shown (what was being opened before gives way)."""
    page.wait_for_function("id => [...document.querySelector('#cd-proj').options].some(o => o.value === id)", arg=pid)
    page.evaluate("id => { document.querySelector('#cd-proj').value = id; return openProject(id); }", pid)
    page.wait_for_selector("#cd-lines .cat-pick")


def _codes(server, pid, coder="A"):  # noqa: F811
    """{line: [category name per dimension]} as saved."""
    pr = _api(server, f"/api/coding/{pid}")
    names = [(d["id"], {c["id"]: c["name"] for c in d["categories"]}) for d in pr["dimensions"]]
    return {int(i): [cats.get(e.get(d)) for d, cats in names] for i, e in pr["codes"][coder].items()}


def test_keys_typed_faster_than_the_codes_are_saved(server, opened):  # noqa: F811
    page, pid, errors = opened("Fast", slow=True)
    for k in ["1", "2", "3", "1", "x", "2", "2"]:       # line 1, line 2, line 3 removed, line 4
        page.keyboard.press(k)
    assert page.evaluate("CD.visible[CD.active]") == 4   # the cursor did not wait for the disk
    page.evaluate("cdSaved()")
    assert _codes(server, pid) == {0: ["emotion", "non-human"], 1: ["other", "human"], 3: ["concern", "non-human"]}
    assert [v["i"] for v in _api(server, f"/api/coding/{pid}")["view"] if v["removed"]] == [2]
    assert page.text_content("#cd-prog").startswith("3 / 11")
    assert errors == []


def test_a_code_that_is_not_saved_is_taken_back(server, opened):  # noqa: F811
    page, pid, _ = opened("Failing")
    page.route("**/code", lambda r: r.fulfill(status=500, content_type="application/json", body='{"detail": "disk full"}'))
    page.keyboard.press("2")
    page.wait_for_selector("#error:not([hidden])")
    assert "disk full" in page.text_content("#error")
    assert page.query_selector("#cd-lines .cat-pick.on") is None and _codes(server, pid) == {}
    assert page.text_content("#cd-prog").startswith("0 / 12")


def test_paging_does_not_skip_lines_of_a_filter(opened):
    """Show > not fully coded: coding the lines of a page must not shift those of the next one."""
    page, pid, errors = opened("Paging", dims=DIMS[:1])
    page.evaluate("CD.perPage = 5")
    page.select_option("#cd-filter", "todo")
    page.evaluate("document.activeElement.blur()")
    for _ in range(5):
        page.keyboard.press("1")
        page.wait_for_load_state("networkidle")
    shown = "() => [...document.querySelectorAll('#cd-lines tr[data-i]')].map(r => +r.dataset.i)"
    assert page.evaluate(shown) == [5, 6, 7, 8, 9]
    assert page.evaluate("CD.visible[CD.active]") == 5
    page.click("#cd-pager button:has-text('Previous')")
    assert page.evaluate(shown) == [0, 1, 2, 3, 4]       # still there, to be checked
    page.click("#cd-pager button:has-text('Next')")
    assert page.evaluate(shown) == [5, 6, 7, 8, 9]
    page.select_option("#cd-filter", "all")
    page.select_option("#cd-filter", "todo")             # chosen again: the list is up to date
    assert page.evaluate(shown) == [5, 6, 7, 8, 9] and page.evaluate("CD.visible.length") == 7
    assert errors == []


def test_display_options_keep_the_active_line(opened):
    page, pid, errors = opened("Active", dims=DIMS[:1])
    page.select_option("#cd-filter", "todo")
    page.evaluate("document.activeElement.blur()")
    for _ in range(3):
        page.keyboard.press("1")
        page.wait_for_load_state("networkidle")
    page.evaluate("detSave({ place: 'column' })")
    assert page.evaluate("CD.visible[CD.active]") == 3
    page.select_option("#cd-ctx", "20")
    page.wait_for_load_state("networkidle")
    assert page.evaluate("CD.visible[CD.active]") == 3
    assert page.get_attribute("#cd-lines tr.active", "data-i") == "3"
    assert errors == []


def test_line_details_changed_while_a_reading_project_is_open(server, opened):  # noqa: F811
    rd = _api(server, "/api/reading", {"name": "Read", "mode": "all", "dimensions": DIMS})["id"]
    page, pid, errors = opened("Lines")
    page.select_option("#cd-proj", rd)
    page.wait_for_function("id => RD.proj?.id === id", arg=rd)
    page.evaluate("detSave({ place: 'column' })")        # as from the concordance's View menu
    _api(server, f"/api/coding/{rd}", method="DELETE")
    assert errors == []


def test_shortcuts_after_using_the_toolbar_with_the_mouse(server, opened):  # noqa: F811
    page, pid, errors = opened("Focus", dims=DIMS[:1])
    page.click("#cd-auto")                                # off
    page.click("#cd-auto")                                # on again
    page.keyboard.press("1")
    page.locator("#cd-order").dispatch_event("pointerdown")
    page.focus("#cd-order")
    page.select_option("#cd-order", "corpus")
    page.keyboard.press("2")
    page.evaluate("cdSaved()")
    assert ["concern"] in _codes(server, pid).values()
    # reached with the keyboard, a menu keeps the focus
    page.focus("#cd-order")
    page.select_option("#cd-order", "sample")
    assert page.evaluate("document.activeElement.id") == "cd-order"
    assert errors == []


def test_import_asks_before_replacing_a_coder(server, opened, tmp_path):  # noqa: F811
    page, pid, errors = opened("Clash", dims=DIMS[:1])
    pr = _api(server, f"/api/coding/{pid}/project.json")
    cats = [c["id"] for c in pr["dimensions"][0]["categories"]]
    pr["codes"] = {"A": {"0": {pr["dimensions"][0]["id"]: cats[1]}}}
    f = tmp_path / "copy.json"
    f.write_text(json.dumps(pr), encoding="utf-8")
    page.keyboard.press("1")
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    page.set_input_files("#cd-import", str(f))
    page.wait_for_function("() => document.querySelector('#cd-import').value === ''")
    assert "replaces the codes here" in asked[0] and _codes(server, pid) == {0: ["emotion"]}
    page.once("dialog", lambda d: d.accept(d.default_value))
    page.set_input_files("#cd-import", str(f))
    page.wait_for_function("() => CD.proj?.codes['A (imported)']")
    assert _codes(server, pid) == {0: ["emotion"]} and _codes(server, pid, "A (imported)") == {0: ["concern"]}
    assert [x for x in errors if "409" not in x] == []


def test_overview_warns_when_lines_were_passed_over(server, opened):  # noqa: F811
    page, pid, errors = opened("Order", dims=DIMS[:1])
    for k in "12":
        page.keyboard.press(k)
    page.click("#cd-tabs button[data-t='analyse']")
    page.wait_for_function("() => /2 of 12 lines coded/.test(document.querySelector('#ca-out').textContent)")
    assert "may not be a random sample" not in page.text_content("#ca-notes")
    page.click("#cd-tabs button[data-t='code']")
    for k in ["ArrowDown", "ArrowDown", "1"]:
        page.keyboard.press(k)
    page.click("#cd-tabs button[data-t='analyse']")
    page.wait_for_function("() => /3 of 12 lines coded/.test(document.querySelector('#ca-out').textContent)")
    assert "2 lines without a code come" in page.text_content("#ca-notes"), page.text_content("#ca-notes")
    assert "Sense: the coded lines may not be a random sample. 2 lines" in page.text_content("#ca-notes")
    assert errors == []


def test_keys_typed_while_a_project_loads(server, browser, opened):  # noqa: F811
    """They go to the lines still shown, never to the same row of the project being opened."""
    page, a, errors = opened("First", dims=DIMS[:1])
    b = _api(server, "/api/coding", {"query": "hope", "qtype": "simple", "name": "Second", "sample_size": 5, "seed": 1,
                                     "dimensions": DIMS[:1]})["id"]
    page.evaluate("""() => { const f = window.fetch; window.fetch = async (u, o) => {
      if (/reading-passages|ctx=20/.test(String(u))) await new Promise(r => setTimeout(r, 600)); return f(u, o); }; }""")
    page.evaluate("loadProjects()")
    page.wait_for_function("id => [...document.querySelector('#cd-proj').options].some(o => o.value === id)", arg=b)
    page.wait_for_timeout(1000)
    page.evaluate("id => { openProject(id); }", b)
    page.wait_for_timeout(300)
    page.keyboard.press("2")
    page.wait_for_function("id => CD.proj.id === id && document.querySelectorAll('#cd-lines tr[data-i]').length === 5", arg=b)
    page.evaluate("cdSaved()")
    assert _codes(server, a) == {0: ["concern"]} and _codes(server, b) == {}
    page.select_option("#cd-ctx", "20")                  # the same project read again: the code typed meanwhile stays
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("1")
    page.wait_for_function("() => CD.ctx === 20 && document.querySelector('#cd-lines .cat-pick.on')?.textContent === 'emotion▾'")
    page.wait_for_timeout(1500)
    assert page.text_content("#cd-lines tr[data-i='0'] .cat-pick") == "emotion▾" and _codes(server, b) == {0: ["emotion"]}
    page.keyboard.press("ArrowUp")
    page.evaluate("id => { openProject(id); }", b)       # opened a second time while a code is typed
    page.keyboard.press("3")
    page.wait_for_timeout(2000)
    assert page.text_content("#cd-lines tr[data-i='0'] .cat-pick") == "other▾" and _codes(server, b) == {0: ["other"]}
    _api(server, f"/api/coding/{b}", method="DELETE")
    assert errors == []


def test_a_note_is_saved_when_clicking_elsewhere(server, opened):  # noqa: F811
    page, pid, errors = opened("Notes")
    page.click("#cd-lines tr[data-i='1'] .note-btn")
    page.keyboard.type("ambiguous")
    page.click("#cd-lines tr[data-i='4'] td.right")
    page.wait_for_function("() => document.querySelector(\"#cd-lines tr[data-i='1'] .note-btn\")?.textContent === 'ambiguous'")
    page.wait_for_load_state("networkidle")
    assert _api(server, f"/api/coding/{pid}")["codes"]["A"]["1"] == {"_note": "ambiguous"}
    page.click("#cd-lines tr[data-i='1'] .note-btn")     # Esc still cancels
    page.keyboard.type(" or not")
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert _api(server, f"/api/coding/{pid}")["codes"]["A"]["1"] == {"_note": "ambiguous"}
    # typing a note, then clicking a category of the same line: both are kept
    page.click("#cd-lines tr[data-i='2'] .note-btn")
    page.keyboard.type("check")
    page.click("#cd-lines tr[data-i='2'] td.cats[data-d='0'] .cat-pick")
    page.click("#cat-menu .cat-opt:nth-child(1)")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    assert _codes(server, pid)[2] == ["emotion", None]
    assert _api(server, f"/api/coding/{pid}")["codes"]["A"]["2"]["_note"] == "check"
    assert errors == []


def test_the_scheme_form_never_saves_into_another_project(server, opened):  # noqa: F811
    other = _api(server, "/api/coding", {"query": "hope", "qtype": "simple", "name": "Other", "sample_size": 5, "seed": 1,
                                         "dimensions": [{"name": "Tone", "categories": [{"name": "x"}, {"name": "y"}]}]})["id"]
    page, pid, errors = opened("Mine")
    page.click("#cd-edit")
    page.wait_for_selector("#cd-form:not([hidden])")
    _open(page, other)
    assert page.is_hidden("#cd-form")
    assert [d["name"] for d in _api(server, f"/api/coding/{other}")["dimensions"]] == ["Tone"]
    _api(server, f"/api/coding/{other}", method="DELETE")
    assert errors == []


def test_removing_a_dimension_asks_first(server, opened):  # noqa: F811
    page, pid, errors = opened("Dims")
    page.keyboard.press("1")
    page.wait_for_load_state("networkidle")
    page.click("#cd-edit")
    page.click("#cd-dims .cd-dim:nth-child(1) button[aria-label='Remove this dimension']")
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    page.click("#cd-form-save")
    page.wait_for_timeout(300)
    assert asked and "Sense" in asked[0]
    assert len(_api(server, f"/api/coding/{pid}")["dimensions"]) == 2 and _codes(server, pid) == {0: ["emotion", None]}
    # a dimension whose name was emptied would go too
    page.click("#cd-form-cancel")
    page.click("#cd-edit")
    page.fill("#cd-dims .cd-dim:nth-child(1) .dname", "")
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    page.click("#cd-form-save")
    page.wait_for_timeout(300)
    assert len(asked) == 2 and "Sense" in asked[1]
    assert errors == []


def test_analyses_follow_the_codes_and_the_project(server, opened):  # noqa: F811
    other = _api(server, "/api/coding", {"query": "hope", "qtype": "simple", "name": "Other 2", "sample_size": 5, "seed": 1,
                                         "dimensions": [{"name": "Tone", "categories": [{"name": "x"}, {"name": "y"}]}]})["id"]
    page, pid, errors = opened("Stale", slow=True)
    analyse, code = "#cd-tabs button[data-t='analyse']", "#cd-tabs button[data-t='code']"
    page.click(analyse)
    page.wait_for_function("() => /0 of 12 lines coded/.test(document.querySelector('#ca-out').textContent)")
    page.click(code)
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("1")
    page.click(analyse)                                   # while the code is being saved
    page.wait_for_function("() => /1 of 12 lines coded/.test(document.querySelector('#ca-out').textContent)")
    # another kind of analysis stays chosen, and is run again after a change
    page.select_option("#ca-kind", "dimdim")
    page.click("#ca-run")
    page.wait_for_function("() => /Sense by Agent/.test(document.querySelector('#ca-out').textContent)")
    page.click(code)
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("2")
    page.click(analyse)
    page.wait_for_function("() => CD.lastAnalysis.n === 1")
    assert page.input_value("#ca-kind") == "dimdim"
    page.select_option("#cd-proj", other)
    page.wait_for_function("() => /Tone/.test(document.querySelector('#ca-out').textContent)")
    assert "Sense" not in page.text_content("#ca-out")
    assert page.eval_on_selector_all("#ca-dim option", "os => os.map(o => o.textContent)") == ["Tone"]
    _api(server, f"/api/coding/{other}", method="DELETE")
    assert errors == []


def test_overview_claims_exact_counts_only_when_every_hit_is_coded(server, opened):  # noqa: F811
    page, pid, errors = opened("Every hit", n=0, dims=DIMS)
    pr = _api(server, f"/api/coding/{pid}")
    N, (d, d2) = pr["total_hits"], pr["dimensions"]
    assert len(pr["view"]) == N

    def code(dim, lines):
        for i in lines:
            _api(server, f"/api/coding/{pid}/code", {"coder": "A", "line": i, "dim": dim["id"], "cat": dim["categories"][0]["id"]})

    def overview():
        page.evaluate("runAnalysis()")
        page.wait_for_load_state("networkidle")
        return page.text_content("#ca-notes"), page.eval_on_selector_all("#ca-out .ca-block", "bs => bs.map(b => b.textContent.includes('Est. in all'))")
    page.click("#cd-tabs button[data-t='analyse']")
    code(d, range(5))
    note, est = overview()
    assert "exact counts" not in note and "Wilson" in note and est == [True, True]
    code(d, range(5, N))
    note, est = overview()
    assert "Every hit of the query is coded on Sense" in note and "Wilson" in note and est == [False, True]
    code(d2, range(N))
    note, est = overview()
    assert "Every hit of the query is coded: these are exact counts" in note and "Wilson" not in note and est == [False, False]
    assert errors == []


# ---------------------------------------------------------------- concordance
def _kwic(browser, server, js=None):  # noqa: F811
    ctx = browser.new_context(viewport={"width": 1366, "height": 900})
    if js:
        ctx.add_init_script(js)
    page = ctx.new_page()
    errors = _watch(page)
    page.goto(server + "/#kwic")
    page.wait_for_load_state("networkidle")
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_selector("table.kwic td.node")
    page.wait_for_load_state("networkidle")
    return ctx, page, errors


def test_a_late_answer_does_not_replace_the_last_search(server, browser):  # noqa: F811
    ctx, page, errors = _kwic(browser, server, """(() => { const f = window.fetch; window.fetch = async (u, o) => {
      if (/api\\/kwic$/.test(String(u)) && /"query":"hope"/.test(o.body)) await new Promise(r => setTimeout(r, 700));
      return f(u, o); }; })()""")
    page.evaluate("setQuery({ qtype: 'simple', text: 'hope' }); runKwic(1); setQuery({ qtype: 'simple', text: 'fear' }); runKwic(1)")
    page.wait_for_timeout(1200)
    assert page.evaluate("S.kwic.body.query") == "fear"
    nodes = page.eval_on_selector_all("table.kwic td.node", "ns => ns.map(n => n.textContent.toLowerCase())")
    assert nodes and not any("hope" in n for n in nodes)
    assert errors == []
    ctx.close()


def test_wider_context_stops_at_its_limit(server, browser):  # noqa: F811
    ctx, page, errors = _kwic(browser, server)
    page.click("table.kwic td.node")
    page.wait_for_selector("#drawer:not([hidden])")
    for _ in range(6):
        if page.is_disabled("#ctx-more"):
            break
        page.click("#ctx-more")
        page.wait_for_load_state("networkidle")
    assert page.is_disabled("#ctx-more") and page.is_hidden("#error")
    assert errors == []
    ctx.close()


def test_an_invalid_filter_is_not_kept(server, browser):  # noqa: F811
    ctx, page, _ = _kwic(browser, server)
    page.click("[data-act=filter]")
    page.fill("#f-value", "(")
    page.click("#f-apply")
    page.wait_for_selector("#error:not([hidden])")
    assert page.is_visible("#filter-panel") and page.input_value("#f-value") == "("
    assert page.evaluate("S.filter") is None
    ctx.close()


def test_basic_search_and_sample_do_not_inherit_earlier_settings(server, browser):  # noqa: F811
    ctx, page, errors = _kwic(browser, server)
    sample = "S.sample = { n: 3, seed: 1, per_doc: 0, cochran: null, key: sampleKey() }"
    page.evaluate(f"setQuery({{ qtype: 'cql', text: '\"fear\"', default_attr: 'lemma' }}); {sample}; runKwic(1)")
    page.wait_for_load_state("networkidle")
    assert page.evaluate("S.kwic.res.total") == 3
    page.click("[data-act=new]")
    page.click("[data-ftab=basic]")
    page.fill("#q-basic", '"fear"')
    page.press("#q-basic", "Enter")
    page.wait_for_function("() => S.kwic.body.default_attr === 'word'")
    assert page.evaluate("[S.kwic.body.default_attr, S.kwic.res.sample]") == ["word", None]
    assert errors == []
    ctx.close()


def test_a_click_on_a_column_edge_keeps_the_default_widths(server, browser):  # noqa: F811
    ctx, page, errors = _kwic(browser, server)
    page.click("#k-table th:nth-child(2) .col-grip")
    assert page.evaluate("store.get('cols.' + document.querySelector('#k-table')._kind, null)") is None
    assert page.evaluate("document.querySelector('#k-table').style.width") == ""
    assert errors == []
    ctx.close()


def test_reading_keys_typed_while_saving(server, browser):  # noqa: F811
    """H twice, then a note and a category at once, on a slow disk: one highlight, nothing lost."""
    pid = _api(server, "/api/reading", {"name": "Slow keys", "mode": "all", "dimensions": DIMS})["id"]
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    ctx.add_init_script("""(() => { const f = window.fetch; window.fetch = async (u, o) => {
      if (/\\/mark/.test(String(u))) await new Promise(r => setTimeout(r, 400)); return f(u, o); }; })()""")
    page = ctx.new_page()
    errors = _watch(page)
    page.goto(server + "/#code")
    page.wait_for_load_state("networkidle")
    page.select_option("#cd-proj", pid)
    page.wait_for_function("id => RD.proj?.id === id", arg=pid)
    page.wait_for_selector("#rd-text span[data-i='20']")
    page.click("#rd-text span[data-i='3']")
    page.click("#rd-text span[data-i='6']", modifiers=["Shift"])
    page.keyboard.press("h")
    page.keyboard.press("h")
    page.wait_for_function("() => document.querySelectorAll('#rd-list .rd-item').length === 1")
    page.wait_for_load_state("networkidle")
    assert page.is_hidden("#error")
    page.click("#rd-text span[data-i='10']")
    page.click("#rd-text span[data-i='14']", modifiers=["Shift"])
    page.keyboard.press("1")
    page.wait_for_selector("#rd-edit .rd-note")
    page.fill("#rd-edit .rd-note", "irony")
    page.click("#rd-edit .rd-dim:nth-of-type(2) .rd-cat:nth-child(2)")
    page.click("#rd-next")                               # the next document waits for the changes
    page.wait_for_function("() => RD.k === 1")
    data = _api(server, f"/api/coding/{pid}")["codes"]["A"]
    assert len(data["highlights"]) == 1 and len(data["segments"]) == 1
    seg = data["segments"][0]
    assert seg["note"] == "irony" and len(seg["codes"]) == 2
    _api(server, f"/api/coding/{pid}", method="DELETE")
    assert errors == []
    ctx.close()
