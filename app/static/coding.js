// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// ------------------------------------------------------------------ coding concordance lines
// Depends on app.js globals: $, $$, el, api, S, store, fmtInt, fmtNum, fmtP, showError, openContext,
// queryBody, subcName, refLabel, download, icon.

const CD = { corpus: null, projects: [], proj: null, coder: null, page: 1, perPage: 100, active: 0, dim: 0,
  visible: [], editing: false, lastAnalysis: null, ctx: store.get("code.ctx", 10), requery: null, library: [] };
const CTX_SIZES = [5, 10, 15, 20, 30, 40];
const CAT_COLORS = ["#024127", "#5a9e84", "#b5dccb", "#b0603a", "#e8b597", "#4d5f9e", "#b7c1ea", "#8d6e14", "#dcc57c", "#7b4a8c", "#d3b3df", "#5d5d5d"];
const enc = encodeURIComponent;
const cq = () => "?corpus=" + enc(S.corpus);

// Codes, notes and removed lines are shown at once and saved one after the other, in the order they
// were made: keys can be typed faster than a slow disk saves. Whatever reads the project from the
// server (opening it, analyses, exports) first waits for the changes being saved (cdSaved).
function cdSave(fn) {
  CD.changes = (CD.changes || 0) + 1;
  CD.queue = (CD.queue || Promise.resolve()).then(fn).catch(e => showError(e.message));
  return CD.queue;
}
const cdSaved = () => Promise.all([CD.queue, RD.queue]);

function codingReset() {
  Object.assign(CD, { corpus: null, projects: [], proj: null, coder: null, page: 1, active: 0, dim: 0, visible: [] });
  if ($("#cd-main")) { $("#cd-main").hidden = true; $("#cd-form").hidden = true; }
}
async function codingEnter() {
  if (CD.corpus !== S.corpus) await loadProjects();
}
async function loadProjects(selectId) {
  CD.corpus = S.corpus;
  try {
    const r = await api("/api/coding" + cq());
    CD.projects = r.projects;
  } catch (e) { showError(e.message); return; }
  const sel = $("#cd-proj");
  sel.replaceChildren(...CD.projects.map(p => el("option", { value: p.id },
    p.kind === "reading" ? `${p.name} (reading, ${fmtInt(p.n_docs)} documents)` : `${p.name} (${fmtInt(p.n_lines)} lines)`)));
  const want = selectId || store.get("code.proj." + S.corpus, null);
  const has = CD.projects.some(p => p.id === want);
  $("#cd-empty").hidden = CD.projects.length > 0 || !$("#cd-form").hidden;
  for (const b of ["#cd-edit", "#cd-csv", "#cd-xlsx", "#cd-json", "#cd-del", "#cd-coder-add"]) $(b).disabled = !CD.projects.length;
  if (!CD.projects.length) { CD.proj = null; $("#cd-main").hidden = true; $("#rd-main").hidden = true; $("#cd-coder").replaceChildren(); return; }
  sel.value = has ? want : CD.projects[0].id;
  await openProject(sel.value);
}
async function openProject(pid, keep) {
  const seq = CD.seq = (CD.seq || 0) + 1;
  // the scheme form edits the project that was open: it must not be saved into another one
  if (CD.editing && CD.proj?.id !== pid) { $("#cd-form").hidden = true; CD.requery = null; }
  // everything is read before the page changes: a key typed meanwhile still goes to the lines shown,
  // and the project is then read again, with that change
  let proj, passages, changes;
  try {
    do {
      changes = CD.changes;
      await cdSaved();
      proj = await api(`/api/coding/${pid}${cq()}&ctx=${CD.ctx}`);
      passages = {};
      if (proj.kind !== "reading") {
        try { passages = (await api(`/api/coding/${pid}/reading-passages${cq()}`)).lines; } catch (e) { /* the lines are shown without them */ }
      }
    } while (seq === CD.seq && changes !== CD.changes);
  } catch (e) { if (seq === CD.seq) showError(e.message); return; }
  if (seq !== CD.seq) return;            // another project was chosen meanwhile
  keep = keep && CD.proj?.id === pid;
  CD.proj = proj;
  store.set("code.proj." + S.corpus, pid);
  const P = CD.proj;
  const coders = Object.keys(P.codes);
  const want = store.get("code.coder." + pid, coders[0]);
  CD.coder = coders.includes(want) ? want : coders[0];
  $("#cd-coder").replaceChildren(...coders.map(c => el("option", { value: c }, c)));
  $("#cd-coder").value = CD.coder;
  if (!keep) { CD.page = 1; CD.active = 0; CD.dim = 0; }
  CD.lastAnalysisFor = null;
  $("#cd-empty").hidden = true;
  if (P.kind === "reading") { $("#cd-main").hidden = true; rdOpen(P, keep); return; }
  $("#rd-main").hidden = true;
  $("#cd-main").hidden = false;
  $("#cd-empty").hidden = true;
  const mm = $("#cd-mismatch");
  mm.hidden = !P.mismatch;
  mm.textContent = P.mismatch ? `${P.mismatch} lines no longer point to the same words: the index was rebuilt differently since this project was created (e.g. hyphen handling). Their codes are kept, but rebuild with the same settings, or start a new project.` : "";
  buildFilterOptions();
  buildAnalysisOptions();
  renderInfo();
  CD.passages = passages;
  $("#cd-sugg-l").hidden = !Object.keys(CD.passages).length;
  renderLines(keep);
  if (!$("#cd-analyse").hidden) setCodingTab("analyse");
}
// passages of reading projects that contain the line's hit: a read-only note, and (option) the
// categories they propose on this project's dimensions of the same name, to accept line by line
const fold = x => x.trim().toLocaleLowerCase();
function passageNote(i) {
  const ps = CD.passages?.[i];
  if (!ps?.length) return "";
  const txt = p => `${p.codes.map(c => `${c.dim}: ${c.cat}`).join(" · ") || "no category"} (${p.project}, coder ${p.coder})`;
  return el("span", { class: "rd-in", title: "In a passage of a reading project:\n" + ps.map(p => txt(p) + (p.note ? ` · note: ${p.note}` : "")).join("\n") },
    "In a passage: " + ps.map(txt).join("; "));
}
function suggestions(i, d) {
  const out = new Map();
  for (const p of CD.passages?.[i] || []) for (const c of p.codes) {
    if (fold(c.dim) !== fold(d.name)) continue;
    const ci = d.categories.findIndex(x => fold(x.name) === fold(c.cat));
    if (ci >= 0) (out.get(ci) || out.set(ci, []).get(ci)).push(`${p.project}, coder ${p.coder}`);
  }
  return out;
}
function renderInfo() {
  const P = CD.proj;
  const s = P.summary, n = activeCount(), removed = P.view.length - n, hist = P.history || [];
  $("#cd-info").replaceChildren(el("code", {}, P.cql), ` · ${P.subcorpus_name || "Whole corpus"} · `,
    el("b", {}, fmtInt(n)), ` lines sampled from ${fmtInt(P.total_hits)} hits · seed ${P.seed}`,
    removed ? ` (${fmtInt(removed)} more removed)` : "",
    P.max_per_doc ? ` · max ${P.max_per_doc} per document` : "", ` · ${P.dimensions.length} dimension${P.dimensions.length === 1 ? "" : "s"}`,
    hist.length ? el("span", { class: "cd-hist", title: "Earlier queries:\n" + hist.map(h => `${h.cql} (${h.subcorpus_name || "Whole corpus"}) until ${h.until}`).join("\n") },
      ` · query changed ${hist.length === 1 ? "once" : hist.length + " times"}`) : "");
  const done = s.progress[CD.coder] || 0;
  $("#cd-bar").style.width = `${(100 * done / Math.max(1, n)).toFixed(1)}%`;
  $("#cd-prog").textContent = `${fmtInt(done)} / ${fmtInt(n)} fully coded by ${CD.coder}`;
}
const activeCount = () => CD.proj.view.filter(v => !v.removed).length;

// ------------------------------------------------------------------ the coding table
const codesOf = (coder = CD.coder) => (CD.proj.codes[coder] = CD.proj.codes[coder] || {});
const entryOf = (i, coder) => codesOf(coder)[String(i)] || {};
const isDone = (i, coder) => CD.proj.dimensions.length > 0 && CD.proj.dimensions.every(d => entryOf(i, coder)[d.id]);
function buildFilterOptions() {
  const P = CD.proj, sel = $("#cd-filter"), prev = sel.value;
  const opts = [el("option", { value: "all" }, "all lines"), el("option", { value: "todo" }, "not fully coded"),
    el("option", { value: "done" }, "fully coded"), el("option", { value: "note" }, "with a note"),
    el("option", { value: "removed" }, "removed from the sample")];
  for (const d of P.dimensions) {
    const g = el("optgroup", { label: d.name });
    g.append(el("option", { value: `cat:${d.id}:` }, `${d.name}: not coded`), ...d.categories.map(c => el("option", { value: `cat:${d.id}:${c.id}` }, `${d.name} = ${c.name}`)));
    opts.push(g);
  }
  const others = Object.keys(P.codes).filter(c => c !== CD.coder);
  if (others.length) {
    const g = el("optgroup", { label: "Compare with another coder" });
    g.append(...others.map(c => el("option", { value: "dis:" + c }, `disagreements with ${c}`)));
    opts.push(g);
  }
  sel.replaceChildren(...opts);
  sel.value = [...sel.querySelectorAll("option")].some(o => o.value === prev) ? prev : "all";
}
function visibleLines() {
  const P = CD.proj, f = $("#cd-filter").value;
  let idx = P.view.filter(v => f === "removed" ? v.removed : !v.removed).map(v => v.i);
  if (f === "todo") idx = idx.filter(i => !isDone(i));
  else if (f === "done") idx = idx.filter(i => isDone(i));
  else if (f === "note") idx = idx.filter(i => entryOf(i)._note);
  else if (f.startsWith("cat:")) {
    const [, dim, cat] = f.split(":");
    idx = idx.filter(i => (entryOf(i)[dim] || "") === cat);
  } else if (f.startsWith("dis:")) {
    const other = f.slice(4);
    idx = idx.filter(i => P.dimensions.some(d => entryOf(i)[d.id] && entryOf(i, other)[d.id] && entryOf(i)[d.id] !== entryOf(i, other)[d.id]));
  }
  if ($("#cd-order").value === "corpus") idx.sort((a, b) => P.view[a].start - P.view[b].start);
  return idx;
}
// keep: the list of lines stays the one the filter gave when it was chosen, without the lines removed
// since (or put back). A line that no longer matches the filter because it was just coded keeps its
// place, so that the pages do not shift under the coder; the active line stays active.
function renderLines(keep) {
  const P = CD.proj;
  const gone = $("#cd-filter").value === "removed";
  CD.visible = keep ? CD.visible.filter(i => P.view[i] && P.view[i].removed === gone) : visibleLines();
  const pages = Math.max(1, Math.ceil(CD.visible.length / CD.perPage));
  if (keep) {
    CD.active = Math.max(0, Math.min(CD.active, CD.visible.length - 1));
    CD.page = Math.floor(CD.active / CD.perPage) + 1;
  } else {
    CD.page = Math.min(CD.page, pages);
    CD.active = (CD.page - 1) * CD.perPage;
  }
  const slice = CD.visible.slice((CD.page - 1) * CD.perPage, CD.page * CD.perPage);
  const f = $("#cd-filter").value;
  const other = f.startsWith("dis:") ? f.slice(4) : null;
  const t = $("#cd-lines");
  closePicker();
  t.replaceChildren();
  const above = detSettings().place === "above";
  t.classList.toggle("det-above", above);
  kwicHead(t, above ? "code-above" : "code", [above ? { key: "src", label: "#", w: "64px" } : { key: "src", label: "# · source", w: "118px" }, { key: "left", label: "Left context", w: null, cls: "left" },
    { key: "node", label: "Node", w: "130px", cls: "node" }, { key: "right", label: "Right context", w: null },
    ...P.dimensions.map((d, k) => ({ key: "dim" + k, label: d.name, w: "160px", cls: "dimh" })), { key: "note", label: "Note", w: "130px" }]);
  const span = 5 + P.dimensions.length;
  t.append(el("tbody", {}, slice.length ? slice.flatMap((i, k) => {
    const tr = lineRow(i, other), z = k % 2 ? "z" : "";
    if (z) tr.classList.add(z);
    if (!above) return [tr];
    const v = P.view[i];
    return [detRow(v, span, z, () => { CD.active = CD.visible.indexOf(i); markActive(false); }), tr];
  }) : [el("tr", {}, el("td", { colspan: 5 + P.dimensions.length, class: "empty" },
    f === "removed" ? "No line was removed from the sample" : P.dimensions.length ? "No lines for this filter" : "Add dimensions to the coding scheme first (Scheme & sample)"))]));
  const pager = $("#cd-pager");
  pager.replaceChildren();
  if (pages > 1) {
    pager.append(el("button", { class: "btn small", disabled: CD.page <= 1, onclick: () => goPage(CD.page - 1) }, "‹ Previous"),
      el("span", { class: "hint" }, ` page ${CD.page} / ${pages} (${fmtInt(CD.visible.length)} lines) `),
      el("button", { class: "btn small", disabled: CD.page >= pages, onclick: () => goPage(CD.page + 1) }, "Next ›"));
  } else pager.append(el("span", { class: "hint" }, `${fmtInt(CD.visible.length)} lines`));
  markActive(false);
}
const goPage = p => { CD.active = (p - 1) * CD.perPage; renderLines(true); };
const catStyle = ci => `--c:${CAT_COLORS[ci % CAT_COLORS.length]};--t:${[0, 3, 5, 7, 9, 11].includes(ci % 12) ? "#fff" : "#1a1c1c"}`;
function lineRow(i, other) {
  const P = CD.proj, v = P.view[i], e = entryOf(i), o = other ? entryOf(i, other) : null;
  const tr = el("tr", { "data-i": i, class: (isDone(i) ? "done" : "") + (v.removed ? " removed" : ""), onclick: ev => {
    if (ev.target.closest("button, input")) return;
    CD.active = CD.visible.indexOf(i); markActive(false);
  } });
  tr.append(el("td", { class: "src", title: v.meta.file }, el("b", { class: "ln" }, String(i + 1),
    el("button", { type: "button", class: "rm-btn", title: v.removed ? "Put this line back in the sample (X)" : "Remove this line from the sample, e.g. a false positive (X). Its codes are kept but no longer counted.",
      "aria-label": v.removed ? "Put the line back" : "Remove the line", onclick: () => { CD.active = CD.visible.indexOf(i); setRemoved(i, !v.removed); } }, v.removed ? "↺" : "✕")),
    detSettings().place === "above" ? "" : el("span", { title: detTitle(v) }, detText(v) || refLabel(v.meta))),
    el("td", { class: "left" }, el("div", { class: "kx" }, v.left + (v.ws_left ? " " : ""))),
    el("td", { class: "node", title: "Wider context (Enter)", onclick: () => openContext({ start: v.start, end: v.end }) }, el("div", { class: "kx" }, v.node)),
    el("td", { class: "right" }, el("div", { class: "kx" }, (v.ws_right ? " " : "") + v.right), passageNote(i)));
  P.dimensions.forEach((d, di) => {
    const ci = d.categories.findIndex(c => c.id === e[d.id]);
    const oi = o ? d.categories.findIndex(c => c.id === o[d.id]) : -1;
    const btn = el("button", { type: "button", class: "cat-pick" + (ci >= 0 ? " on" : ""), "aria-haspopup": "listbox", "aria-expanded": "false",
      "aria-label": `${d.name}: ${ci >= 0 ? d.categories[ci].name : "not coded"}`, title: "Choose a category (click, Space, or keys 1–9)",
      style: ci >= 0 ? catStyle(ci) : "", onclick: () => { CD.active = CD.visible.indexOf(i); CD.dim = di; markActive(false); openPicker(i, di); } },
      el("span", { class: "cat-name" }, ci >= 0 ? d.categories[ci].name : "choose"), el("span", { class: "caret", "aria-hidden": "true" }, "▾"));
    const sugg = $("#cd-sugg").checked ? [...suggestions(i, d)].filter(([k]) => k !== ci) : [];
    tr.append(el("td", { class: "cats", "data-d": di }, btn,
      oi >= 0 && oi !== ci ? el("div", { class: "cat-other", title: `${other} chose this` }, `${other}: ${d.categories[oi].name}`) : "",
      ...sugg.map(([k, from]) => el("button", { type: "button", class: "cat-sugg", style: catStyle(k), title: `Proposed by a passage of ${from.join("; ")}. Click to accept it for this line.`,
        onclick: () => { CD.active = CD.visible.indexOf(i); CD.dim = di; setCode(i, di, k); } }, `${d.categories[k].name} ✓`))));
  });
  const note = e._note || "";
  tr.append(el("td", { class: "note" }, el("button", { type: "button", class: "note-btn" + (note ? " has" : ""), title: note || "Add a note (N)",
    onclick: () => { CD.active = CD.visible.indexOf(i); editNote(i); } }, note ? note : "✎")));
  return tr;
}
function refreshRow(i) {
  const tr = $(`#cd-lines tr[data-i="${i}"]`);
  if (!tr) return;
  const f = $("#cd-filter").value;
  const nr = lineRow(i, f.startsWith("dis:") ? f.slice(4) : null);
  if (tr.classList.contains("z")) nr.classList.add("z");
  tr.replaceWith(nr);
  markActive(false);
  kwicAlign($("#cd-lines"));
}
function markActive(scroll = true) {
  $$("#cd-lines tr.active").forEach(r => r.classList.remove("active"));
  $$("#cd-lines td.cats.dim-on").forEach(r => r.classList.remove("dim-on"));
  const i = CD.visible[CD.active];
  if (i === undefined) return;
  const tr = $(`#cd-lines tr[data-i="${i}"]`);
  if (!tr) return;
  tr.classList.add("active");
  tr.querySelector(`td.cats[data-d="${CD.dim}"]`)?.classList.add("dim-on");
  if (scroll) tr.scrollIntoView({ block: "nearest", inline: "nearest" });
}
async function setCode(i, di, ci, fromKey) {
  const P = CD.proj, d = P.dimensions[di];
  if (!d) return;
  const cat = ci === null ? null : d.categories[ci]?.id;
  if (ci !== null && !cat) return;
  const coder = CD.coder, corpus = S.corpus, before = entryOf(i)[d.id];
  setEntry(P, coder, i, d.id, cat);
  if (fromKey && cat) {
    if (di < P.dimensions.length - 1) { CD.dim = di + 1; markActive(); }
    else if ($("#cd-auto").checked && isDone(i)) moveLine(1, true);
  }
  await cdSave(async () => {
    try {
      await api(`/api/coding/${P.id}/code`, { corpus, coder, line: i, dim: d.id, cat });
    } catch (err) {
      if ((P.codes[coder]?.[String(i)]?.[d.id] || null) === cat) setEntry(P, coder, i, d.id, before);   // not changed again since
      showError(`Line ${i + 1}: not saved (${err.message})`);
    }
  });
}
// one value (a category, or the note) of a coder's entry for a line, on the page
function setEntry(P, coder, i, key, value) {
  const codes = P.codes[coder] = P.codes[coder] || {};
  const e = codes[String(i)] = codes[String(i)] || {};
  if (value) e[key] = value; else delete e[key];
  if (!Object.keys(e).length) delete codes[String(i)];
  if (CD.proj !== P || CD.coder !== coder) return;
  CD.lastAnalysisFor = null;
  refreshRow(i);
  updateProgress();
}
async function setRemoved(i, removed) {
  const P = CD.proj, corpus = S.corpus;
  const show = on => {
    P.view[i].removed = on;
    if (CD.proj !== P) return;
    CD.lastAnalysisFor = null;
    updateProgress();
    renderLines(true);
  };
  show(removed);
  await cdSave(async () => {
    try { await api(`/api/coding/${P.id}/line`, { corpus, line: i, removed }); }
    catch (e) {
      show(!removed);
      if (CD.proj === P) renderLines();      // the line comes back in the list
      showError(`Line ${i + 1}: not saved (${e.message})`);
    }
  });
}

// ------------------------------------------------------------------ the category menu of a cell
function openPicker(i, di) {
  closePicker();
  const tr = $(`#cd-lines tr[data-i="${i}"]`), btn = tr?.querySelector(`td.cats[data-d="${di}"] .cat-pick`);
  const d = CD.proj.dimensions[di];
  if (!btn || !d) return;
  const cur = entryOf(i)[d.id];
  const pick = ci => { closePicker(true); setCode(i, di, ci, false); };
  const menu = el("div", { class: "cat-menu", id: "cat-menu", role: "listbox", "aria-label": d.name },
    d.categories.map((c, ci) => el("button", { type: "button", role: "option", class: "cat-opt" + (c.id === cur ? " on" : ""),
      "aria-selected": String(c.id === cur), onclick: () => pick(ci) },
      el("span", { class: "sw", style: `background:${CAT_COLORS[ci % CAT_COLORS.length]}` }), el("span", { class: "grow" }, c.name), ci < 9 ? el("kbd", {}, String(ci + 1)) : "")),
    cur ? el("button", { type: "button", role: "option", class: "cat-opt clear", "aria-selected": "false", onclick: () => pick(null) },
      el("span", { class: "grow" }, "Clear"), el("kbd", {}, "0")) : "");
  menu.addEventListener("keydown", ev => {
    ev.stopPropagation();
    const opts = [...menu.querySelectorAll(".cat-opt")], k = opts.indexOf(document.activeElement);
    if (ev.key === "Escape") closePicker(true);
    else if (ev.key === "ArrowDown" || ev.key === "ArrowUp") opts[(k + (ev.key === "ArrowDown" ? 1 : opts.length - 1)) % opts.length]?.focus();
    else if (/^[1-9]$/.test(ev.key) && +ev.key <= d.categories.length) pick(+ev.key - 1);
    else if (ev.key === "0" || ev.key === "Delete" || ev.key === "Backspace") pick(null);
    else if (ev.key === "Tab") closePicker(true);
    else return;
    ev.preventDefault();
  });
  document.body.append(menu);
  btn.setAttribute("aria-expanded", "true");
  CD.picker = { menu, btn };
  placePicker();
  (menu.querySelector(".cat-opt.on") || menu.querySelector(".cat-opt"))?.focus({ preventScroll: true });
}
// under its cell (or above it, near the bottom of the window); again when the rows are realigned
function placePicker() {
  const p = CD.picker;
  if (!p) return;
  const r = p.btn.getBoundingClientRect(), h = p.menu.offsetHeight, w = p.menu.offsetWidth;
  p.menu.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px";
  p.menu.style.top = (r.bottom + 4 + h > innerHeight && r.top - 4 - h > 0 ? r.top - 4 - h : r.bottom + 4) + "px";
}
function closePicker(refocus) {
  const p = CD.picker;
  if (!p) return;
  CD.picker = null;
  p.menu.remove();
  p.btn.setAttribute("aria-expanded", "false");
  if (refocus && p.btn.isConnected) p.btn.focus({ preventScroll: true });
}

function updateProgress() {
  const n = CD.proj.view.filter(v => !v.removed && isDone(v.i)).length;
  CD.proj.summary.progress[CD.coder] = n;
  renderInfo();
}
function moveLine(step, resetDim) {
  const n = CD.visible.length;
  if (!n) return;
  CD.active = Math.max(0, Math.min(n - 1, CD.active + step));
  if (resetDim) CD.dim = 0;
  const pg = Math.floor(CD.active / CD.perPage) + 1;
  if (pg !== CD.page) { CD.page = pg; renderLines(true); }
  markActive();
}
function editNote(i) {
  const tr = $(`#cd-lines tr[data-i="${i}"]`);
  const td = tr?.querySelector("td.note");
  if (!td) return;
  const cur = entryOf(i)._note || "";
  const inp = el("input", { type: "text", value: cur, class: "note-in", placeholder: "Note (Enter or a click elsewhere saves, Esc cancels)" });
  td.replaceChildren(inp);
  inp.focus({ preventScroll: true });
  const P = CD.proj, coder = CD.coder, corpus = S.corpus;
  let open = true;
  // delay: a click elsewhere in the row must reach its button before the row is drawn again
  const close = (save, delay = 0) => {
    if (!open) return;
    open = false;
    const val = inp.value.trim();
    const redraw = () => { if (td.contains(inp) && td.isConnected) refreshRow(i); };
    if (save && val !== cur) {
      const codes = P.codes[coder] = P.codes[coder] || {};
      const e = codes[String(i)] = codes[String(i)] || {};
      if (val) e._note = val; else delete e._note;
      if (!Object.keys(e).length) delete codes[String(i)];
      CD.lastAnalysisFor = null;
      cdSave(async () => {
        try { await api(`/api/coding/${P.id}/code`, { corpus, coder, line: i, note: val }); }
        catch (err) {
          setEntry(P, coder, i, "_note", cur);
          showError(`Line ${i + 1}: note not saved (${err.message}). Its text was: ${val}`);
        }
      });
    }
    if (delay) setTimeout(redraw, delay); else redraw();
  };
  inp.addEventListener("keydown", ev => {
    ev.stopPropagation();
    if (ev.key === "Escape") close(false);
    else if (ev.key === "Enter") close(true);
  });
  // a click elsewhere saves the note (the window losing the focus leaves it open)
  inp.addEventListener("blur", () => { if (document.activeElement !== inp) close(true, 150); });
}
function codingKeys(ev) {
  if (S.page !== "code" || !CD.proj || CD.proj.kind === "reading" || $("#cd-code").hidden || !$("#cd-form").hidden || !$("#drawer").hidden && ev.key !== "Escape") return;
  if (ev.target.closest("input, select, textarea, .cat-menu") || ev.ctrlKey || ev.metaKey || ev.altKey) return;
  const P = CD.proj, i = CD.visible[CD.active];
  if (i === undefined) return;
  const nd = P.dimensions.length;
  let handled = true;
  if (ev.key === "ArrowDown" || ev.key === "j") moveLine(1);
  else if (ev.key === "ArrowUp" || ev.key === "k") moveLine(-1);
  else if (ev.key === "ArrowRight" || (ev.key === "Tab" && !ev.shiftKey)) { CD.dim = (CD.dim + 1) % Math.max(1, nd); markActive(); }
  else if (ev.key === "ArrowLeft" || (ev.key === "Tab" && ev.shiftKey)) { CD.dim = (CD.dim - 1 + nd) % Math.max(1, nd); markActive(); }
  else if (/^[1-9]$/.test(ev.key)) setCode(i, CD.dim, +ev.key - 1, true);
  else if (ev.key === "0" || ev.key === "Backspace" || ev.key === "Delete") setCode(i, CD.dim, null, true);
  else if (ev.key === "n" || ev.key === "N") editNote(i);
  else if (ev.key === " " && nd) openPicker(i, CD.dim);
  else if (ev.key === "x" || ev.key === "X") setRemoved(i, !P.view[i].removed);
  else if (ev.key === "Enter") { const v = P.view[i]; openContext({ start: v.start, end: v.end }); }
  else handled = false;
  if (handled) ev.preventDefault();
}

// ------------------------------------------------------------------ scheme editor and new project
function dimCard(d = { name: "", categories: [] }) {
  const ta = el("textarea", { rows: Math.max(3, d.categories.length + 1), placeholder: "one category per line\ne.g.\nemotion\nconcern / worry\nother" });
  ta.value = d.categories.map(c => c.name).join("\n");
  const card = el("div", { class: "cd-dim card" },
    el("div", { class: "row" }, el("input", { type: "text", class: "dname", value: d.name, placeholder: "Dimension (e.g. Sense)", "aria-label": "Dimension" }),
      el("button", { type: "button", class: "btn small", title: "Save this dimension and its categories, to add them to other coding projects (Saved dimensions)",
        onclick: () => saveToLibrary(card) }, "Save"),
      el("button", { type: "button", class: "btn small", title: "Remove this dimension", "aria-label": "Remove this dimension", onclick: () => card.remove() }, "×")), ta);
  card.dataset.id = d.id || "";
  card.dataset.cats = JSON.stringify(d.categories || []);
  return card;
}
function collectDims() {
  const lost = [];
  const dims = $$("#cd-dims .cd-dim").map(card => {
    const old = JSON.parse(card.dataset.cats || "[]");
    const names = card.querySelector("textarea").value.split("\n").map(x => x.trim()).filter(Boolean);
    const used = new Set();
    const cats = names.map(n => {
      const m = old.find(o => o.name === n && !used.has(o.id));
      if (m) { used.add(m.id); return { id: m.id, name: n }; }
      return { name: n };
    });
    cats.forEach((c, j) => { if (!c.id && old[j] && !used.has(old[j].id) && !names.includes(old[j].name)) { c.id = old[j].id; used.add(old[j].id); } });
    const name = card.querySelector(".dname").value.trim();
    if (name) old.filter(o => !used.has(o.id)).forEach(o => lost.push(`${name}: ${o.name}`));
    return { id: card.dataset.id || undefined, name, categories: cats };
  }).filter(d => d.name);
  // dimensions of the project whose card was removed, or whose name was emptied
  if (CD.editing) for (const d of CD.proj.dimensions) if (!dims.some(x => x.id === d.id)) lost.push(`${d.name} (the whole dimension)`);
  return { dims, lost };
}
// ------------------------------------------------------------------ saved dimensions (any project, any corpus)
async function loadLibrary() {
  try { CD.library = (await api("/api/coding-dimensions")).dimensions; } catch (e) { showError(e.message); }
  renderLibrary();
}
function renderLibrary() {
  const sel = $("#cd-lib"), prev = sel.value;
  sel.replaceChildren(el("option", { value: "" }, CD.library.length ? "Saved dimensions…" : "No saved dimension yet"),
    ...CD.library.map(d => el("option", { value: d.name, title: d.categories.join(" · ") }, `${d.name} (${d.categories.join(", ")})`)));
  sel.value = CD.library.some(d => d.name === prev) ? prev : "";
  $("#cd-lib-add").disabled = $("#cd-lib-del").disabled = !sel.value;
}
async function saveToLibrary(card) {
  const name = card.querySelector(".dname").value.trim();
  const categories = card.querySelector("textarea").value.split("\n").map(x => x.trim()).filter(Boolean);
  if (!name || categories.length < 2) { showError("Give the dimension a name and at least two categories before saving it."); return; }
  if (CD.library.some(d => d.name === name) && !confirm(`Replace the saved dimension “${name}”?`)) return;
  try {
    CD.library = (await api("/api/coding-dimensions", { name, categories })).dimensions;
    showError("");
  } catch (e) { showError(e.message); return; }
  renderLibrary();
  $("#cd-lib").value = name;
  renderLibrary();
  $("#cd-lib-msg").textContent = `“${name}” saved: add it to any project from Saved dimensions.`;
}
function addFromLibrary() {
  const d = CD.library.find(x => x.name === $("#cd-lib").value);
  if (!d) return;
  const card = dimCard({ name: d.name, categories: d.categories.map(name => ({ name })) });
  card.dataset.cats = "[]";      // new categories in this project
  const blank = $$("#cd-dims .cd-dim").find(c => !c.querySelector(".dname").value.trim() && !c.querySelector("textarea").value.trim());
  if (blank) blank.replaceWith(card); else $("#cd-dims").append(card);
  $("#cd-lib-msg").textContent = "";
}
async function deleteFromLibrary() {
  const name = $("#cd-lib").value;
  if (!name || !confirm(`Delete the saved dimension “${name}”? Projects that use it keep it.`)) return;
  try { CD.library = (await api(`/api/coding-dimensions?name=${enc(name)}`, null, "DELETE")).dimensions; } catch (e) { showError(e.message); return; }
  renderLibrary();
}

// ------------------------------------------------------------------ changing the query of a project
async function previewRequery() {
  const box = $("#cd-rq-preview");
  if (!CD.requery) { box.hidden = true; $("#cd-rq-use").hidden = false; return; }
  const size = +$("#cd-esize").value || 0;
  const q = CD.requery;
  box.hidden = false;
  $("#cd-rq-use").hidden = true;
  box.replaceChildren("Counting…");
  try {
    const r = await api(`/api/coding/${CD.proj.id}/requery`, { ...q.body, sample_size: size, dry_run: true });
    if (CD.requery !== q) return;
    q.res = r;
    box.replaceChildren(el("p", {}, "New query: ", el("code", {}, q.body.query), ` (${q.body.qtype}) in `, el("b", {}, q.subc),
      q.body.filter ? " with the current filter" : "", ` · ${fmtInt(r.total_hits)} hits.`),
      el("p", {}, `The sample will have ${fmtInt(r.n)} lines: `, el("b", {}, `${fmtInt(r.kept)} stay`), ` with their codes (${fmtInt(r.kept_coded)} coded), `,
        el("b", {}, `${fmtInt(r.dropped)} leave`), r.dropped_coded ? ` (${fmtInt(r.dropped_coded)} coded: their codes are lost)` : "", ` and ${fmtInt(r.added)} new lines are drawn. Click Save to apply.`),
      el("button", { type: "button", class: "btn small", onclick: () => { CD.requery = null; previewRequery(); } }, "Keep the current query"));
  } catch (e) { box.replaceChildren(el("span", { class: "err" }, e.message)); }
}

function openForm(edit) {
  CD.editing = edit;
  CD.requery = null;
  $("#cd-lib-msg").textContent = "";
  loadLibrary();
  $("#cd-form").hidden = false;
  $("#cd-empty").hidden = true;
  $("#cd-form-new").hidden = edit;
  $("#cd-form-edit").hidden = !edit;
  const rdEdit = edit && CD.proj?.kind === "reading";
  $$("#cd-form-edit .kwic-only").forEach(x => { x.hidden = rdEdit; });
  if (!edit) setNewType(CD.newType || "kwic");
  $("#cd-form-title").textContent = rdEdit ? "Coding scheme" : edit ? "Coding scheme and sample" : "New coding project";
  $("#cd-form-save").textContent = edit ? "Save" : "Create";
  const box = $("#cd-dims");
  if (rdEdit) {
    const P = CD.proj;
    $("#cd-ename").value = P.name;
    $("#cd-form-info").textContent = `Reading project · ${rdSelectionNote(P)} · created ${P.created}.`;
    box.replaceChildren(...P.dimensions.map(d => dimCard(d)));
    if (!P.dimensions.length) box.append(dimCard());
  } else if (edit) {
    const P = CD.proj;
    $("#cd-ename").value = P.name;
    $("#cd-esize").value = P.view.length;
    const removed = P.view.length - activeCount();
    $("#cd-form-info").textContent = `Query ${P.cql} · ${P.subcorpus_name} · seed ${P.seed} · ${fmtInt(P.eligible)} lines can be sampled${P.max_per_doc ? ` (max ${P.max_per_doc} per document)` : ""}${removed ? ` · ${fmtInt(removed)} of the lines drawn were removed by hand` : ""}${P.cochran ? ` · initial size ${fmtInt(P.cochran.n)} from Cochran (1977): ${cochranLabel(P.cochran)}` : ""}. Created ${P.created}.`;
    $("#cd-rq-cur").replaceChildren("Lines of ", el("code", {}, P.query_text || P.cql), ` in ${P.subcorpus_name || "Whole corpus"}. To code the lines of another query, run it in Concordance, then come back here.`);
    const q = S.q || {};
    $("#cd-rq-use").disabled = !q.text?.trim();
    $("#cd-rq-use").textContent = q.text?.trim() ? `Use the current Concordance search: ${q.text.trim()}` : "Use the current Concordance search (none yet)";
    previewRequery();
    box.replaceChildren(...P.dimensions.map(d => dimCard(d)));
  } else {
    const q = S.q || {};
    $("#cd-form-query").replaceChildren(q.text?.trim()
      ? el("span", {}, "Lines of the current search: ", el("code", {}, q.text), ` (${q.qtype}) in `, el("b", {}, subcName()), S.filter ? " with the current filter" : "", ". Change the search in Concordance to sample another one.")
      : el("b", {}, "Run a search in Concordance first: the project samples its lines."));
    $("#cd-name").value = q.text ? q.text.trim() : "";
    CD.cochran = null;
    if (S.sample && S.sample.key === sampleKey()) {
      $("#cd-size").value = S.sample.n ?? ""; $("#cd-seed").value = S.sample.seed; $("#cd-maxdoc").value = S.sample.per_doc;
      if (S.sample.cochran && S.sample.n) CD.cochran = { params: S.sample.cochran, n: S.sample.n };
    }
    $("#cd-form-query").append(CD.cochran ? el("span", {}, ` Sample size from Cochran (1977): ${cochranLabel(CD.cochran.params)}, as in the concordance sample (recorded with the project unless you change the number of lines).`) : "");
    box.replaceChildren(dimCard(), dimCard());
  }
  $("#cd-form").scrollIntoView({ block: "start" });
}
async function saveForm() {
  const { dims, lost } = collectDims();
  showError("");
  try {
    if (!CD.editing && CD.newType === "reading") {
      if (!dims.length || dims.some(d => d.categories.length < 2)) { showError("Give each dimension a name and at least two categories."); return; }
      const r = await rdCreate(dims);
      $("#cd-form").hidden = true;
      await loadProjects(r.id);
    } else if (!CD.editing) {
      if (!S.q?.text?.trim()) { showError("Run a search in Concordance first."); return; }
      if (!dims.length || dims.some(d => d.categories.length < 2)) { showError("Give each dimension a name and at least two categories."); return; }
      const seed = $("#cd-seed").value.trim();
      const size = +$("#cd-size").value || 0;
      const cochran = CD.cochran && CD.cochran.n === size ? CD.cochran.params : null;
      const r = await api("/api/coding", { ...queryBody(), name: $("#cd-name").value.trim(), sample_size: size, cochran,
        seed: seed === "" ? null : +seed, max_per_doc: +$("#cd-maxdoc").value || 0, dimensions: dims, coder: $("#cd-coder-name").value.trim() || "A" });
      $("#cd-form").hidden = true;
      await loadProjects(r.id);
    } else {
      if (lost.length && !confirm(`These categories will be removed, with their codes:\n${lost.join("\n")}\n\nContinue?`)) return;
      const P = CD.proj, rq = CD.requery;
      if (P.kind === "reading") {
        await api(`/api/coding/${P.id}${cq()}`, { name: $("#cd-ename").value, dimensions: dims, corpus: S.corpus }, "PUT");
        $("#cd-form").hidden = true;
        await loadProjects(P.id);
        return;
      }
      const size = +$("#cd-esize").value || 0;
      if (rq && !rq.res) { showError("Wait for the counts of the new query."); return; }
      await api(`/api/coding/${P.id}${cq()}`, { name: $("#cd-ename").value, dimensions: dims, sample_size: rq || size === P.view.length ? null : size, corpus: S.corpus }, "PUT");
      if (rq) await api(`/api/coding/${P.id}/requery`, { ...rq.body, sample_size: size });
      CD.requery = null;
      $("#cd-form").hidden = true;
      await loadProjects(P.id);
    }
  } catch (e) { showError(e.message); }
}

// ------------------------------------------------------------------ analyses
function buildAnalysisOptions() {
  const P = CD.proj;
  const fill = (sel, opts) => { const prev = sel.value; sel.replaceChildren(...opts); if (opts.some(o => o.value === prev)) sel.value = prev; };
  fill($("#ca-dim"), P.dimensions.map(d => el("option", { value: d.id }, d.name)));
  fill($("#ca-coder2"), Object.keys(P.codes).filter(c => c !== CD.coder).map(c => el("option", { value: c }, c)));
  syncAnalysisControls();
}
function syncAnalysisControls() {
  const k = $("#ca-kind").value, P = CD.proj, I = S.info;
  $("#ca-dim-l").hidden = k === "summary" || k === "agreement";
  $("#ca-by-l").hidden = !["crosstab", "dimdim", "time"].includes(k);
  $("#ca-bin-l").hidden = k !== "time";
  $("#ca-coder2-l").hidden = k !== "agreement";
  const by = $("#ca-by"), prev = by.value;
  let opts = [];
  if (k === "crosstab") opts = groupAttrs(40).map(a => el("option", { value: "attr:" + a.name }, a.label));
  if (k === "dimdim") opts = P.dimensions.filter(d => d.id !== $("#ca-dim").value).map(d => el("option", { value: "dim:" + d.id }, d.name));
  if (k === "time") opts = (I?.time_attrs || []).map(a => el("option", { value: a }, attrLabel(a)));
  by.replaceChildren(...opts);
  if ([...by.options].some(o => o.value === prev)) by.value = prev;
  by.onchange = k === "time" ? () => fillBins($("#ca-bin"), attrOf(by.value), numText, "5") : null;
  if (k === "time") fillBins($("#ca-bin"), attrOf(by.value), numText, "5");
}
async function runAnalysis() {
  const P = CD.proj;
  let kind = $("#ca-kind").value;
  const body = { coder: CD.coder, kind: kind === "dimdim" ? "crosstab" : kind, dim: $("#ca-dim").value || null, by: $("#ca-by").value || null,
    coder2: $("#ca-coder2").value || null, bin_size: +$("#ca-bin").value || 1, granularity: "year" };
  if (kind === "agreement" && !body.coder2) { showError("Add a second coder first (+ coder), and code the same lines."); return; }
  if (["crosstab", "dimdim", "time"].includes(kind) && !body.by) { showError(kind === "dimdim" ? "This needs a second dimension." : "Nothing to group by."); return; }
  showError("");
  const seq = CD.anSeq = (CD.anSeq || 0) + 1;
  try {
    await cdSaved();
    const res = await api(`/api/coding/${P.id}/analysis`, body);
    if (seq !== CD.anSeq || CD.proj !== P) return;      // another analysis or project was asked for
    CD.lastAnalysis = res;
    ({ summary: renderSummary, crosstab: renderCrosstab, dimdim: renderCrosstab, time: renderTimeCoding, agreement: renderAgreement })[kind](res);
  } catch (e) { showError(e.message); }
}
const statCard = (k, v, title, warn) => $("#ca-stats").append(el("div", { class: "stat" + (warn ? " warn" : ""), title: title || "" }, el("div", { class: "k" }, k), el("div", { class: "v" }, v)));
const pct = (x, d = 1) => x === null || x === undefined ? "–" : fmtNum(100 * x, d) + "%";
function renderSummary(res) {
  $("#ca-stats").replaceChildren();
  const capped = CD.proj.max_per_doc > 0, removed = res.n_removed > 0;
  // every hit is in the sample and has a category on the dimension: counts, not estimates
  const full = d => !removed && res.n_lines >= res.total_hits && d.coded >= res.n_lines;
  const exact = res.dims.filter(full), allFull = res.dims.length > 0 && exact.length === res.dims.length;
  const out = $("#ca-out");
  out.replaceChildren(...res.dims.map(d => {
    const rows = d.categories;
    const t = el("table", { class: "data" },
      el("thead", {}, el("tr", {}, el("th", {}, "Category"), el("th", { class: "num" }, "Lines"), el("th", { class: "num" }, "%"), el("th", { class: "num", title: "Wilson score interval" }, "95% CI"), el("th", {}, ""),
        !capped && !removed && !full(d) ? el("th", { class: "num", title: "Proportion × all hits of the query" }, `Est. in all ${fmtInt(res.total_hits)} hits [95% CI]`) : null)),
      el("tbody", {}, rows.map((c, k) => el("tr", {},
        el("td", {}, el("span", { class: "sw", style: `background:${CAT_COLORS[k % CAT_COLORS.length]}` }), c.name),
        el("td", { class: "num" }, fmtInt(c.n)), el("td", { class: "num" }, pct(c.p)), el("td", { class: "num" }, c.p === null ? "–" : `${pct(c.lo)} – ${pct(c.hi)}`),
        el("td", {}, ciBar(c.p, c.lo, c.hi, CAT_COLORS[k % CAT_COLORS.length])),
        !capped && !removed && !full(d) ? el("td", { class: "num" }, c.est === null ? "–" : `${fmtInt(Math.round(c.est))} [${fmtInt(Math.round(c.est_lo))}–${fmtInt(Math.round(c.est_hi))}]`) : null))));
    return el("div", { class: "card pad ca-block" }, el("h3", {}, d.name), el("p", { class: "hint" }, `${fmtInt(d.coded)} of ${fmtInt(res.n_lines)} lines coded by ${CD.coder}`), el("div", { class: "table-card" }, t));
  }));
  const notes = [];
  if (capped) notes.push(el("p", {}, `With at most ${CD.proj.max_per_doc} lines per document, the sample is not a simple random sample of the hits: the proportions describe hits with each document's weight capped, so no estimate for all hits is given.`));
  if (removed) notes.push(el("p", {}, `${fmtInt(res.n_removed)} lines were removed from the sample by hand: the counts and proportions describe the ${fmtInt(res.n_lines)} lines kept. The hits of the query also include lines like the removed ones, so the proportions are not carried over to all ${fmtInt(res.total_hits)} hits.`));
  if (allFull) notes.push(el("p", {}, "Every hit of the query is coded: these are exact counts, not estimates."));
  else if (exact.length) notes.push(el("p", {}, `Every hit of the query is coded on ${exact.map(d => d.name).join(", ")}: exact counts, not estimates.`));
  if (!allFull && !capped) notes.push(el("p", {}, "The confidence intervals (Wilson 1927) treat the lines as a simple random sample of the hits. Lines from the same document are not fully independent, so the intervals are somewhat too narrow when a few documents contribute many lines (use Max. lines per document to limit this)."));
  for (const d of res.dims.filter(x => x.skipped)) notes.push(el("p", { class: "warn-note" }, el("b", {}, `${d.name}: the coded lines may not be a random sample. `),
    `${fmtInt(d.skipped)} ${d.skipped === 1 ? "line without a code comes" : "lines without a code come"} before the last coded line in the random order of the sample. The percentages, their intervals and the estimates assume that the coded lines are a random part of the sample: they can be biased if lines were coded in corpus order, or passed over because they were hard to code. Code these lines (Show → not fully coded, in the sample's order) to remove the doubt.`));
  if (res.notes) notes.push(el("p", {}, `${res.notes} lines have a note (Show → with a note).`));
  $("#ca-notes").replaceChildren(...notes);
}
function ciBar(p, lo, hi, color) {
  const W = 220, H = 16, ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("width", W); svg.setAttribute("height", H);
  const add = (tag, a) => { const e = document.createElementNS(ns, tag); for (const [k, v] of Object.entries(a)) e.setAttribute(k, v); svg.append(e); };
  add("rect", { x: 0, y: 3, width: W, height: 10, rx: 2, fill: "var(--surface-container)" });
  if (p !== null && p !== undefined) {
    add("rect", { x: 0, y: 3, width: W * p, height: 10, rx: 2, fill: color, opacity: .85 });
    add("line", { x1: W * lo, x2: W * hi, y1: 8, y2: 8, stroke: "var(--on-surface)", "stroke-width": 1.4 });
    for (const v of [lo, hi]) add("line", { x1: W * v, x2: W * v, y1: 4, y2: 12, stroke: "var(--on-surface)", "stroke-width": 1.4 });
  }
  return svg;
}
function testCards(res) {
  if (res.chi2 === undefined) { statCard("Test", "needs at least two groups and two categories with lines"); return; }
  statCard(`χ² (df = ${res.df})`, `${fmtNum(res.chi2, 2)} · p = ${fmtP(res.p)}`, "Pearson's chi-squared test of independence");
  if (res.p_sim !== undefined) statCard("Monte Carlo p", `${fmtP(res.p_sim)} (${fmtInt(res.n_sim)} permutations)`, "Exact-in-spirit p-value from permuting the codes (Hope 1968); use it when expected counts are small");
  statCard("Cramér's V", fmtNum(res.cramers_v, 3), "Effect size of the association (0 = none, 1 = perfect)");
  if (res.fisher_p !== undefined) statCard("Fisher's exact test", `p = ${fmtP(res.fisher_p)} · OR = ${fmtNum(res.odds_ratio, 2)}`);
  if (res.small_expected) statCard("Warning", `${res.small_expected} of ${res.cells} cells expect < 5 lines: rely on the Monte Carlo p`, "", true);
}
function crossTable(res, rowsLabel) {
  const cats = res.categories, T = res.table;
  const colTot = cats.map((_, k) => T.reduce((s, r) => s + r[k], 0));
  return el("table", { class: "data ct" },
    el("thead", {}, el("tr", {}, el("th", {}, rowsLabel), ...cats.map((c, k) => el("th", { class: "num" }, el("span", { class: "sw", style: `background:${CAT_COLORS[k % CAT_COLORS.length]}` }), c)),
      el("th", { class: "num" }, "Lines"), res.group_docs ? el("th", { class: "num", title: "Documents these lines come from" }, "Docs") : null)),
    el("tbody", {}, res.groups.map((g, r) => {
      const tot = T[r].reduce((a, b) => a + b, 0);
      return el("tr", {}, el("td", {}, el("b", {}, g)), ...cats.map((_, k) => {
        const z = res.adj_residuals?.[r]?.[k];
        const cls = z === null || z === undefined ? "" : z > 1.96 ? "res-pos" : z < -1.96 ? "res-neg" : "";
        return el("td", { class: "num " + cls, title: z === null || z === undefined ? "" : `adjusted residual ${fmtNum(z, 2)}; expected ${fmtNum(res.expected[r][k] ?? NaN, 1)}; 95% CI of the row % ${pct(res.row_lo[r][k])}–${pct(res.row_hi[r][k])}` },
          fmtInt(T[r][k]), el("span", { class: "rp" }, pct(res.row_pct[r][k], 0)));
      }), el("td", { class: "num" }, fmtInt(tot)), res.group_docs ? el("td", { class: "num" }, fmtInt(res.group_docs[r])) : null);
    }), el("tr", { class: "tot" }, el("td", {}, "All"), ...colTot.map(v => el("td", { class: "num" }, fmtInt(v), el("span", { class: "rp" }, pct(v / Math.max(1, res.n), 0)))),
      el("td", { class: "num" }, fmtInt(res.n)), res.group_docs ? el("td", {}) : null)));
}
function stackedBars(labels, props, cats, ns, title) {
  const W = 1100, rowH = 30, padL = 170, padR = 70, top = 8;
  const H = top + labels.length * rowH + 30;
  const svgNS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(svgNS, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const add = (tag, a, text) => { const e = document.createElementNS(svgNS, tag); for (const [k, v] of Object.entries(a)) e.setAttribute(k, v); if (text !== undefined) e.textContent = text; svg.append(e); return e; };
  const x = v => padL + (W - padL - padR) * v;
  for (const v of [0, .25, .5, .75, 1]) {
    add("line", { x1: x(v), x2: x(v), y1: top, y2: top + labels.length * rowH, stroke: "var(--surface-container)" });
    add("text", { x: x(v), y: H - 8, "text-anchor": "middle" }, `${v * 100}%`);
  }
  labels.forEach((lab, r) => {
    const y = top + r * rowH + 4;
    add("text", { x: padL - 10, y: y + 15, "text-anchor": "end", class: "lab" }, lab);
    let acc = 0;
    props[r].forEach((p, k) => {
      if (!p) return;
      const rect = add("rect", { x: x(acc), y, width: Math.max(0, x(acc + p) - x(acc)), height: rowH - 8, fill: CAT_COLORS[k % CAT_COLORS.length] });
      const t = document.createElementNS(svgNS, "title"); t.textContent = `${lab} · ${cats[k]}: ${pct(p)}`; rect.append(t);
      if (p > 0.07) add("text", { x: (x(acc) + x(acc + p)) / 2, y: y + 15, "text-anchor": "middle", style: `fill:${[0, 3, 5, 7, 9, 11].includes(k % 12) ? "#fff" : "#1a1c1c"}`, "font-size": 12 }, pct(p, 0));
      acc += p;
    });
    add("text", { x: W - padR + 8, y: y + 15, class: "lab" }, `n = ${fmtInt(ns[r])}`);
  });
  return el("div", { class: "card pad ca-block" }, el("h3", {}, title),
    el("div", { class: "legend" }, cats.map((c, k) => el("span", {}, el("span", { class: "sw", style: `background:${CAT_COLORS[k % CAT_COLORS.length]}` }), c))), svg);
}
function renderCrosstab(res) {
  $("#ca-stats").replaceChildren();
  testCards(res);
  const isDim = $("#ca-kind").value === "dimdim";
  if (isDim) delete res.group_docs;
  const ns = res.table.map(r => r.reduce((a, b) => a + b, 0));
  $("#ca-out").replaceChildren(
    el("div", { class: "card table-card ca-block" }, crossTable(res, res.group)),
    stackedBars(res.groups, res.row_pct.map(r => r.map(x => x || 0)), res.categories, ns, `${res.dim} by ${res.group}`));
  $("#ca-notes").replaceChildren(
    el("p", {}, "Each cell: lines and row percentage. Green / red cells have an adjusted residual beyond ±1.96 (more / fewer lines than expected under independence; Agresti 2013). Hover a cell for the residual, the expected count and the 95% CI of the row percentage."),
    isDim ? el("p", {}, "Both dimensions come from the same coder and the same lines.")
      : el("p", {}, "The tests treat each line as independent. Lines from the same document are not, so check the Docs column: when a few documents supply many lines, the p-values are too small (Max. lines per document limits this)."),
    res.n_uncoded ? el("p", {}, `${fmtInt(res.n_uncoded)} lines without a code on ${res.dim} are left out.`) : "");
}
function renderTimeCoding(res) {
  $("#ca-stats").replaceChildren();
  testCards(res);
  const ns = res.table.map(r => r.reduce((a, b) => a + b, 0));
  const k = res.categories.length;
  const trend = el("table", { class: "data" },
    el("thead", {}, el("tr", {}, el("th", {}, "Category"), ...res.groups.map(g => el("th", { class: "num" }, g)), el("th", { class: "num", title: "Cochran-Armitage test for a linear trend in the proportion" }, "Trend z"), el("th", { class: "num" }, `p (Bonf. ×${k})`))),
    el("tbody", {}, res.categories.map((c, j) => el("tr", {}, el("td", {}, el("span", { class: "sw", style: `background:${CAT_COLORS[j % CAT_COLORS.length]}` }), c),
      ...res.groups.map((_, r) => el("td", { class: "num", title: `${fmtInt(res.table[r][j])} of ${fmtInt(ns[r])} lines; 95% CI ${pct(res.row_lo[r][j])}–${pct(res.row_hi[r][j])}` }, pct(res.row_pct[r][j], 0))),
      el("td", { class: "num" }, res.trend[j] ? fmtNum(res.trend[j].z, 2) : "–"),
      el("td", { class: "num" + (res.trend[j] && res.trend[j].p * k <= 0.05 ? " sig" : "") }, res.trend[j] ? fmtP(Math.min(1, res.trend[j].p * k)) : "–")))));
  $("#ca-out").replaceChildren(stackedBars(res.groups, res.row_pct.map(r => r.map(x => x || 0)), res.categories, ns, `${res.dim} by period`),
    el("div", { class: "card table-card ca-block" }, trend));
  $("#ca-notes").replaceChildren(el("p", {}, "Trend: Cochran-Armitage test (Cochran 1954; Armitage 1955) on the share of each category across the periods in order (scores = start of each period); + = rising. χ² tests whether the distribution of categories differs between periods at all. Lines are treated as independent (see Docs in Category × document attribute)."),
    ns.some(n => n < 10) ? el("p", {}, "Some periods have fewer than 10 lines: their percentages are unstable. Use wider bins.") : "");
}
function renderAgreement(res) {
  $("#ca-stats").replaceChildren();
  $("#ca-out").replaceChildren(...res.dims.map(d => {
    const head = el("p", {}, d.n < 2 ? `Only ${d.n} lines coded by both on this dimension.` :
      el("span", {}, `${fmtInt(d.n)} lines coded by both · agreement ${pct(d.agreement)} · Cohen's κ = `, el("b", {}, fmtNum(d.kappa, 3)),
        d.kappa_ci ? ` ${ivl(fmtNum(d.kappa_ci[0], 3), fmtNum(d.kappa_ci[1], 3))}` : "", " · Krippendorff's α = ", el("b", {}, fmtNum(d.alpha, 3)),
        d.alpha_ci ? ` ${ivl(fmtNum(d.alpha_ci[0], 3), fmtNum(d.alpha_ci[1], 3))}` : ""));
    const conf = d.confusion ? el("table", { class: "data ct" },
      el("thead", {}, el("tr", {}, el("th", {}, `${res.coder} ↓ / ${res.coder2} →`), ...d.categories.map(c => el("th", { class: "num" }, c)))),
      el("tbody", {}, d.categories.map((c, r) => el("tr", {}, el("td", {}, el("b", {}, c)), ...d.categories.map((_, k) => el("td", { class: "num" + (r === k ? " diag" : d.confusion[r][k] ? " off" : "") }, fmtInt(d.confusion[r][k]))))))) : "";
    return el("div", { class: "card pad ca-block" }, el("h3", {}, d.name), head, conf,
      d.disagreements.length ? el("button", { class: "btn small", onclick: () => reviewDisagreements(res.coder2) }, `Review the ${d.disagreements.length} disagreements`) : "");
  }));
  $("#ca-notes").replaceChildren(el("p", {}, "Cohen's κ (Cohen 1960) and Krippendorff's α for nominal data (Krippendorff 2004), with 95% bootstrap intervals over lines. Both correct agreement for chance; α also corrects for small samples. A common reading (Artstein & Poesio 2008) treats values above about .8 as reliable and .67–.8 as allowing tentative conclusions. Only lines coded by both coders count."));
}
function reviewDisagreements(other) {
  setCodingTab("code");
  buildFilterOptions();
  $("#cd-filter").value = "dis:" + other;
  CD.page = 1;
  renderLines();
}
function setCodingTab(t) {
  $$("#cd-tabs button").forEach(b => b.classList.toggle("on", b.dataset.t === t));
  $("#cd-code").hidden = t !== "code";
  $("#cd-analyse").hidden = t !== "analyse";
  if (t !== "analyse") return;
  buildAnalysisOptions();
  // run again if a code, the coder or the project changed (the last two go back to the Overview)
  const key = CD.proj.id + CD.coder;
  if (CD.lastAnalysisFor === key) return;
  if (CD.analysisKey !== key) $("#ca-kind").value = "summary";
  syncAnalysisControls();
  runAnalysis();
  CD.lastAnalysisFor = CD.analysisKey = key;
}

// the kind of a new project: concordance lines (a sample of a query's hits) or whole documents
function setNewType(t) {
  CD.newType = t;
  $$("#cd-type button").forEach(b => b.classList.toggle("on", b.dataset.t === t));
  $("#cd-new-kwic").hidden = t !== "kwic";
  $("#cd-new-reading").hidden = t !== "reading";
  if (t === "reading") rdFormOptions();
}
async function codingNewFrom(cql, name) {
  setQuery({ qtype: "cql", text: cql });
  S.filter = null;
  setPage("code");
  await codingEnter();
  openForm(false);
  if (name) $("#cd-name").value = name;
}

// Import a project file. For a coder who already has other codes in the project here, ask what to do
// with those of the file (the proposed name keeps both). Returns null if the import is given up.
async function importProject(file) {
  const choice = {};
  await cdSaved();
  for (;;) {
    const fd = new FormData(); fd.append("file", file);
    try {
      return await api(`/api/coding/import${cq()}&coders=${enc(JSON.stringify(choice))}`, fd);
    } catch (e) {
      if (e.status !== 409 || !e.detail?.coders) throw e;
      for (const c of e.detail.coders) {
        const tried = choice[c] !== undefined ? `The name “${choice[c]}” is taken too. ` : "";
        const name = prompt(`${tried}Coder “${c}” has different codes in this project and in the file.\n\n`
          + `Name for the codes of the file:\n- another name keeps both;\n- “${c}” replaces the codes here (they are lost);\n- empty leaves the codes of the file out.`, `${c} (imported)`);
        if (name === null) return null;
        choice[c] = name.trim();
      }
    }
  }
}

// ------------------------------------------------------------------ wiring
(function initCoding() {
  if (!$("#page-code")) return;
  $("#cd-proj").addEventListener("change", () => openProject($("#cd-proj").value));
  $("#cd-coder").addEventListener("change", async () => {
    await cdSaved();
    CD.coder = $("#cd-coder").value; store.set("code.coder." + CD.proj.id, CD.coder);
    if (CD.proj.kind === "reading") { rdOpen(CD.proj, true); return; }
    buildFilterOptions(); buildAnalysisOptions(); renderInfo(); renderLines(); CD.lastAnalysisFor = null;
    if (!$("#cd-analyse").hidden) setCodingTab("analyse");
  });
  $("#cd-coder-add").addEventListener("click", async () => {
    const name = (prompt("Name of the new coder (e.g. B, or a colleague's initials):") || "").trim();
    if (!name || !CD.proj) return;
    try {
      await api(`/api/coding/${CD.proj.id}${cq()}`, { add_coder: name, corpus: S.corpus }, "PUT");
      store.set("code.coder." + CD.proj.id, name);
      await openProject(CD.proj.id);
    } catch (e) { showError(e.message); }
  });
  $("#cd-new").addEventListener("click", () => openForm(false));
  $$("#cd-type button").forEach(b => b.addEventListener("click", () => setNewType(b.dataset.t)));
  $("#cd-edit").addEventListener("click", () => CD.proj && openForm(true));
  $("#cd-dim-add").addEventListener("click", () => $("#cd-dims").append(dimCard()));
  $("#cd-form-cancel").addEventListener("click", () => { $("#cd-form").hidden = true; $("#cd-empty").hidden = CD.projects.length > 0; });
  $("#cd-form-save").addEventListener("click", saveForm);
  $("#cd-del").addEventListener("click", async () => {
    if (!CD.proj || !confirm(`Delete the coding project "${CD.proj.name}" and all its codes? Export it first if in doubt.`)) return;
    try { await api(`/api/coding/${CD.proj.id}${cq()}`, null, "DELETE"); CD.proj = null; await loadProjects(); } catch (e) { showError(e.message); }
  });
  for (const [btn, file] of [["#cd-csv", "export.csv"], ["#cd-xlsx", "export.xlsx"], ["#cd-json", "project.json"]])
    $(btn).addEventListener("click", async () => { await cdSaved(); if (CD.proj) location.href = `/api/coding/${CD.proj.id}/${file}${cq()}`; });
  // a menu or a box of the page used with the mouse gives the keyboard back to the lines
  // (reached with Tab, it keeps the focus: the arrows then go through its options)
  const ctl = "select, input[type=checkbox]";
  let byMouse = null;
  $("#page-code").addEventListener("pointerdown", e => { byMouse = e.target.closest(ctl) || e.target.closest("label")?.querySelector(ctl) || null; });
  document.addEventListener("keydown", e => { if (e.key === "Tab") byMouse = null; }, true);
  $("#page-code").addEventListener("change", e => { if (e.target === byMouse && !e.target.closest("#cd-form")) { byMouse = null; e.target.blur(); } });
  $("#cd-import").addEventListener("change", async e => {
    const f = e.target.files[0];
    if (!f) return;
    try {
      const r = await importProject(f);
      if (!r) { e.target.value = ""; return; }
      await loadProjects(r.id);
      if (r.mismatch) showError(`Imported, but ${r.mismatch} lines do not match this corpus index (was the project made on another corpus or index?).`);
    } catch (err) { showError(err.message); }
    e.target.value = "";
  });
  $("#cd-rq-use").addEventListener("click", () => {
    if (!S.q?.text?.trim()) { showError("Run a search in Concordance first."); return; }
    CD.requery = { body: queryBody(), subc: subcName() };
    previewRequery();
  });
  $("#cd-esize").addEventListener("change", () => { if (CD.requery) previewRequery(); });
  $("#cd-lib").addEventListener("change", renderLibrary);
  $("#cd-lib-add").addEventListener("click", addFromLibrary);
  $("#cd-lib-del").addEventListener("click", deleteFromLibrary);
  const ctx = $("#cd-ctx");
  ctx.replaceChildren(...CTX_SIZES.map(n => el("option", { value: n }, `${n} tokens`)));
  ctx.value = String(CTX_SIZES.includes(CD.ctx) ? CD.ctx : 10);
  ctx.addEventListener("change", () => {
    CD.ctx = +ctx.value; store.set("code.ctx", CD.ctx);
    if (CD.proj) openProject(CD.proj.id, true);
  });
  // the category menu closes on a click elsewhere, and when the page scrolls or the window is resized
  document.addEventListener("pointerdown", e => { if (CD.picker && !e.target.closest(".cat-menu, .cat-pick")) closePicker(); });
  window.addEventListener("scroll", e => { if (CD.picker && !(e.target instanceof Element && e.target.closest(".cat-menu"))) closePicker(); }, true);
  window.addEventListener("resize", () => closePicker());
  $("#cd-filter").addEventListener("change", () => { CD.page = 1; renderLines(); });
  $("#cd-order").addEventListener("change", () => { CD.page = 1; renderLines(); });
  $("#cd-sugg").checked = store.get("code.sugg", false);
  $("#cd-sugg").addEventListener("change", e => { store.set("code.sugg", e.target.checked); renderLines(true); });
  $$("#cd-tabs button").forEach(b => b.addEventListener("click", () => setCodingTab(b.dataset.t)));
  $("#ca-kind").addEventListener("change", syncAnalysisControls);
  $("#ca-dim").addEventListener("change", syncAnalysisControls);
  $("#ca-run").addEventListener("click", runAnalysis);
  document.addEventListener("keydown", codingKeys);
})();
