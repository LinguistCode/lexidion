// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// Corpora page: list of corpora, creating and importing corpora (background tasks run by the
// server, app/manage.py), comparing two annotations; and the annotation tools / data folder card
// of the Settings page. Uses $, $$, el, api, fmtInt,
// showError, loadCorpora, loadInfo, switchCorpus and setPage from app.js.

const MG = { status: null, jobs: [], timer: null, open: new Set(), logs: {}, tab: "text", inspectTimers: {}, inspectSeq: {}, known: {}, filled: false };
const ACTIVE = new Set(["queued", "running"]);
const hasBridge = () => !!(window.pywebview && window.pywebview.api && window.pywebview.api.pick);

async function mgEnter() {
  await mgRefresh();
}

async function mgRefresh() {
  try { MG.status = await api("/api/manage", null, null, { quiet: true }); } catch (e) { showError(e.message); return; }
  const st = MG.status;
  $("#mg-on").hidden = !st.enabled;
  $("#mg-off").hidden = st.enabled;
  $("#st-server").hidden = !st.enabled;
  $$("#page-corpora [data-desktop], #page-settings [data-desktop]").forEach(x => { x.hidden = !st.desktop; });
  $("#mg-quit").hidden = !(st.desktop && !hasBridge());
  $$("#page-corpora .browse, #page-settings .browse").forEach(b => { b.hidden = !hasBridge(); });
  $("#mg-first").hidden = S.corpora.length > 0 || S.unreadable.length > 0 || !!(st.misplaced || []).length;
  mgRenderUnreadable();
  mgRenderMisplaced();
  mgFillSettings();
  if (typeof upRender === "function") upRender();
  mgReannFill();
  if (!$("#mg-table .mg-rename, #mg-table .mg-confirm")) mgRenderTable();     // not over a name being typed
  mgFillCompare();
  if (st.enabled) await mgPoll();
}

// ------------------------------------------------------------------ list of corpora
function fmtBytes(b) {
  if (!b && b !== 0) return "–";
  return b >= 1 << 30 ? `${(b / (1 << 30)).toFixed(1)} GB` : `${Math.max(0.1, b / (1 << 20)).toFixed(1)} MB`;
}
function annotationLabel(model) {
  if (!model) return "–";
  return /^[a-z]{2}_core_/.test(model) ? `spaCy ${model}` : model;
}
const LANGS = { en: "English", fr: "French" };

function mgRenderTable() {
  const st = MG.status || {};
  const busy = new Set(st.busy || []);
  const manage = st.enabled;
  const cols = [
    { key: "name", label: "Corpus", fmt: r => el("span", {}, el("b", {}, r.name), r.id === S.corpus ? el("span", { class: "chip mg-current" }, "open") : "") },
    { key: "tokens", label: "Tokens", num: true, fmt: r => fmtInt(r.tokens) },
    { key: "docs", label: "Documents", num: true, fmt: r => fmtInt(r.docs) },
    { key: "model", label: "Annotation", fmt: r => annotationLabel(r.model) },
    { key: "language", label: "Language", fmt: r => LANGS[r.language] || r.language || "–" },
    { key: "built", label: "Built", fmt: r => r.built ? el("span", {}, ...r.built.split(" ").flatMap((x, i) => [i ? " " : "", el("span", { class: "mg-nowrap" }, x)])) : "–" },
    { key: "bytes", label: "Size", num: true, fmt: r => fmtBytes(r.bytes) },
    { key: "inverted_index", label: "Fast search", title: "Inverted index: faster CQL queries (about 4 bytes per token and attribute on disk)",
      fmt: r => r.inverted_index ? "yes" : (manage && !r.legacy && !busy.has(r.id)
        ? el("button", { type: "button", class: "btn small", onclick: () => mgInvindex(r) }, "Add") : "no") },
    { key: "semantic_tags", label: "Semantic tags", title: "USAS semantic tags (the sem attribute), added with PyMUSAS: English and French corpora",
      fmt: r => r.semantic_tags ? "yes" : (manage && !r.legacy && !busy.has(r.id) && (st.models?.usas || {})[r.language]
        ? el("button", { type: "button", class: "btn small", onclick: () => mgSemtags(r) }, "Add") : "no") },
    { key: "_", label: "", noSort: true, noCsv: true, fmt: r => mgActions(r, manage && !r.legacy, busy.has(r.id)) },
  ];
  renderTable("mg-table", cols, S.corpora.slice(), { empty: "No corpus yet" });
}

function mgActions(r, manage, busy) {
  const box = el("span", { class: "mg-actions" });
  const reset = () => box.replaceChildren(...buttons());
  const buttons = () => [
    r.id !== S.corpus ? el("button", { type: "button", class: "btn small", onclick: async () => { $("#corpus").value = r.id; await switchCorpus(r.id); setPage("dash"); } }, "Open") : "",
    el("a", { class: "btn small", href: `/api/export/archive?corpus=${encodeURIComponent(r.id)}`, download: "",
      title: "Download the corpus as a portable archive (.zip): annotation, metadata schema, subcorpora, excluded documents and coding projects, to import on another computer (From an archive)" }, "Archive"),
    manage ? el("button", { type: "button", class: "btn small", disabled: busy, onclick: () => {
      const inp = el("input", { value: r.name, "aria-label": "New name", class: "mg-rename" });
      const save = async () => {
        const name = inp.value.trim();
        if (!name || name === r.name) { reset(); return; }
        try { await api(`/api/manage/corpora/${encodeURIComponent(r.id)}`, { name }, "PUT"); reset(); await mgCorporaChanged([r.id]); }
        catch (e) { showError(e.message); reset(); }
      };
      inp.addEventListener("keydown", e => { if (e.key === "Enter") save(); if (e.key === "Escape") reset(); });
      box.replaceChildren(inp, el("button", { type: "button", class: "btn small primary", onclick: save }, "Save"),
        el("button", { type: "button", class: "btn small", onclick: reset }, "Cancel"));
      inp.focus(); inp.select();
    } }, "Rename") : "",
    manage ? el("button", { type: "button", class: "btn small", disabled: busy, title: "Annotate this corpus again with spaCy or unitok + TreeTagger, as a new corpus", onclick: () => mgReannOpen(r) }, "Re-annotate…") : "",
    manage ? el("button", { type: "button", class: "btn small mg-danger", disabled: busy, onclick: () => {
      box.replaceChildren(el("span", { class: "mg-confirm" }, `Delete “${r.name}” and its subcorpora for good?`),
        el("button", { type: "button", class: "btn small mg-danger-solid", onclick: async () => {
          try { await api(`/api/manage/corpora/${encodeURIComponent(r.id)}`, null, "DELETE"); reset(); await mgCorporaChanged([r.id], true); }
          catch (e) { showError(e.message); reset(); }
        } }, "Delete"),
        el("button", { type: "button", class: "btn small", onclick: reset }, "Keep"));
    } }, "Delete") : "",
  ];
  reset();
  return box;
}

// after a corpus was created, replaced, renamed or deleted
// ids: these corpora; the open one is loaded again only if it is among them (replaced: its results
// are out of date)
async function mgCorporaChanged(ids = [], reload = false) {
  const before = S.corpus;
  await loadCorpora();
  if (!S.corpora.length) {
    S.corpus = null; S.info = null; S.gen++;
    $("#corpus-size").textContent = "no corpus";
  } else if (S.corpus !== before || (reload && ids.includes(before))) {
    if (typeof PT !== "undefined") PT.builtFor = null;
    if (typeof LX !== "undefined") LX.builtFor = null;
    await switchCorpus(S.corpus);
  } else if (!S.info || ids.includes(before)) {
    await loadInfo();
  }
  if (S.page === "corpora") await mgRefresh();
}

async function mgSemtags(r) {
  try { await api("/api/manage/semtags", { corpus: r.id }); await mgRefresh(); mgScrollToJobs(); }
  catch (e) { showError(e.message); }
}
async function mgInvindex(r) {
  try { await api("/api/manage/invindex", { corpus: r.id }); await mgRefresh(); mgScrollToJobs(); }
  catch (e) { showError(e.message); }
}

// ------------------------------------------------------------------ corpora in the wrong place
function mgRenderUnreadable() {
  $("#mg-unreadable").hidden = !S.unreadable.length;
  $("#mg-unreadable-table").replaceChildren(
    el("thead", {}, el("tr", {}, ["Folder", "Error"].map(h => el("th", {}, h)))),
    el("tbody", {}, S.unreadable.map(u => el("tr", {}, el("td", { class: "mg-path" }, u.path), el("td", { class: "mg-path" }, u.error)))));
}

// After the data folder is changed, the old data folder is easily moved *into* the new one
// (<new>\data\corpora\<corpus>) instead of its contents; the server finds such folders
// (app/relocate.py) and can move them into <data folder>\corpora.
const MISPLACED_KIND = { corpus: "Corpus", lexicons: "Lexicons", reference: "Reference lists" };
function mgRenderMisplaced() {
  const st = MG.status || {};
  const items = st.misplaced || [];
  $("#mg-misplaced").hidden = !items.length;
  if (!items.length) return;
  const sep = st.data_dir.includes("\\") ? "\\" : "/";
  $("#mg-misplaced-where").textContent = `${st.data_dir}${sep}corpora${sep}<corpus folder>`;
  const t = $("#mg-misplaced-table");
  t.replaceChildren(
    el("thead", {}, el("tr", {}, ["What", "Where it is now", "Moves to", ""].map(h => el("th", {}, h)))),
    el("tbody", {}, items.map(it => el("tr", {},
      el("td", {}, el("b", {}, it.kind === "corpus" ? it.name : MISPLACED_KIND[it.kind]), it.kind === "corpus" ? "" : ` (${it.name})`),
      el("td", { class: "mg-path" }, it.path, it.where === "old" ? el("span", { class: "dim" }, " (the previous data folder)") : ""),
      el("td", { class: "mg-path" }, it.target),
      el("td", {}, it.blocked && it.kind === "corpus"
        ? el("span", { class: "hint bad" }, `Cannot be moved: ${it.blocked}.`)
        : [el("button", { type: "button", class: "btn small", onclick: () => mgRelocate(it.path) }, "Move"),
           it.blocked ? el("span", { class: "hint" }, ` ${it.blocked}`) : ""])))));
  $("#mg-misplaced-all").hidden = items.filter(it => !(it.blocked && it.kind === "corpus")).length < 2;
}
async function mgRelocate(path) {
  showError("");
  try {
    const r = await api("/api/manage/relocate", path ? { path } : {});
    const parts = [];
    if (r.moved.length) parts.push(`Moved: ${r.moved.join(", ")}.`);
    if (r.kept.length) parts.push(`Left where they are (same name already in the data folder): ${r.kept.join(", ")}.`);
    if (r.errors.length) parts.push(`Not moved: ${r.errors.join("; ")}.`);
    await mgCorporaChanged();
    $("#mg-misplaced-msg").textContent = parts.join(" ");
    if (r.errors.length) showError(parts.join("\n"));
  } catch (e) { showError(e.message); }
}

// ------------------------------------------------------------------ tasks (jobs)
async function mgPoll() {
  clearTimeout(MG.timer);
  let res;
  try { res = await api("/api/manage/jobs", null, null, { quiet: true }); } catch { MG.timer = setTimeout(mgPoll, 3000); return; }
  MG.jobs = res.jobs;
  const changed = [];
  let ended = false;
  for (const j of MG.jobs) {
    const prev = MG.known[j.id];
    if (prev && ACTIVE.has(prev) && !ACTIVE.has(j.status)) {
      ended = true;
      if (j.status === "done" && j.corpus) changed.push(j.corpus);
    }
    MG.known[j.id] = j.status;
    if (MG.open.has(j.id)) await mgFetchLog(j.id);
  }
  mgRenderJobs();
  if (changed.length) await mgCorporaChanged(changed, true);
  else if (ended && S.page === "corpora") await mgRefresh();     // its buttons can be used again
  if (MG.jobs.some(j => ACTIVE.has(j.status))) MG.timer = setTimeout(mgPoll, 1000);
}

async function mgFetchLog(id) {
  const L = MG.logs[id] || (MG.logs[id] = { lines: [], next: 0 });
  try {
    const r = await api(`/api/manage/jobs/${id}?since=${L.next}`, null, null, { quiet: true });
    if (r.log_from > L.next) L.lines.push(`… ${r.log_from - L.next} earlier lines not kept …`);
    L.lines.push(...r.log);
    L.next = r.log_from + r.log.length;
    if (L.lines.length > 4000) L.lines.splice(0, L.lines.length - 4000);
  } catch { /* job list will show the error */ }
}

const STATUS = { queued: "waiting", running: "running", done: "done", failed: "failed", cancelled: "cancelled" };
function fmtElapsed(s) {
  if (s === null || s === undefined) return "";
  s = Math.round(s);
  return s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${Math.floor(s / 3600)} h ${Math.floor(s % 3600 / 60)} min`;
}

function mgRenderJobs() {
  const box = $("#mg-jobs");
  $("#mg-jobs-card").hidden = !MG.jobs.length;
  box.replaceChildren(...MG.jobs.slice(0, 12).map(j => {
    const active = ACTIVE.has(j.status);
    const pct = j.progress === null || j.progress === undefined ? null : Math.round(100 * j.progress);
    const bar = el("div", { class: "mg-bar" + (active && pct === null ? " indeterminate" : ""), role: "progressbar",
      "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": pct ?? undefined, "aria-label": j.title },
      el("span", { style: `width:${j.status === "done" ? 100 : pct ?? (active ? 30 : 0)}%` }));
    const open = MG.open.has(j.id);
    const log = open ? el("pre", { class: "mg-log" }, (MG.logs[j.id]?.lines || []).join("\n")) : null;
    const acts = el("span", { class: "mg-job-acts" },
      active ? el("button", { type: "button", class: "btn small", onclick: async () => {
        try { await api(`/api/manage/jobs/${j.id}/cancel`, {}); await mgPoll(); } catch (e) { showError(e.message); }
      } }, "Cancel") : "",
      j.status === "done" && j.corpus && S.corpora.some(c => c.id === j.corpus) && j.corpus !== S.corpus
        ? el("button", { type: "button", class: "btn small primary", onclick: async () => { $("#corpus").value = j.corpus; await switchCorpus(j.corpus); setPage("dash"); } }, "Open the corpus") : "",
      el("button", { type: "button", class: "btn small", "aria-expanded": String(open), onclick: async () => {
        if (open) MG.open.delete(j.id); else { MG.open.add(j.id); await mgFetchLog(j.id); }
        mgRenderJobs();
        const pre = $(`#mg-job-${j.id} .mg-log`); if (pre) pre.scrollTop = pre.scrollHeight;
      } }, open ? "Hide details" : "Details"));
    const stage = j.status === "failed" ? el("div", { class: "mg-error" }, j.error || "Failed")
      : j.status === "done" && j.result ? el("div", { class: "hint mg-stage mg-result" }, mgResultText(j.result))
      : el("div", { class: "hint mg-stage" }, j.status === "done" ? "Done" : j.status === "cancelled" ? "Cancelled" : j.stage || (j.status === "queued" ? "Waiting for the task before it" : "Starting…"));
    const node = el("div", { class: `mg-job ${j.status}`, id: `mg-job-${j.id}` },
      el("div", { class: "mg-job-head" }, el("b", {}, j.title),
        el("span", { class: `chip mg-st-${j.status}` }, STATUS[j.status] || j.status),
        el("span", { class: "dim small" }, [pct !== null && active ? `${pct}%` : "", fmtElapsed(j.elapsed)].filter(Boolean).join(" · ")),
        el("span", { class: "grow" }), acts),
      bar, stage, log);
    return node;
  }));
  for (const pre of $$("#mg-jobs .mg-log")) pre.scrollTop = pre.scrollHeight;
}
function mgScrollToJobs() { $("#mg-jobs-card").scrollIntoView({ behavior: "smooth", block: "start" }); }

// ------------------------------------------------------------------ re-annotate a corpus
// A new corpus from the text rebuilt from an existing one (reannotate.py); the source is unchanged.
function mgChange(a, b) {
  const d = b - a;
  const sign = d >= 0 ? "+" : "−";
  return `${fmtInt(a)} → ${fmtInt(b)} (${sign}${fmtInt(Math.abs(d))}` + (a ? `, ${sign}${Math.abs(100 * d / a).toFixed(2)}%)` : ")");
}
const ARCHIVE_PARTS = { "schema.json": "metadata schema", "subcorpora.json": "subcorpora", "excluded.json": "excluded documents", coding: "coding projects" };
function mgResultText(r) {
  if (r.files) return r.files.length ? `Done, with its ${r.files.map(f => ARCHIVE_PARTS[f] || f).join(", ")}.` : "Done.";
  const o = r.old, n = r.new;
  return `Done. Tokens: ${mgChange(o.n_tokens, n.n_tokens)}; sentences: ${mgChange(o.n_sentences, n.n_sentences)}; documents: ${fmtInt(n.n_docs)}.`
    + (r.copied.length ? " Subcorpora and metadata settings copied." : "")
    + (r.text === "approximate" ? " The text was rebuilt approximately (no spacing in the source)." : "");
}

async function mgReannOpen(r) {
  showError("");
  let p;
  try { p = await api(`/api/manage/reannotate?corpus=${encodeURIComponent(r.id)}`, null, null, { quiet: true }); }
  catch (e) { showError(e.message); return; }
  MG.reann = p;
  const f = $("#mg-reann");
  $("#mg-reann-title").textContent = `Re-annotate “${p.name}”`;
  $("#mg-reann-lead").textContent = `Now annotated with ${annotationLabel(p.model)}: ${fmtInt(p.n_tokens)} tokens, ${fmtInt(p.n_sentences)} sentences, ${fmtInt(p.n_docs)} documents. ` +
    "The text of each document is rebuilt from this corpus and annotated again, as a new corpus; this corpus is not changed. " +
    "The tokenisation changes with the annotation, so the number of tokens and every frequency and statistic will differ.";
  $("#mg-reann-approx").hidden = p.spacing !== "unknown";
  $("#mg-reann-nopara").hidden = p.current !== "vertical" || p.paragraph_marks;
  $("#mg-reann-preview-sum").textContent = `Start of the rebuilt text${p.first_doc ? ` (${p.first_doc})` : ""}`;
  $("#mg-reann-text").textContent = p.text || "(empty)";
  $("#mg-reann-name").value = p.suggested_name;
  $(`input[name=mg-reann-lang][value=${p.language === "fr" ? "fr" : "en"}]`).checked = true;
  $(`input[name=mg-reann-ann][value=${p.suggested}]`).checked = true;
  $("#mg-reann-copy").textContent = "Copied to the new corpus: the documents' metadata, the metadata settings (Corpus info), the subcorpora and the excluded documents." +
    (p.coding_projects ? ` Not copied: ${p.coding_projects} coding project${p.coding_projects > 1 ? "s" : ""}, whose lines are token positions, which change with the tokenisation.` : "");
  mgReannFill();
  f.hidden = false;
  f.scrollIntoView({ behavior: "smooth", block: "start" });
  $("#mg-reann-name").focus();
}

// which pipelines can run for the chosen language (as in the new-corpus form)
function mgReannFill() {
  const st = MG.status;
  if (!st || !st.enabled || !MG.reann) return;
  const lang = $("input[name=mg-reann-lang]:checked").value;
  const spOk = !!st.models[lang];
  const ttOk = st.treetagger.ok && st.treetagger.languages.includes(lang) && st.unitok.ok;
  $("input[name=mg-reann-ann][value=spacy]").disabled = !spOk;
  $("input[name=mg-reann-ann][value=treetagger]").disabled = !ttOk;
  $("#mg-reann-spacy-state").textContent = spOk ? `(${lang === "fr" ? "fr_core_news_sm" : "en_core_web_sm"})` : "(model not installed)";
  $("#mg-reann-tt-state").textContent = ttOk ? "" : "(set up TreeTagger and unitok in Settings first)";
  if (!ttOk && $("input[name=mg-reann-ann][value=treetagger]").checked && spOk) $("input[name=mg-reann-ann][value=spacy]").checked = true;
  const ann = $("input[name=mg-reann-ann]:checked").value;
  $("#mg-reann-hyph-row").hidden = ann !== "spacy";
  // the suggested name follows the chosen annotation until the user edits it
  const nm = $("#mg-reann-name");
  const auto = [`${MG.reann.name} (spaCy)`, `${MG.reann.name} (TreeTagger)`];
  if (auto.includes(nm.value)) nm.value = `${MG.reann.name} (${ann === "spacy" ? "spaCy" : "TreeTagger"})`;
}

function mgReannClose() { $("#mg-reann").hidden = true; MG.reann = null; }

async function mgReannSubmit() {
  showError("");
  const p = MG.reann;
  if (!p) return;
  const body = {
    corpus: p.corpus, name: $("#mg-reann-name").value.trim(),
    language: $("input[name=mg-reann-lang]:checked").value,
    annotation: $("input[name=mg-reann-ann]:checked").value,
    split_hyphens: !$("#mg-reann-hyphens").checked,
  };
  if (!body.name) { showError("Give the new corpus a name."); return; }
  try {
    await api("/api/manage/reannotate", body);
    mgReannClose();
    await mgRefresh();
    mgScrollToJobs();
  } catch (e) { showError(e.detail && e.detail.message ? e.detail.message : e.message); }
}

// ------------------------------------------------------------------ new corpus
function mgSetTab(t) {
  MG.tab = t;
  $$("[data-mgtab]").forEach(b => { b.classList.toggle("on", b.dataset.mgtab === t); b.setAttribute("aria-selected", String(b.dataset.mgtab === t)); });
  $$("#mg-form [data-src]").forEach(d => { d.hidden = !d.dataset.src.split(" ").includes(t); });
  $("#mg-go").textContent = t === "vertical" || t === "archive" ? "Import the corpus" : "Create the corpus";
}

function mgInspect(kind, input, out) {
  clearTimeout(MG.inspectTimers[kind]);
  const n = MG.inspectSeq[kind] = (MG.inspectSeq[kind] || 0) + 1;       // only the last path typed
  if (kind === "table") for (const x of ["#mg-text-col", "#mg-id-col"]) $(x).replaceChildren();   // the columns of another file
  MG.inspectTimers[kind] = setTimeout(async () => {
    const path = $(input).value.trim();
    const o = $(out);
    o.classList.remove("bad");
    if (!path) { o.textContent = ""; return; }
    try {
      const r = await api("/api/manage/inspect", { kind, path }, null, { quiet: true });
      if (n !== MG.inspectSeq[kind]) return;
      if (kind === "text") {
        const types = Object.entries(r.types || {}).map(([k, n]) => `${fmtInt(n)} .${k}`).join(", ");
        o.textContent = r.files ? `${fmtInt(r.files)} file${r.files > 1 ? "s" : ""} (${types}; ${fmtBytes(r.bytes)})` + (r.depth ? `, in up to ${r.depth} sub-folder level${r.depth > 1 ? "s" : ""}` : "") +
          (r.dated ? `; ${fmtInt(r.dated)} with a date or year in the name` : "") + (r.examples.length ? `. e.g. ${r.examples[0]}` : "")
          : "No documents (.txt, .docx, .pptx, .xlsx, .pdf, .html) in this folder or its sub-folders.";
        if (!r.files) o.classList.add("bad");
        if (r.depth && !$("#mg-folder-attr").value) $("#mg-folder-attr").placeholder = `${r.depth} level${r.depth > 1 ? "s" : ""}: e.g. ${["author", "work", "part", "section"].slice(0, r.depth).join(",")}`;
        if (!$("#mg-name").value) $("#mg-name").value = path.split(/[\\/]/).filter(Boolean).pop() || "";
      } else if (kind === "vertical") {
        o.textContent = `${r.files} file${r.files > 1 ? "s" : ""} (${fmtBytes(r.bytes)}); columns ${r.columns.join(", ")}; ` +
          (r.tagset ? `tagset ${r.tagset}` + (r.language ? ` (${LANGS[r.language] || r.language})` : "")
            : r.columns.includes("pos") ? "POS column copied" : `tagset not recognised (most frequent tags: ${r.top_tags.join(" ")})`) +
          (r.escaped ? "; XML entities (&amp; …) decoded" : "") + (r.encodings.length ? `; not UTF-8: read as ${r.encodings.join(", ")}` : "") +
          (r.doc_struct ? `. No <doc>: each <${r.doc_struct}> is a document` : "") +
          (r.structs.length ? `. No <doc> or <text>: each file will be one document, unless you name the structure that is the document (found: ${r.structs.join(", ")})` : "");
        if (!r.tagset && r.columns.includes("tag") && !r.columns.includes("pos")) o.classList.add("bad");
        if (!$("#mg-name").value) $("#mg-name").value = (path.split(/[\\/]/).filter(Boolean).pop() || "").replace(/\.(vert|vrt|vertical|txt|tsv)$/i, "");
      } else if (kind === "table") {
        const cols = r.columns;
        o.textContent = `${fmtInt(r.rows)} row${r.rows === 1 ? "" : "s"} (${r.encoding}, ${r.delimiter}-separated); columns: ${cols.join(", ")}` +
          (r.empty_texts ? `. ${fmtInt(r.empty_texts)} row${r.empty_texts === 1 ? " has" : "s have"} no text and will be skipped` : "");
        $("#mg-text-col").replaceChildren(...cols.map(c => el("option", { value: c }, c)));
        $("#mg-text-col").value = r.text_column;
        $("#mg-id-col").replaceChildren(el("option", { value: "" }, "row numbers"), ...cols.map(c => el("option", { value: c }, c)));
        $("#mg-id-col").value = r.id_column || "";
        if (!$("#mg-name").value) $("#mg-name").value = (path.split(/[\\/]/).filter(Boolean).pop() || "").replace(/\.(csv|tsv|tab|txt)$/i, "");
      } else if (kind === "archive") {
        const extra = [r.schema ? "metadata schema" : "", r.subcorpora ? "subcorpora" : "", r.excluded ? "excluded documents" : "",
          r.coding_projects ? `${r.coding_projects} coding project${r.coding_projects > 1 ? "s" : ""}` : ""].filter(Boolean);
        o.textContent = `“${r.name}”: ${fmtInt(r.n_docs)} documents, ${fmtInt(r.n_tokens)} tokens; attributes ${(r.attrs || []).join(", ")}` +
          (r.language ? ` (${LANGS[r.language] || r.language})` : "") + (extra.length ? `; with its ${extra.join(", ")}` : "") +
          `. Written by Lexidion Lab ${r.app_version || "?"}${r.created ? ` on ${r.created.slice(0, 10)}` : ""}; ${fmtBytes(r.bytes)} once unpacked.`;
        if (!$("#mg-name").value) $("#mg-name").value = r.name || "";
      } else {
        o.textContent = r.has_file ? `${fmtInt(r.rows)} rows (${r.encoding}, ${r.delimiter}-separated); columns: ${r.columns.join(", ")}`
          : `No "file" column (columns: ${r.columns.join(", ") || "none"}): the first row must name the columns, one of them "file".`;
        if (!r.has_file) o.classList.add("bad");
      }
    } catch (e) { if (n === MG.inspectSeq[kind]) { o.textContent = e.message; o.classList.add("bad"); } }
  }, 350);
}

async function mgSubmit(replace) {
  showError("");
  const t = MG.tab;
  if (t === "archive") return mgImportArchive();
  const body = {
    source: t,
    input: ({ text: $("#mg-in-text"), web: $("#mg-in-web"), vertical: $("#mg-in-vert"), table: $("#mg-in-table") })[t].value.trim(),
    name: $("#mg-name").value.trim(),
    metadata: t === "web" || t === "table" ? null : $("#mg-meta").value.trim() || null,
    folder_attr: t === "web" || t === "table" ? "" : (t === "text" ? $("#mg-folder-attr") : $("#mg-vfolder-attr")).value.trim(),
    filename_dates: t !== "web" && t !== "table" && $("#mg-dates").checked,
  };
  if (t === "table") {
    body.text_column = $("#mg-text-col").value || null;
    body.id_column = $("#mg-text-col").value ? $("#mg-id-col").value : null;
  }
  if (t === "web") {
    body.depth = $("#mg-web-depth").checked ? 1 : 0;
    body.max_pages = +$("#mg-web-max").value || 200;
  }
  body.semantic_tags = $("#mg-sem").checked;
  if (t === "text" || t === "web" || t === "table") {
    body.language = $("input[name=mg-lang]:checked").value;
    body.annotation = $("input[name=mg-ann]:checked").value;
    body.split_hyphens = !$("#mg-hyphens").checked;
  } else {
    body.doc_struct = $("#mg-doc-struct").value.trim() || null;
  }
  if (!body.input) { showError({ text: "Choose the folder of documents.", web: "Give the addresses of the web pages.", vertical: "Choose the vertical file.", table: "Choose the table of documents." }[t]); return; }
  if (!body.name) { showError("Give the corpus a name."); return; }
  if (replace) body.replace = replace;
  $("#mg-replace")?.remove();
  try {
    await api("/api/manage/build", body);
    await mgRefresh();
    mgScrollToJobs();
  } catch (e) {
    if (e.status === 409 && e.detail && e.detail.exists) {
      const box = el("div", { class: "alert mg-replace", id: "mg-replace" }, e.detail.message + " ",
        el("button", { type: "button", class: "btn small mg-danger-solid", onclick: () => mgSubmit(e.detail.exists) }, "Replace it"),
        " ", el("button", { type: "button", class: "btn small", onclick: () => $("#mg-replace").remove() }, "Cancel"));
      $("#mg-go").closest(".row").after(box);
    } else showError(e.message);
  }
}

async function mgImportArchive() {
  const path = $("#mg-in-archive").value.trim(), name = $("#mg-name").value.trim();
  if (!path) { showError("Choose the corpus archive (.zip)."); return; }
  if (!name) { showError("Give the corpus a name."); return; }
  try {
    await api("/api/manage/import-archive", { path, name });
    await mgRefresh();
    mgScrollToJobs();
  } catch (e) { showError(e.detail && e.detail.message ? e.detail.message : e.message); }
}

// ------------------------------------------------------------------ settings
function mgFillSettings() {
  const st = MG.status;
  if (!st || !st.enabled) return;
  const s = st.settings;
  if (!MG.filled) {
    $("#mg-tt").value = s.treetagger || "";
    $("#mg-ut").value = s.unitok || "";
    $("#mg-nproc").value = s.n_process || 0;
    $("#mg-data").value = s.data_dir || st.data_dir;
    MG.filled = true;
  }
  const msg = (id, r) => { const o = $(id); o.textContent = r.message; o.classList.toggle("bad", !r.ok && r.message !== "Not set"); o.classList.toggle("good", r.ok); };
  msg("#mg-tt-msg", st.treetagger);
  msg("#mg-ut-msg", st.unitok);
  $("#mg-version").textContent = `Lexidion Lab ${st.version} · data folder: ${st.data_dir}`;
  $("#mg-nproc-auto").textContent = `0 = automatic (${st.auto_processes} on this computer)`;
  const pending = st.desktop && s.data_dir && s.data_dir !== st.data_dir;
  $("#mg-data-msg").textContent = (pending ? `In use until the app restarts: ${st.data_dir}. ` : "Changing it takes effect the next time the app starts. ")
    + "Then move what is inside the current data folder (the folders corpora, lexicons and reference) into the new one; if you move the whole folder instead, this page offers to put the corpora in place.";
  const lang = $("input[name=mg-lang]:checked").value;
  $("#mg-spacy-model").textContent = st.models[lang] ? `(${lang === "fr" ? "fr_core_news_sm" : "en_core_web_sm"}, included)` : "(model not installed)";
  $("input[name=mg-ann][value=spacy]").disabled = !st.models[lang];
  const ttOk = st.treetagger.ok && st.treetagger.languages.includes(lang) && st.unitok.ok;
  $("input[name=mg-ann][value=treetagger]").disabled = !ttOk;
  $("#mg-tt-state").textContent = ttOk ? "" : "(set up TreeTagger and unitok in Settings first)";
  if (!ttOk && $("input[name=mg-ann][value=treetagger]").checked) $("input[name=mg-ann][value=spacy]").checked = true;
}

async function mgSaveSettings() {
  showError("");
  const body = { treetagger: $("#mg-tt").value.trim(), unitok: $("#mg-ut").value.trim(), n_process: Math.max(0, +$("#mg-nproc").value || 0) };
  if (MG.status?.desktop) body.data_dir = $("#mg-data").value.trim();
  try {
    MG.status = await api("/api/manage/settings", body, "PUT");
    mgFillSettings();
    const b = $("#mg-save"); b.textContent = "Saved"; setTimeout(() => { b.textContent = "Save settings"; }, 1500);
  } catch (e) { showError(e.message); }
}

// ------------------------------------------------------------------ compare
function mgFillCompare() {
  const opts = () => S.corpora.filter(c => !c.legacy).map(c => el("option", { value: c.id }, c.name));
  const a = $("#mg-cmp-corpus"), b = $("#mg-cmp-ref");
  const va = a.value, vb = b.value;
  a.replaceChildren(...opts());
  b.replaceChildren(el("option", { value: "" }, "—"), ...opts());
  if (va) a.value = va;
  b.value = vb || "";
}
async function mgCompare() {
  showError("");
  const reference = $("#mg-cmp-file").value.trim() || $("#mg-cmp-ref").value;
  if (!$("#mg-cmp-corpus").value || !reference) { showError("Choose a corpus and a reference (another corpus or a vertical file)."); return; }
  try {
    const j = await api("/api/manage/compare", { corpus: $("#mg-cmp-corpus").value, reference });
    MG.open.add(j.id);
    await mgRefresh();
    mgScrollToJobs();
  } catch (e) { showError(e.message); }
}

// ------------------------------------------------------------------ native dialogs (desktop app)
async function mgBrowse(btn) {
  if (!hasBridge()) return;
  try {
    const p = await window.pywebview.api.pick(btn.dataset.browse, $(btn.dataset.target).value || "");
    if (p) { const inp = $(btn.dataset.target); inp.value = p; inp.dispatchEvent(new Event("input")); }
  } catch (e) { showError(String(e.message || e)); }
}

function mgInit() {
  $$("[data-mgtab]").forEach(b => b.addEventListener("click", () => mgSetTab(b.dataset.mgtab)));
  $("#mg-form").addEventListener("submit", e => { e.preventDefault(); mgSubmit(null); });
  $("#mg-in-text").addEventListener("input", () => mgInspect("text", "#mg-in-text", "#mg-inspect-text"));
  $("#mg-in-vert").addEventListener("input", () => mgInspect("vertical", "#mg-in-vert", "#mg-inspect-vert"));
  $("#mg-in-table").addEventListener("input", () => mgInspect("table", "#mg-in-table", "#mg-inspect-table"));
  $("#mg-in-archive").addEventListener("input", () => mgInspect("archive", "#mg-in-archive", "#mg-inspect-archive"));
  $("#mg-web-depth").addEventListener("change", () => { $("#mg-web-max-l").hidden = !$("#mg-web-depth").checked; });
  $("#mg-meta").addEventListener("input", () => mgInspect("csv", "#mg-meta", "#mg-inspect-meta"));
  $$("input[name=mg-lang]").forEach(r => r.addEventListener("change", mgFillSettings));
  $$("#page-corpora .browse, #page-settings .browse").forEach(b => b.addEventListener("click", () => mgBrowse(b)));
  $("#mg-save").addEventListener("click", mgSaveSettings);
  $("#mg-unreadable-retry").addEventListener("click", async e => {
    const b = e.currentTarget;
    b.disabled = true; showError("");
    try { await mgCorporaChanged(); } catch (x) { showError(x.message); }
    b.disabled = false;
  });
  $("#mg-misplaced-all").addEventListener("click", () => mgRelocate(null));
  $("#mg-open").addEventListener("click", async () => { try { await api("/api/manage/open", {}); } catch (e) { showError(e.message); } });
  $("#mg-quit").addEventListener("click", async () => {
    try { await api("/api/manage/quit", {}); } catch (e) { showError(e.message); return; }
    document.body.replaceChildren(el("div", { class: "card pad mg-bye" }, el("h2", {}, "Lexidion Lab has stopped"), el("p", {}, "You can close this tab.")));
  });
  $("#mg-cmp-go").addEventListener("click", mgCompare);
  $("#mg-reann").addEventListener("submit", e => { e.preventDefault(); mgReannSubmit(); });
  $("#mg-reann-cancel").addEventListener("click", mgReannClose);
  $$("input[name=mg-reann-lang], input[name=mg-reann-ann]").forEach(x => x.addEventListener("change", mgReannFill));
  $("#mg-tools-files").addEventListener("change", async e => {
    const files = [...e.target.files];
    e.target.value = "";
    if (!files.length) return;
    const fd = new FormData();
    files.forEach(f => fd.append("files", f));
    const msg = $("#mg-tools-msg");
    msg.classList.remove("bad"); msg.textContent = `Installing ${files.map(f => f.name).join(", ")}…`;
    try {
      const r = await api("/api/manage/tools", fd);
      MG.status = r; MG.filled = false;
      mgFillSettings();
      msg.textContent = r.messages.join("\n");
    } catch (err) { msg.textContent = err.message; msg.classList.add("bad"); }
  });
  window.addEventListener("pywebviewready", () => { if (S.page === "corpora" || S.page === "settings") mgRefresh(); else $$("#page-corpora .browse, #page-settings .browse").forEach(b => { b.hidden = false; }); });
  mgSetTab("text");
}
mgInit();
