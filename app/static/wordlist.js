// SPDX-License-Identifier: GPL-3.0-or-later
// Word list: every item, n-gram or skip-gram of the corpus or subcorpus, with frequency, range,
// dispersion (DP) and ARF. Sorted, filtered and paged by the server (/api/wordlist), because a list
// can have hundreds of thousands of rows; CSV = the whole filtered list (/api/wordlist.csv).
// Functions only: loaded before app.js, bound by wlBind() from init().
const WL = { res: null, body: null, key: null };

const WL_ATTRS = { lc: "word forms", word: "word forms (case)", lemma: "lemmas", tag: "tags", pos: "POS", sem: "semantic tags" };

function wlSyncOpts() {
  const n = +$("#wl-n").value;
  $("#wl-skip-l").hidden = n === 1;
  $("#wl-sent-l").hidden = n === 1;
  if (n === 1) $("#wl-skip").value = "0";
  const min = $("#wl-min");
  min.min = n === 1 ? "1" : "2";
  // n-grams seen once are not listed: a minimum of 1 becomes 2, and is back with single items
  if (n > 1 && +min.value < 2) { min.dataset.before = min.value; min.value = "2"; }
  else if (n === 1 && min.dataset.before !== undefined) {
    if (min.value === "2") min.value = min.dataset.before;
    delete min.dataset.before;
  }
}

function wlBody(page = 1) {
  const n = +$("#wl-n").value;
  return {
    subcorpus: $("#subc").value || null, attr: $("#wl-attr").value, unit: $("#wl-unit").value, n,
    skip: n === 1 ? 0 : +$("#wl-skip").value, within_s: $("#wl-sent").checked,
    min_freq: Math.max(n === 1 ? 1 : 2, +$("#wl-min").value || 1), min_range: Math.max(1, +$("#wl-range").value || 1),
    item_regex: $("#wl-regex").value.trim(), sort: $("#wl-sort").value, page, page_size: 100,
  };
}
const wlKey = () => { const b = wlBody(); delete b.page; return JSON.stringify([S.defs, S.corpus, b]); };

// from: the request of the list shown, for its other pages (the controls may have been changed since)
async function runWl(page = 1, from = null) {
  showError("");
  const body = from ? { ...from, page } : wlBody(page), live = latest("wl"), key = from ? WL.key : wlKey();
  try {
    const res = await api("/api/wordlist", body);
    if (!live()) return;
    WL.key = key;
    renderWl(res, body);
  } catch (e) { if (live()) runFailed(e, wlReset); }
}

function wlWhat(s) {
  const a = WL_ATTRS[s.attr] || s.attr;
  if (s.n === 1) return a;
  return (s.skip ? `${s.skip}-skip-${s.n}-grams` : `${s.n}-grams`) + ` of ${a}`;
}

function renderWl(res, body) {
  WL.res = res; WL.body = body;
  const s = res.summary;
  $("#wl-summary").replaceChildren(
    el("b", {}, s.subcorpus), `; ${fmtInt(s.N)} ${unitLabel(s.unit)} in ${fmtInt(s.parts)} documents; `,
    el("b", {}, fmtInt(s.types)), ` distinct ${wlWhat(s)}`,
    s.n > 1 ? ` (${fmtInt(s.occurrences)} occurrences${s.within_s ? ", within sentences" : ""})` : "",
    "; ", el("b", {}, fmtInt(res.total)), ` listed (frequency ≥ ${s.min_freq}, range ≥ ${s.min_range})`);
  const start = (res.page - 1) * res.page_size;
  res.rows.forEach((r, i) => { r.rank = start + i + 1; });
  const cols = [
    { key: "pn", label: "", noCsv: true, noSort: true, cls: "pn", fmt: r => pnButtons(() => concordanceFor(r.cql, body.subcorpus)) },
    { key: "rank", label: "#", num: true, noSort: true },
    { key: "item", label: s.n === 1 ? "Item" : "N-gram", noSort: true },
    ...semCol(s.attr, "item").map(c => ({ ...c, noSort: true })),
    { key: "f", label: "Frequency", num: true, noSort: true, fmt: r => fmtInt(r.f) },
    { ...rfCol("pm", rfShort(), 2), noSort: true },
    { key: "range", label: "Range", num: true, noSort: true, fmt: r => fmtInt(r.range), title: "Number of documents in which the item occurs" },
    { key: "range_pct", label: "Range %", num: true, noSort: true, fmt: r => fmtNum(r.range_pct, 1) },
    { key: "dp", label: "DP", num: true, noSort: true, fmt: r => fmtNum(r.dp, 3), title: "Deviation of proportions (Gries 2008): 0 = spread over the documents in proportion to their size, close to 1 = concentrated in few documents" },
    { key: "dp_norm", label: "DPnorm", num: true, noSort: true, fmt: r => fmtNum(r.dp_norm, 3), title: "DP / (1 − share of the smallest document) (Lijffijt & Gries 2012)" },
    { key: "cv", label: "CV", num: true, noSort: true, fmt: r => fmtNum(r.cv, 2), title: "Coefficient of variation of the relative frequencies in the documents: SD / mean (0 = the same relative frequency everywhere)" },
    { key: "juilland_d", label: "D", num: true, noSort: true, fmt: r => fmtNum(r.juilland_d, 3), title: "Juilland's D = 1 − CV / √(n − 1), n = number of documents (Juilland & Chang-Rodríguez 1964): 1 = even, 0 = all in one document. Depends on the number of documents (Gries 2008)" },
    { key: "arf", label: "ARF", num: true, noSort: true, fmt: r => fmtNum(r.arf, 1), title: "Average reduced frequency (Savický & Hlaváčová 2002): the frequency discounted for clustering" },
  ];
  renderTable("wl-table", cols, res.rows, { empty: "Nothing to list with these settings" });
  $("#wl-csv").disabled = !res.total;
  const p = $("#wl-pager");
  p.replaceChildren();
  if (res.pages > 1) {
    const go = k => runWl(Math.max(1, Math.min(res.pages, k)), body);
    p.append(el("button", { onclick: () => go(1), disabled: res.page === 1, title: "First" }, "«"),
      el("button", { onclick: () => go(res.page - 1), disabled: res.page === 1 }, "‹ Previous"),
      el("span", { class: "dim" }, "Page"), el("input", { type: "number", min: 1, max: res.pages, value: res.page, "aria-label": "Page", onchange: e => go(+e.target.value) }),
      el("span", { class: "dim" }, `of ${fmtInt(res.pages)}`),
      el("button", { onclick: () => go(res.page + 1), disabled: res.page === res.pages }, "Next ›"),
      el("button", { onclick: () => go(res.pages), disabled: res.page === res.pages, title: "Last" }, "»"));
  }
}

async function wlCsv() {
  if (!WL.body) return;
  try { download(await api("/api/wordlist.csv", WL.body), WL.body.n === 1 ? "wordlist.csv" : "ngrams.csv"); }
  catch (e) { showError(e.message); }
}

function wlEnter() {
  if (S.info && WL.key !== wlKey()) runWl(1);
}

function wlReset() {
  WL.res = null; WL.body = null; WL.key = null;
  $("#wl-table").replaceChildren(); $("#wl-summary").replaceChildren(); $("#wl-pager").replaceChildren();
  delete S.tables["wl-table"];
  $("#wl-csv").disabled = true;
}

// keywords: n-gram size and skipped tokens
function kwSyncN() {
  const n = +$("#kw-n").value;
  $("#kw-skip-l").hidden = n === 1;
  if (n === 1) $("#kw-skip").value = "0";
}

function wlBind() {
  $("#wl-run").addEventListener("click", () => runWl(1));
  $("#wl-csv").addEventListener("click", wlCsv);
  $("#wl-n").addEventListener("change", wlSyncOpts);
  $("#wl-min").addEventListener("input", () => { delete $("#wl-min").dataset.before; });   // a value typed is kept
  $("#wl-regex").addEventListener("keydown", e => { if (e.key === "Enter") runWl(1); });
  $("#kw-n").addEventListener("change", kwSyncN);
  wlSyncOpts();
  kwSyncN();
}
