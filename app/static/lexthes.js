// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// ------------------------------------------------------------------ lexicons and similar words
// Depends on app.js / coding.js / patterns.js globals.

const LX = { list: [], cur: null, res: null, editing: null, thes: null, builtFor: null };

function groupOptions(sel, max = 40, withNone = true) {
  const attrs = groupAttrs(max);
  const prev = sel.value, def = S.info?.default_group;
  sel.replaceChildren(...(withNone ? [el("option", { value: "" }, "none")] : []), ...attrs.map(a => el("option", { value: a.name }, a.label)));
  sel.value = [...sel.options].some(o => o.value === prev) && sel.dataset.touched ? prev
    : (attrs.some(a => a.name === def) ? def : (attrs[0]?.name || ""));
  subcChoice(sel, sel.dataset.touched ? prev : undefined);
}
async function lexEnter(p) {
  if (LX.builtFor !== S.corpus) {
    LX.builtFor = S.corpus;
    lexDrop(); thesClear();
  }
  groupOptions($("#lx-by"));
  groupOptions($("#th-by"), 12);
  if (p === "lex") await loadLexicons();
  if (p === "lex" && LX.res && (outdated(LX.res) || LX.res.unit !== unit())) runLex();
  if (p === "thes" && outdated(LX.thes)) runThes(LX.thes.lemma);
  if (p === "thes" && !$("#th-lemma").value && S.q?.text && /^[\w'-]+$/.test(S.q.text.trim())) $("#th-lemma").value = S.q.text.trim();
}

// ------------------------------------------------------------------ lexicons
async function loadLexicons(selectId) {
  try { LX.list = (await api("/api/lexicons")).lexicons; } catch (e) { showError(e.message); return; }
  const sel = $("#lx-lex");
  sel.replaceChildren(...LX.list.map(l => el("option", { value: l.id }, `${l.name} (${Object.keys(l.categories).length} categor${Object.keys(l.categories).length === 1 ? "y" : "ies"})`)));
  const want = selectId || ownStore.get("lex.cur", null);
  if (LX.list.some(l => l.id === want)) sel.value = want;
  $("#lx-empty").hidden = LX.list.length > 0;
  $("#lx-main").hidden = !LX.list.length;
  $("#lx-edit").disabled = $("#lx-del").disabled = !LX.list.length;
  if (LX.list.length) selectLexicon(sel.value);
  else { LX.cur = null; lexClear(); }
}
// the results and the edit form belong to one category of one lexicon: not shown under another
function lexClear() {
  lexDrop();
  LX.editing = null;
  $("#lx-form").hidden = true;
}
// the results only
function lexDrop() {
  LX.res = null;
  RUN.lex = (RUN.lex || 0) + 1;
  emptied("lx-summary", "lx-stats", "lx-top", "lx-groups", "lx-stop");
  $("#lx-groups-card").hidden = true;
  for (const x of ["#lx-kwic", "#lx-cmp", "#lx-time", "#lx-stop-add"]) $(x).disabled = true;
}
function lexChanged() {
  const r = LX.res;
  if (r && (r._lid !== LX.cur?.id || r.category !== $("#lx-catsel").value)) lexClear();
}
function selectLexicon(id) {
  LX.cur = LX.list.find(l => l.id === id);
  ownStore.set("lex.cur", id);
  const cs = $("#lx-catsel"), prev = cs.value;
  const cats = Object.keys(LX.cur.categories);
  cs.replaceChildren(...cats.map(c => el("option", { value: c }, `${c} (${fmtInt(LX.cur.categories[c])} words)`)));
  cs.value = cats.includes(prev) ? prev : (cats.includes("fear") ? "fear" : cats[0]);
  lexChanged();
  $("#lx-about").replaceChildren(el("p", {}, `Source: ${LX.cur.source || "–"}. `,
    /nrc/i.test(LX.cur.source + LX.cur.name) ? "NRC Word-Emotion Association Lexicon (Mohammad & Turney 2013): crowd-sourced associations of words with eight emotions and two sentiments, out of context; check which words actually make up the hits before interpreting a density." : ""));
}
async function runLex() {
  if (!LX.cur) return;
  const g = groupChoice($("#lx-by"));
  if (!g) return;
  showError("");
  const live = latest("lex"), q = ask(), lid = LX.cur.id;
  try {
    const res = await api(`/api/lexicons/${lid}/analyse`, { category: $("#lx-catsel").value, attr: $("#lx-attr").value,
      subcorpus: $("#subc").value || null, ...g, unit: unit() });
    if (!live()) return;
    res._ask = q; res._lid = lid;
    LX.res = res;
    renderLex();
  } catch (e) { if (live()) runFailed(e, lexDrop); }
}
function renderLex() {
  const r = LX.res;
  $("#lx-summary").replaceChildren(el("b", {}, `${r.lexicon}, ${r.category}`), `: ${fmtInt(r.n_words)} words, ${fmtInt(r.words_found)} found in ${r._ask.subName}; `,
    el("b", {}, fmtInt(r.total)), ` hits; ${fmtRf(r.pm, 1)} ${rfLong()} ${unitLabel(r.unit)}; in ${fmtInt(r.docs_with_hits)} of ${fmtInt(r.n_docs)} documents; ${r.ms} ms${overlapNote(r.overlap_docs)}`);
  $("#lx-stats").replaceChildren();
  const card = (k, v, title, warn) => $("#lx-stats").append(el("div", { class: "stat" + (warn ? " warn" : ""), title: title || "" }, el("div", { class: "k" }, k), el("div", { class: "v" }, v)));
  if (r.top5_share !== null) card("Share of the 5 most frequent words", `${fmtNum(100 * r.top5_share, 1)}%`, "When a few words make most of the hits, the category mostly measures those words", r.top5_share > 0.5);
  if (r.stop.length) card("Excluded words", fmtInt(r.stop.length));
  for (const b of ["#lx-kwic", "#lx-cmp", "#lx-time"]) $(b).disabled = !r.total;
  // groups
  const G = r.groups || [];
  $("#lx-groups-card").hidden = !G.length;
  if (G.length) {
    const max = Math.max(1e-9, ...G.map(g => g.pm));   // per million: only the ratio to it is used
    renderTable("lx-groups", [
      { key: "label", label: r.group_attr ? attrLabel(r.group_attr) : "Subcorpus" },
      { key: "docs", label: "Documents", num: true, fmt: x => fmtInt(x.docs) },
      { key: "hits", label: "Hits", num: true, fmt: x => fmtInt(x.hits) },
      { key: "size", label: cap(unitLabel(r.unit)), num: true, fmt: x => fmtInt(x.size) },
      rfCol("pm", `${cap(rfLong())} (pooled)`, 1, { fmt: x => el("span", {}, el("span", { class: "bar", style: `width:${Math.round(90 * x.pm / max)}px` }), " ", fmtRf(x.pm, 1)) }),
      rfCol("mean_doc", `Mean ${rfShort()} per document`, 1),
      rfCol("median_doc", `Median ${rfShort()} per document`, 1),
    ], G);
  }
  // top words
  const maxp = Math.max(1e-9, ...r.top.map(x => x.pct));
  const sub = r._ask.sub;
  renderTable("lx-top", [
    { key: "x", label: "", noSort: true, noCsv: true, fmt: x => el("input", { type: "checkbox", class: "lx-cb", "data-w": x.word, onchange: () => { $("#lx-stop-add").disabled = !$$(".lx-cb:checked").length; } }) },
    { key: "word", label: r.attr === "lemma" ? "Lemma" : "Word form", fmt: x => el("b", {}, x.word) },
    { key: "n", label: "Hits", num: true, fmt: x => fmtInt(x.n) },
    { key: "pct", label: "% of the category", num: true, fmt: x => el("span", {}, el("span", { class: "bar", style: `width:${Math.round(80 * x.pct / maxp)}px` }), " ", fmtNum(100 * x.pct, 1) + "%") },
    rfCol("pm", rfShort(), 1),
    { key: "docs", label: "Docs", num: true, fmt: x => fmtInt(x.docs) },
    { key: "pn", label: "", noSort: true, noCsv: true, cls: "pn", fmt: x => pnButtons(() => concordanceFor(`[${r.attr}=="${lit(x.word)}"%c]`, sub)) },
  ], r.top, { empty: "No hits" });
  $("#lx-stop-add").disabled = true;
  $("#lx-stop").replaceChildren(r.stop.length ? el("div", { class: "lx-stopchips" }, r.stop.map(w => el("span", { class: "chip" }, w,
    el("button", { title: "Put back", onclick: () => changeStop({ remove: [w] }) }, "×")))) : el("span", { class: "hint" }, "None. Tick words that do not express the category in your corpus (e.g. a homonym, or the query word itself) and exclude them."));
}
async function changeStop(body) {
  const r = LX.res;
  if (!r) return;
  try {
    await api(`/api/lexicons/${r._lid}/stop`, { category: r.category, ...body });
    if (LX.res === r) await runLex();
  } catch (e) { showError(e.message); }
}
function lexGo(page) {
  const r = LX.res;
  if (!r) return;
  setQuery({ qtype: "cql", text: r.cql });
  setSubc(r._ask.sub || "");
  S.filter = null;
  if (page === "kwic") runKwic(1);
  else {
    if (page === "cmp" && r.group_attr) { const v = "attr:" + r.group_attr; if ([...$("#cmp-by").options].some(o => o.value === v)) $("#cmp-by").value = v; }
    setPage(page);
  }
}
function openLexForm(edit) {
  const ed = LX.editing = edit ? { lid: LX.cur.id, cat: $("#lx-catsel").value } : null;
  $("#lx-save").disabled = !!edit;                // until the words are there
  $("#lx-form").hidden = false;
  $("#lx-form-title").textContent = edit ? `Edit the words of “${$("#lx-catsel").value}”` : "New word list";
  $("#lx-name").parentElement.hidden = !!edit;
  $("#lx-cat-l").hidden = !edit;
  if (edit) {
    $("#lx-cat").value = $("#lx-catsel").value;
    $("#lx-words").value = "";
    api(`/api/lexicons/${ed.lid}`).then(l => {
      if (LX.editing !== ed) return;
      $("#lx-words").value = (l.categories[ed.cat] || []).join("\n");
      $("#lx-save").disabled = false;
    }).catch(e => { if (LX.editing === ed) showError(e.message); });
  } else { $("#lx-name").value = ""; $("#lx-words").value = ""; }
}
const skippedNote = n => n === 1 ? "1 multi-word entry was left out (only single words are matched)."
  : `${fmtInt(n)} multi-word entries were left out (only single words are matched).`;
async function saveLexForm() {
  const words = $("#lx-words").value.split(/[\n,;]/).map(w => w.trim()).filter(Boolean);
  try {
    if (!LX.editing) {
      const name = $("#lx-name").value.trim();
      if (!name || !words.length) { showError("Give the list a name and at least one word."); return; }
      const r = await api("/api/lexicons", { name, text: words.join("\n") });
      $("#lx-form").hidden = true;
      await loadLexicons(r.id);
      if (r.skipped) showError(skippedNote(r.skipped));
    } else {
      const ed = LX.editing, cat = $("#lx-cat").value.trim() || ed.cat;
      const r = await api(`/api/lexicons/${ed.lid}/category`, { category: ed.cat, name: cat, words }, "PUT");
      $("#lx-form").hidden = true;
      await loadLexicons(ed.lid);
      if ([...$("#lx-catsel").options].some(o => o.value === cat)) $("#lx-catsel").value = cat;
      lexClear();                                 // the words changed
      if (r.skipped) showError(skippedNote(r.skipped));
    }
  } catch (e) { showError(e.message); }
}

// ------------------------------------------------------------------ similar words
function thesClear() {
  LX.thes = null;
  emptied("th-out", "th-summary"); $("#th-csv").disabled = true;
}
async function runThes(lemma) {
  if (lemma) $("#th-lemma").value = lemma;
  const l = $("#th-lemma").value.trim();
  if (!l) { showError("Type a lemma."); return; }
  const g = groupChoice($("#th-by"));
  if (!g) return;
  showError("");
  $("#th-summary").replaceChildren("Building the model (a few seconds the first time)…");
  const live = latest("thes"), q = ask();
  try {
    const res = await api("/api/similar", { lemma: l, pos: $("#th-pos").value || null, subcorpus: $("#subc").value || null, ...g,
      window: +$("#th-win").value, min_freq: +$("#th-min").value || 10, top: +$("#th-top").value || 30 });
    if (!live()) return;
    res._ask = q;
    LX.thes = res;
    renderThes();
  } catch (e) { if (live()) runFailed(e, thesClear); }
}
function renderThes() {
  const r = LX.thes, G = r.groups;
  const first = G.find(g => g.target);
  $("#th-summary").replaceChildren(first ? el("span", {}, el("b", {}, `${first.target} (${first.target_pos})`), `; window ±${r.window} content words; min. frequency ${r.min_freq}; ${r.ms} ms${overlapNote(r.overlap_docs)}`) : "");
  const counts = {};
  G.forEach(g => (g.rows || []).forEach(x => { const k = x.word + "|" + x.pos; counts[k] = (counts[k] || 0) + 1; }));
  $("#th-out").replaceChildren(...G.map(g => {
    const maxs = Math.max(1e-9, ...(g.rows || []).map(x => x.sim));
    return el("div", { class: "card th-col" },
      el("div", { class: "th-head" }, el("h3", {}, g.label), g.missing ? el("p", { class: "hint" }, `${r.lemma} is under the minimum frequency here.`)
        : el("p", { class: "hint" }, `${g.target} ${g.target_pos}: ${fmtInt(g.target_freq)} × in ${fmtInt(g.n_tok)} content words; top contexts: ${(g.top_contexts || []).slice(0, 6).join(", ")}`)),
      el("table", { class: "data th-table" }, el("tbody", {}, (g.rows || []).map((x, i) => el("tr", { title: `shared collocates: ${x.shared.join(", ")}; frequency ${fmtInt(x.freq)}` },
        el("td", { class: "num n" }, String(i + 1)),
        el("td", {}, el("a", { href: "#", class: G.length > 1 && counts[x.word + "|" + x.pos] === 1 ? "only" : "", onclick: ev => { ev.preventDefault(); $("#th-pos").value = x.pos; runThes(x.word); } }, x.word), el("span", { class: "posl" }, " " + x.pos)),
        el("td", { class: "num" }, el("span", { class: "bar", style: `width:${Math.round(60 * x.sim / maxs)}px` }), " ", fmtNum(x.sim, 3)),
        el("td", { class: "pn" }, pnButtons(() => concordanceFor(`[lemma=="${lit(x.word)}"%c]`, r._ask.sub))))))));
  }));
  $("#th-out").style.gridTemplateColumns = `repeat(${Math.min(G.length, 4)}, minmax(0, 1fr))`;
  $("#th-csv").disabled = false;
}
function exportThes() {
  const r = LX.thes;
  if (!r) return;
  const q = v => /[",\n]/.test(String(v ?? "")) ? `"${String(v).replace(/"/g, '""')}"` : (v ?? "");
  const lines = ["group,rank,word,pos,similarity,frequency,shared_collocates"];
  r.groups.forEach(g => (g.rows || []).forEach((x, i) => lines.push([g.label, i + 1, x.word, x.pos, x.sim, x.freq, x.shared.join(" ")].map(q).join(","))));
  saveCsv(csvNote(r, `similar words to ${r.lemma}`, `window ${r.window}`, `min. frequency ${r.min_freq}`) + lines.join("\n"), `similar_${r.lemma}.csv`);
}

// ------------------------------------------------------------------ wiring
(function initLexThes() {
  if (!$("#page-lex")) return;
  $("#lx-lex").addEventListener("change", () => { selectLexicon($("#lx-lex").value); lexClear(); });
  $("#lx-catsel").addEventListener("change", lexClear);
  $("#lx-upload").addEventListener("change", async e => {
    const f = e.target.files[0];
    if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api("/api/lexicons/upload?name=" + encodeURIComponent(f.name.replace(/\.[^.]+$/, "")), fd);
      await loadLexicons(r.id);
      if (r.skipped) showError(skippedNote(r.skipped));
    } catch (err) { showError(err.message); }
    e.target.value = "";
  });
  $("#lx-new").addEventListener("click", () => openLexForm(false));
  $("#lx-edit").addEventListener("click", () => LX.cur && openLexForm(true));
  $("#lx-cancel").addEventListener("click", () => { $("#lx-form").hidden = true; });
  $("#lx-save").addEventListener("click", saveLexForm);
  $("#lx-del").addEventListener("click", async () => {
    if (!LX.cur || !confirm(`Delete the lexicon “${LX.cur.name}”?`)) return;
    try { await api(`/api/lexicons/${LX.cur.id}`, null, "DELETE"); await loadLexicons(); } catch (e) { showError(e.message); }
  });
  $("#lx-run").addEventListener("click", runLex);
  $("#lx-by").addEventListener("change", () => { $("#lx-by").dataset.touched = "1"; });
  $("#th-by").addEventListener("change", () => { $("#th-by").dataset.touched = "1"; });
  $("#lx-stop-add").addEventListener("click", () => { const w = $$(".lx-cb:checked").map(c => c.dataset.w); if (w.length) changeStop({ add: w }); });
  $("#lx-kwic").addEventListener("click", () => lexGo("kwic"));
  $("#lx-cmp").addEventListener("click", () => lexGo("cmp"));
  $("#lx-time").addEventListener("click", () => lexGo("time"));
  $("#th-run").addEventListener("click", () => runThes());
  $("#th-lemma").addEventListener("keydown", e => { if (e.key === "Enter") runThes(); });
  $("#th-csv").addEventListener("click", exportThes);
})();
