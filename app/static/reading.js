// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// ------------------------------------------------------------------ reading projects: code passages of whole documents
// A coding project of kind "reading" (app/reading.py): the coder reads documents and codes any run of
// words (a passage; passages may overlap) on the project's dimensions, or highlights it as a reminder.
// Depends on app.js and coding.js globals: $, $$, el, api, S, store, fmtInt, fmtNum, fmtP, showError,
// refLabel, groupAttrs, attrLabel, CD, cq, enc, CAT_COLORS, catStyle, setCodingTab.

const RD = { proj: null, k: 0, doc: null, sel: null, caret: null, mark: null, active: null, dim: 0, paint: [], para: null };
const HL_COLORS = ["yellow", "green", "blue", "pink", "orange"];
const escHtml = s => s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

// ------------------------------------------------------------------ project
function rdSelectionNote(P) {
  const n = P.documents.length;
  return (P.selection === "random" ? `${fmtInt(n)} documents drawn at random (seed ${P.seed}) from ${fmtInt(P.n_eligible)}` : `all ${fmtInt(n)} documents`)
    + ` of ${P.subcorpus_name || "Whole corpus"}`;
}
function rdFormOptions() {
  const sel = $("#rd-subc"), prev = sel.value;
  sel.replaceChildren(el("option", { value: "" }, "Whole corpus"), ...(S.info?.subcorpora || []).map(s => el("option", { value: s.id }, `${s.name} (${fmtInt(s.docs)} documents)`)));
  sel.value = [...sel.options].some(o => o.value === prev) ? prev : ($("#subc").value || "");
  rdModeSync();
}
function rdModeSync() {
  const random = $("#rd-mode").value === "random";
  $("#rd-n-l").hidden = !random;
  $("#rd-seed-l").hidden = !random;
}
async function rdCreate(dims) {
  const seed = $("#rd-seed").value.trim();
  return api("/api/reading", { corpus: S.corpus, subcorpus: $("#rd-subc").value || null, name: $("#rd-name").value.trim(),
    mode: $("#rd-mode").value, n: $("#rd-mode").value === "random" ? (+$("#rd-n").value || null) : null,
    seed: seed === "" ? null : +seed, dimensions: dims, coder: $("#rd-coder-name").value.trim() || "A" });
}
const rdData = () => {
  const d = RD.proj.codes[CD.coder] = RD.proj.codes[CD.coder] || {};
  for (const k of ["segments", "highlights", "done"]) d[k] = d[k] || [];
  return d;
};
async function rdOpen(P, keep) {
  if (!keep && RD.proj?.id !== P.id) $("#rd-find").value = "";
  RD.proj = P;
  $("#rd-main").hidden = false;
  const mm = $("#rd-mismatch");
  mm.hidden = !P.mismatch;
  mm.textContent = P.mismatch ? `${P.mismatch} passages no longer point to the same words: the corpus was rebuilt differently since they were coded.` : "";
  rdInfo();
  rdDocList();
  if (!$("#rd-analyse").hidden) { rdAnalyseOptions(); rdRunAnalysis(); return; }
  const k = keep ? RD.k : store.get("read.k." + P.id, 0);
  await rdLoadDoc(Math.max(0, Math.min(P.documents.length - 1, k)));
}
function rdInfo() {
  const P = RD.proj, d = rdData();
  $("#rd-info").replaceChildren(`${rdSelectionNote(P)} · ${fmtInt(d.segments.length)} passages`);
  const done = d.done.length, n = P.documents.length;
  $("#rd-bar").style.width = `${(100 * done / Math.max(1, n)).toFixed(1)}%`;
  $("#rd-prog").textContent = `${fmtInt(done)} / ${fmtInt(n)} documents read`;
}
function rdDocList() {
  const P = RD.proj, d = rdData(), done = new Set(d.done);
  const count = {};
  d.segments.forEach(x => { count[x.doc] = (count[x.doc] || 0) + 1; });
  const hits = rdFound();
  $("#rd-doc-list").replaceChildren(...P.documents.map((x, k) => hits && !hits.has(k) ? "" : el("button", { type: "button", class: "rd-doc-item" + (k === RD.k ? " on" : "") + (done.has(x.doc) ? " done" : ""),
    title: x.file, onclick: () => rdLoadDoc(k) },
    el("span", { class: "rd-doc-n" }, done.has(x.doc) ? "✓" : String(k + 1)),
    el("span", { class: "rd-doc-name" }, refLabel(P.doc_meta?.[k] || { file: x.file })),
    count[x.doc] ? el("span", { class: "rd-doc-count", title: `${count[x.doc]} passages` }, String(count[x.doc])) : "")),
    hits && !hits.size ? el("p", { class: "hint rd-nofind" }, "No document of the project matches.") : "");
}
// Find a document: every word typed must occur in its file name or one of its metadata values
// (case and accents ignored). Returns the ranks found, or null when nothing is typed.
const rdFold = s => String(s).normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
function rdFound() {
  const words = rdFold($("#rd-find").value).split(/\s+/).filter(Boolean);
  if (!words.length) return null;
  const P = RD.proj, out = new Set();
  P.documents.forEach((x, k) => {
    const hay = rdFold([x.file, ...Object.values(P.doc_meta?.[k] || {})].join("\u0001"));
    if (words.every(w => hay.includes(w))) out.add(k);
  });
  return out;
}

// ------------------------------------------------------------------ one document
async function rdLoadDoc(k) {
  const P = RD.proj, seq = RD.seq = (RD.seq || 0) + 1;
  await RD.queue;                        // the changes to the document shown are saved first
  let doc;
  try {
    doc = await api(`/api/reading/${P.id}/doc/${k}${cq()}&coder=${enc(CD.coder)}`);
  } catch (e) { if (seq === RD.seq) showError(e.message); return; }
  if (seq !== RD.seq || RD.proj !== P) return;      // another document was chosen meanwhile
  RD.doc = doc;
  RD.k = k;
  store.set("read.k." + P.id, k);
  Object.assign(RD, { sel: null, caret: null, mark: null, active: null, paint: [] });
  const D = RD.doc;
  $("#rd-title").textContent = `${k + 1}. ${refLabel(D.meta)}`;
  $("#rd-meta").textContent = Object.entries(D.meta).filter(([key]) => key !== "file").map(([key, v]) => `${attrLabel(key)}: ${v}`).join(" · ") + ` · ${fmtInt(D.tokens.length)} tokens · ${D.meta.file}`;
  $("#rd-done").checked = D.done;
  $("#rd-prev").disabled = k === 0;
  $("#rd-next").disabled = k >= P.documents.length - 1;
  // paragraphs (a token followed by a paragraph break ends one) and sentences
  const html = [];
  RD.para = new Int32Array(D.tokens.length);
  let p = 0, open = true;
  html.push("<p>");
  D.tokens.forEach(([w, ws], i) => {
    if (!open) { html.push("<p>"); open = true; }
    RD.para[i] = p;
    html.push(`<span data-i="${i}">${escHtml(w)}</span>`);
    if (ws === 2) { html.push("</p>"); open = false; p++; } else if (ws === 1) html.push(`<i data-g="${i}"> </i>`);
  });
  if (open) html.push("</p>");
  $("#rd-text").innerHTML = html.join("");
  RD.spans = $$("#rd-text span[data-i]");
  RD.gaps = new Map($$("#rd-text i[data-g]").map(g => [+g.dataset.g, g]));
  RD.sentStart = D.sent;
  $("#rd-scroll").scrollTop = 0;
  rdDocList();
  rdRefresh();
}
const rdSegs = () => rdData().segments.filter(x => x.doc === RD.doc.doc);
const rdHls = () => rdData().highlights.filter(x => x.doc === RD.doc.doc);
const rdItem = id => rdData().segments.find(x => x.id === id) || rdData().highlights.find(x => x.id === id);
const rdIsHl = it => !!it && "color" in it;
function rdRefresh() {
  rdPaint();
  rdBars();
  rdPanel();
  rdList();
  rdInfo();
}

// the classes of the words: in a passage, in the active one, selected, highlighted
function rdPaint() {
  const D = RD.doc, n = D.tokens.length, a = D.start;
  const cover = new Int32Array(n + 1);
  for (const x of rdSegs()) { cover[x.s - a]++; cover[x.e - a]--; }
  const hl = new Array(n).fill("");
  for (const x of rdHls()) for (let i = x.s - a; i < x.e - a; i++) hl[i] = "hl-" + x.color;
  const act = RD.active ? rdItem(RD.active) : null;
  let c = 0;
  const next = new Array(n);
  for (let i = 0; i < n; i++) {
    c += cover[i];
    let cls = c > 0 ? "sg" : "";
    if (hl[i]) cls += " " + hl[i];
    if (act && i >= act.s - a && i < act.e - a) cls += " act";
    if (RD.sel && i >= RD.sel.s && i < RD.sel.e) cls += " sel";
    if (RD.mark === i) cls += " mk";
    next[i] = cls.trim();
  }
  for (let i = 0; i < n; i++) if ((RD.paint[i] || "") !== next[i]) RD.spans[i].className = next[i];
  // the space between two words takes the marks they share, so that a passage reads as one stretch
  for (const [i, g] of RD.gaps) {
    if (RD.paint[i] === next[i] && RD.paint[i + 1] === next[i + 1]) continue;
    const b = new Set((next[i + 1] || "").split(" "));
    g.className = next[i].split(" ").filter(c => c && c !== "mk" && b.has(c)).join(" ");
  }
  RD.paint = next;
}

// one bar per passage in the margin, in lanes so that overlapping passages stay apart
function rdBars() {
  const g = $("#rd-gutter"), D = RD.doc, a = D.start;
  const segs = rdSegs().slice().sort((x, y) => x.s - y.s || y.e - x.e);
  const lanes = [];
  const place = segs.map(x => {
    let l = lanes.findIndex(end => end <= x.s);
    if (l < 0) { l = lanes.length; lanes.push(0); }
    lanes[l] = x.e;
    return l;
  });
  const W = lanes.length > 8 ? 4 : 6, gap = 2;
  const width = Math.max(10, lanes.length * (W + gap) + 6);
  $("#rd-scroll").style.setProperty("--gutter", width + "px");
  const d0 = RD.proj.dimensions[0];
  g.replaceChildren(...segs.map((x, j) => {
    const first = RD.spans[x.s - a], last = RD.spans[x.e - a - 1];
    if (!first || !last) return "";
    const top = first.offsetTop, bottom = last.offsetTop + last.offsetHeight;
    const dimWith = RD.proj.dimensions.find(dd => x.codes?.[dd.id]) || d0;
    const ci = dimWith ? dimWith.categories.findIndex(cat => cat.id === x.codes?.[dimWith.id]) : -1;
    return el("div", { class: "rd-bar" + (ci < 0 ? " uncoded" : "") + (x.id === RD.active ? " on" : ""),
      style: `top:${top}px;height:${Math.max(6, bottom - top)}px;left:${3 + place[j] * (W + gap)}px;width:${W}px;` + (ci >= 0 ? `background:${CAT_COLORS[ci % CAT_COLORS.length]}` : ""),
      title: `${rdCodesText(x) || "no category yet"}: ${rdExcerpt(x.text, 12)}`, onclick: () => rdActivate(x.id, false) });
  }));
}
const RD_RO = typeof ResizeObserver === "function" ? new ResizeObserver(() => { if (RD.doc && !$("#rd-main").hidden) requestAnimationFrame(rdBars); }) : null;

function rdExcerpt(text, n = 10) {
  const w = text.split(/\s+/);
  return w.length <= 2 * n ? text : `${w.slice(0, n).join(" ")} … ${w.slice(-Math.ceil(n / 2)).join(" ")}`;
}
function rdCodesText(x) {
  return RD.proj.dimensions.map(d => { const c = d.categories.find(cat => cat.id === x.codes?.[d.id]); return c ? `${d.name}: ${c.name}` : null; }).filter(Boolean).join(" · ");
}
function rdSelText() {
  const D = RD.doc;
  return D.tokens.slice(RD.sel.s, RD.sel.e).map(([w, ws], i, arr) => w + (i < arr.length - 1 && ws ? " " : "")).join("");
}

// ------------------------------------------------------------------ the side panel
// Changes are saved one after the other: a click made while the previous change is being saved
// waits for it, then applies to the passage as it is then (the one just created from the selection,
// not a second passage), so that no click is lost or misapplied on a slow disk.
function rdQueue(fn) {
  RD.queue = (RD.queue || Promise.resolve()).then(fn).catch(e => showError(e.message));
  return RD.queue;
}
// a category chosen for dimension di: codes the selection (a new passage) or the active passage
function rdPick(di, ci, btn) {
  btn?.classList.add("pending");
  rdQueue(async () => {
    const d = RD.proj.dimensions[di], it = RD.active ? rdItem(RD.active) : null;
    if (!d || ci >= d.categories.length) return;
    if (RD.sel) await rdCreate1(d, ci);
    else if (it && !rdIsHl(it)) await rdSetCode(it, d, ci);
  }).finally(() => btn?.classList.remove("pending"));
}
function rdCatRow(d, di, current, onPick) {
  return el("div", { class: "rd-dim" + (di === RD.dim ? " cur" : "") },
    el("div", { class: "rd-dim-name", onclick: () => { RD.dim = di; rdPanel(); } }, d.name),
    el("div", { class: "rd-cats" }, d.categories.map((c, ci) => el("button", { type: "button", class: "rd-cat" + (current === c.id ? " on" : ""), style: catStyle(ci),
      title: ci < 9 && di === RD.dim ? `Key ${ci + 1}` : "", onclick: ev => onPick(di, ci, ev.currentTarget) },
      ci < 9 && di === RD.dim ? el("kbd", {}, String(ci + 1)) : "", c.name))));
}
function rdPanel() {
  const box = $("#rd-edit"), P = RD.proj;
  const act = RD.active ? rdItem(RD.active) : null;
  if (act && rdIsHl(act)) {
    box.replaceChildren(el("h3", {}, "Highlight"), el("p", { class: "rd-excerpt" }, rdExcerpt(act.text, 14), el("span", { class: "hint" }, ` (${fmtInt(act.e - act.s)} tokens)`)),
      el("div", { class: "rd-colors" }, HL_COLORS.map(c => el("button", { type: "button", class: `rd-color hl-${c}` + (act.color === c ? " on" : ""), title: c, "aria-label": c,
        onclick: () => rdQueue(() => rdUpdate(act.id, { color: c })) }))),
      rdNoteBox(act),
      el("div", { class: "row" }, el("button", { type: "button", class: "btn small primary", onclick: () => rdQueue(() => rdUpdate(act.id, { to_segment: true })) }, "Code this passage"),
        el("button", { type: "button", class: "btn small", onclick: () => rdQueue(() => rdDelete(act.id)) }, "Delete")));
  } else if (act) {
    box.replaceChildren(el("h3", {}, "Passage"), el("p", { class: "rd-excerpt" }, rdExcerpt(act.text, 14), el("span", { class: "hint" }, ` (${fmtInt(act.e - act.s)} tokens)`)),
      ...P.dimensions.map((d, di) => rdCatRow(d, di, act.codes?.[d.id], rdPick)),
      rdNoteBox(act),
      el("div", { class: "row" }, el("button", { type: "button", class: "btn small", title: "Del", onclick: () => rdQueue(() => rdDelete(act.id)) }, "Delete passage"),
        el("button", { type: "button", class: "btn small", title: "Esc", onclick: () => rdClear() }, "Close")));
  } else if (RD.sel) {
    box.replaceChildren(el("h3", {}, "Selection"), el("p", { class: "rd-excerpt" }, rdExcerpt(rdSelText(), 14), el("span", { class: "hint" }, ` (${fmtInt(RD.sel.e - RD.sel.s)} tokens)`)),
      el("p", { class: "hint" }, P.dimensions.length ? "Choose a category to code the passage:" : "This project has no dimension yet: add one with Scheme."),
      ...P.dimensions.map((d, di) => rdCatRow(d, di, null, rdPick)),
      el("div", { class: "row" },
        el("button", { type: "button", class: "btn small", title: "Code later: a passage with no category yet", onclick: () => rdQueue(() => RD.sel && rdCreate1(null)) }, "Keep as passage"),
        el("span", { class: "rd-colors" }, HL_COLORS.map(c => el("button", { type: "button", class: `rd-color hl-${c}`, title: `Highlight (${c}): a reminder, not a code (H)`, "aria-label": `highlight ${c}`, onclick: () => rdQueue(() => rdHighlight(c)) }))),
        el("button", { type: "button", class: "btn small", title: "Esc", onclick: () => rdClear() }, "Cancel")));
  } else {
    box.replaceChildren(el("p", { class: "hint" }, "Select words in the text to code a passage, or click a bar in the margin to open one."),
      RD.mark !== null ? el("p", { class: "hint" }, "Start of a passage set: click its last word, then press ]") : "");
  }
}
function rdNoteBox(it) {
  const t = el("textarea", { class: "rd-note", rows: 2, placeholder: "Note (N)", "aria-label": "Note" });
  t.value = it.note || "";
  t.addEventListener("change", () => { const note = t.value; rdQueue(() => rdUpdate(it.id, { note }, true)); });
  t.addEventListener("keydown", e => { if (e.key === "Escape") t.blur(); });
  return t;
}
function rdList() {
  const items = [...rdSegs(), ...rdHls()].sort((x, y) => x.s - y.s || y.e - x.e);
  $("#rd-list").replaceChildren(...(items.length ? items.map(x => el("button", { type: "button", class: "rd-item" + (x.id === RD.active ? " on" : ""), onclick: () => rdActivate(x.id, true) },
    rdIsHl(x) ? el("span", { class: `rd-sw hl-${x.color}` }) : el("span", { class: "rd-sws" }, RD.proj.dimensions.map(d => {
      const ci = d.categories.findIndex(c => c.id === x.codes?.[d.id]);
      return el("span", { class: "rd-sw" + (ci < 0 ? " none" : ""), style: ci < 0 ? "" : `background:${CAT_COLORS[ci % CAT_COLORS.length]}`, title: d.name });
    })),
    el("span", { class: "rd-item-text" }, el("span", { class: "rd-item-codes" }, rdIsHl(x) ? "highlight" : (rdCodesText(x) || "no category yet")), rdExcerpt(x.text, 6),
      x.note ? el("span", { class: "rd-item-note" }, " · " + x.note) : ""))) : [el("p", { class: "hint" }, "None yet.")]));
}

// ------------------------------------------------------------------ changes (saved at once)
async function rdCreate1(dim, ci) {
  const D = RD.doc, P = RD.proj, sel = RD.sel;
  const codes = dim ? { [dim.id]: dim.categories[ci].id } : {};
  try {
    const it = await api(`/api/reading/${P.id}/mark`, { corpus: S.corpus, coder: CD.coder, what: "segment", doc: D.doc, s: D.start + RD.sel.s, e: D.start + RD.sel.e, codes });
    rdData().segments.push(it);
    if (RD.sel === sel) { RD.sel = null; RD.active = it.id; }      // else other words were selected meanwhile
    rdDocList();
    rdRefresh();
  } catch (e) { showError(e.message); }
}
async function rdHighlight(color) {
  const D = RD.doc, P = RD.proj, sel = RD.sel;
  if (!sel) return;
  try {
    const it = await api(`/api/reading/${P.id}/mark`, { corpus: S.corpus, coder: CD.coder, what: "highlight", doc: D.doc, s: D.start + RD.sel.s, e: D.start + RD.sel.e, color });
    rdData().highlights.push(it);
    if (RD.sel === sel) { RD.sel = null; RD.active = it.id; }
    rdRefresh();
  } catch (e) { showError(e.message); }
}
async function rdSetCode(it, dim, ci) {
  const cat = dim.categories[ci].id;
  RD.dim = RD.proj.dimensions.indexOf(dim);
  await rdUpdate(it.id, { codes: { [dim.id]: it.codes?.[dim.id] === cat ? null : cat } });
}
async function rdUpdate(id, body, quiet) {
  const P = RD.proj, d = rdData();
  try {
    const it = await api(`/api/reading/${P.id}/mark/${id}`, { corpus: S.corpus, coder: CD.coder, ...body }, "PUT");
    d.segments = d.segments.filter(x => x.id !== id);
    d.highlights = d.highlights.filter(x => x.id !== id);
    ("color" in it ? d.highlights : d.segments).push(it);
    if (quiet) { rdList(); return; }
    rdDocList();
    rdRefresh();
  } catch (e) { showError(e.message); }
}
async function rdDelete(id) {
  if (!rdItem(id)) return;               // deleted by the previous key
  const P = RD.proj, d = rdData();
  try {
    await api(`/api/reading/${P.id}/mark/${id}${cq()}&coder=${enc(CD.coder)}`, null, "DELETE");
    d.segments = d.segments.filter(x => x.id !== id);
    d.highlights = d.highlights.filter(x => x.id !== id);
    if (RD.active === id) RD.active = null;
    rdDocList();
    rdRefresh();
  } catch (e) { showError(e.message); }
}
async function rdSetDone(done) {
  const P = RD.proj, D = RD.doc, d = rdData();
  try {
    await api(`/api/reading/${P.id}/done`, { corpus: S.corpus, coder: CD.coder, doc: D.doc, done });
    d.done = d.done.filter(x => x !== D.doc);
    if (done) d.done.push(D.doc);
    rdDocList();
    rdInfo();
  } catch (e) { showError(e.message); $("#rd-done").checked = !done; }
}

// ------------------------------------------------------------------ selecting words
function rdClear() { RD.sel = null; RD.active = null; RD.mark = null; rdPaint(); rdBars(); rdPanel(); rdList(); }
function rdActivate(id, scroll) {
  RD.active = id;
  RD.sel = null;
  const it = rdItem(id);
  rdPaint(); rdBars(); rdPanel(); rdList();
  if (scroll && it) RD.spans[it.s - RD.doc.start]?.scrollIntoView({ block: "center" });
}
function rdSelect(s, e) {
  RD.sel = { s: Math.max(0, Math.min(s, e)), e: Math.min(RD.doc.tokens.length, Math.max(s, e)) };
  if (RD.sel.e <= RD.sel.s) RD.sel = null;
  RD.active = null;
  rdPaint(); rdBars(); rdPanel(); rdList();
}
// the token of a point of a DOM range: side "start" takes the next word after a space, "end" the previous one
function rdTokenAt(node, side) {
  const gap = (node.nodeType === 3 ? node.parentElement : node)?.closest?.("i[data-g]");
  if (gap) return +gap.dataset.g + (side === "start" ? 1 : 0);
  const sp = (node.nodeType === 3 ? node.parentElement : node)?.closest?.("span[data-i]");
  if (sp) return +sp.dataset.i;
  let n = node.nodeType === 3 ? node : node;
  for (let k = 0; k < 4 && n; k++) {
    const sib = side === "start" ? n.nextElementSibling || n.nextSibling : n.previousElementSibling || n.previousSibling;
    if (sib?.dataset?.i !== undefined) return +sib.dataset.i;
    n = sib;
  }
  return null;
}
function rdSentence(i) {
  const st = RD.sentStart;
  let lo = 0, hi = st.length - 1;
  while (lo < hi) { const m = (lo + hi + 1) >> 1; if (st[m] <= i) lo = m; else hi = m - 1; }
  return [st[lo], lo + 1 < st.length ? st[lo + 1] : RD.doc.tokens.length];
}
function rdParagraph(i) {
  const p = RD.para[i];
  let s = i, e = i;
  while (s > 0 && RD.para[s - 1] === p) s--;
  while (e < RD.para.length && RD.para[e] === p) e++;
  return [s, e];
}
function rdMouseUp(ev) {
  if (ev.button !== 0) return;
  const sel = window.getSelection();
  const sp = ev.target.closest?.("span[data-i]");
  const i = sp ? +sp.dataset.i : null;
  if (ev.detail >= 2 && i !== null) {            // double-click: the sentence; triple-click: the paragraph
    sel.removeAllRanges();
    const [s, e] = ev.detail === 2 ? rdSentence(i) : rdParagraph(i);
    RD.caret = i;
    rdSelect(s, e);
    return;
  }
  if (sel && !sel.isCollapsed && sel.rangeCount) {
    const r = sel.getRangeAt(0);
    if (!$("#rd-text").contains(r.commonAncestorContainer)) return;
    const s = rdTokenAt(r.startContainer, "start"), e = rdTokenAt(r.endContainer, "end");
    sel.removeAllRanges();
    if (s !== null && e !== null && e >= s) { RD.caret = e; rdSelect(s, e + 1); }
    return;
  }
  if (i === null) return;
  if (ev.shiftKey && RD.caret !== null) { rdSelect(Math.min(RD.caret, i), Math.max(RD.caret, i) + 1); return; }
  RD.caret = i;
  // a click on a coded word opens the shortest passage around it
  const a = RD.doc.start, around = [...rdSegs(), ...rdHls()].filter(x => x.s - a <= i && i < x.e - a).sort((x, y) => (x.e - x.s) - (y.e - y.s));
  if (around.length) rdActivate(around[0].id, false);
  else if (RD.sel || RD.active) rdClear();
}

function rdKeys(ev) {
  if (S.page !== "code" || CD.proj?.kind !== "reading" || $("#rd-main").hidden || $("#rd-read").hidden || !$("#cd-form").hidden) return;
  if (!$("#drawer").hidden || ev.target.closest("input:not([type=checkbox]), select, textarea") || ev.ctrlKey || ev.metaKey) return;
  const P = RD.proj, act = RD.active ? rdItem(RD.active) : null, n = RD.doc?.tokens.length || 0;
  let handled = true;
  if (ev.altKey && (ev.key === "ArrowDown" || ev.key === "ArrowUp")) {
    const k = RD.k + (ev.key === "ArrowDown" ? 1 : -1);
    if (k >= 0 && k < P.documents.length) rdLoadDoc(k);
  } else if (ev.altKey) handled = false;
  else if (ev.key === "Escape") rdClear();
  else if (ev.key === "[" && RD.caret !== null) { RD.mark = RD.caret; RD.sel = null; RD.active = null; rdPaint(); rdPanel(); }
  else if (ev.key === "]" && RD.mark !== null && RD.caret !== null) { const m = RD.mark; RD.mark = null; rdSelect(Math.min(m, RD.caret), Math.max(m, RD.caret) + 1); }
  else if (ev.shiftKey && (ev.key === "ArrowDown" || ev.key === "ArrowUp") && RD.sel) {
    if (ev.key === "ArrowDown" && RD.sel.e < n) rdSelect(RD.sel.s, rdSentence(RD.sel.e)[1]);
    else if (ev.key === "ArrowUp") { const [s0] = rdSentence(RD.sel.e - 1); if (s0 > RD.sel.s) rdSelect(RD.sel.s, s0); }
  } else if ((ev.key === "Tab" || ev.key === "ArrowRight" || ev.key === "ArrowLeft") && (RD.sel || act) && P.dimensions.length) {
    RD.dim = (RD.dim + (ev.key === "ArrowLeft" || (ev.key === "Tab" && ev.shiftKey) ? -1 : 1) + P.dimensions.length) % P.dimensions.length;
    rdPanel();
  } else if (/^[1-9]$/.test(ev.key) && (RD.sel || (act && !rdIsHl(act))) && P.dimensions[RD.dim]) {
    if (+ev.key - 1 >= P.dimensions[RD.dim].categories.length) return;
    rdPick(RD.dim, +ev.key - 1, $$("#rd-edit .rd-dim")[RD.dim]?.querySelectorAll(".rd-cat")[+ev.key - 1]);
  } else if (ev.key === "0" && act && !rdIsHl(act) && P.dimensions[RD.dim]) { const dim = P.dimensions[RD.dim].id; rdQueue(() => rdUpdate(act.id, { codes: { [dim]: null } })); }
  else if ((ev.key === "h" || ev.key === "H") && RD.sel) rdQueue(() => rdHighlight(HL_COLORS[0]));
  else if ((ev.key === "n" || ev.key === "N") && act) $("#rd-edit .rd-note")?.focus();
  else if ((ev.key === "Delete" || ev.key === "Backspace") && act) rdQueue(() => rdDelete(act.id));
  else handled = false;
  if (handled) ev.preventDefault();
}

// ------------------------------------------------------------------ analyses
function rdTab(t) {
  $$("#rd-tabs button").forEach(b => b.classList.toggle("on", b.dataset.t === t));
  $("#rd-read").hidden = t !== "read";
  $("#rd-analyse").hidden = t !== "analyse";
  if (t === "analyse") { rdAnalyseOptions(); rdRunAnalysis(); }
  else if (RD.doc) requestAnimationFrame(rdBars);
}
function rdAnalyseOptions() {
  const P = RD.proj;
  const keep = (sel, opts) => { const prev = sel.value; sel.replaceChildren(...opts); if ([...sel.options].some(o => o.value === prev)) sel.value = prev; };
  keep($("#ra-dim"), P.dimensions.map(d => el("option", { value: d.id }, d.name)));
  keep($("#ra-by"), groupAttrs(40).map(a => el("option", { value: "attr:" + a.name }, a.label)));
  keep($("#ra-coder2"), Object.keys(P.codes).filter(c => c !== CD.coder).map(c => el("option", { value: c }, c)));
  rdAnalyseSync();
}
function rdAnalyseSync() {
  const k = $("#ra-kind").value;
  $("#ra-dim-l").hidden = k !== "groups";
  $("#ra-by-l").hidden = k !== "groups";
  $("#ra-coder2-l").hidden = k !== "agreement";
}
const rdCard = (k, v, title, warn) => $("#ra-stats").append(el("div", { class: "stat" + (warn ? " warn" : ""), title: title || "" }, el("div", { class: "k" }, k), el("div", { class: "v" }, v)));
const rdPct = x => x === null || x === undefined ? "–" : fmtNum(100 * x, 1) + "%";
const rdNum = (x, d = 2) => x === null || x === undefined ? "–" : fmtNum(x, d);
async function rdRunAnalysis() {
  const P = RD.proj, kind = $("#ra-kind").value;
  const body = { corpus: S.corpus, coder: CD.coder, kind };
  if (kind === "groups") Object.assign(body, { dim: $("#ra-dim").value, by: $("#ra-by").value });
  if (kind === "agreement") {
    if (!$("#ra-coder2").value) { showError("Add a second coder first (+ coder)."); return; }
    body.coder2 = $("#ra-coder2").value;
  }
  showError("");
  $("#ra-stats").replaceChildren(); $("#ra-out").replaceChildren(); $("#ra-notes").replaceChildren();
  let r;
  try { r = await api(`/api/coding/${P.id}/analysis`, body); } catch (e) { showError(e.message); return; }
  const basis = b => b === "done" ? "the documents marked as read" : "every document of the project (none is marked as read yet)";
  if (kind === "summary") {
    rdCard("Documents counted", fmtInt(r.n_docs), `The analyses count ${basis(r.basis)}`, r.basis !== "done");
    rdCard("Passages", fmtInt(r.n_segments));
    rdCard("Words read", fmtInt(r.words), "Words (tokens without punctuation) of the documents counted: the base of the rates");
    if (r.highlights) rdCard("Highlights", fmtInt(r.highlights), "Reminders, not counted in the analyses");
    $("#ra-out").replaceChildren(...r.dims.map(d => el("div", { class: "card table-card ca-block" }, el("h3", { class: "rd-h3" }, d.name),
      el("table", { class: "data" }, el("thead", {}, el("tr", {}, ...["Category", "Passages", "% of passages", "Per 1,000 words", "Documents", "Tokens covered", "% of the text"].map((h, i) => el("th", { class: i ? "num" : "" }, h)))),
        el("tbody", {}, ...d.categories.map((c, ci) => el("tr", {}, el("td", {}, el("span", { class: "rd-sw", style: `background:${CAT_COLORS[ci % CAT_COLORS.length]}` }), el("b", {}, c.name)),
          el("td", { class: "num" }, fmtInt(c.n)), el("td", { class: "num" }, rdPct(c.share)), el("td", { class: "num" }, rdNum(c.per_1000)),
          el("td", { class: "num" }, fmtInt(c.docs)), el("td", { class: "num" }, fmtInt(c.tokens)), el("td", { class: "num" }, rdPct(c.coverage)))),
          d.uncoded ? el("tr", { class: "zero" }, el("td", {}, "no category on this dimension"), el("td", { class: "num" }, fmtInt(d.uncoded)), el("td", { colspan: 5 }, "")) : "")))));
    $("#ra-notes").replaceChildren(el("p", {}, `Counts over ${basis(r.basis)}. Rates are passages per 1,000 words of those documents; “tokens covered” counts each token once even when passages of the category overlap. Passages are chosen by the reader, not drawn at random: these figures describe the documents read, with no sampling error to estimate, so no confidence interval is given.`));
  } else if (kind === "groups") {
    rdCard("Documents counted", fmtInt(r.n_docs), `Counted: ${basis(r.basis)}`, r.basis !== "done");
    const G = r.groups;
    const head = el("tr", {}, el("th", {}, attrLabel(r.attr)), el("th", { class: "num" }, "Documents"), el("th", { class: "num" }, "Words"),
      ...r.categories.map(c => el("th", { class: "num", title: "Passages per 1,000 words, all the group's documents pooled; below: mean and median of the documents' rates" }, c)));
    const rows = G.map(g => el("tr", {}, el("td", {}, el("b", {}, g.label)), el("td", { class: "num" }, fmtInt(g.docs)), el("td", { class: "num" }, fmtInt(g.words)),
      ...g.categories.map(c => el("td", { class: "num", title: `${fmtInt(c.n)} passages` }, rdNum(c.per_1000), el("div", { class: "hint" }, c.desc ? `mean ${rdNum(c.desc.mean)} · median ${rdNum(c.desc.median)}` : "")))));
    const test = el("tr", { class: "grp-row" }, el("td", { colspan: 3 }, "Kruskal-Wallis on the documents' rates"),
      ...r.tests.map(t => el("td", { class: "num" }, t ? `H = ${fmtNum(t.h, 2)} · p = ${fmtP(t.p)} · Bonf. ${fmtP(t.p_adj ?? t.p)} · ε² = ${fmtNum(t.epsilon2, 3)}` : "–")));
    $("#ra-out").replaceChildren(el("div", { class: "card table-card" }, el("table", { class: "data" }, el("thead", {}, head), el("tbody", {}, ...rows, test))));
    $("#ra-notes").replaceChildren(el("p", {}, `Each document is one observation: its rate is its number of passages of the category per 1,000 words. The Kruskal-Wallis test (Kruskal & Wallis 1952) compares the groups on these rates, one test per category, with a Bonferroni correction over the ${r.categories.length} categories; ε² is its effect size (Tomczak & Tomczak 2014). The pooled rate is given for reading, not tested: it weighs long documents more.`));
  } else {
    rdCard("Documents read by both", fmtInt(r.n_docs));
    rdCard("Tokens compared", fmtInt(r.tokens));
    $("#ra-out").replaceChildren(...r.dims.map(d => el("div", { class: "card table-card ca-block" }, el("h3", { class: "rd-h3" }, d.name),
      el("table", { class: "data" }, el("thead", {}, el("tr", {}, ...["Category", "Krippendorff's α", `Tokens (${r.coder})`, `Tokens (${r.coder2})`, "Both", "Jaccard", "Same decision"].map((h, i) => el("th", { class: i ? "num" : "" }, h)))),
        el("tbody", {}, ...d.categories.map(c => el("tr", {}, el("td", {}, el("b", {}, c.name)), el("td", { class: "num" }, el("b", {}, rdNum(c.alpha, 3))),
          el("td", { class: "num" }, fmtInt(c.tokens_a)), el("td", { class: "num" }, fmtInt(c.tokens_b)), el("td", { class: "num" }, fmtInt(c.both)),
          el("td", { class: "num" }, rdNum(c.jaccard, 3)), el("td", { class: "num" }, rdPct(c.agreement)))))))));
    $("#ra-notes").replaceChildren(el("p", {}, "Agreement on where each category applies, token by token, over the documents both coders marked as read. For each category, every token is “in” (inside at least one passage of the category) or “out” for each coder; Krippendorff's α for nominal data (Krippendorff 2004) is computed on these binary values (undefined when neither coder used the category). Jaccard: tokens marked by both / tokens marked by either. Tokens are not independent, so no interval is given. This token-level α is not the segment-based unitizing α of Krippendorff (1995), which does not allow a coder's passages to overlap."));
  }
}

// ------------------------------------------------------------------ wiring
(function initReading() {
  if (!$("#rd-main")) return;
  $("#rd-mode").addEventListener("change", rdModeSync);
  $("#rd-text").addEventListener("mouseup", rdMouseUp);
  $("#rd-text").addEventListener("mousedown", e => { if (e.shiftKey || e.detail >= 2) e.preventDefault(); });   // no native word selection
  const find = $("#rd-find");
  find.addEventListener("input", () => { if (RD.proj) rdDocList(); });
  find.addEventListener("keydown", e => {
    if (e.key === "Escape") { find.value = ""; rdDocList(); }
    else if (e.key === "Enter") {
      e.preventDefault();
      const k = [...(rdFound() || [])][0];
      if (k !== undefined) rdLoadDoc(k);
    }
  });
  $("#rd-prev").addEventListener("click", () => rdLoadDoc(RD.k - 1));
  $("#rd-next").addEventListener("click", () => rdLoadDoc(RD.k + 1));
  $("#rd-done").addEventListener("change", e => { const done = e.target.checked; rdQueue(() => rdSetDone(done)); });
  $$("#rd-tabs button").forEach(b => b.addEventListener("click", () => rdTab(b.dataset.t)));
  $("#ra-kind").addEventListener("change", () => { rdAnalyseSync(); rdRunAnalysis(); });
  $("#ra-run").addEventListener("click", rdRunAnalysis);
  document.addEventListener("keydown", rdKeys);
  if (RD_RO) RD_RO.observe($("#rd-text"));
})();
