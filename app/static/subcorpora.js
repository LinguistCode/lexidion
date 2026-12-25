// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// Subcorpora page: list of subcorpora and the editor (text types, documents ticked one by one,
// documents of a concordance). Definitions and their semantics: app/subcorpora.py.
// Loaded before app.js: these functions use app.js's globals ($, el, api, S…) only when called.

const SC = {
  editing: null,          // id of the subcorpus being edited (null: a new one)
  mode: "text_types",     // text_types | documents
  sel: {},                // text types: attribute -> Set of ticked values
  values: {},             // attribute -> [{value, docs, tokens}] (corpus SC.valuesFor)
  valuesFor: null,
  docs: null, docsFor: null,  // documents table of the corpus
  ticked: new Set(),      // documents mode: ticked document positions
  shown: 300,
  seq: 0, timer: null,
  status: null,           // message kept under the editor after a save
  kept: [],               // conditions of the definition that no field can show (see scKept)
  saving: false,          // a save is under way
  dirty: false,           // the definition was changed since the editor opened
};
const SC_PAGE = 300;           // documents listed at once (Show more adds as many)
const SC_FILTER_AT = 12;       // a filter box above value lists longer than this

function subcChanged() {
  // results computed on a subcorpus whose definition changed (or with other metadata settings) must
  // be computed again: S.defs is part of the key of every result
  S.defs++;
}
function setSubc(v) {
  for (const id of ["#subc", "#subc-form"]) $(id).value = v;
  store.set("subc." + S.corpus, v);
  if (S.page === "subc" && S.info) renderSubcTable();
}
function refreshSubcLists() {
  const scs = S.info.subcorpora || [];
  if ($("#cmp-by")) buildCmpOptions();
  if ($("#cg-by")) buildCgOptions();
  if ($("#dv-by")) buildDvOptions();
  if ($("#cor-by")) caOptions();
  if ($("#mx-subcs")) subcTicks($("#mx-subcs"));
  for (const id of ["#subc", "#subc-form", "#kw-focus", "#kw-refsub", "#mx-subc", "#ex-subc"]) {
    const s = $(id);
    if (!s) continue;                 // the export cards of Corpus info are made after the lists
    const cur = s.value;
    s.replaceChildren(el("option", { value: "" }, "Whole corpus"), ...scs.map(sc => el("option", { value: sc.id }, sc.name)));
    if ([...s.options].some(o => o.value === cur)) s.value = cur;
  }
  renderSubcTable();
}
function subcUpdated(list) {
  S.info.subcorpora = list;
  subcChanged();
  refreshSubcLists();
}

// ------------------------------------------------------------------ table of subcorpora
const pctOf = (x, total) => total ? `${(100 * x / total).toLocaleString(NUM.locale, { maximumFractionDigits: 1 })}%` : "–";
function renderSubcTable() {
  const scs = S.info?.subcorpora || [];
  const cur = $("#subc").value;
  const ex = S.info?.excluded || { tokens: 0 };
  const total = (S.info?.tokens || 0) - ex.tokens;
  $("#sc-count").textContent = scs.length ? `${scs.length} subcorpus${scs.length > 1 ? "es" : ""}`.replace("subcorpuses", "subcorpora") : "";
  const act = (label, title, fn, cls = "") => el("button", { type: "button", class: "btn small " + cls, title, onclick: ev => { ev.stopPropagation(); fn(ev); } }, label);
  renderTable("sc-table", [
    { key: "name", label: "Name", link: r => scOpen(r), cls: "sc-name", csv: r => r.name, fmt: r => el("div", {},
        el("span", { class: "sc-n" }, r.name),
        r.id === cur ? el("span", { class: "chip sc-inuse", title: "Selected in the top bar" }, "in use")
          : el("button", { type: "button", class: "btn small sc-use", title: "Select it in the top bar: searches and analyses use it",
              onclick: ev => { ev.stopPropagation(); setSubc(r.id); } }, "Use"),
        el("div", { class: "sc-def" }, r.description,
          r.missing_docs ? el("span", { class: "bad" }, ` · ${fmtInt(r.missing_docs)} no longer in the corpus`) : "",
          r.excluded_docs ? ` · ${fmtInt(r.excluded_docs)} excluded` : "")) },
    { key: "docs", label: "Docs", num: true, fmt: r => fmtInt(r.docs), title: "Documents" },
    { key: "tokens", label: "Tokens", num: true, title: "Tokens of the subcorpus, and their share of the corpus",
      fmt: r => el("div", {}, fmtInt(r.tokens), el("div", { class: "sc-def" }, pctOf(r.tokens, total))) },
  ], scs.slice(), { empty: (S.info?.problems || []).find(p => p.startsWith("subcorpora.json")) || "No subcorpora yet: create one with the editor." });
}
// ------------------------------------------------------------------ editor
async function scValues() {
  if (SC.valuesFor === S.corpus) return;
  const gen = S.gen, values = {};
  const attrs = docAttrs().filter(a => a.values || a.type === "category" || a.type === "text");
  await Promise.all(attrs.filter(a => a.values).map(async a => {
    try { values[a.name] = (await api("/api/doc-values", { attr: a.name, limit: 5000 }, undefined, { quiet: true })).values; }
    catch { values[a.name] = []; }
  }));
  if (gen !== S.gen) return;
  SC.values = values;
  SC.valuesFor = S.corpus;
}
async function scDocs() {
  if (SC.docsFor === S.corpus && SC.docs) return SC.docs;
  const gen = S.gen, r = await api("/api/documents");
  if (gen !== S.gen) return null;                  // the documents of the corpus left
  SC.docs = r.documents.map(d => ({ ...d, hay: [d.meta.file, ...Object.values(d.meta)].join("\u0001").toLowerCase() }));
  SC.docsFor = S.corpus;
  return SC.docs;
}
// after (re)loading the corpus's info: documents, values or exclusions may have changed
function scReset() {
  SC.valuesFor = null; SC.docsFor = null; SC.docs = null;
  if (S.info) scOpen(null);
}
// Open the editor: sc = a saved subcorpus (edit, or copy with opts.copy) or null (new);
// opts.mode / opts.ids / opts.name / opts.note: a new list of documents (from a concordance).
async function buildSubcForm(sc, opts = {}) { return scOpen(sc, opts); }
async function scOpen(sc, opts = {}) {
  if (!S.info) return;
  const copy = !!opts.copy, live = latest("scOpen");
  $("#sc-save").disabled = $("#sc-save-new").disabled = true;      // until the definition is shown
  SC.editing = sc && !copy ? sc.id : null;
  SC.sel = {};
  SC.ticked = new Set(opts.ids || []);
  SC.shown = SC_PAGE;
  SC.mode = opts.mode || (sc ? (sc.kind || (sc.docs ? "documents" : "text_types")) : "text_types");
  if (!opts.keepStatus) { SC.status = null; $("#sc-size .sc-status")?.remove(); }   // not left over while the editor loads
  SC.dirty = !!opts.ids || copy;
  $("#sc-form-title").textContent = SC.editing ? `Edit “${sc.name}”` : copy ? `Copy of “${sc.name}”` : "New subcorpus";
  $("#sc-name").value = opts.name ?? (sc ? (copy ? `${sc.name} (copy)` : sc.name) : "");
  $("#sc-save").textContent = SC.editing ? "Save changes" : "Create subcorpus";
  $("#sc-save-new").hidden = !SC.editing;
  $("#sc-delete").hidden = !SC.editing;
  const note = $("#sc-from-note");
  note.hidden = !opts.note; note.textContent = opts.note || "";
  $("#sc-doc-q").value = ""; $("#sc-doc-show").value = opts.ids ? "on" : "all";
  if (sc && SC.mode === "text_types") for (const [k, v] of Object.entries(sc.filters || {})) SC.sel[k] = new Set(v.map(String));
  await scValues();
  if (!live()) return;                             // another subcorpus was opened meanwhile
  scBuildFields(sc && SC.mode === "text_types" ? sc : null);
  if (sc && SC.mode === "documents" && !opts.ids) {
    try {
      const r = await api("/api/subcorpora/preview", { id: sc.id, with_ids: true });
      if (!live()) return;
      SC.ticked = new Set(r.doc_ids);
    } catch (e) { if (!live()) return; showError(e.message); }
  }
  scSetMode(SC.mode);
  $("#sc-save").disabled = $("#sc-save-new").disabled = SC.saving;
}
function scSetMode(m) {
  SC.mode = m;
  $$("#sc-mode button").forEach(b => { const on = b.dataset.m === m; b.classList.toggle("on", on); b.setAttribute("aria-selected", on ? "true" : "false"); });
  $("#sc-tt").hidden = m !== "text_types";
  $("#sc-docs").hidden = m !== "documents";
  if (m === "documents") scDocs().then(scRenderDocs).catch(e => showError(e.message));
  scPreview(false);
}

// the bounds of a subcorpus on a number or date attribute, whichever type it had when they were saved
// (a year is a number and a date)
function scBounds(sc, a) {
  const fits = p => p && (a.type === "date" || p.every(x => x === null || x === "" || Number.isFinite(+x)));
  const d = sc?.dates?.[a.name], r = sc?.ranges?.[a.name];
  return (a.type === "date" ? [d, r] : [r, d]).find(fits) || [];
}
// Conditions that the fields cannot show (the attribute has another type now, or is gone): they stay
// in the definition, listed above the fields, until they are removed.
function scKept(sc) {
  SC.kept = [];
  for (const kind of ["filters", "ranges", "dates"]) for (const [name, v] of Object.entries(sc?.[kind] || {})) {
    const a = attrOf(name);
    if (!a || (kind !== "filters" && (!["number", "date"].includes(a.type) || scBounds(sc, a) !== v))) SC.kept.push({ kind, name, v });
  }
  const box = $("#sc-fields");
  const draw = () => {
    $("#sc-kept")?.remove();
    if (SC.kept.length) box.prepend(el("div", { class: "field", id: "sc-kept" }, el("div", { class: "name" }, "Other conditions"),
      el("div", { class: "vchips" }, SC.kept.map(k => el("span", { class: "chip" }, `${attrLabel(k.name)}: ` + (k.kind === "filters" ? k.v.map(scValueLabel).join(", ") : `from ${k.v[0] ?? "…"} to ${k.v[1] ?? "…"}`),
        el("button", { type: "button", title: "Remove this condition", onclick: () => { SC.kept = SC.kept.filter(x => x !== k); draw(); scPreview(); } }, "×")))),
      el("span", { class: "hint" }, "Set when the attribute had another type; still applied.")));
  };
  draw();
}

// one field per document attribute
function scBuildFields(sc) {
  const box = $("#sc-fields");
  box.replaceChildren();
  scKept(sc);
  for (const a of docAttrs()) {
    const f = el("div", { class: "field", "data-attr": a.name, "data-type": a.type }, el("div", { class: "name" }, a.label,
      el("span", { class: "sc-type" }, a.type === "date" ? ` · date${a.precision && a.precision !== "year" ? " (to the " + a.precision + ")" : ""}` : a.type === "number" ? " · number" : "")));
    const ranged = a.type === "number" || a.type === "date";
    if (ranged) {
      const r = scBounds(sc, a);
      const vals = a.values || [];
      const attrs = a.type === "number" ? { type: "number", step: "any" } : { type: "text", inputmode: "numeric", pattern: "\\d{4}(-\\d{2}(-\\d{2})?)?", spellcheck: "false" };
      f.append(el("div", { class: "row-inline sc-range" },
        el("label", {}, "from ", el("input", { ...attrs, class: "lo", value: r[0] ?? "", placeholder: vals[0] ?? (a.type === "date" ? "YYYY-MM-DD" : ""), "aria-label": `${a.label} from` })),
        el("label", {}, "to ", el("input", { ...attrs, class: "hi", value: r[1] ?? "", placeholder: vals.at(-1) ?? (a.type === "date" ? "YYYY-MM-DD" : ""), "aria-label": `${a.label} to` })),
        el("span", { class: "hint" }, a.type === "date" ? "YYYY, YYYY-MM or YYYY-MM-DD; both ends included" : "both ends included")));
      if (a.values) {
        const d = el("details", { class: "sc-pick" }, el("summary", {}, "or tick values"));
        if (SC.sel[a.name]?.size) d.open = true;
        d.append(scChips(a));
        f.append(d);
      }
    } else if (a.values) {
      f.append(scChips(a));
    } else {
      f.append(scSearchValues(a));
    }
    if (a.n_missing && !a.values) f.append(el("div", { class: "hint" }, `${fmtInt(a.n_missing)} documents have no value`));
    box.append(f);
  }
  for (const i of $$("#sc-fields input.lo, #sc-fields input.hi")) i.addEventListener("input", scPreview);
}
const scValueLabel = v => v === "" ? "(no value)" : String(v);
function scChip(a, v, n) {
  const sel = SC.sel[a.name] || (SC.sel[a.name] = new Set());
  const inp = el("input", { type: "checkbox", value: v, checked: sel.has(String(v)) });
  inp.addEventListener("change", () => { inp.checked ? sel.add(String(v)) : sel.delete(String(v)); scPreview(); });
  return el("label", { title: n ? `${fmtInt(n.docs)} documents, ${fmtInt(n.tokens)} tokens` : "" }, inp, scValueLabel(v),
    n ? el("span", { class: "n" }, fmtInt(n.docs)) : "");
}
// ticked values of a listed attribute (category, or values of a number/date attribute)
function scChips(a) {
  const counts = new Map((SC.values[a.name] || []).map(x => [x.value, x]));
  const vals = [...a.values.map(String), ...(counts.has("") ? [""] : [])];
  const chips = el("div", { class: "vchips sc-chips" }, vals.map(v => scChip(a, v, counts.get(v))));
  if (vals.length <= SC_FILTER_AT) return chips;
  const q = el("input", { type: "search", class: "sc-vq", placeholder: `Filter the ${fmtInt(vals.length)} values`, "aria-label": `Filter the values of ${a.label}`, autocomplete: "off" });
  const shown = () => [...chips.children].filter(l => !l.hidden);
  q.addEventListener("input", () => {
    const t = q.value.trim().toLowerCase();
    for (const l of chips.children) l.hidden = !!t && !l.textContent.toLowerCase().includes(t);
  });
  const set = on => () => { for (const l of shown()) { const i = l.querySelector("input"); if (i.checked !== on) { i.checked = on; i.dispatchEvent(new Event("change")); } } };
  return el("div", {}, el("div", { class: "row-inline sc-vtools" }, q,
    el("button", { type: "button", class: "btn small", onclick: set(true) }, "Tick shown"),
    el("button", { type: "button", class: "btn small", onclick: set(false) }, "Untick shown")), chips);
}
// attributes with too many values to list (titles, identifiers): search, then tick
function scSearchValues(a) {
  const sel = SC.sel[a.name] || (SC.sel[a.name] = new Set());
  const picked = el("div", { class: "vchips sc-picked" });
  const found = el("div", { class: "vchips sc-found" });
  const info = el("span", { class: "hint" });
  const drawPicked = () => picked.replaceChildren(...[...sel].map(v => el("label", { class: "on", title: "Click to remove" },
    el("input", { type: "checkbox", checked: true, onchange: () => { sel.delete(v); drawPicked(); search(); scPreview(); } }), scValueLabel(v))));
  let t = null, seq = 0;
  const q = el("input", { type: "search", placeholder: `Search the ${fmtInt(a.n_values)} values`, "aria-label": `Search the values of ${a.label}`, autocomplete: "off" });
  const search = () => {
    clearTimeout(t);
    const my = ++seq;
    if (!q.value.trim()) { found.replaceChildren(); info.textContent = ""; return; }
    t = setTimeout(async () => {
      try {
        const r = await api("/api/doc-values", { attr: a.name, q: q.value.trim(), limit: 60 }, undefined, { quiet: true });
        if (my !== seq) return;
        found.replaceChildren(...r.values.filter(x => !sel.has(x.value)).map(x => {
          const inp = el("input", { type: "checkbox", value: x.value });
          inp.addEventListener("change", () => { sel.add(x.value); drawPicked(); search(); scPreview(); });
          return el("label", { title: `${fmtInt(x.docs)} documents, ${fmtInt(x.tokens)} tokens` }, inp, scValueLabel(x.value), el("span", { class: "n" }, fmtInt(x.docs)));
        }));
        info.textContent = r.n_matching > r.values.length ? `first ${r.values.length} of ${fmtInt(r.n_matching)} matching values` : `${fmtInt(r.n_matching)} matching value${r.n_matching === 1 ? "" : "s"}`;
      } catch (e) { info.textContent = e.message; }
    }, 200);
  };
  q.addEventListener("input", search);
  drawPicked();
  return el("div", {}, picked, el("div", { class: "row-inline sc-vtools" }, q, info), found);
}

// the definition in the editor, as sent to the server
function scTextTypes() {
  const filters = {}, ranges = {}, dates = {};
  for (const f of $$("#sc-fields .field")) {
    const name = f.dataset.attr, type = f.dataset.type;
    const sel = SC.sel[name];
    if (sel && sel.size) filters[name] = [...sel];
    const lo = f.querySelector(".lo")?.value.trim() ?? "", hi = f.querySelector(".hi")?.value.trim() ?? "";
    if (lo === "" && hi === "") continue;
    if (type === "number") ranges[name] = [lo === "" ? null : +lo, hi === "" ? null : +hi];
    else dates[name] = [lo || null, hi || null];
  }
  const out = { filters, ranges, dates };
  for (const k of SC.kept) if (!(k.name in out[k.kind])) out[k.kind][k.name] = k.v;
  return out;
}
const scEmptyTT = d => !Object.keys(d.filters).length && !Object.keys(d.ranges).length && !Object.keys(d.dates).length;
function scDefinition() {
  return SC.mode === "documents" ? { documents: [...SC.ticked].sort((a, b) => a - b) } : scTextTypes();
}

// live size of the selection
function scSizeLine(r) {
  const parts = [el("b", {}, `${fmtInt(r.docs)} document${r.docs === 1 ? "" : "s"}`), " · ", el("b", {}, fmtInt(r.tokens)), " tokens",
    ` · ${pctOf(r.tokens, r.corpus.tokens)} of the corpus`];
  if (r.excluded_docs) parts.push(el("span", { class: "hint" }, ` · ${fmtInt(r.excluded_docs)} excluded on the Duplicates page, left out`));
  if (r.missing_docs) parts.push(el("span", { class: "hint bad" }, ` · ${fmtInt(r.missing_docs)} no longer in the corpus`));
  return parts;
}
function scPreview(ev) {
  if (ev !== false) SC.dirty = true;
  clearTimeout(SC.timer);
  const box = $("#sc-size");
  const my = ++SC.seq;
  const status = SC.status ? [el("div", { class: "sc-status" }, ...SC.status)] : [];
  const def = scDefinition();
  if (SC.mode === "documents" && !def.documents.length) { box.replaceChildren(...status, el("span", { class: "hint" }, "Tick the documents of the subcorpus.")); return; }
  if (SC.mode === "text_types" && scEmptyTT(def)) { box.replaceChildren(...status, el("span", { class: "hint" }, "Tick values or give a range: the size of the selection appears here.")); return; }
  SC.timer = setTimeout(async () => {
    try {
      const r = await api("/api/subcorpora/preview", def, undefined, { quiet: true });
      if (my !== SC.seq) return;
      box.replaceChildren(...status, el("div", { class: r.docs ? "" : "hint bad" }, "Selection: ", ...scSizeLine(r)));
    } catch (e) { if (my === SC.seq) box.replaceChildren(...status, el("div", { class: "hint bad" }, e.message)); }
  }, 200);
}

async function scSave(asNew) {
  const name = $("#sc-name").value.trim();
  if (!name) { showError("Give the subcorpus a name."); $("#sc-name").focus(); return; }
  if (SC.saving || $("#sc-save").disabled) return;   // a double click would create it twice
  const id = asNew ? null : SC.editing, gen = S.gen;
  SC.saving = true;
  $("#sc-save").disabled = $("#sc-save-new").disabled = true;
  try {
    // an unchanged definition is kept as saved (a list keeps documents missing after a rebuild)
    const res = id && !SC.dirty ? { ...(await api(`/api/subcorpora/${id}/rename`, { name })), id }
      : await api("/api/subcorpora", { id, name, ...scDefinition() });
    if (gen !== S.gen) return;                       // saved, but another corpus is open now
    showError("");
    subcUpdated(res.subcorpora);
    const sc = res.subcorpora.find(s => s.id === res.id);
    SC.status = [el("b", {}, `“${sc.name}” ${id ? "saved" : "created"}`), ": ", ...scSizeLine({ ...sc, corpus: { tokens: (S.info.tokens - (S.info.excluded?.tokens || 0)) } }), " ",
      $("#subc").value === sc.id ? el("span", { class: "chip" }, "in use") : el("button", { type: "button", class: "btn small primary", onclick: () => { setSubc(sc.id); SC.status = SC.status.slice(0, -1); scPreview(false); } }, "Use it now")];
    SC.saving = false;
    await scOpen(null, { keepStatus: true });
  } catch (e) {
    if (gen === S.gen) { showError(e.message); $("#sc-save").disabled = $("#sc-save-new").disabled = false; }
  } finally { SC.saving = false; }
}

// ------------------------------------------------------------------ documents mode
function scFilteredDocs() {
  const q = $("#sc-doc-q").value.trim().toLowerCase();
  const show = $("#sc-doc-show").value;
  const words = q ? q.split(/\s+/) : [];
  return (SC.docs || []).filter(d => (!words.length || words.every(w => d.hay.includes(w)))
    && (show === "all" || (show === "on") === SC.ticked.has(d.i)));
}
function scRenderDocs() {
  const list = $("#sc-doc-list");
  if (!SC.docs) return;
  const rows = scFilteredDocs();
  const keys = kwicKeys(null).slice(0, 2);
  const tickable = rows.filter(d => !d.excluded);
  $("#sc-doc-shown").textContent = `${fmtInt(rows.length)} of ${fmtInt(SC.docs.length)} documents shown · ${fmtInt(SC.ticked.size)} ticked`;
  $("#sc-doc-all").disabled = !tickable.length; $("#sc-doc-none").disabled = !tickable.length;
  const body = el("tbody");
  for (const d of rows.slice(0, SC.shown)) {
    const inp = el("input", { type: "checkbox", checked: SC.ticked.has(d.i), disabled: d.excluded, "aria-label": `Tick ${d.meta.file}` });
    inp.addEventListener("change", () => { inp.checked ? SC.ticked.add(d.i) : SC.ticked.delete(d.i); scDocsCount(); scPreview(); });
    body.append(el("tr", { class: d.excluded ? "sc-excl" : "", onclick: e => { if (e.target !== inp && !d.excluded) { inp.checked = !inp.checked; inp.dispatchEvent(new Event("change")); } } },
      el("td", { class: "sc-tick" }, inp),
      el("td", { class: "sc-file", title: d.meta.file }, d.meta.file, d.excluded ? el("span", { class: "chip sc-exclchip", title: "Excluded on the Duplicates page" }, "excluded") : ""),
      ...keys.map(k => el("td", {}, d.meta[k] ?? "")),
      el("td", { class: "num" }, fmtInt(d.tokens))));
  }
  if (!rows.length) body.append(el("tr", {}, el("td", { colspan: keys.length + 3, class: "empty" }, "No document matches.")));
  list.replaceChildren(el("table", { class: "data sc-doc-table" },
    el("thead", {}, el("tr", {}, el("th", {}, ""), el("th", {}, "Document"), ...keys.map(k => el("th", {}, attrLabel(k))), el("th", { class: "num" }, "Tokens"))), body));
  const more = $("#sc-doc-more");
  more.hidden = rows.length <= SC.shown;
  more.textContent = `Show more (${fmtInt(rows.length - SC.shown)} not shown)`;
}
function scDocsCount() {
  const rows = scFilteredDocs();
  $("#sc-doc-shown").textContent = `${fmtInt(rows.length)} of ${fmtInt(SC.docs.length)} documents shown · ${fmtInt(SC.ticked.size)} ticked`;
}

// ------------------------------------------------------------------ from a concordance
async function subcFromConcordance() {
  if (!S.kwic) return;
  try {
    const body = S.kwic.body, gen = S.gen;
    const r = await api("/api/subcorpora/from-concordance", body);
    if (gen !== S.gen) return;
    if (!r.doc_ids.length) { showError("The concordance has no lines."); return; }
    const inSub = body.subcorpus ? ` in ${(S.info.subcorpora.find(s => s.id === body.subcorpus) || {}).name || "the subcorpus"}` : "";
    const how = [body.filter ? "after the filter" : "", r.sample ? "of the sample" : ""].filter(Boolean).join(", ");
    setPage("subc");
    await scOpen(null, { mode: "documents", ids: r.doc_ids, name: `With “${body.query.slice(0, 60)}”`,
      note: `The ${fmtInt(r.doc_ids.length)} documents containing the ${fmtInt(r.lines)} lines${how ? " " + how : ""} of the concordance of ${r.cql}${inSub}. Untick some or add others, then create the subcorpus.` });
  } catch (e) { showError(e.message); }
}

// ------------------------------------------------------------------ events (called by app.js's init)
function subcBind() {
  $("#sc-save").addEventListener("click", () => scSave(false));
  $("#sc-save-new").addEventListener("click", () => scSave(true));
  $("#sc-reset").addEventListener("click", () => scOpen(null));
  $("#sc-delete").addEventListener("click", async () => {
    const sc = (S.info.subcorpora || []).find(s => s.id === SC.editing);
    if (!sc || !confirm(`Delete subcorpus “${sc.name}”? Only its definition is deleted, not the documents.`)) return;
    try {
      const gen = S.gen, res = await api("/api/subcorpora/" + sc.id, null, "DELETE");
      if (gen !== S.gen) return;
      if ($("#subc").value === sc.id) setSubc("");
      subcUpdated(res.subcorpora);
      SC.status = [el("b", {}, `“${sc.name}” deleted.`)];
      await scOpen(null, { keepStatus: true });
    } catch (e) { showError(e.message); }
  });
  $("#sc-new").addEventListener("click", () => { scOpen(null); $("#sc-name").focus(); });
  $("#subc-add").addEventListener("click", ev => { ev.preventDefault(); ev.stopPropagation(); setPage("subc"); scOpen(null).then(() => $("#sc-name").focus()); });
  $$("#sc-mode button").forEach(b => b.addEventListener("click", () => { if (SC.mode !== b.dataset.m) { scSetMode(b.dataset.m); SC.dirty = true; } }));
  $("#sc-split").addEventListener("click", async () => {
    try {
      const gen = S.gen, r = await api("/api/subcorpora/split", { attr: $("#sc-split-attr").value });
      if (gen !== S.gen) return;
      subcUpdated(r.subcorpora);
      showError(r.skipped.length ? `Not created: ${r.skipped.map(x => `${x.value} (${x.reason})`).join("; ")}` : "");
    } catch (e) { showError(e.message); }
  });
  let t = null;
  $("#sc-doc-q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { SC.shown = SC_PAGE; scRenderDocs(); }, 150); });
  $("#sc-doc-show").addEventListener("change", () => { SC.shown = SC_PAGE; scRenderDocs(); });
  $("#sc-doc-more").addEventListener("click", () => { SC.shown += SC_PAGE; scRenderDocs(); });
  const tickAll = on => () => { for (const d of scFilteredDocs()) if (!d.excluded) on ? SC.ticked.add(d.i) : SC.ticked.delete(d.i); scRenderDocs(); scPreview(); };
  $("#sc-doc-all").addEventListener("click", tickAll(true));
  $("#sc-doc-none").addEventListener("click", tickAll(false));
  $("#sc-doc-tt").addEventListener("click", async () => {
    const def = scTextTypes();
    if (scEmptyTT(def)) { showError("Select text types in the Text types tab first."); return; }
    try {
      const live = latest("scTick"), r = await api("/api/subcorpora/preview", { ...def, with_ids: true });
      if (!live()) return;
      for (const i of r.doc_ids) SC.ticked.add(i);
      showError(""); scRenderDocs(); scPreview();
    } catch (e) { showError(e.message); }
  });
  $("#sc-name").addEventListener("keydown", e => { if (e.key === "Enter") scSave(false); });
  $("[data-act=subc]").addEventListener("click", subcFromConcordance);
}
