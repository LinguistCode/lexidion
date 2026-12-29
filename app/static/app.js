// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false) e.append(k instanceof Node ? k : document.createTextNode(k));
  return e;
};

// ------------------------------------------------------------------ icons (inline, no external font)
const P = d => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
const ICONS = {
  menu: P('<path d="M4 6h16M4 12h16M4 18h16"/>'),
  kwic: P('<path d="M4 6h16M8 10h8M4 14h16M8 18h8"/>'),
  db: P('<ellipse cx="12" cy="5.5" rx="7" ry="2.5"/><path d="M5 5.5v13c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5v-13M5 12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5"/>'),
  dash: P('<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>'),
  freq: P('<path d="M4 20h16"/><rect x="6" y="11" width="3" height="7" rx=".5"/><rect x="11" y="6" width="3" height="12" rx=".5"/><rect x="16" y="13" width="3" height="5" rx=".5"/>'),
  coll: P('<circle cx="12" cy="12" r="3"/><circle cx="5" cy="5" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="18" cy="19" r="2"/><circle cx="5" cy="18" r="2"/><path d="M6.5 6.5l3.3 3.3M17.6 7.3l-3.4 3M16.6 17.6l-2.5-3.4M6.5 16.6l3.3-2.9"/>'),
  key: P('<circle cx="8" cy="15" r="4"/><path d="M11 12l8-8M16 7l2 2M14 9l2 2"/>'),
  subc: P('<path d="M12 4l8 4-8 4-8-4 8-4z"/><path d="M4 12l8 4 8-4M4 16l8 4 8-4"/>'),
  info: P('<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>'),
  help: P('<circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.6M12 16.8v.4"/>'),
  gear: P('<circle cx="12" cy="12" r="3"/><path d="M19.4 13.5a7.6 7.6 0 0 0 0-3l2-1.6-2-3.4-2.4 1a7.5 7.5 0 0 0-2.6-1.5L14 2.5h-4l-.4 2.5A7.5 7.5 0 0 0 7 6.5l-2.4-1-2 3.4 2 1.6a7.6 7.6 0 0 0 0 3l-2 1.6 2 3.4 2.4-1a7.5 7.5 0 0 0 2.6 1.5l.4 2.5h4l.4-2.5a7.5 7.5 0 0 0 2.6-1.5l2.4 1 2-3.4z"/>'),
  search: P('<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>'),
  filter: P('<path d="M4 5h16l-6 7.5V19l-4 1.5v-8L4 5z"/>'),
  sort: P('<path d="M8 4v16M4.5 7.5L8 4l3.5 3.5M16 20V4M12.5 16.5L16 20l3.5-3.5"/>'),
  view: P('<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>'),
  download: P('<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19h14"/>'),
  upload: P('<path d="M12 15V4M7.5 8.5L12 4l4.5 4.5M5 19h14"/>'),
  close: P('<path d="M6 6l12 12M18 6L6 18"/>'),
  pat: P('<path d="M4 6h7M4 12h11M4 18h5"/><path d="M15 5l3 3-3 3M19 15l2 2-2 2"/>'),
  dup: P('<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>'),
  dice: P('<rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="9" cy="9" r="1.2"/><circle cx="15" cy="15" r="1.2"/><circle cx="15" cy="9" r="1.2"/><circle cx="9" cy="15" r="1.2"/>'),
  lex: P('<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h11"/><path d="M9 8h6"/>'),
  thes: P('<circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="6" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8.3 11l7.4-3.8M8.3 13l7.4 3.8"/>'),
  tag: P('<path d="M3 12V4h8l9 9-8 8z"/><circle cx="7.5" cy="8.5" r="1.3"/>'),
  div: P('<path d="M4 20V10M9 20V6M14 20v-8M19 20V4"/><path d="M3 20h18"/>'),
  time: P('<path d="M4 19h16"/><path d="M4 15l4-5 4 3 7-8"/><circle cx="8" cy="10" r="1"/><circle cx="12" cy="13" r="1"/>'),
  list: P('<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4.5 6h.01M4.5 12h.01M4.5 18h.01" stroke-width="2.6"/>'),
  ca: P('<path d="M4 12h16M12 4v16"/><circle cx="7.5" cy="8" r="1.4"/><circle cx="16.5" cy="7" r="1.4"/><circle cx="15" cy="16" r="1.4"/><circle cx="8" cy="15.5" r="1.4"/>'),
  cmp: P('<path d="M7 4v16M17 4v16"/><rect x="4" y="8" width="6" height="7" rx="1"/><rect x="14" y="6" width="6" height="9" rx="1"/>'),
};
function paintIcons(root = document) {
  for (const i of $$("i[data-icon]", root)) if (!i.firstChild) i.innerHTML = ICONS[i.dataset.icon] || "";
}
const icon = name => { const i = el("i", { "data-icon": name }); i.innerHTML = ICONS[name] || ""; return i; };

// ------------------------------------------------------------------ state
const QTYPES = { simple: "simple", lemma: "lemma", phrase: "phrase", word: "word", character: "character", cql: "CQL" };
const store = {
  get(k, d) { try { const v = localStorage.getItem("corpus." + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("corpus." + k, JSON.stringify(v)); } catch { /* storage unavailable */ } },
};
// The corpus, its subcorpus, the query and the lexicon in use belong to the window (sessionStorage), so
// that two windows can work on different ones; a new window starts with those used last (localStorage).
const ownStore = {
  get(k, d) { try { const v = sessionStorage.getItem("corpus." + k); return v === null ? store.get(k, d) : JSON.parse(v); } catch { return store.get(k, d); } },
  set(k, v) { store.set(k, v); try { sessionStorage.setItem("corpus." + k, JSON.stringify(v)); } catch { /* storage unavailable */ } },
};
const S = {
  info: null, gen: 0, defs: 0, page: "dash", corpus: null, corpora: [], unreadable: [], collView: "table",
  q: ownStore.get("q", { qtype: "simple", text: "", match_case: false, default_attr: "word" }),
  filter: null,
  view: store.get("view", { view: "kwic", show: "word", ctx: 10, pageSize: 50, sort: "none", sortAttr: "lc" }),
  kwic: null, kwicPage: 1, showForm: true,
  ranFor: { freq: null, coll: null, cmp: null, time: null }, tables: {}, ctxLine: null, ctxWidth: 120,
};

// ------------------------------------------------------------------ utilities
// Numbers shown on screen (Settings › Numbers): English (12,345.67) or French (12 345,67) format;
// decimal places of scores and statistics (fmtNum with 2 decimals or more: 2, 3 or 4, each call
// keeping its offset from 2) and of p-values. Exports (CSV, Excel) keep the raw numbers.
const NUM = { locale: "en-US", dec: 2, pdec: 4 };
function loadNumPrefs() {
  NUM.locale = store.get("numFormat", "en") === "fr" ? "fr-FR" : "en-US";
  const dec = store.get("decScore", 2), pdec = store.get("decP", 4);
  NUM.dec = [2, 3, 4].includes(dec) ? dec : 2;
  NUM.pdec = [2, 3, 4].includes(pdec) ? pdec : 4;
}
loadNumPrefs();
const numFmt = (x, d) => (x === null || x === undefined || Number.isNaN(x)) ? "–" :
  (!Number.isFinite(x) ? (x > 0 ? "∞" : "−∞") : x.toLocaleString(NUM.locale, { minimumFractionDigits: d, maximumFractionDigits: d }));
const fmtInt = n => (n ?? 0).toLocaleString(NUM.locale);
const fmtNum = (x, d = 2) => numFmt(x, d >= 2 ? d + NUM.dec - 2 : d);
// p below 10^-decimals: in scientific notation (1.2e-7), so that it never shows as 0
const fmtP = p => p === null || p === undefined ? "–" : (p < Math.pow(10, -NUM.pdec)
  ? (NUM.locale === "fr-FR" ? p.toExponential(1).replace(".", ",") : p.toExponential(1)) : numFmt(p, NUM.pdec));
// an interval [lo, hi]; with French decimal commas, [lo ; hi]
const ivl = (lo, hi) => `[${lo}${NUM.locale === "fr-FR" ? " ; " : ", "}${hi}]`;
const rxEscape = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const quote = s => s.replace(/"/g, '\\"');                                  // in a regex
const lit = s => String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"');     // after == or !== (no regex)

let busyCount = 0;
function busy(on) { busyCount += on ? 1 : -1; $("#busy").hidden = busyCount <= 0; }
function showError(msg) { const e = $("#error"); e.textContent = msg || ""; e.hidden = !msg; if (msg) window.scrollTo({ top: 0 }); }

// Several requests of one tool can be under way (a slow one, then another query, subcorpus or corpus):
// only the answer to the last one is shown. const live = latest("freq") before the request; an answer
// or an error for which live() is false is dropped. S.gen: number of corpus changes.
const RUN = {};
function latest(tool) {
  const n = RUN[tool] = (RUN[tool] || 0) + 1, gen = S.gen;
  return () => RUN[tool] === n && S.gen === gen;
}
// What a result was asked for, kept with it (res._ask): its summary, its P buttons and its CSV must
// not follow the controls, which can change afterwards.
const ask = () => ({ sub: $("#subc").value || null, subName: subcName(), filter: S.filter, unit: unit(), defs: S.defs });
// a result on screen made with another subcorpus, or before a subcorpus or the metadata was changed
const outdated = res => !!res && (res._ask.sub !== ($("#subc").value || null) || res._ask.defs !== S.defs);

// Empties the page of a tool: for a new corpus, and after a run that failed (its error must not stand
// above the results of the run before). wlReset, caReset, ufaClear, lexDrop… do the same for the others.
const emptied = (...ids) => ids.forEach(x => { $("#" + x).replaceChildren(); delete S.tables[x]; });
const CLEAR = {
  freq() {
    S.freqRes = S.ranFor.freq = null; Object.assign(PG, { res: null, key: null, plot: null });
    emptied("fr-table", "fr-summary", "fr-stats"); $("#fr-plot-card").hidden = $("#fr-csv").disabled = true;
  },
  coll() {
    S.collRes = S.collBody = S.ranFor.coll = null; NET.nodes = []; NET.body = null;
    emptied("c-table", "c-summary", "net", "net-side"); $("#c-csv").disabled = true;
    CLEAR.cg();
  },
  cg() { S.cgRes = S.cgKey = null; emptied("cg-table", "cg-summary"); $("#cg-csv").disabled = true; },
  cmp() {
    S.cmpRes = S.ranFor.cmp = null;
    emptied("cmp-groups", "cmp-pairs", "cmp-summary", "cmp-stats", "cmp-notes"); $("#cmp-plot-card").hidden = $("#cmp-csv").disabled = true;
  },
  div() {
    S.dvRes = S.dvKey = null;
    emptied("dv-groups", "dv-docs", "dv-stats", "dv-summary"); $("#dv-plot-card").hidden = $("#dv-pairs-wrap").hidden = $("#dv-csv").disabled = true;
  },
  time() {
    S.timeRes = S.ranFor.time = null;
    emptied("t-table", "t-summary", "t-stats"); $("#t-chart-card").hidden = $("#t-csv").disabled = true;
  },
  kw() { S.kwRes = null; emptied("kw-table", "kw-summary"); $("#kw-csv").disabled = true; },
};
function runFailed(e, clear) { clear(); showError(e.message); }

// quiet: no busy overlay (background polling). Errors carry .status and the server's .detail.
async function api(path, body, method, { quiet = false } = {}) {
  if (!quiet) busy(true);
  try {
    // X-Corpus-App: the desktop app refuses changes without it (a cross-site form cannot send it)
    const opts = { method: method || (body ? "POST" : "GET"), headers: { "X-Corpus-App": "1" } };
    if (S.corpus && path !== "/api/corpora" && !path.includes("?")) {
      if (body && !(body instanceof FormData)) { if (body.corpus === undefined) body = { ...body, corpus: S.corpus }; }
      else if (!body) path += "?corpus=" + encodeURIComponent(S.corpus);
    }
    if (body instanceof FormData) opts.body = body;
    else if (body) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
    const r = await fetch(path, opts);
    if (!r.ok) {
      let msg = r.statusText, detail = null;
      try {
        const j = await r.json(); detail = j.detail;
        msg = typeof detail === "string" ? detail
          : Array.isArray(detail) ? detail.map(d => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ") : detail && detail.message ? detail.message : JSON.stringify(detail);
      } catch { /* not JSON */ }
      throw Object.assign(new Error(msg), { status: r.status, detail });
    }
    return (r.headers.get("content-type") || "").includes("json") ? r.json() : r.blob();
  } finally { if (!quiet) busy(false); }
}
function download(blob, name) {
  const a = el("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
// a CSV made in the browser; the byte order mark makes Excel read it as UTF-8
const saveCsv = (text, name) => download(new Blob(["\ufeff" + text], { type: "text/csv" }), name);
// the first line of a table's CSV: what the result was computed on (res._ask), then other settings
function csvNote(res, ...more) {
  const q = res._ask, flt = filterChain(q.filter).map(f => `${filterKind(f)} ${filterText(f)}`).join("; ") || "none";
  return "# " + [S.info.name, ...(res.cql ? [`query: ${res.cql}`] : []), `subcorpus: ${q.subName}`, ...(res.cql || res.series ? [`filter: ${flt}`] : []),
    ...more].filter(Boolean).join(" | ").replace(/\s*[\r\n]+\s*/g, " ") + "\n";
}
const csvBase = u => `relative frequencies ${rfLong()} ${unitLabel(u)}`;
const csvCell = v => { const s = v === null || v === undefined ? "" : String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
function csvOf(cols, rows) {
  const esc = csvCell;
  const c2 = cols.filter(c => !c.noCsv);
  return [c2.map(c => esc(c.label)).join(","), ...rows.map(r => c2.map(c => esc(c.csv ? c.csv(r) : r[c.key])).join(","))].join("\n");
}

// sortable table. cols: {key,label,num,fmt,link,title,sortVal,noCsv,csvOnly}
function renderTable(id, cols, rows, opts = {}) {
  const t = $("#" + id);
  const old = S.keepSort && S.tables[id];      // the same results drawn again: keep the order chosen
  const st = S.tables[id] = { cols, rows, opts, sortKey: old?.sortKey ?? null, desc: !!old?.desc };
  cols = cols.filter(c => !c.csvOnly);
  const sort = () => {
    const c = cols.find(x => x.key === st.sortKey);
    if (!c) return;
    const v = r => (c.sortVal ? c.sortVal(r) : r[c.key]);
    const isNum = x => typeof x === "number" || (typeof x === "string" && x.trim() !== "" && Number.isFinite(+x));
    const vals = rows.map(v).filter(x => x !== null && x !== undefined && x !== "" && x !== "(none)");
    const num = vals.length > 0 && vals.every(isNum);          // years, chapter numbers… stored as text
    const key = r => { const x = v(r); return num && isNum(x) ? +x : x; };
    rows.sort((a, b) => { const x = key(a), y = key(b); const cmp = typeof x === "number" && typeof y === "number" ? x - y : String(x ?? "").localeCompare(String(y ?? "")); return st.desc ? -cmp : cmp; });
  };
  if (st.sortKey) sort();
  const draw = () => {
    t.replaceChildren();
    t.append(el("thead", {}, el("tr", {}, cols.map(c => el("th", {
      class: c.num ? "num" : "", title: c.title || "",
      onclick: () => {
        if (c.noSort) return;
        st.desc = st.sortKey === c.key ? !st.desc : !!c.num;
        st.sortKey = c.key;
        sort();
        draw();
      },
    }, (c.head || c.label) + (st.sortKey === c.key ? (st.desc ? " ▾" : " ▴") : ""))))));
    const body = el("tbody");
    for (const r of rows) {
      body.append(el("tr", {}, cols.map(c => {
        const content = c.fmt ? c.fmt(r) : r[c.key];
        const td = el("td", { class: [c.num ? "num" : "", c.link ? "link" : "", c.cls || ""].join(" ").trim() });
        if (content instanceof Node) td.append(content); else td.textContent = content ?? "";
        if (c.link) td.addEventListener("click", () => c.link(r));
        return td;
      })));
    }
    if (!rows.length) body.append(el("tr", {}, el("td", { colspan: cols.length, class: "empty" }, opts.empty || "No results")));
    t.append(body);
  };
  draw();
}
const pnButtons = (onP, onN) => el("span", {},
  onP && el("button", { class: "pn-btn", title: "Positive: show these lines", onclick: e => { e.stopPropagation(); onP(); } }, "P"),
  onN && el("button", { class: "pn-btn", title: "Negative: show the other lines", onclick: e => { e.stopPropagation(); onN(); } }, "N"));

// ------------------------------------------------------------------ query
const UNIT_LABEL = { tokens: "tokens", words: "words", nopunctnum: "words (no numbers)", alpha: "letter-only words" };
const unit = () => $("#unit").value || "tokens";
const unitLabel = (u = unit()) => UNIT_LABEL[u] || u;

// Relative frequencies. The server always returns them per million (keys pm, pmw_*, mean, median…,
// and every test and score is computed from counts or from these per-million values). The base chosen
// in the top bar (a preference of this browser, not of the corpus) only rescales what is displayed
// and exported: f / N × base = (f / N × 10^6) / (10^6 / base). Dividing by the exact integer
// 10^6 / base (1, 10 or 100) gives the correctly rounded quotient. Statistics that are ratios or
// ranks (G², Log Ratio, %DIFF, p-values, ρ, τ, U, r, d, DP…) do not depend on the base; slopes,
// means, medians, SDs, LOWESS values and bootstrap intervals of relative frequencies scale with it.
// Simple maths (Kilgarriff 2009) is the exception: its constant N is added to per-million
// frequencies, so it stays computed per million whatever the display base.
const RF_BASES = {
  1000000: { long: "per million", short: "pm", tag: "pm" },
  100000: { long: "per 100,000", short: "per 100k", tag: "per100k" },
  10000: { long: "per 10,000", short: "per 10k", tag: "per10k" },
};
const rfValid = b => Object.prototype.hasOwnProperty.call(RF_BASES, String(b));
const rfBase = () => { const b = +($("#rf-base")?.value); return rfValid(b) ? b : 1000000; };
const rfDiv = () => 1000000 / rfBase();                  // 1, 10 or 100
const rf = x => (typeof x === "number" ? x / rfDiv() : x);  // null / undefined pass through
const rfDec = (d = 2) => d + Math.round(Math.log10(rfDiv()));  // same absolute resolution as per million
const fmtRf = (x, d = 2) => numFmt(rf(x), rfDec(d));
const rfLong = () => RF_BASES[rfBase()].long;
const rfShort = () => RF_BASES[rfBase()].short;
const rfTag = () => RF_BASES[rfBase()].tag;
// decimals for an axis tick of size `tick` (1, 2, 2.5 or 5 × 10^k)
const tickDec = tick => Math.max(0, Math.min(8, Math.ceil(-Math.log10(tick) - 1e-9) + (Math.abs(tick / Math.pow(10, Math.floor(Math.log10(tick) + 1e-9)) - 2.5) < 1e-9 ? 1 : 0)));
// a table column of relative frequencies: label states the base, display and CSV are rescaled,
// sorting uses the per-million value (same order)
const rfCol = (key, label, d = 2, o = {}) => {
  const get = o.get || (r => r[key]);
  return { key, num: true, ...o, label, sortVal: r => get(r) ?? -Infinity,
    fmt: o.fmt || (r => fmtRf(get(r), d)), csv: r => rf(get(r)) };
};

// ------------------------------------------------------------------ document metadata (corpus schema)
// Labels, types, default attributes and the hierarchy of documents come from the corpus's
// schema (Corpus info → Metadata), so nothing here assumes particular attribute names.
const docAttrs = () => S.info?.doc_attrs || [];
const attrOf = name => docAttrs().find(a => a.name === name);
const attrLabel = name => attrOf(name)?.label || name;
const fineDate = a => a.type === "date" && a.precision && a.precision !== "year";
const groupAttrs = (max = Infinity) => docAttrs().filter(a => a.groupable && a.values && a.values.length >= 2 && a.values.length <= max);
function fillGroupSelect(sel, max, { none = false, keep = true } = {}) {
  const prev = sel.value, attrs = groupAttrs(max), def = S.info?.default_group;
  sel.replaceChildren(...(none ? [el("option", { value: "" }, "none")] : []), ...attrs.map(a => el("option", { value: "attr:" + a.name }, `by ${a.label}`)),
    el("option", { value: "__subc" }, "chosen subcorpora…"));
  if (keep && prev && [...sel.options].some(o => o.value === prev)) sel.value = prev;
  else if (def && attrs.some(a => a.name === def)) sel.value = "attr:" + def;
  else sel.value = attrs.length ? "attr:" + attrs[0].name : (none ? "" : "__subc");
}
// "chosen subcorpora…" in a Compare by / Bands select whose other options are attribute names:
// the subcorpora are ticked in a box of chips placed after the select's label (id <select id>-subcs).
// prev: the value to restore after the options were rebuilt.
function subcChoice(sel, prev) {
  if (![...sel.options].some(o => o.value === "__subc")) sel.append(el("option", { value: "__subc" }, "chosen subcorpora…"));
  if (prev === "__subc") sel.value = "__subc";
  let box = document.getElementById(sel.id + "-subcs");
  if (!box) {
    box = el("div", { id: sel.id + "-subcs", class: "vchips subc-ticks" });
    sel.closest("label").after(box);
    sel.addEventListener("change", () => { box.hidden = sel.value !== "__subc"; });
  }
  subcTicks(box, "No subcorpora yet: create them on the Subcorpora page.");
  box.hidden = sel.value !== "__subc";
}
// the request fields for such a select: {<key>_attr} or {<key>_subcorpora}; null after an error message
function groupChoice(sel, key = "group", min = 2) {
  if (sel.value !== "__subc") return { [key + "_attr"]: sel.value || null };
  const ids = $$(`#${sel.id}-subcs input:checked`).map(i => i.value);
  if (ids.length < min) { showError(min > 1 ? `Tick at least ${min} subcorpora.` : "Tick at least one subcorpus."); return null; }
  return { [key + "_subcorpora"]: ids };
}
// a box of subcorpora to tick, filled again after any change to them: the ticks stay
function subcTicks(box, empty = "No subcorpora yet.") {
  const ticked = new Set($$("input:checked", box).map(i => i.value)), list = S.info?.subcorpora || [];
  box.replaceChildren(...(list.length ? list.map(sc => el("label", {}, el("input", { type: "checkbox", value: sc.id, checked: ticked.has(sc.id) }), sc.name))
    : [el("span", { class: "hint" }, empty)]));
}
// documents in more than one of the chosen subcorpora: counted in each group
const overlapWarn = n => `${fmtInt(n)} document${n > 1 ? "s are" : " is"} in more than one group: no test is made between groups that share documents, only their frequencies and effect sizes are given`;
const overlapNote = n => n ? `; ${fmtInt(n)} document${n > 1 ? "s are" : " is"} in more than one of the chosen subcorpora and counted in each` : "";
// unit of observation for text-level statistics: documents, or a level that contains them
function unitObsOptions(sel) {
  if (!sel) return;
  const prev = sel.value, levels = S.info?.schema?.levels || [];
  const others = docAttrs().filter(a => a.type === "category" && !levels.includes(a.name));
  sel.replaceChildren(el("option", { value: "auto" }, levels.length ? `automatic (${levels.map(attrLabel).join(" › ")})` : "documents (automatic)"),
    el("option", { value: "documents" }, "documents"), ...levels.map(n => el("option", { value: n }, attrLabel(n))),
    ...(others.length ? [el("optgroup", { label: "other attribute" }, others.map(a => el("option", { value: a.name }, a.label)))] : []));
  sel.value = [...sel.querySelectorAll("option")].some(o => o.value === prev) ? prev : "auto";
}
const unitsName = u => (u && u.attr) ? u.label : "documents";
const unitsNoun = u => (u && u.attr) ? u.label.toLowerCase() : "document";
function unitsCard(card, u, what) {
  if (!u) return;
  if (u.attr) card("Unit of observation", `${u.label} (${u.mode === "auto" ? "from the hierarchy" : "chosen"})`,
    `${what} use one value per ${u.label.toLowerCase()}: its documents are pooled (hits and sizes summed), and the bootstrap resamples whole ${u.label.toLowerCase()} units (Davison & Hinkley 1997: §3.8; Ren et al. 2010).`);
  if (u.note) card("Note", u.note, "", true);
}
// attributes shown next to a document (KWIC, document tables): the schema's choice, else all but
// a year that repeats a more precise date
function kwicKeys(meta) {
  const kw = S.info?.schema?.kwic;
  if (kw) return kw;
  const all = docAttrs();
  return all.filter(a => !(a.type === "date" && a.precision === "year" && all.some(b => fineDate(b) && (!meta || meta[b.name])))).map(a => a.name);
}
const cap = t => t.charAt(0).toUpperCase() + t.slice(1);
function queryBody() {
  return { query: S.q.text, qtype: S.q.qtype, match_case: !!S.q.match_case, default_attr: S.q.default_attr || "word",
    subcorpus: $("#subc").value || null, filter: S.filter, unit: unit() };
}
// S.defs: number of changes to subcorpora or metadata, which make earlier results out of date
const qKey = () => JSON.stringify([S.defs, queryBody()]);
// S.filter can follow another filter (S.filter.prev): the lines of a table made with a filter
const filterChain = f => f ? [...filterChain(f.prev), f] : [];
const filterOf = chain => chain.reduce((prev, f) => ({ ...f, prev }), null);
const filterKind = f => f.node ? "node" : f.mode === "pos" ? "containing" : "not containing";
const filterText = f => f.node ? `${f.node.attr} = “${f.node.value}”` : `${f.attr} “${f.value}” (${f.left}L ${f.right}R)`;
const filterChips = then => filterChain(S.filter).map((f, i, all) => el("span", { class: "chip" }, el("span", { class: "k" }, filterKind(f)), filterText(f),
  el("button", { title: "Remove filter", onclick: () => { S.filter = filterOf(all.filter((_, k) => k !== i)); then(); } }, "×")));
const subcName = () => $("#subc").selectedOptions[0]?.textContent || "Whole corpus";

function setQuery(q, { history = true } = {}) {
  S.q = { ...S.q, ...q };
  ownStore.set("q", S.q);
  if (history && S.q.text.trim()) {
    const h = store.get("history", []).filter(x => !(x.qtype === S.q.qtype && x.text === S.q.text));
    h.unshift({ qtype: S.q.qtype, text: S.q.text, match_case: S.q.match_case, default_attr: S.q.default_attr });
    store.set("history", h.slice(0, 12));
  }
}

function fillForm() {
  const q = S.q;
  const basic = q.qtype === "simple" && !S.filter;
  setFormTab(basic ? "basic" : "advanced");
  $("#q-basic").value = q.qtype === "simple" ? q.text : "";
  $$("input[name=qtype]").forEach(r => { r.checked = r.value === q.qtype; });
  $("#q-adv").value = q.qtype !== "cql" ? q.text : "";
  $("#q-cql").value = q.qtype === "cql" ? q.text : "";
  $("#match-case").checked = !!q.match_case;
  $("#default-attr").value = q.default_attr || "word";
  const f = filterChain(S.filter).filter(x => !x.node).at(-1);
  if (f) {
    $("#ff-mode").value = f.mode; $("#ff-attr").value = f.attr; $("#ff-value").value = f.value;
    $("#ff-left").value = f.left; $("#ff-right").value = f.right;
  } else $("#ff-value").value = "";
  syncQtype();
}
function setFormTab(t) {
  $$("[data-ftab]").forEach(b => b.classList.toggle("on", b.dataset.ftab === t));
  $("#ftab-basic").hidden = t !== "basic";
  $("#ftab-advanced").hidden = t !== "advanced";
  (t === "basic" ? $("#q-basic") : (currentQtype() === "cql" ? $("#q-cql") : $("#q-adv"))).focus();
}
const currentQtype = () => $("input[name=qtype]:checked")?.value || "simple";
const HINTS = {
  simple: "Each word matches a word form or a lemma, in any case (as in Sketch Engine): fear also finds fears, feared, fearing. * = any characters, ? = one character.",
  lemma: "Each word is a lemma: “be afraid” finds was afraid, are afraid…",
  phrase: "Exact word forms in sequence: “fear itself”.",
  word: "Exact word form(s).",
  character: "Word forms containing this string: “fear” finds fearful, fearless, fearmongering…",
  cql: "Corpus Query Language. Ctrl+Enter to search.",
};
function syncQtype() {
  const t = currentQtype();
  const cql = t === "cql";
  const wasCql = !$("#q-cql").hidden;
  if (cql !== wasCql) {
    const from = cql ? $("#q-adv") : $("#q-cql"), to = cql ? $("#q-cql") : $("#q-adv");
    if (!to.value.trim() && from.value.trim() && !(cql === false && /[\[\]"]/.test(from.value))) to.value = from.value;
  }
  $("#q-adv").hidden = cql; $("#q-cql").hidden = !cql;
  $("#opt-case").hidden = cql; $("#opt-default").hidden = !cql; $("#cql-help-link").hidden = !cql;
  $("#q-adv").placeholder = { simple: "fear*, or afraid of", lemma: "be afraid", phrase: "fear itself", word: "terror", character: "fear" }[t] || "";
  $("#qtype-hint").textContent = HINTS[t];
}

function submitForm() {
  const basic = !$("#ftab-basic").hidden;
  let q;
  if (basic) {
    const txt = $("#q-basic").value.trim();
    // A query that looks like CQL ([attr="…"], "…", a parenthesised group, possibly labelled, a structure
    // <s/> or <doc …/>, or CWB's MU(…)) is run as CQL
    const looksCql = /^(\w+:\s*)?[\[(]/.test(txt) || /^(\w+:\s*)?"[^"]*"(%c)?(\s|$)/.test(txt) || /^(<\s*(s|doc|text)\b|MU\s*\()/.test(txt);
    q = { qtype: looksCql ? "cql" : "simple", text: txt, match_case: false, default_attr: "word" };
  }
  else {
    const t = currentQtype();
    q = { qtype: t, text: (t === "cql" ? $("#q-cql").value : $("#q-adv").value).trim(),
      match_case: $("#match-case").checked, default_attr: $("#default-attr").value };
  }
  if (!q.text) { showError("Type a query first."); return; }
  const fv = basic ? "" : $("#ff-value").value.trim();
  S.filter = fv ? { mode: $("#ff-mode").value, attr: $("#ff-attr").value, value: fv, left: +$("#ff-left").value || 0, right: +$("#ff-right").value || 0 } : null;
  setQuery(q);
  S.view.sort = "none";
  runKwic(1);
}

// compact query bar on Frequency / Collocations
function renderQbars() {
  for (const box of $$("[data-qbar]")) {
    // a query typed but not yet run stays when the bar is drawn again (another subcorpus, a filter removed)
    const old = box._q === S.q && box.querySelector(".qbar input");
    const shown = old ? { qtype: box.querySelector(".qbar select").value, text: old.value } : S.q;
    box._q = S.q;
    const sel = el("select", { "aria-label": "Query type" }, Object.entries(QTYPES).map(([v, l]) => el("option", { value: v, selected: v === shown.qtype }, l)));
    const inp = el("input", { value: shown.text, spellcheck: "false", class: shown.qtype === "cql" ? "mono" : "", placeholder: "query" });
    sel.addEventListener("change", () => { inp.className = sel.value === "cql" ? "mono" : ""; });
    const go = () => {
      if (!inp.value.trim()) { showError("Type a query first."); return; }
      setQuery({ qtype: sel.value, text: inp.value.trim() });
      const pg = box.closest(".page").id.replace("page-", "");
      ({ freq: runFreq, coll: runColl, cmp: runCmp, time: runTime })[pg]();
    };
    inp.addEventListener("keydown", e => { if (e.key === "Enter") go(); });
    box.replaceChildren(el("div", { class: "qbar" }, icon("search"), sel, inp, ...filterChips(() => setPage(S.page, false)),
      el("button", { class: "btn primary", type: "button", onclick: go }, "Search")));
  }
}

// ------------------------------------------------------------------ navigation
const NO_CORPUS_PAGES = new Set(["corpora", "settings", "help"]);
// the manual's chapter for each page ("?" next to the page title)
const HELP_OF = { dash: "tour", kwic: "concordance", freq: "frequency", wl: "word-list", coll: "collocations", pat: "patterns", code: "coding",
  kw: "keywords", cmp: "compare-groups", ca: "correspondence-analysis", time: "over-time", div: "lexical-diversity", lex: "lexicons", thes: "similar-words",
  subc: "subcorpora", dup: "duplicates", info: "metadata", corpora: "corpora", settings: "settings" };
const MANUAL = "/static/manual/index.html?v=" + (document.querySelector("meta[name=app-version]")?.content || "");
function showManual(sec) {
  const f = $("#help-frame");
  // The section is opened by the manual's own manualGoTo, not by a #fragment in the URL: a
  // fragment jump inside the iframe would also scroll this page.
  const go = () => { const w = f.contentWindow; if (sec && w && w.manualGoTo) w.manualGoTo(sec); };
  if (!f.dataset.loaded) {
    f.dataset.loaded = "1";
    f.addEventListener("load", go, { once: true });
    f.src = MANUAL;
    return;
  }
  go();
}
// The PDF of the manual ships with the Windows app; without it (running from the source), the
// button prints the manual, whose print style sheet gives the same document.
function manualPdfButton(hasPdf) {
  const b = $("#help-pdf");
  if (hasPdf || b.dataset.print) return;
  b.dataset.print = "1";
  b.removeAttribute("download");
  b.setAttribute("href", "#help");
  b.title = "Print the manual, or save it as a PDF from the print dialog";
  b.lastChild.textContent = " Print / PDF";
  b.addEventListener("click", ev => {
    ev.preventDefault();
    const f = $("#help-frame");
    const print = () => f.contentWindow.print();
    if (f.dataset.loaded && f.contentWindow.manualGoTo) print();
    else { f.addEventListener("load", print, { once: true }); if (!f.dataset.loaded) showManual(null); }
  });
}
function setPage(p, push = true) {
  let sec = null;                                   // #help/<section of the manual>
  if (p.startsWith("help/")) { sec = p.slice(5); p = "help"; }
  const unknown = !document.getElementById("page-" + p);   // not a selector: an address can hold any character
  if (unknown) p = "dash";
  if (!S.info && !NO_CORPUS_PAGES.has(p)) p = "corpora";   // no corpus yet (or it failed to load)
  S.page = p;
  $$(".page").forEach(s => s.classList.toggle("on", s.id === "page-" + p));
  $$(".sidebar a").forEach(a => a.classList.toggle("on", a.dataset.page === p));
  $("#help-btn").classList.toggle("on", p === "help");
  $("#sidebar").classList.remove("open");
  $("#menu-btn").setAttribute("aria-expanded", "false");
  document.body.classList.toggle("nav-rail", p !== "dash");   // only the icons, except on the dashboard
  closeMenus();
  showError("");
  const hash = "#" + (sec ? `help/${sec}` : p);
  if (unknown) history.replaceState(null, "", hash);
  else if (push && location.hash !== hash) history.pushState(null, "", hash);
  if (p === "help") showManual(sec);
  if (p === "kwic") showKwicView();
  if (p === "dash") renderHistory();
  if (p === "div" && S.info && S.dvKey !== dvKey()) runDiv();
  if (p === "wl") wlEnter();
  if (p === "ca") caEnter();
  if (p === "code" && typeof codingEnter === "function") codingEnter();
  if ((p === "pat" || p === "dup") && typeof patEnter === "function") patEnter(p);
  if ((p === "lex" || p === "thes") && typeof lexEnter === "function") lexEnter(p);
  if ((p === "corpora" || p === "settings") && typeof mgEnter === "function") mgEnter();
  if (p === "settings" && typeof stFill === "function") stFill();
  if (["freq", "coll", "cmp", "time"].includes(p)) {
    renderQbars();
    const extra = p === "freq" ? freqKey() : p === "cmp" ? cmpKey() : p === "time" ? timeKey() : "";
    if (S.q.text.trim() && S.ranFor[p] !== qKey() + extra) ({ freq: runFreq, coll: runColl, cmp: runCmp, time: runTime })[p]();
  }
  window.scrollTo({ top: 0 });
}
function showKwicView() {
  const results = !S.showForm && S.kwic;
  $("#kwic-form-view").hidden = !!results;
  $("#kwic-results-view").hidden = !results;
  if (!results) fillForm();
}

// ------------------------------------------------------------------ concordance
const KWIC_COLS = [{ key: "n", label: "#", w: "52px", cls: "n" }, { key: "ref", label: "Source", w: "170px" },
  { key: "left", label: "Left context", w: "42%", cls: "left" }, { key: "node", label: "Node", w: "16%", cls: "node" },
  { key: "right", label: "Right context", w: "42%" }];
function tokSpan(t, show) {
  const [w, lemma, tag, pos] = t;
  const sem = t.length > 5 ? t[4] : null;     // [word, lemma, tag, pos, (sem,) ws]
  const s = el("span", { class: "tok", title: `${lemma} / ${tag} / ${pos}` + (sem ? ` / ${sem} ${semLabel(sem)}` : "") }, w);
  if (show !== "word") {
    const which = show.split("/")[1];
    s.append(el("sub", {}, which === "lemma" ? lemma : which === "tag" ? tag : which === "sem" ? (sem || "") : pos));
  }
  return s;
}

// ------------------------------------------------------------------ USAS semantic tags (sem)
const SEM_SELECTS = { "#ff-attr": "semantic tag", "#sort-attr": "semantic tag", "#f-attr": "semantic tag",
  "#wl-attr": "semantic tags (USAS)", "#c-attr": "semantic tag (USAS)", "#kw-attr": "semantic tags (key domains)" };
const hasSem = () => !!(S.info && S.info.attrs.includes("sem"));
function semLabel(tag) {
  if (!tag || !S.semLabels) return "";
  return String(tag).split(" ").map(t => S.semLabels[t] || "").join(" | ");
}
async function semSetup() {
  const on = hasSem();
  for (const [id, label] of Object.entries(SEM_SELECTS)) {
    const s = $(id);
    if (!s) continue;
    const opt = s.querySelector("option[value=sem]");
    if (on && !opt) s.append(el("option", { value: "sem" }, label));
    if (!on && opt) { if (s.value === "sem") s.selectedIndex = 0; opt.remove(); }
  }
  const show = $("#show-attr option[value='word/sem']");
  if (show) { show.hidden = !on; if (!on && $("#show-attr").value === "word/sem") $("#show-attr").value = "word"; }
  S.semLabels = null;
  if (on) {
    const gen = S.gen;
    let labels = {};
    try { labels = await api("/api/semtags", null, null, { quiet: true }); } catch { /* the tags without their meaning */ }
    if (gen === S.gen) S.semLabels = labels;
  }
}
// the meaning of a semantic tag, as a table column after the item's
function semCol(attr, key) {
  if (attr !== "sem") return [];
  return [{ key: "_meaning", label: "Meaning", sortVal: r => semLabel(r[key]), fmt: r => semLabel(r[key]), csv: r => semLabel(r[key]),
    title: "Description of the USAS tag (UCREL's tagset); + and − are the poles of a scale (++, +++: stronger); m, f, n: male, female, neuter; c: potential antecedent of conceptual anaphor" }];
}
function tokRun(tokens, show, trailing = false) {
  const frag = document.createDocumentFragment();
  tokens.forEach((t, i) => { frag.append(tokSpan(t, show)); if ((trailing || i < tokens.length - 1) && t[t.length - 1]) frag.append(" "); });
  return frag;
}
// a match longer than the server sends (a whole <s/> or <doc/>): how many tokens are not shown
const nodeMore = l => l.node_more ? el("span", { class: "node-more", title: "The match continues: click for its context" },
  ` … (+${fmtInt(l.node_more)} tokens)`) : "";
function refLabel(meta) {
  const keys = kwicKeys(meta);
  const parts = keys.slice(0, 2).map(k => meta[k]).filter(Boolean);
  return parts.length ? parts.join(", ") : meta.file;
}

// ------------------------------------------------------------------ line details (source of a hit)
// What is shown about the source of each line of a concordance or a coding table, and where:
// above the line in small type (as in Sketch Engine) or in a column. Kept per app (localStorage
// corpus.details); attributes that the open corpus lacks are skipped.
const DET_FIXED = [["doc", "Document number", "The document's rank in the corpus, counted from 1"],
  ["file", "File name", "The file the document was imported from"],
  ["dpos", "Position in the document", "Rank of the node's first token in its document, counted from 1"]];
function detSettings() {
  const d = store.get("details", null) || {};
  const keys = d.keys || ["doc", "file", ...kwicKeys(null).filter(k => k !== "file").slice(0, 2)];
  return { place: d.place === "column" ? "column" : "above", keys };
}
function detSave(ch) {
  store.set("details", { ...detSettings(), ...ch });
  detSync();
  if (S.kwic?.res) renderKwic(S.kwic.res);
  if (typeof CD !== "undefined" && CD.proj?.view && $("#cd-lines").tBodies.length) renderLines(true);
}
// the parts shown for a line ({ doc, dpos, meta }), in the order of the options
function detParts(l) {
  const keys = new Set(detSettings().keys), out = [];
  for (const [k] of DET_FIXED) {
    if (!keys.has(k)) continue;
    if (k === "doc" && l.doc != null) out.push(["doc", `doc #${l.doc + 1}`]);
    if (k === "file" && l.meta?.file) out.push(["file", l.meta.file]);
    if (k === "dpos" && l.dpos != null) out.push(["dpos", `token ${fmtInt(l.dpos)}`]);
  }
  for (const a of docAttrs()) if (a.name !== "file" && keys.has(a.name) && l.meta?.[a.name] != null && l.meta[a.name] !== "")
    out.push([a.name, `${a.label}: ${l.meta[a.name]}`]);
  return out;
}
const detText = l => detParts(l).map(p => p[1]).join(" • ");
const detTitle = l => [l.doc != null ? `document #${l.doc + 1}` : null, l.dpos != null ? `token ${fmtInt(l.dpos)} of the document` : null,
  ...Object.entries(l.meta || {}).map(([k, x]) => `${attrLabel(k)}: ${x}`)].filter(Boolean).join("\n");
// the small line above a hit
function detRow(l, span, cls = "", onclick = null) {
  const parts = detParts(l);
  return el("tr", { class: "kmeta" + (cls ? " " + cls : "") }, el("td", { colspan: span, title: detTitle(l), onclick },
    parts.length ? parts.flatMap(([k, t], j) => [j ? el("span", { class: "sep", "aria-hidden": "true" }, " • ") : "", el("span", { class: "d-" + k }, t)]) : "\u00a0"));
}
// the options, in the concordance's View menu and the coding toolbar (.det-opts)
function buildDetailOpts() {
  const opts = [...DET_FIXED, ...docAttrs().filter(a => a.name !== "file").map(a => [a.name, a.label, ""])];
  $$(".det-opts").forEach(box => box.replaceChildren(
    el("label", { title: "Where the source of each line (document, file, metadata) is shown" }, "Source ",
      el("select", { class: "det-place", onchange: e => detSave({ place: e.target.value }) },
        el("option", { value: "above" }, "above each line"), el("option", { value: "column" }, "in a column"))),
    el("div", { class: "det-keys", role: "group", "aria-label": "Details shown" }, el("span", { class: "dim" }, "Details:"),
      ...opts.map(([k, label, title]) => el("label", { title }, el("input", { type: "checkbox", value: k, onchange: () =>
        detSave({ keys: opts.map(o => o[0]).filter(x => box.querySelector(`.det-keys input[value="${x}"]`)?.checked) }) }), " " + label)))));
  detSync();
}
function detSync() {
  const d = detSettings();
  $$(".det-place").forEach(s => { s.value = d.place; });
  $$(".det-keys input").forEach(c => { c.checked = d.keys.includes(c.value); });
}

// ------------------------------------------------------------------ Cochran sample size
const pctPts = x => `${+(x * 100).toFixed(2)}`;
function cochranLabel(c) {
  return `${pctPts(c.confidence)}% ± ${pctPts(c.margin)} pts, p = ${c.p}` + (c.deff !== 1 ? `, deff ${c.deff}` : "")
    + (c.fpc ? "" : ", beyond the corpus");
}
function cochranParams() {
  return { confidence: +$("#smp-conf").value, margin: (+$("#smp-margin").value || 5) / 100, p: +$("#smp-p").value || 0.5,
    deff: +$("#smp-deff").value || 1, fpc: $("#smp-fpc").checked };
}
const smpMode = () => $("#smp-mode .on")?.dataset.m || "fixed";
let smpPreviewTimer = null;
function previewCochran() {
  clearTimeout(smpPreviewTimer);
  const out = $("#smp-n-preview");
  if (smpMode() !== "cochran") return;
  if (!S.q?.text?.trim()) { out.textContent = "Run a search first."; return; }
  smpPreviewTimer = setTimeout(async () => {
    try {
      const r = await api("/api/sample-size", { ...queryBody(), cochran: cochranParams(), per_doc: +$("#smp-doc").value || 0,
        seed: +$("#smp-seed").value || 0 });
      out.replaceChildren(el("b", {}, `n = ${fmtInt(r.n)}`), ` of ${fmtInt(r.N)} hits (z = ${numFmt(r.z, 3)}, n₀ = ${fmtNum(r.n0, 1)}`,
        r.fpc ? `, after the finite population correction` : "", `). Achieved margin ±${r.achieved_margin === null ? "–" : pctPts(r.achieved_margin)} pts.`,
        !r.enough_hits && r.N ? ` The query has fewer hits than the ${fmtInt(Math.ceil(r.n0))} needed: every hit is taken and the margin is not reached.` : "",
        r.per_doc && r.eligible < r.n ? ` Only ${fmtInt(r.eligible)} lines are eligible with this maximum per document.` : "",
        r.per_doc ? " With a maximum per document the lines are not a simple random sample of the hits, so this precision is not guaranteed." : "");
    } catch (e) { out.textContent = e.message; }
  }, 250);
}

// what a sample was drawn from: another search, subcorpus, filter or corpus drops it
const sampleKey = () => JSON.stringify([S.corpus, S.q.text, S.q.qtype, S.q.match_case, S.q.default_attr || "word", $("#subc").value, S.filter]);
// Returns false if the search failed. Only the answer to the last search is shown: a slow one
// that arrives after a later one is ignored.
async function runKwic(page = 1) {
  const seq = S.kwicSeq = (S.kwicSeq || 0) + 1;
  showError("");
  closeMenus();
  const v = S.view;
  const body = { ...queryBody(), page, page_size: v.pageSize, sort: v.sort, sort_attr: v.sortAttr, ctx: v.ctx, view: v.view };
  if (S.sample && S.sample.key !== sampleKey()) S.sample = null;   // a new search drops the sample
  if (S.sample) body.sample = { n: S.sample.n, seed: S.sample.seed, per_doc: S.sample.per_doc,
    ...(S.sample.cochran ? { cochran: S.sample.cochran } : {}) };
  try {
    const res = await api("/api/kwic", body);
    if (seq !== S.kwicSeq) return true;
    S.kwic = { body, res };
    if (S.sample && res.sample) S.sample.n = res.sample.n;   // Cochran: the size the server computed
    S.kwicPage = page;
    S.showForm = false;
    store.set("view", S.view);
    if (S.page !== "kwic") setPage("kwic"); else showKwicView();
    renderKwic(res);
    return true;
  } catch (e) {
    if (seq !== S.kwicSeq) return true;
    showError(e.message);
    // lines of another query or subcorpus do not stay under the new one (a filter that failed is undone by its caller)
    const about = b => JSON.stringify([b.query, b.qtype, b.match_case, b.default_attr, b.subcorpus]);
    if (S.page === "kwic" && S.kwic && about(S.kwic.body) !== about(body)) S.kwic = null;
    if (S.page === "kwic" && !S.kwic) { S.showForm = true; showKwicView(); }
    return false;
  }
}

function renderKwic(res) {
  const v = S.view;
  const chips = $("#k-chips");
  chips.replaceChildren(
    el("span", { class: "chip" }, el("span", { class: "k" }, QTYPES[S.q.qtype]), S.q.qtype === "cql" ? el("code", {}, S.q.text) : S.q.text),
    el("span", { class: "chip" }, el("span", { class: "k" }, "in"), subcName()),
  );
  if (S.q.qtype !== "cql") chips.append(el("span", { class: "chip", title: "The query as CQL" }, el("span", { class: "k" }, "CQL"), el("code", {}, res.cql)));
  chips.append(...filterChips(() => runKwic(1)));
  if (res.sample) chips.append(el("span", { class: "chip" }, el("span", { class: "k" }, "random sample"),
    `${fmtInt(res.total)} of ${fmtInt(res.all_hits)}; seed ${res.sample.seed}` + (res.sample.per_doc ? `; ≤ ${res.sample.per_doc} per document` : "")
      + (res.sample.cochran ? `; Cochran: ${cochranLabel(res.sample.cochran)}` : ""),
    el("button", { title: "All lines", onclick: () => { S.sample = null; runKwic(1); } }, "×")));
  if (v.sort !== "none") chips.append(el("span", { class: "chip" }, el("span", { class: "k" }, "sorted"),
    v.sort === "random" ? "shuffled" : `${v.sort.replace(/left(\d)/, "$1L").replace(/right(\d)/, "$1R")} by ${v.sortAttr}`,
    el("button", { title: "Corpus order", onclick: () => { S.view.sort = "none"; runKwic(1); } }, "×")));
  $("#k-hits").replaceChildren(res.sample ? el("div", {}, el("b", {}, fmtInt(res.total)), ` lines sampled from ${fmtInt(res.all_hits)} hits`) : el("div", {}, el("b", {}, fmtInt(res.total)), " hits"),
    el("div", {}, `${fmtRf(res.pm, 2)} ${rfLong()} ${unitLabel()}; ${fmtInt(res.sample ? res.all_docs : res.docs_with_hits)} documents${res.sample ? ` (sample: ${fmtInt(res.docs_with_hits)})` : ""}; ${res.ms} ms`));
  $$("#view-mode button").forEach(b => b.classList.toggle("on", b.dataset.v === v.view));
  $("#show-attr").value = v.show; $("#ctx").value = v.ctx; $("#page-size").value = String(v.pageSize);

  $("#kwic-layout").value = v.layout || "line";
  const t = $("#k-table");
  // the sentence view, and the paragraph layout of the KWIC view: one cell, the text runs on
  const sentence = v.view === "sentence" || v.layout === "para";
  // the source of each line: above it (a row of its own, spanning the table) or in a column
  const above = detSettings().place === "above";
  t.className = "kwic" + (sentence ? " sentence" : "") + (above ? " det-above" : "");
  t.style.width = "";
  if (sentence) t.replaceChildren(el("colgroup", {}, el("col", { style: "width:52px" }), above ? "" : el("col", { style: "width:170px" }), el("col")));
  else { t.replaceChildren(); kwicHead(t, above ? "kwic-above" : "kwic", above ? KWIC_COLS.filter(c => c.key !== "ref") : KWIC_COLS); }
  const body = el("tbody");
  const offset = (res.page - 1) * res.page_size;
  const span = (sentence ? 3 : 5) - (above ? 1 : 0);
  res.lines.forEach((l, i) => {
    const z = i % 2 ? "z" : "";
    const n = el("td", { class: "n" }, String(offset + i + 1));
    if (above) body.append(detRow(l, span, z, () => openContext(l)));
    const ref = above ? "" : el("td", { class: "ref", title: detTitle(l), onclick: () => openContext(l) }, detText(l) || refLabel(l.meta));
    if (sentence) {
      body.append(el("tr", { class: z }, n, ref, el("td", { class: "sent" }, tokRun(l.left, v.show, true),
        el("span", { class: "nd", onclick: () => openContext(l) }, tokRun(l.node, v.show), nodeMore(l)), l.right.length && l.node.at(-1).at(-1) ? " " : "", tokRun(l.right, v.show))));
    } else {
      body.append(el("tr", { class: z }, n, ref,
        el("td", { class: "left" }, el("div", { class: "kx" }, el("span", {}, tokRun(l.left, v.show)))),
        el("td", { class: "node", onclick: () => openContext(l) }, el("div", { class: "kx" }, tokRun(l.node, v.show), nodeMore(l))),
        el("td", { class: "right" }, el("div", { class: "kx" }, tokRun(l.right, v.show)))));
    }
  });
  if (!res.lines.length) body.append(el("tr", {}, el("td", { colspan: span, class: "empty" }, "No hits. Check the query, the subcorpus or the filter.")));
  t.append(body);
  if (!sentence) { if (!store.get("cols." + t._kind, null)) kwicFitNode(t); kwicWatch(t); }

  const pages = Math.max(1, Math.ceil(res.total / res.page_size));
  const p = $("#k-pager");
  p.replaceChildren();
  if (pages > 1) {
    const go = k => runKwic(Math.max(1, Math.min(pages, k)));
    p.append(el("button", { onclick: () => go(1), disabled: res.page === 1, title: "First" }, "«"),
      el("button", { onclick: () => go(res.page - 1), disabled: res.page === 1 }, "‹ Previous"),
      el("span", { class: "dim" }, "Page"), el("input", { type: "number", min: 1, max: pages, value: res.page, onchange: e => go(+e.target.value) }),
      el("span", { class: "dim" }, `of ${fmtInt(pages)}`),
      el("button", { onclick: () => go(res.page + 1), disabled: res.page === pages }, "Next ›"),
      el("button", { onclick: () => go(pages), disabled: res.page === pages, title: "Last" }, "»"));
  }
}

const CTX_MAX = 2000;   // tokens on each side (the server's limit)
async function openContext(line, width) {
  S.ctxLine = line;
  S.ctxWidth = Math.min(CTX_MAX, width || 120);
  try {
    const res = await api("/api/context", { start: line.start, end: line.end, width: S.ctxWidth });
    if (S.ctxLine !== line) return;      // another line was opened meanwhile
    $("#ctx-more").disabled = S.ctxWidth >= CTX_MAX || (res.at_doc_start && res.at_doc_end);
    $("#drawer-title").textContent = refLabel(res.meta);
    $("#drawer-meta").replaceChildren(...Object.entries(res.meta).flatMap(([k, v]) => [el("span", { class: "k" }, k), el("span", {}, v)]));
    const box = $("#drawer-body");
    box.replaceChildren();
    let p = el("p");
    if (!res.at_doc_start) p.append("… ");
    res.tokens.forEach((t, i) => {
      const pos = res.offset + i;
      p.append(el("span", { class: pos >= res.start && pos < res.end ? "hit" : "", title: `${t[1]} / ${t[2]}` }, t[0]));
      const ws = t[t.length - 1];
      if (ws === 2) { box.append(p); p = el("p"); } else if (ws === 1) p.append(" ");
    });
    if (!res.at_doc_end) p.append(" …");
    box.append(p);
    $("#drawer").hidden = false;
    box.querySelector(".hit")?.scrollIntoView({ block: "center" });
  } catch (e) { showError(e.message); }
}

function concordanceFor(cql, subcorpus, filter) {
  setQuery({ qtype: "cql", text: cql });
  if (subcorpus !== undefined) setSubc(subcorpus || "");
  S.filter = filter || null;
  S.view.sort = "none";
  runKwic(1);
}
// the query in the documents with this value: within clauses add up, so the query's own ones still apply
function withDoc(cql, attr, value) {
  const name = /^[\p{L}_][\p{L}\p{N}_.-]*$/u.test(attr) ? attr : `"${quote(attr)}"`;
  return `${cql} within <doc ${name}="${quote(rxEscape(value))}"/>`;
}

// menus
function closeMenus() { $$(".menu").forEach(m => { m.hidden = true; }); $$("[data-menu]").forEach(b => b.classList.remove("on")); }
function toggleMenu(name, btn) {
  const m = $("#menu-" + name);
  const open = m.hidden;
  closeMenus();
  m.hidden = !open;
  btn.classList.toggle("on", open);
}
function buildFreqMenu() {
  const m = $("#menu-freq");
  const go = by => () => { closeMenus(); $("#fr-by").value = by; setPage("freq"); };
  m.replaceChildren(el("div", { class: "menu-title" }, "Text types"),
    ...docAttrs().filter(a => !fineDate(a)).map(a => el("button", { onclick: go("doc_attr:" + a.name) }, `by ${a.label}`)),
    el("button", { onclick: go("doc") }, "by document"),
    el("button", { onclick: () => { closeMenus(); setPage("time"); } }, "over time…"),
    el("div", { class: "menu-sep" }), el("div", { class: "menu-title" }, "Node"),
    el("button", { onclick: go("node:lc") }, "word forms"), el("button", { onclick: go("node:lemma") }, "lemmas"),
    el("button", { onclick: go("node:tag") }, "tags"), el("button", { onclick: go("node:pos") }, "POS"));
}

// ------------------------------------------------------------------ frequency
async function runFreq() {
  if (!S.q.text.trim()) { showError("Type a query first."); return; }
  showError("");
  const v = $("#fr-by").value, by = v.split(":")[0], attr = v.slice(by.length + 1);
  const live = latest("freq"), q = ask(), key = qKey() + freqKey();
  try {
    const res = await api("/api/frequency", { ...queryBody(), by, attr: attr || null, zero_docs: by === "doc" && $("#fr-zero").checked });
    if (!live()) return;
    res._ask = q;
    S.ranFor.freq = key;
    renderFreq(res, by, attr);
  } catch (e) { if (live()) runFailed(e, CLEAR.freq); }
}
const freqKey = () => $("#fr-by").value + ($("#fr-by").value === "doc" && $("#fr-zero").checked ? ":zero" : "");
// dispersion plot: one lane per group of documents, the hits binned along the lane's text
function dispPlot(plot) {
  const W = 1100, padL = 170, padR = 16, laneH = 30, barH = 18, top = 6;
  const lanes = plot.lanes, B = plot.bins, w = W - padL - padR;
  const H = top + lanes.length * laneH + 34;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "boxplot disp-plot");
  const add = (parent, tag, attrs, text) => { const e = document.createElementNS(ns, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text !== undefined) e.textContent = text; parent.append(e); return e; };
  const maxc = Math.max(1, ...lanes.flatMap(l => l.bins.map(b => b[1])));
  lanes.forEach((l, i) => {
    const y = top + i * laneH;
    const lab = l.label.length > 22 ? l.label.slice(0, 21) + "…" : l.label;
    add(add(svg, "text", { x: padL - 10, y: y + barH / 2 + 4.5, "text-anchor": "end", class: "lab" }, `${lab} (${fmtInt(l.hits)})`), "title", {}, `${l.label}: ${fmtInt(l.hits)} hits in ${fmtInt(l.docs)} documents, ${fmtInt(l.size)} ${unitLabel(plot.unit)}`);
    add(svg, "rect", { x: padL, y, width: w, height: barH, fill: "var(--surface-container)" });
    for (const d of l.doc_starts || []) add(svg, "line", { x1: padL + d * w / B, x2: padL + d * w / B, y1: y, y2: y + barH, stroke: "var(--outline-variant)", "stroke-width": 1 });
    for (const [b, c] of l.bins) {
      const r = add(svg, "rect", { x: padL + b * w / B, y, width: Math.max(1.5, w / B), height: barH, fill: "var(--primary)", "fill-opacity": (0.35 + 0.65 * c / maxc).toFixed(3) });
      add(r, "title", {}, `${fmtInt(c)} hit${c > 1 ? "s" : ""} at ${fmtNum(100 * b / B, 1)}–${fmtNum(100 * (b + 1) / B, 1)}% of the text`);
    }
  });
  const axisY = top + lanes.length * laneH + 2;
  for (const p of [0, 25, 50, 75, 100]) {
    const x = padL + p / 100 * w;
    add(svg, "line", { x1: x, x2: x, y1: axisY - 2, y2: axisY + 4, stroke: "var(--outline)" });
    add(svg, "text", { x, y: axisY + 17, "text-anchor": p === 0 ? "start" : p === 100 ? "end" : "middle" }, `${p}%`);
  }
  add(svg, "text", { x: padL + w / 2, y: H - 1, "text-anchor": "middle" }, "position in the text (start → end)");
  return svg;
}
// small dispersion plot of one document (positions of its hits in row_bins equal parts)
function miniDisp(bins, B) {
  const ns = "http://www.w3.org/2000/svg", W = 120, H = 14;
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "mini-disp");
  const add = (tag, attrs) => { const e = document.createElementNS(ns, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); svg.append(e); return e; };
  add("rect", { x: 0, y: 0, width: W, height: H, fill: "var(--surface-container)" });
  const maxc = Math.max(1, ...bins.map(b => b[1]));
  for (const [b, c] of bins) add("rect", { x: b * W / B, y: 0, width: Math.max(1.2, W / B), height: H, fill: "var(--primary)", "fill-opacity": (0.45 + 0.55 * c / maxc).toFixed(3) });
  return svg;
}
function renderFreq(res, by, attr) {
  S.freqRes = [res, by, attr];
  $("#fr-zero-l").hidden = by !== "doc";
  const sm = res.summary, q = res._ask, ul = unitLabel(q.unit);
  $("#fr-summary").replaceChildren(el("b", {}, fmtInt(sm.total)), " hits; ", el("b", {}, fmtRf(sm.pm, 2)), ` ${rfLong()} ${ul}; ${q.subName} (${fmtInt(sm.size)} ${ul})`);
  const cards = $("#fr-stats");
  cards.replaceChildren();
  const card = (k, v, title, warn) => cards.append(el("div", { class: "stat" + (warn ? " warn" : ""), title: title || "" }, el("div", { class: "k" }, k), el("div", { class: "v" }, v)));
  if (sm.dispersion) {
    card("Range (documents)", `${fmtInt(sm.dispersion.range)} / ${fmtInt(sm.dispersion.parts)}`);
    card("DP / DPnorm", `${fmtNum(sm.dispersion.dp, 3)} / ${fmtNum(sm.dispersion.dp_norm, 3)}`,
      "Deviation of proportions over documents (Gries 2008; Lijffijt & Gries 2012): 0 = even, 1 = maximally uneven.");
    card("Juilland's D / CV", `${fmtNum(sm.dispersion.juilland_d, 3)} / ${fmtNum(sm.dispersion.cv, 2)}`,
      `On the relative frequencies in the documents: CV = SD / mean (SD = ${fmtRf(sm.dispersion.sd, 2)} ${rfLong()}); D = 1 − CV / √(n − 1) (Juilland & Chang-Rodríguez 1964): 1 = even, 0 = all in one document. D depends on the number of documents (Gries 2008).`);
  }
  if (sm.arf !== undefined) card("ARF", `${fmtNum(sm.arf, 1)}  (${fmtNum(100 * sm.arf / Math.max(1, sm.total), 1)}% of f)`,
    "Average reduced frequency (Savický & Hlaváčová 2002): the frequency discounted for clustering. Equal to f when the hits are evenly spread through the searched text, close to 1 when they all occur together.");
  const g = res.gof;
  if (g) {
    card(`χ² (df = ${g.df})`, `${fmtNum(g.chi2, 2)}; p = ${fmtP(g.chi2_p)}`, "Goodness of fit: observed hits per category vs expected hits proportional to category size.");
    card(`G (df = ${g.df})`, `${fmtNum(g.g, 2)}; p = ${fmtP(g.g_p)}`);
    card("Cohen's w", fmtNum(g.cohen_w, 3), "√(χ²/n). Benchmarks: 0.1 small, 0.3 medium, 0.5 large.");
    if (g.min_expected < 5) card("Warning", `min. expected = ${fmtNum(g.min_expected, 1)} (< 5)`, "", true);
  }
  const plot = res.plot;
  $("#fr-plot-card").hidden = !(plot && sm.total);
  if (plot && sm.total) {
    freqPlot(plot, by, attr);
  }
  if (by === "node" && sm.nodes_total > sm.nodes_listed) card("Forms listed", `${fmtInt(sm.nodes_listed)} / ${fmtInt(sm.nodes_total)}`, "Only the most frequent forms are listed");
  if (by === "doc" && sm.docs_total > sm.docs_listed) card("Documents listed", `${fmtInt(sm.docs_listed)} / ${fmtInt(sm.docs_total)}`, "Only the documents with the most hits are listed");
  const maxPm = Math.max(1e-9, ...res.rows.map(r => r.pm || 0));
  const maxPct = Math.max(1e-9, ...res.rows.map(r => r.pct || 0));
  const bar = (v, max, f = fmtNum) => el("span", {}, el("span", { class: "bar", style: `width:${Math.round(90 * v / max)}px` }), " ", f(v, 2));
  const rfBar = rfCol("pm", `Rel. freq (${rfShort()})`, 2, { fmt: r => bar(r.pm, maxPm, fmtRf) });
  const cql = res.cql, sub = q.sub, keepFilter = q.filter;
  let cols;
  if (by === "doc_attr") {
    cols = [
      { key: "pn", label: "", noCsv: true, noSort: true, cls: "pn", fmt: r => pnButtons(() => concordanceFor(withDoc(cql, attr, r.value === "(none)" ? "" : r.value), sub, keepFilter)) },
      { key: "value", label: attr, head: attrLabel(attr) },   // head: shown on screen; label: the CSV's column name
      { key: "hits", label: "Frequency", num: true, fmt: r => fmtInt(r.hits) },
      rfBar,
      { key: "size", label: cap(ul), num: true, fmt: r => fmtInt(r.size) },
      { key: "docs_with_hits", label: "Docs with hits", num: true, fmt: r => `${fmtInt(r.docs_with_hits)} / ${fmtInt(r.docs)}` },
      { key: "expected", label: "Expected", num: true, fmt: r => fmtNum(r.expected, 1) },
      { key: "residual", label: "Std. residual", num: true, title: "(O − E)/√E; beyond ±1.96 ≈ p < .05 for that cell",
        fmt: r => el("span", { class: r.residual > 1.96 ? "pos-res" : r.residual < -1.96 ? "neg-res" : "" }, fmtNum(r.residual, 2)) },
    ];
  } else if (by === "doc") {
    const extra = kwicKeys(null).slice(0, 2).map(attrOf).filter(Boolean).map(a => ({ key: "m_" + a.name, label: a.label, sortVal: r => r.meta[a.name] || "", fmt: r => r.meta[a.name] || "", csv: r => r.meta[a.name] || "" }));
    cols = [
      { key: "pn", label: "", noCsv: true, noSort: true, cls: "pn", fmt: r => pnButtons(() => concordanceFor(withDoc(cql, "file", r.name || r.value), sub, keepFilter)) },
      { key: "value", label: "Document", cls: "doc-name", csv: r => r.name || r.value, fmt: r => el("span", { title: r.name || r.value }, r.name || r.value) }, ...extra,
      { key: "hits", label: "Frequency", num: true, fmt: r => fmtInt(r.hits) },
      rfBar,
      { key: "size", label: cap(ul), num: true, fmt: r => fmtInt(r.size) },
      { key: "disp", label: "Dispersion", noCsv: true, noSort: true, title: "Positions of the hits in the document (start → end), in 100 equal parts", fmt: r => r.hits ? miniDisp(r.bins, res.row_bins) : "" },
    ];
  } else {
    cols = [
      { key: "pn", label: "", noCsv: true, noSort: true, cls: "pn", fmt: r => pnButtons(() => concordanceFor(cql, sub, { node: { attr, value: r.value }, prev: keepFilter })) },
      { key: "value", label: { lc: "word form", lemma: "lemma", tag: "tag", pos: "POS", word: "word", sem: "semantic tag" }[attr] || attr, head: cap({ lc: "word form", lemma: "lemma", tag: "tag", pos: "POS", word: "word", sem: "semantic tag" }[attr] || attr) },
      ...semCol(attr, "value"),
      { key: "hits", label: "Frequency", num: true, fmt: r => fmtInt(r.hits) },
      { key: "pct", label: "% of hits", num: true, fmt: r => bar(r.pct, maxPct) },
      { key: "arf", label: "ARF", num: true, fmt: r => fmtNum(r.arf, 1), title: "Average reduced frequency (Savický & Hlaváčová 2002): frequency discounted for clustering in the searched text" },
      { key: "arf_pct", label: "ARF / f", num: true, sortVal: r => r.arf / r.hits, fmt: r => fmtNum(100 * r.arf / r.hits, 1) + "%", csv: r => r.arf / r.hits, title: "100% = evenly spread; low = bursty" },
    ];
  }
  renderTable("fr-table", cols, res.rows, { empty: "No hits" });
  $("#fr-csv").disabled = !res.rows.length;
}

// ------------------------------------------------------------------ collocations
// association measures of the Collocations page (keys of stats.CPN_STATS); short = column / network label
const COLL_STATS = {
  logdice: { short: "logDice", dec: 2, title: "14 + log2(2·O11 / (f_node + f_collocate)) (Rychlý 2008); max 14" },
  ll: { short: "Log-likelihood", dec: 1, title: "Dunning (1993). – = undefined: the co-occurrences exceed the frequency of the node or of the collocate, so the 2×2 table has a negative cell" },
  mi: { short: "MI", dec: 2, title: "log2(O11 / E11) (Church & Hanks 1990)" },
  mi3: { short: "MI3", dec: 2, title: "log2(O11³ / E11) (Daille 1994)" },
  t: { short: "T-score", dec: 2, title: "(O11 − E11) / √O11 (Church, Gale, Hanks & Hindle 1991)" },
  freq: { short: "Co-occ.", dec: 0, title: "Co-occurrence frequency O11" },
  mu: { short: "MU", dec: 2, title: "O11 / E11 (Brezina, McEnery & Wattam 2015)" },
  mi2: { short: "MI2", dec: 2, title: "log2(O11² / E11) (Brezina, McEnery & Wattam 2015)" },
  z: { short: "z-score", dec: 2, title: "(O11 − E11) / √E11 (Brezina, McEnery & Wattam 2015)" },
  dice: { short: "Dice", dec: 4, title: "2·O11 / (f_node + f_collocate); logDice = 14 + log2 Dice" },
  log_ratio: { short: "Log Ratio", dec: 2, title: "log2((O11 / R1) / (O21 / R2)): the collocate's relative frequency near the node vs elsewhere; a zero replaced by 0.5 (Hardie 2014)" },
  ms: { short: "MS", dec: 4, title: "Minimum sensitivity min(O11 / R1, O11 / C1) (Brezina, McEnery & Wattam 2015)" },
  delta_p: { short: "ΔP coll.|node", dec: 4, title: "Delta P = P(collocate | node) − P(collocate | no node) = O11/R1 − O21/R2 (Gries 2013)" },
  delta_p_rev: { short: "ΔP node|coll.", dec: 4, title: "Delta P = P(node | collocate) − P(node | no collocate) = O11/C1 − O12/C2 (Gries 2013)" },
};
const collScore = (r, stat) => stat === "freq" ? r.f_ab : r[stat];
const collStatName = stat => COLL_STATS[stat]?.short || stat;
async function runColl() {
  if (!S.q.text.trim()) { showError("Type a query first."); return; }
  showError("");
  const body = collBody(), live = latest("coll"), q = ask(), key = qKey();
  try {
    const res = await api("/api/collocations", body);
    if (!live()) return;
    res._ask = q;
    S.collRes = res; S.collBody = body;
    S.ranFor.coll = key;
    $("#c-summary").replaceChildren("Node: ", el("b", {}, fmtInt(res.f_a)), ` hits; ${q.subName}${res.docs_searched !== null ? `, only the ${fmtInt(res.docs_searched)} documents that the query searches` : ""} (N = ${fmtInt(res.n)} ${unitLabel(q.unit)}); range ${body.left}L–${body.right}R${body.within_s ? " within sentence" : ""}; `,
      el("b", {}, fmtInt(res.rows.length)), " collocates",
      res.expected === "span" ? `; span-based counting (Evert 2008): R1 = ${fmtInt(res.span_tokens)} tokens in the spans, sample N = ${fmtInt(res.sample)}` : "",
      "; ", el("span", { class: "cpn", title: "Collocation parameters notation (Brezina, McEnery & Wattam 2015): statistic ID and name (version a = expected frequency from the node frequency), cut-off, span, minimum frequency of the collocate (C) and of the collocation (NC), filters. Report it with the results." }, "CPN ", el("code", {}, res.cpn)));
    const span = res.expected === "span";
    const attr = res.attr;
    const sub = q.sub;
    const flt = (mode, r) => ({ mode, attr, value: rxEscape(r.item), left: body.left, right: body.right, prev: q.filter });
    const cols = [
      { key: "pn", label: "", noCsv: true, noSort: true, cls: "pn", fmt: r => pnButtons(() => concordanceFor(res.cql, sub, flt("pos", r)), () => concordanceFor(res.cql, sub, flt("neg", r))) },
      { key: "item", label: "Collocate" },
      ...semCol(attr, "item"),
      { key: "f_ab", label: "Co-occ.", num: true, fmt: r => fmtInt(r.f_ab), title: span ? "Collocate tokens inside the node's spans, each counted once (O11; Evert 2008)" : "Co-occurrences in the range (window positions)" },
      { key: "f_b", label: "Candidate freq", num: true, fmt: r => fmtInt(r.f_b), title: "Frequency of the collocate in the (sub)corpus" },
      { key: "left", label: "L", num: true, fmt: r => fmtInt(r.left) },
      { key: "right", label: "R", num: true, fmt: r => fmtInt(r.right) },
      ...["logdice", "mi", "mi3", "t", "ll", "mu", "mi2", "z", "dice", "log_ratio", "ms", "delta_p", "delta_p_rev"].map(k => ({
        key: k, label: COLL_STATS[k].short, num: true, sortVal: r => r[k] ?? -Infinity, fmt: r => fmtNum(r[k], COLL_STATS[k].dec),
        // the five classic measures are always shown; the others in the CSV, and on screen when they are the sort statistic
        csvOnly: !["logdice", "mi", "mi3", "t", "ll"].includes(k) && k !== res.sort,
        title: COLL_STATS[k].title + (k === "logdice" || k === "dice" ? "" : span ? ". Table: O11 = collocate tokens in the spans, R1 = tokens in the spans, N = tokens other than the node, E11 = R1·C1/N (Evert 2008)" : ". Table: O11 = window positions, R1 = node frequency, C1 = collocate frequency, E11 = R1·C1/N as in Sketch Engine (no window-span factor)") })),
    ];
    renderTable("c-table", cols, res.rows, { empty: "No collocates above the thresholds" });
    $("#c-csv").disabled = !res.rows.length;
    if (S.collView === "network") netInit();
    if (S.collView === "groups") runCollGroups();
  } catch (e) { if (live()) runFailed(e, CLEAR.coll); }
}
function collBody() {
  return { ...queryBody(), attr: $("#c-attr").value, left: +$("#c-left").value, right: +$("#c-right").value,
    within_s: $("#c-sent").checked, exclude_punct: $("#c-punct").checked, min_fab: +$("#c-minab").value || 1,
    min_fb: +$("#c-minb").value || 1, sort: $("#c-sort").value, expected: $("#c-exp").value,
    min_stat: $("#c-minstat").value.trim() === "" ? null : +$("#c-minstat").value };
}
function setCollView(v) {
  S.collView = v;
  $$("#c-view button").forEach(b => b.classList.toggle("on", b.dataset.v === v));
  $("#c-view-table").hidden = v !== "table";
  $("#c-view-network").hidden = v !== "network";
  $("#c-view-groups").hidden = v !== "groups";
  if (v === "network" && S.collRes && NET.body !== S.collBody) netInit();
  if (v === "groups" && S.q.text.trim() && S.cgKey !== qKey() + cgKey()) runCollGroups();
}

// ------------------------------------------------------------------ collocation network (GraphColl style)
const NET = { nodes: [], edges: [], byKey: new Map(), sel: null, tf: { x: 0, y: 0, k: 1 }, root: null };
const cssv = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function mix(c1, c2, t) {
  const h = c => { c = c.replace("#", ""); if (c.length === 3) c = [...c].map(x => x + x).join(""); return [0, 2, 4].map(i => parseInt(c.slice(i, i + 2), 16)); };
  const a = h(c1), b = h(c2);
  return "#" + a.map((v, i) => Math.round(v + (b[i] - v) * t).toString(16).padStart(2, "0")).join("");
}
// WCAG relative luminance of a #rrggbb colour, and the text colour (near-black or white) with the higher contrast on it
function luminance(c) {
  c = c.replace("#", ""); if (c.length === 3) c = [...c].map(x => x + x).join("");
  const [r, g, b] = [0, 2, 4].map(i => parseInt(c.slice(i, i + 2), 16) / 255).map(v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a, b) => { const x = luminance(a), y = luminance(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
const inkOn = bg => contrast("#1a1c1c", bg) >= contrast("#ffffff", bg) ? "#1a1c1c" : "#ffffff";
// America and america are two words of the network; only the word searched is recognised in any case
const netKey = (attr, item) => NET.single && item.toLowerCase() === NET.root.label.toLowerCase() ? "__root" : attr + ":" + item;
function netInit() {
  const res = S.collRes;
  if (!res) return;
  NET.nodes = []; NET.edges = []; NET.byKey = new Map(); NET.sel = null; NET.tf = { x: 0, y: 0, k: 1 };
  NET.attr = res.attr; NET.body = S.collBody; NET.cql = res.cql; NET.sub = res._ask.sub; NET.filter = res._ask.filter; NET.cpn = res.cpn;
  const text = NET.body.query.trim();
  NET.single = NET.body.qtype !== "cql" && text.split(/\s+/).length === 1 && !/[*?]/.test(text);
  const root = { key: "__root", label: text, x: 0, y: 0, level: 0, expanded: true, isRoot: true, f_a: res.f_a };
  NET.root = root;
  NET.nodes.push(root); NET.byKey.set(root.key, root);
  netAddChildren(root, res.rows.slice(0, +$("#n-k").value || 12), res.sort || $("#c-sort").value);
  netFit();
  netSelect(root);
  netDraw();
}
function netAddChildren(parent, rows, sort) {
  const sortKey = NET.body?.sort || "logdice";
  rows = rows.filter(r => netKey(NET.attr, r.item) !== parent.key && collScore(r, sortKey) !== null);
  if (!rows.length) return;
  const sc = rows.map(r => collScore(r, sortKey));
  const lo = Math.min(...sc), hi = Math.max(...sc);
  const norm = v => hi > lo ? (v - lo) / (hi - lo) : 1;
  const fmax = Math.max(...rows.map(r => r.f_ab));
  const isRoot = parent.isRoot;
  const away = isRoot ? 0 : Math.atan2(parent.y - NET.root.y, parent.x - NET.root.x);
  const base = isRoot ? 1 : 0.95;
  const before = new Set(NET.nodes.map(n => n.key));
  const place = (group, center, spread) => {
    const g = group.slice().sort((a, b) => collScore(b, sortKey) - collScore(a, sortKey));
    const n = g.length;
    const offsets = g.map((_, i) => (i === 0 ? 0 : (i % 2 ? 1 : -1) * Math.ceil(i / 2))).map(o => n > 1 ? o * spread / Math.max(1, n - 1) * 2 : 0);
    g.forEach((r, i) => {
      const ang = center + offsets[i];
      const d = (110 + 230 * (1 - norm(collScore(r, sortKey)))) * base;
      netLink(parent, r, parent.x + d * Math.cos(ang), parent.y + d * Math.sin(ang), Math.log1p(r.f_ab) / Math.log1p(fmax), sortKey);
    });
  };
  if (isRoot) {
    const left = rows.filter(r => r.left > r.right), right = rows.filter(r => !(r.left > r.right));
    place(left, Math.PI, Math.min(1.25, 0.18 * left.length));
    place(right, 0, Math.min(1.25, 0.18 * right.length));
  } else {
    place(rows, away, Math.min(1.5, 0.2 * rows.length));
  }
  netRelax(NET.nodes.filter(n => !before.has(n.key)));
}
function netFit() {
  if (!NET.nodes.length) return;
  const xs = NET.nodes.map(n => n.x), ys = NET.nodes.map(n => n.y);
  const x0 = Math.min(...xs) - 70, x1 = Math.max(...xs) + 70, y0 = Math.min(...ys) - 30, y1 = Math.max(...ys) + 30;
  const k = Math.min(1.4, Math.max(0.3, Math.min(1120 / (x1 - x0), 660 / (y1 - y0))));
  NET.tf = { k, x: -((x0 + x1) / 2) * k, y: -((y0 + y1) / 2) * k };
}
function netRelax(fresh) {
  // push newly placed words apart from every other word (simple collision avoidance)
  const w = n => Math.max(34, n.label.length * 7.6 + 18);
  for (let it = 0; it < 40; it++) {
    let moved = false;
    for (const a of fresh) for (const b of NET.nodes) {
      if (a === b) continue;
      const dx = a.x - b.x, dy = a.y - b.y;
      const minX = (w(a) + w(b)) / 2 + 6, minY = 30;
      if (Math.abs(dx) < minX && Math.abs(dy) < minY) {
        const push = (minY - Math.abs(dy)) / 2 + 1;
        a.y += dy >= 0 ? push : -push;
        moved = true;
      }
    }
    if (!moved) break;
  }
}
function netLink(parent, r, x, y, shade, sortKey) {
  const key = netKey(NET.attr, r.item);
  let n = NET.byKey.get(key);
  if (!n) {
    n = { key, label: r.item, x, y, level: parent.level + 1, expanded: false, shade, parent: parent.key };
    NET.nodes.push(n); NET.byKey.set(key, n);
  }
  if (!NET.edges.some(e => (e.a === parent.key && e.b === key) || (e.a === key && e.b === parent.key)))
    NET.edges.push({ a: parent.key, b: key, score: collScore(r, sortKey), f_ab: r.f_ab, left: r.left, right: r.right, shade, stat: sortKey });
}
async function netExpand(node) {
  if (node.expanded) return;
  const k = +$("#n-k").value || 12;
  const body = { ...NET.body, query: `[${NET.attr}=="${lit(node.label)}"]`, qtype: "cql", filter: null, limit: k };
  const net = NET.nodes, live = latest("netExpand:" + node.key);
  try {
    const res = await api("/api/collocations", body);
    if (!live() || NET.nodes !== net) return;       // another network is shown now
    node.expanded = true;
    netAddChildren(node, res.rows.slice(0, k + 1));
    netFit();
    netDraw();
    netSelect(node);
  } catch (e) { if (NET.nodes === net) showError(e.message); }
}
function netDraw() {
  const box = $("#net");
  const ns = "http://www.w3.org/2000/svg";
  let svg = box.querySelector("svg");
  if (!svg) {
    svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "-560 -330 1120 660");
    box.append(svg);
    netBindEvents(svg);
  }
  svg.replaceChildren();
  const g = document.createElementNS(ns, "g");
  g.setAttribute("transform", `translate(${NET.tf.x} ${NET.tf.y}) scale(${NET.tf.k})`);
  svg.append(g);
  const col = { light: cssv("--secondary-container") || "#cce5dc", dark: cssv("--primary") || "#024127", line: cssv("--outline-variant") || "#bfc9c4",
    node: cssv("--node") || "#693527", ink: cssv("--on-surface") || "#1a1c1c", sel: cssv("--surface-tint") || "#29695b", bg: cssv("--surface-lowest") || "#fff" };
  const degree = {};
  for (const e of NET.edges) { degree[e.a] = (degree[e.a] || 0) + 1; degree[e.b] = (degree[e.b] || 0) + 1; }
  for (const e of NET.edges) {
    const a = NET.byKey.get(e.a), b = NET.byKey.get(e.b);
    const l = svgEl(g, "line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: col.line, "stroke-width": a.isRoot ? 1.6 : 1.1 });
    svgEl(l, "title", {}, `${a.label} — ${b.label}: ${collStatName(e.stat)} ${fmtNum(e.score, COLL_STATS[e.stat]?.dec ?? 2)}, co-freq ${fmtInt(e.f_ab)} (L ${e.left} / R ${e.right})`);
  }
  for (const n of NET.nodes) {
    const w = Math.max(34, n.label.length * (n.isRoot ? 9.5 : 7.6) + 18), h = n.isRoot ? 32 : 24;
    const grp = svgEl(g, "g", { class: "nd", transform: `translate(${n.x} ${n.y})`, "data-key": n.key });
    let t = Math.min(1, Math.max(0, n.shade ?? 0.5)), fill = n.isRoot ? col.node : mix(col.light, col.dark, t);
    // mid-tones give no label colour 4.5:1 (WCAG AA): move them toward the nearer end of the scale
    for (let i = 0; !n.isRoot && i < 20 && contrast(inkOn(fill), fill) < 4.5; i++) { t = t < 0.5 ? Math.max(0, t - 0.05) : Math.min(1, t + 0.05); fill = mix(col.light, col.dark, t); }
    const shared = !n.isRoot && (degree[n.key] || 0) >= 2;
    svgEl(grp, "rect", { x: -w / 2, y: -h / 2, width: w, height: h, rx: h / 2, fill,
      stroke: NET.sel === n ? col.sel : shared ? col.node : "none", "stroke-width": NET.sel === n ? 3 : shared ? 2 : 0 });
    if (n.expanded && !n.isRoot) svgEl(grp, "circle", { cx: w / 2 - 4, cy: -h / 2 + 4, r: 3.5, fill: col.node });
    svgEl(grp, "text", { x: 0, y: 4.5, "text-anchor": "middle", "font-size": n.isRoot ? 15 : 12.5, "font-weight": n.isRoot ? 700 : 600, fill: inkOn(fill) }, n.label);
    svgEl(grp, "title", {}, n.isRoot ? `${n.label} (${fmtInt(n.f_a)} hits)` : `${n.label}${n.expanded ? " (expanded)" : " — double-click to expand"}`);
  }
}
function netBindEvents(svg) {
  let drag = null;
  const toWorld = (ev) => {
    const pt = svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
    const p = pt.matrixTransform(svg.getScreenCTM().inverse());
    return { x: (p.x - NET.tf.x) / NET.tf.k, y: (p.y - NET.tf.y) / NET.tf.k, sx: p.x, sy: p.y };
  };
  svg.addEventListener("pointerdown", ev => {
    const nd = ev.target.closest(".nd");
    const w = toWorld(ev);
    if (nd) {
      const n = NET.byKey.get(nd.dataset.key);
      drag = { type: "node", n, dx: w.x - n.x, dy: w.y - n.y, moved: false };
    } else drag = { type: "pan", sx: w.sx, sy: w.sy, tx: NET.tf.x, ty: NET.tf.y, moved: false };
    svg.setPointerCapture(ev.pointerId);
    svg.classList.add("dragging");
  });
  svg.addEventListener("pointermove", ev => {
    if (!drag) return;
    const w = toWorld(ev);
    if (drag.type === "node") {
      const nx = w.x - drag.dx, ny = w.y - drag.dy;
      if (Math.abs(nx - drag.n.x) + Math.abs(ny - drag.n.y) > 0.5) drag.moved = true;
      drag.n.x = nx; drag.n.y = ny;
    } else {
      NET.tf.x = drag.tx + (w.sx - drag.sx); NET.tf.y = drag.ty + (w.sy - drag.sy);
      drag.moved = true;
    }
    netDraw();
  });
  let lastClick = { key: null, t: 0 };
  svg.addEventListener("pointerup", () => {
    if (drag && drag.type === "node" && !drag.moved) {
      const now = Date.now();
      // the SVG is redrawn on every click, so double-clicks are detected here rather than with "dblclick"
      if (lastClick.key === drag.n.key && now - lastClick.t < 400) { netExpand(drag.n); lastClick = { key: null, t: 0 }; }
      else { lastClick = { key: drag.n.key, t: now }; netSelect(drag.n); }
    }
    drag = null;
    svg.classList.remove("dragging");
  });
  svg.addEventListener("wheel", ev => {
    ev.preventDefault();
    const w = toWorld(ev);
    const k = Math.min(4, Math.max(0.25, NET.tf.k * (ev.deltaY < 0 ? 1.12 : 1 / 1.12)));
    NET.tf.x = w.sx - w.x * k; NET.tf.y = w.sy - w.y * k; NET.tf.k = k;
    netDraw();
  }, { passive: false });
}
function netSelect(n) {
  NET.sel = n;
  netDraw();
  const side = $("#net-side");
  const links = NET.edges.filter(e => e.a === n.key || e.b === n.key);
  const sub = NET.sub;
  const kv = [];
  if (n.isRoot) kv.push(["Hits", fmtInt(n.f_a)], ["Collocates shown", fmtInt(links.length)]);
  else {
    const e = links.find(l => l.a === n.parent || l.b === n.parent) || links[0];
    const par = NET.byKey.get(n.parent);
    kv.push(["Collocate of", par ? par.label : "–"], [collStatName(e.stat), fmtNum(e.score, COLL_STATS[e.stat]?.dec ?? 2)], ["Co-frequency", fmtInt(e.f_ab)], ["Left / right", `${fmtInt(e.left)} / ${fmtInt(e.right)}`]);
    if (links.length > 1) kv.push(["Linked to", links.map(l => NET.byKey.get(l.a === n.key ? l.b : l.a).label).join(", ")]);
  }
  const conc = () => {
    if (n.isRoot) return concordanceFor(NET.cql, sub, NET.filter);
    const par = NET.byKey.get(n.parent);
    const parentCql = par.isRoot ? NET.cql : `[${NET.attr}=="${lit(par.label)}"]`;
    concordanceFor(parentCql, sub, { mode: "pos", attr: NET.attr, value: rxEscape(n.label), left: NET.body.left, right: NET.body.right, prev: par.isRoot ? NET.filter : null });
  };
  side.replaceChildren(
    el("h3", {}, n.label),
    el("div", { class: "kv" }, kv.flatMap(([k, v]) => [el("span", {}, k), el("span", {}, v)])),
    el("div", { class: "row" },
      !n.expanded ? el("button", { class: "btn primary small", onclick: () => netExpand(n) }, "Expand") : null,
      el("button", { class: "btn small", onclick: conc }, n.isRoot ? "Concordance" : "Lines with both"),
      !n.isRoot ? el("button", { class: "btn small", onclick: () => concordanceFor(`[${NET.attr}=="${lit(n.label)}"]`, sub) }, "Concordance of this word") : null));
}
function netExportSvg() {
  const svg = $("#net svg");
  if (!svg) return;
  const c = svg.cloneNode(true);
  c.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  c.setAttribute("width", "1120"); c.setAttribute("height", "660");
  const st = document.createElementNS("http://www.w3.org/2000/svg", "style");
  st.textContent = "text{font-family:Manrope,Arial,sans-serif}";
  c.prepend(st);
  // the settings of the network, as the collocation parameters notation (Brezina, McEnery & Wattam 2015)
  if (NET.cpn) svgEl(c, "text", { x: -550, y: 320, "font-size": 11, fill: "#3f4945" }, `CPN: ${NET.cpn}`);
  download(new Blob([new XMLSerializer().serializeToString(c)], { type: "image/svg+xml" }), "collocation_network.svg");
}

// ------------------------------------------------------------------ collocates by group
function cgGroups() {
  const v = $("#cg-by").value;
  if (v === "__subc") return { group_subcorpora: $$("#cg-subcs input:checked").map(i => i.value) };
  return { group_attr: v.replace(/^attr:/, "") };
}
const cgKey = () => JSON.stringify([cgGroups(), $("#cg-top").value, collBody()]);
function buildCgOptions() {
  const sel = $("#cg-by");
  fillGroupSelect(sel, 8);
  const box = $("#cg-subcs");
  subcTicks(box);
  box.hidden = sel.value !== "__subc";
}
async function runCollGroups() {
  if (!S.q.text.trim()) { showError("Type a query first."); return; }
  const g = cgGroups();
  if (g.group_subcorpora && g.group_subcorpora.length < 2) { showError("Tick at least two subcorpora."); return; }
  showError("");
  const live = latest("cg"), q = ask(), key = qKey() + cgKey(), body = { ...collBody(), ...g, top_n: +$("#cg-top").value || 25 };
  try {
    const res = await api("/api/collocations/groups", body);
    if (!live()) return;
    res._ask = q; res._body = body;
    S.cgRes = res; S.cgKey = key;
    renderCollGroups();
  } catch (e) { if (live()) runFailed(e, CLEAR.cg); }
}
function renderCollGroups() {
  const res = S.cgRes;
  if (!res) return;
  const filter = $("#cg-filter").value;
  const n = res.groups.length;
  const rows = res.rows.filter(r => filter === "all" || (filter === "key" ? r.key_for : r.shared === n));
  const statName = collStatName(res.sort);
  $("#cg-summary").replaceChildren(`${fmtInt(res.rows.length)} collocates (top ${res.top_n} of each group${res.min_stat == null ? "" : ` with ${statName} ≥ ${res.min_stat}`}, union); `,
    ...res.groups.flatMap((g, i) => [i ? "; " : "", el("b", {}, g.label), ` ${fmtInt(g.f_a)} hits`]), `; ${res.ms} ms`,
    res.overlap_docs ? `; ${fmtInt(res.overlap_docs)} documents are in more than one group, so no collocate is tested as key for a group (the group and the others pooled would share co-occurrences)` : "");
  const lines = (gi, item) => {
    const b = res._body, g = res.groups[gi];
    const flt = { mode: "pos", attr: res.attr, value: rxEscape(item), left: b.left, right: b.right, prev: res._ask.filter };
    if (g.subcorpus) concordanceFor(res.cql, g.subcorpus, flt);
    else concordanceFor(withDoc(res.cql, b.group_attr, g.label === "(none)" ? "" : g.label), res._ask.sub, flt);
  };
  const t = $("#cg-table");
  t.replaceChildren(
    el("thead", {},
      el("tr", {}, el("th", {}, ""), ...res.groups.map(g => el("th", { colspan: 3, class: "grp sep" }, g.label)), el("th", { class: "sep" }, "")),
      el("tr", {}, el("th", {}, "Collocate"), ...res.groups.flatMap(() => [el("th", { class: "num sep" }, "f"), el("th", { class: "num" }, statName), el("th", {}, "")]),
        el("th", { class: "sep" }, "Key for (Log Ratio)"))),
    el("tbody", {}, rows.length ? rows.map(r => el("tr", {},
      el("td", {}, el("b", {}, r.item)),
      ...r.groups.flatMap((g, gi) => {
        const isKey = r.key_for === res.groups[gi].label;
        return [el("td", { class: "num sep" + (g.f_ab ? "" : " miss") }, fmtInt(g.f_ab)),
          el("td", { class: "num" + (isKey ? " key" : "") + (g.score === null ? " miss" : "") }, g.score === null ? "–" : fmtNum(g.score, 2)),
          el("td", { class: "pn" }, g.f_ab ? pnButtons(() => lines(gi, r.item)) : "")];
      }),
      el("td", { class: "sep" }, r.key_for ? `${r.key_for} (${fmtNum(r.groups[res.groups.findIndex(g => g.label === r.key_for)].log_ratio, 2)})` : "–")))
      : [el("tr", {}, el("td", { colspan: 2 + 3 * n, class: "empty" }, "No collocates for this filter"))]));
  $("#cg-csv").disabled = !res.rows.length;
}
function exportCollGroups() {
  const res = S.cgRes;
  if (!res) return;
  const head = ["collocate", ...res.groups.flatMap(g => [`${g.label}_f`, `${g.label}_${res.sort}`, `${g.label}_LL`, `${g.label}_p`, `${g.label}_LogRatio`]), "key_for"];
  const lines = res.rows.map(r => [r.item, ...r.groups.flatMap(g => [g.f_ab, g.score ?? "", g.ll ?? "", g.p ?? "", g.log_ratio ?? ""]), r.key_for || ""].map(csvCell).join(","));
  saveCsv(csvNote(res, ...(res.min_stat == null ? [] : [`${res.sort} >= ${res.min_stat}`]), `Bonferroni alpha ${res.alpha}`) + [head.map(csvCell).join(","), ...lines].join("\n"), "collocates_by_group.csv");
}

// ------------------------------------------------------------------ compare groups
function cmpGroups() {
  const v = $("#cmp-by").value;
  if (v === "__subc") return { group_subcorpora: $$("#cmp-subcs input:checked").map(i => i.value) };
  return { group_attr: v.replace(/^attr:/, "") };
}
const cmpKey = () => JSON.stringify([cmpGroups(), $("#cmp-min").value, $("#cmp-boot").value, $("#cmp-units").value]);
function buildCmpOptions() {
  const sel = $("#cmp-by");
  fillGroupSelect(sel, 12);
  unitObsOptions($("#cmp-units"));
  const box = $("#cmp-subcs");
  subcTicks(box, "No subcorpora yet: create some in Subcorpora.");
  box.hidden = sel.value !== "__subc";
}
async function runCmp() {
  if (!S.q.text.trim()) { showError("Type a query first."); return; }
  const g = cmpGroups();
  if (g.group_subcorpora && g.group_subcorpora.length < 2) { showError("Tick at least two subcorpora."); return; }
  showError("");
  const live = latest("cmp"), q = ask(), key = qKey() + cmpKey();
  try {
    const res = await api("/api/compare", { ...queryBody(), ...g, min_size: +$("#cmp-min").value || 0, n_boot: +$("#cmp-boot").value, cluster: $("#cmp-units").value });
    if (!live()) return;
    res._ask = q;
    S.ranFor.cmp = key;
    renderCmp(res);
  } catch (e) { if (live()) runFailed(e, CLEAR.cmp); }
}
function boxPlot(groups, o = {}) {
  const W = 1100, rowH = 46, padL = 160, padR = 30, top = 10;
  const H = top + groups.length * rowH + 52;
  const pooled = o.pooled || (g => g.pm);
  const descOf = o.desc || (g => g.desc);
  const fmtTick = o.fmt || ((v, t) => numFmt(v, tickDec(t)));
  const hi = Math.max(1e-9, ...groups.map(g => descOf(g) ? Math.max(descOf(g).whisker_hi, pooled(g) ?? 0, descOf(g).mean) : 0));
  let min = 0;
  if (o.zoom) {
    const lo = Math.min(...groups.map(g => descOf(g) ? Math.min(descOf(g).whisker_lo, pooled(g) ?? Infinity, descOf(g).mean) : Infinity));
    min = Math.max(0, lo - (hi - lo) * 0.08);
  }
  const max = min + (hi - min) * 1.05 || 1;
  const x = v => padL + (W - padL - padR) * (v - min) / (max - min);
  groups = groups.map(g => ({ ...g, desc: descOf(g), pm: pooled(g) }));
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "boxplot");
  const add = (tag, attrs, text) => { const e = document.createElementNS(ns, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text !== undefined) e.textContent = text; svg.append(e); return e; };
  const axisY = top + groups.length * rowH + 6;
  const span = max - min;
  const step = Math.pow(10, Math.floor(Math.log10(span / 4)));
  const tick = [1, 2, 2.5, 5, 10].map(m => m * step).find(t => span / t <= 6) || step * 10;
  // ticks are whole multiples of the step (no rounding drift; + 0 turns -0 into 0, never shown as "-0")
  for (let k = Math.ceil(min / tick - 1e-9), v = k * tick + 0; v <= max + 1e-12; k++, v = k * tick + 0) {
    add("line", { x1: x(v), x2: x(v), y1: top, y2: axisY, stroke: "var(--surface-container)" });
    add("text", { x: x(v), y: axisY + 16, "text-anchor": "middle" }, fmtTick(v, tick));
  }
  groups.forEach((g, i) => {
    const cy = top + i * rowH + rowH / 2;
    add("text", { x: padL - 12, y: cy + 4, "text-anchor": "end", class: "lab" }, g.label);
    const d = g.desc;
    if (!d) return;
    add("line", { x1: x(d.whisker_lo), x2: x(d.q1), y1: cy, y2: cy, stroke: "var(--outline)" });
    add("line", { x1: x(d.q3), x2: x(d.whisker_hi), y1: cy, y2: cy, stroke: "var(--outline)" });
    for (const w of [d.whisker_lo, d.whisker_hi]) add("line", { x1: x(w), x2: x(w), y1: cy - 7, y2: cy + 7, stroke: "var(--outline)" });
    add("rect", { x: x(d.q1), y: cy - 13, width: Math.max(1, x(d.q3) - x(d.q1)), height: 26, rx: 3, fill: "var(--secondary-container)", stroke: "var(--surface-tint)" });
    add("line", { x1: x(d.median), x2: x(d.median), y1: cy - 13, y2: cy + 13, stroke: "var(--primary)", "stroke-width": 2.5 });
    const m = x(d.mean);
    add("path", { d: `M${m} ${cy - 5} L${m + 5} ${cy} L${m} ${cy + 5} L${m - 5} ${cy} Z`, fill: "var(--node)" });
    if (g.pm === null || g.pm === undefined) return;
    const p = x(g.pm);
    add("path", { d: `M${p} ${cy - 21} L${p + 5} ${cy - 14} L${p - 5} ${cy - 14} Z`, fill: "var(--primary)" });
  });
  add("text", { x: (padL + W - padR) / 2, y: H - 4, "text-anchor": "middle" }, o.axis || `${rfLong()} ${unitLabel()}, per document`);
  return svg;
}
function renderCmp(res) {
  const ul = unitLabel(res.unit);
  // the box plot and the group table show the relative frequencies in the chosen base
  const rfDesc = d => d && Object.fromEntries(Object.entries(d).map(([k, v]) => [k, ["n", "outliers"].includes(k) ? v : rf(v)]));
  const groups = res.groups.map(g => ({ ...g, pm: rf(g.pm), desc: rfDesc(g.desc) }));
  $("#cmp-summary").replaceChildren(el("b", {}, fmtInt(res.total_hits)), ` hits for `, el("code", {}, res.cql), `; ${res._ask.subName}; ${res.groups.length} groups, ${res.pairs.length} pairs (Bonferroni ×${res.n_pairs}); ${res.ms} ms`,
    res.excluded_small ? `; ${fmtInt(res.excluded_small)} documents under ${fmtInt(res.min_size)} ${ul} left out` : "");
  const cards = $("#cmp-stats");
  cards.replaceChildren();
  const card = (k, v, title, warn) => cards.append(el("div", { class: "stat" + (warn ? " warn" : ""), title: title || "" }, el("div", { class: "k" }, k), el("div", { class: "v" }, v)));
  const un = unitsNoun(res.units), uu = res.units?.attr ? res.units.label : "Documents";
  unitsCard(card, res.units, "Text-level tests");
  if (res.kruskal) card(`Kruskal-Wallis (text level, df = ${res.kruskal.df})`, `H = ${fmtNum(res.kruskal.h, 2)}; p = ${fmtP(res.kruskal.p)}; ε² = ${fmtNum(res.kruskal.epsilon2, 3)}`,
    `Do the groups differ in frequency per ${un}? ε² (Tomczak & Tomczak 2014): ≈ .01 small, .08 medium, .26 large.`);
  if (res.overlap_docs) card("Warning", overlapWarn(res.overlap_docs), "The tests assume independent samples. Tests of the other pairs are not affected.", true);
  $("#cmp-plot-card").hidden = false;
  $("#cmp-plot-title").textContent = `Relative frequency per ${un}`;
  $("#cmp-plot").replaceChildren(boxPlot(groups, { axis: `${rfLong()} ${ul}, per ${un}` }));
  renderTable("cmp-groups", [
    { key: "label", label: "Group" },
    { key: "docs", label: "Documents", num: true, fmt: r => fmtInt(r.docs) },
    { key: "docs_with_hits", label: "With hits", num: true, fmt: r => `${fmtInt(r.docs_with_hits)} (${fmtNum(100 * r.docs_with_hits / Math.max(1, r.docs), 0)}%)` },
    ...(res.units?.attr ? [{ key: "units", label: uu, num: true, fmt: r => fmtInt(r.units), title: "Units of observation of the text-level tests" },
      { key: "units_with_hits", label: "With hits", num: true, fmt: r => `${fmtInt(r.units_with_hits)} (${fmtNum(100 * r.units_with_hits / Math.max(1, r.units), 0)}%)` }] : []),
    { key: "hits", label: "Hits", num: true, fmt: r => fmtInt(r.hits) },
    { key: "size", label: cap(ul), num: true, fmt: r => fmtInt(r.size) },
    { key: "pm", label: `${rfShort()} (pooled)`, num: true, fmt: r => fmtNum(r.pm, rfDec(2)), title: "Corpus-level: all hits of the group / its size" },
    { key: "mean", label: `Mean ${rfShort()} / ${un}`, num: true, sortVal: r => r.desc?.mean ?? 0, fmt: r => fmtNum(r.desc?.mean, rfDec(2)), csv: r => r.desc?.mean },
    { key: "median", label: `Median ${rfShort()} / ${un}`, num: true, sortVal: r => r.desc?.median ?? 0, fmt: r => fmtNum(r.desc?.median, rfDec(2)), csv: r => r.desc?.median },
    { key: "sd", label: `SD (${rfShort()})`, num: true, sortVal: r => r.desc?.sd ?? 0, fmt: r => fmtNum(r.desc?.sd, rfDec(2)), csv: r => r.desc?.sd },
  ], groups);

  const t = $("#cmp-pairs");
  const boot = res.n_boot > 0;
  const sig = p => p !== undefined && p !== null && p <= 0.05;
  const pcell = (p, extra = "") => el("td", { class: "num" + (sig(p) ? " sig" : "") + extra }, fmtP(p));
  const ci = (v, lo, hi) => `${fmtNum(v, 2)} ${ivl(fmtNum(lo, 2), fmtNum(hi, 2))}`;
  t.replaceChildren(
    el("thead", {},
      el("tr", {}, el("th", { colspan: 3 }, ""), el("th", { colspan: 3, class: "grp sep" }, "Token level (all hits pooled)"),
        el("th", { colspan: boot ? 9 : 6, class: "grp sep" }, `Text level (frequency per ${un})`)),
      el("tr", {}, el("th", {}, "Pair"), el("th", { class: "num" }, `${rfShort()} A`), el("th", { class: "num" }, `${rfShort()} B`),
        el("th", { class: "num sep", title: "Log-likelihood, signed (+ = more frequent in A)" }, "LL"), el("th", { class: "num" }, "p (Bonf.)"),
        el("th", { class: "num", title: "log2 of the ratio of relative frequencies, 95% CI (Poisson approximation)" }, "Log Ratio [95% CI]"),
        el("th", { class: "num sep", title: `Mann-Whitney U on the frequencies per ${un}` }, "U"), el("th", { class: "num" }, "p (Bonf.)"),
        el("th", { class: "num", title: "Rank-biserial correlation (+ = A tends higher)" }, "r"),
        el("th", { class: "num", title: `Welch's t-test on the frequencies per ${un}` }, "Welch p (Bonf.)"),
        el("th", { class: "num", title: `Cohen's d on the frequencies per ${un}` }, "d"),
        el("th", { class: "num", title: `Difference of the mean frequency per ${un} (${rfLong()} ${ul})` }, `Δ mean (${rfShort()})`),
        boot ? el("th", { class: "num", title: `Bootstrap over ${unitsName(res.units).toLowerCase()} (resampled with replacement within each group): 95% CI of the log2 ratio of pooled frequencies` }, "Bootstrap log2 CI") : null,
        boot ? el("th", { class: "num", title: `Bootstrap test of Lijffijt et al. (2016) on the pooled frequencies` }, "Boot. p (Bonf.)") : null,
        boot ? el("th", { class: "num", title: `Permutation test: the ${unitsName(res.units).toLowerCase()} are relabelled between the two groups (all relabellings when there are at most ${fmtInt(res.n_boot)}, otherwise ${fmtInt(res.n_boot)} random ones); statistic: difference of pooled frequencies divided by its standard error (Janssen 1997; Chung & Romano 2013). Exact level when units are exchangeable under H0.` }, "Perm. p (Bonf.)") : null)),
    el("tbody", {}, res.pairs.map(r => el("tr", {},
      el("td", {}, el("b", {}, r.a), " vs ", el("b", {}, r.b), r.shared_docs ? el("span", { class: "dim", title: `${fmtInt(r.shared_docs)} shared documents: the two samples are not independent` }, " (not tested)") : ""),
      el("td", { class: "num" }, fmtRf(r.pm_a, 1)), el("td", { class: "num" }, fmtRf(r.pm_b, 1)),
      el("td", { class: "num sep" }, fmtNum(r.ll, 2)), pcell(r.ll_p_adj), el("td", { class: "num" }, r.shared_docs ? fmtNum(r.lr, 2) : ci(r.lr, r.lr_lo, r.lr_hi)),
      el("td", { class: "num sep" }, fmtNum(r.mw_u, 0)), pcell(r.mw_p_adj), el("td", { class: "num" }, fmtNum(r.r_rb, 2)),
      pcell(r.welch_p_adj), el("td", { class: "num" }, fmtNum(r.cohen_d, 2)), el("td", { class: "num" }, fmtRf(r.mean_a - r.mean_b, 1)),
      boot ? el("td", { class: "num" }, r.boot_p === null || r.boot_p === undefined ? "–" : ivl(fmtNum(r.boot_lr_lo ?? -Infinity, 2), fmtNum(r.boot_lr_hi ?? Infinity, 2))) : null,
      boot ? pcell(r.boot_p_adj) : null,
      boot ? pcell(r.perm_p_adj) : null))));
  S.cmpRes = res;
  $("#cmp-csv").disabled = false;
  const notes = [el("p", {}, `Bold p-values are ≤ .05 after Bonferroni correction. Token-level tests treat every token as independent; text-level tests treat each ${un} as one observation, which accounts for the fact that some texts use a word much more than others (Lijffijt et al. 2016).` +
    (res.units?.attr ? ` Documents are nested in ${res.units.label.toLowerCase()} units, so the ${un} rather than the document is the independent observation.` : ""))];
  if (res.units?.few_units && boot) notes.push(el("p", {}, el("b", {}, `Few ${res.units.attr ? un + " units" : "documents"} per group (smallest group: ${res.units.min_units}). `),
    "With fewer than about 20 units per group the bootstrap test rejects too often (in simulations at α = .05: about 10–11% with 6 units per group, 8% with 12, 6–7% with 20–24) and its confidence interval is too narrow. The permutation test compares the same pooled frequencies and keeps its nominal level when the units of the two groups are exchangeable under H0: use its p-value."));
  const unstable = res.pairs.filter(r => sig(r.ll_p_adj) && !(boot ? sig(r.perm_p_adj) : sig(r.welch_p_adj)));
  const opposite = res.pairs.filter(r => sig(r.ll_p_adj) && sig(r.mw_p_adj) && Math.sign(r.ll) !== Math.sign(r.r_rb) && r.r_rb !== 0);
  if (unstable.length) notes.push(el("p", {}, el("b", {}, "Significant at token level only: " + unstable.map(r => `${r.a} vs ${r.b}`).join(", ") + ". "),
    `The pooled difference is not significant once ${unitsName(res.units).toLowerCase()} rather than tokens are the observations${boot ? " (permutation test)" : " (Welch's t)"}: it is probably driven by a few texts. Check them with Frequency → documents.`));
  if (opposite.length) notes.push(el("p", {}, el("b", {}, "Opposite directions: " + opposite.map(r => `${r.a} vs ${r.b}`).join(", ") + ". "),
    `The pooled frequency is higher in one group, but most ${un} units of that group use the query less (Mann-Whitney): a few with many hits outweigh the rest.`));
  $("#cmp-notes").replaceChildren(...notes);
}
function exportCmp() {
  const r = S.cmpRes;
  if (!r) return;
  const cols = ["a", "b", "shared_docs", "pm_a", "pm_b", "ll", "ll_p", "ll_p_adj", "lr", "lr_lo", "lr_hi", "mw_u", "mw_p", "mw_p_adj", "r_rb", "welch_t", "welch_p", "welch_p_adj", "cohen_d", "mean_a", "mean_b", "median_a", "median_b", "boot_lr_lo", "boot_lr_hi", "boot_p", "boot_p_adj", "perm_p", "perm_p_adj", "perm_exact", "perm_n"];
  // relative frequencies (per million in the response) in the chosen base, named after it
  const RF = { pm_a: `${rfTag()}_a`, pm_b: `${rfTag()}_b`, mean_a: `mean_${rfTag()}_a`, mean_b: `mean_${rfTag()}_b`, median_a: `median_${rfTag()}_a`, median_b: `median_${rfTag()}_b` };
  const csv = [cols.map(c => RF[c] || c).join(","), ...r.pairs.map(p => cols.map(c => csvCell(RF[c] ? rf(p[c]) : p[c])).join(","))].join("\n");
  const g = csvOf(S.tables["cmp-groups"].cols, S.tables["cmp-groups"].rows);
  saveCsv(`${csvNote(r, csvBase(r.unit))}# groups\n${g}\n\n# pairs (Bonferroni over ${r.n_pairs})\n${csv}\n`, "compare_groups.csv");
}

// ------------------------------------------------------------------ lexical diversity
function dvGroups() {
  const v = $("#dv-by").value;
  if (v === "__subc") return { group_subcorpora: $$("#dv-subcs input:checked").map(i => i.value) };
  if (v === "") return {};
  return { group_attr: v.replace(/^attr:/, "") };
}
const dvKey = () => JSON.stringify([S.defs, dvGroups(), $("#dv-attr").value, $("#dv-unit").value, $("#dv-win").value, $("#dv-min").value, $("#subc").value, $("#dv-units").value]);
function buildDvOptions() {
  const sel = $("#dv-by");
  fillGroupSelect(sel, 40, { none: true, keep: !!S.dvByTouched });
  unitObsOptions($("#dv-units"));
  const box = $("#dv-subcs");
  subcTicks(box);
  box.hidden = sel.value !== "__subc";
}
async function runDiv() {
  const g = dvGroups();
  if (g.group_subcorpora && g.group_subcorpora.length < 2) { showError("Tick at least two subcorpora."); return; }
  showError("");
  $("#dv-summary").replaceChildren("Computing…");
  const live = latest("div"), q = ask(), key = dvKey();
  try {
    const res = await api("/api/diversity", { subcorpus: $("#subc").value || null, attr: $("#dv-attr").value, unit: $("#dv-unit").value,
      window: +$("#dv-win").value || 500, min_size: +$("#dv-min").value || 0, cluster: $("#dv-units").value, ...g });
    if (!live()) return;
    res._ask = q;
    S.dvRes = res; S.dvKey = key;
    renderDiv();
  } catch (e) { if (live()) runFailed(e, CLEAR.div); }
}
const DV_UNIT = { tokens: "tokens", words: "words", nopunctnum: "words", alpha: "letter-only words" };
function renderDiv() {
  const res = S.dvRes;
  if (!res) return;
  const metric = S.dvMetric || "mattr";
  const mname = metric === "mattr" ? `MATTR (w = ${res.window})` : "Über index";
  const ul = DV_UNIT[res.unit] || res.unit;
  const typeName = { lc: "word forms", word: "case-sensitive forms", lemma: "lemmas" }[res.attr];
  $("#dv-summary").replaceChildren(`${res._ask.subName}; ${fmtInt(res.overall.docs)} documents; ${fmtInt(res.overall.tokens)} ${ul}; types = ${typeName}; ${res.ms} ms`,
    res.short_docs ? `; ${fmtInt(res.short_docs)} documents shorter than the window have no MATTR` : "",
    res.excluded_small ? `; ${fmtInt(res.excluded_small)} documents under ${fmtInt(res.min_size)} ${ul} left out` : "");
  const cards = $("#dv-stats");
  cards.replaceChildren();
  const card = (k, v, title, warn) => cards.append(el("div", { class: "stat" + (warn ? " warn" : ""), title: title || "" }, el("div", { class: "k" }, k), el("div", { class: "v" }, v)));
  const T = res.tests[metric];
  const un = unitsNoun(res.units);
  unitsCard(card, res.units, "The tests");
  if (res.overlap_docs) card("Warning", overlapWarn(res.overlap_docs), "The tests assume independent samples. Tests of the other pairs are not affected.", true);
  if (T?.kruskal) card(`Kruskal-Wallis on ${metric === "mattr" ? "MATTR" : "Über"} (df = ${T.kruskal.df})`, `H = ${fmtNum(T.kruskal.h, 2)}; p = ${fmtP(T.kruskal.p)}; ε² = ${fmtNum(T.kruskal.epsilon2, 3)}`,
    `Do the groups differ in lexical diversity per ${un}? ε² (Tomczak & Tomczak 2014): ≈ .01 small, .08 medium, .26 large.`);
  if (res.trend?.mattr) card(`Trend: Spearman ρ, ${attrLabel(res.trend.attr)} × MATTR`, `ρ = ${fmtNum(res.trend.mattr.rho, 3)}; p = ${fmtP(res.trend.mattr.p)}; n = ${fmtInt(res.trend.mattr.n)}`,
    `Rank correlation between each ${un}'s ${attrLabel(res.trend.attr)} and its MATTR`);
  const rows = res.groups.length ? [...res.groups, res.overall] : [res.overall];
  renderTable("dv-groups", [
    { key: "label", label: "Group", fmt: r => r.label === "All" && res.groups.length ? el("b", {}, "All") : r.label },
    { key: "docs", label: "Documents", num: true, fmt: r => fmtInt(r.docs) },
    { key: "tokens", label: cap(ul), num: true, fmt: r => fmtInt(r.tokens) },
    { key: "types", label: "Types", num: true, fmt: r => fmtInt(r.types) },
    { key: "ttr", label: "TTR", num: true, fmt: r => fmtNum(r.ttr, 4), title: "Pooled: types of the whole group / its tokens. Depends heavily on size." },
    { key: "uber", label: "Über (pooled)", num: true, fmt: r => fmtNum(r.uber, 2), title: "Über index of the group as one text" },
    { key: "uber_med", label: `Über median / ${un}`, num: true, sortVal: r => r.desc_uber?.median ?? 0, fmt: r => fmtNum(r.desc_uber?.median, 2), csv: r => r.desc_uber?.median },
    { key: "mattr", label: "MATTR (pooled)", num: true, fmt: r => fmtNum(r.mattr, 4), title: "Mean TTR over every window of the group's documents" },
    { key: "mattr_med", label: `MATTR median / ${un}`, num: true, sortVal: r => r.desc_mattr?.median ?? 0, fmt: r => fmtNum(r.desc_mattr?.median, 4), csv: r => r.desc_mattr?.median },
    { key: "mattr_sd", label: "SD", num: true, sortVal: r => r.desc_mattr?.sd ?? 0, fmt: r => fmtNum(r.desc_mattr?.sd, 4), csv: r => r.desc_mattr?.sd },
    { key: "docs_mattr", label: "Docs ≥ window", num: true, fmt: r => fmtInt(r.docs_mattr) },
  ], rows);
  // plot
  $("#dv-plot-card").hidden = false;
  $("#dv-plot-title").textContent = `${mname} per ${un}`;
  $$("#dv-metric button").forEach(b => b.classList.toggle("on", b.dataset.m === metric));
  const dk = metric === "mattr" ? "desc_mattr" : "desc_uber";
  $("#dv-plot").replaceChildren(boxPlot(rows.filter(r => r[dk]), { zoom: true, desc: r => r[dk], pooled: r => r[metric], axis: `${mname}, per ${un}`,
    fmt: (v, tick) => fmtNum(v, Math.max(0, -Math.floor(Math.log10(tick)) + (tick * 10 ** Math.floor(-Math.log10(tick)) % 1 ? 1 : 0))) }));
  // pairs
  const pairs = T?.pairs || [];
  const many = res.groups.length > 2 && !pairs.length && res.groups.filter(g => g["units_" + metric]).length > 12;
  $("#dv-pairs-wrap").hidden = !pairs.length;
  if (many) card("Pairwise comparisons", `not shown above 12 groups (${res.groups.length} here)`, "With so many pairs the Bonferroni correction leaves little power, and the table would be unreadable. Read the Kruskal-Wallis test, or compare fewer groups, for example subcorpora.", true);
  $("#dv-pairs-title").textContent = `Pairwise comparisons (${metric === "mattr" ? "MATTR" : "Über"} per ${un}, Bonferroni ×${Math.max(1, pairs.filter(p => p.mw_p_adj !== null).length)})`;
  const dg = metric === "mattr" ? 4 : 2;
  renderTable("dv-pairs", [
    { key: "pair", label: "Pair", sortVal: r => r.a + r.b, fmt: r => el("span", {}, el("b", {}, r.a), " vs ", el("b", {}, r.b)), csv: r => `${r.a} vs ${r.b}` },
    { key: "median_a", label: "Median A", num: true, fmt: r => fmtNum(r.median_a, dg) },
    { key: "median_b", label: "Median B", num: true, fmt: r => fmtNum(r.median_b, dg) },
    { key: "mw_u", label: "U", num: true, fmt: r => fmtNum(r.mw_u, 0) },
    { key: "mw_p_adj", label: "p (Bonf.)", num: true, fmt: r => el("span", { class: r.mw_p_adj !== null && r.mw_p_adj <= 0.05 ? "sig" : "" }, fmtP(r.mw_p_adj)) },
    { key: "r_rb", label: "r (rank-biserial)", num: true, fmt: r => fmtNum(r.r_rb, 2), title: "+ = A tends higher" },
    { key: "cohen_d", label: "Cohen's d", num: true, fmt: r => fmtNum(r.cohen_d, 2) },
  ], pairs);
  // documents
  const docs = res.docs;
  renderTable("dv-docs", [
    { key: "file", label: "Document" },
    ...(res.groups.length ? [{ key: "group", label: "Group" }] : []),
    { key: "tokens", label: cap(ul), num: true, fmt: r => fmtInt(r.tokens) },
    { key: "types", label: "Types", num: true, fmt: r => fmtInt(r.types) },
    { key: "ttr", label: "TTR", num: true, fmt: r => fmtNum(r.ttr, 4) },
    { key: "uber", label: "Über", num: true, fmt: r => fmtNum(r.uber, 2) },
    { key: "mattr", label: `MATTR (w = ${res.window})`, num: true, sortVal: r => r.mattr ?? -1, fmt: r => r.mattr === null ? el("span", { class: "muted", title: "Shorter than the window" }, "–") : fmtNum(r.mattr, 4) },
  ], docs);
  $("#dv-csv").disabled = false;
}
function exportDiv() {
  const r = S.dvRes;
  if (!r) return;
  const g = csvOf(S.tables["dv-groups"].cols, S.tables["dv-groups"].rows);
  const d = csvOf(S.tables["dv-docs"].cols, r.docs);
  const p = S.tables["dv-pairs"] ? csvOf(S.tables["dv-pairs"].cols, S.tables["dv-pairs"].rows) : "";
  saveCsv(`${csvNote(r, `lexical diversity: types = ${r.attr}, tokens = ${r.unit}, MATTR window = ${r.window}`)}# groups\n${g}\n\n# pairwise (${S.dvMetric || "mattr"})\n${p}\n\n# documents\n${d}\n`, "lexical_diversity.csv");
}

// ------------------------------------------------------------------ over time
const BAND_COLORS = ["#cce5dc", "#ffdbd1", "#dfe3f5", "#fbefc4", "#d9ecf6", "#eedcf2", "#e3f0cf", "#f3e0d0"];
const BIN_SIZES = [1, 2, 4, 5, 10, 25, 50, 100];
const numText = n => (NUM.locale === "fr-FR" ? String(n).replace(".", ",") : String(n));
// sizes of the periods: years or units; numbers with decimals also have sizes below 1. When 1 does not
// suit the attribute (values from 0 to 1), the first size that gives at most 20 periods is proposed.
function fillBins(sel, a, label, def = "1") {
  const prev = +sel.value, range = a?.type === "number" && a.decimals ? a.range[1] - a.range[0] : 0;
  const sizes = range ? [0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5].filter(n => range / n <= 200).concat(BIN_SIZES) : BIN_SIZES;
  sel.replaceChildren(...sizes.map(n => el("option", { value: n }, label(n))));
  const ok = n => sizes.includes(n) && !(range && range / n < 2);
  sel.value = String(ok(prev) ? prev : ok(+def) ? def : sizes.find(n => range / n <= 20) ?? 1);
}
function timeParams() {
  const attr = $("#t-attr").value, a = attrOf(attr);
  const fine = a && fineDate(a);
  return { time_attr: attr || null, granularity: fine ? $("#t-gran").value : "year",
    bin_size: (!fine || $("#t-gran").value === "year") ? +$("#t-bin").value : 1,
    ...bandChoice(), frac: +$("#t-frac").value, n_boot: +$("#t-boot").value, min_size: +$("#t-min").value || 0,
    cluster: $("#t-units").value };
}
function bandChoice() {
  const b = $("#t-band");
  if (b.value !== "__subc") return { band_attr: b.value || null };
  return { band_subcorpora: $$("#t-band-subcs input:checked").map(i => i.value) };
}
const timeKey = () => JSON.stringify(timeParams());
function syncTimeOpts() {
  const a = attrOf($("#t-attr").value);
  const fine = !!(a && fineDate(a));
  $("#t-gran-l").hidden = !fine;
  $("#t-bin-l").hidden = fine && $("#t-gran").value !== "year";
  // bins: years for dates, plain units for numbers; aligned on multiples of the size (or the schema's bin origin)
  const bin = $("#t-bin"), prev = bin.value || "1", isDate = a?.type === "date";
  fillBins(bin, a, n => isDate ? `${n} year${n > 1 ? "s" : ""}` : numText(n));
}
function buildTimeOptions() {
  const I = S.info;
  const tattrs = I.time_attrs || [];
  const t = $("#t-attr"), prev = t.value;
  t.replaceChildren(...(tattrs.length ? tattrs.map(a => el("option", { value: a }, attrLabel(a))) : [el("option", { value: "" }, "(no date or number)")]));
  if (tattrs.includes(prev)) t.value = prev;
  const b = $("#t-band"), prevB = b.value;
  const cats = groupAttrs(12).filter(a => a.type === "category");
  b.replaceChildren(el("option", { value: "" }, "none"), ...cats.map(a => el("option", { value: a.name }, a.label)));
  b.value = cats.some(a => a.name === prevB) ? prevB : (cats.some(a => a.name === I.default_group) ? I.default_group : (cats[0]?.name || ""));
  subcChoice(b, prevB);
  unitObsOptions($("#t-units"));
  syncTimeOpts();
  const page = $("#page-time");
  if (page) page.classList.toggle("no-time", !tattrs.length);
  const nt = $("#t-none");
  if (nt) nt.hidden = !!tattrs.length;
}
async function runTime() {
  if (!S.q.text.trim()) { showError("Type a query first."); return; }
  showError("");
  const live = latest("time"), q = ask(), key = qKey() + timeKey(), band = $("#t-band").value;
  if (S.ufaKey !== qKey()) ufaClear();          // the fluctuation of another query
  try {
    const res = await api("/api/time", { ...queryBody(), ...timeParams() });
    if (!live()) return;
    res._ask = q; res._band = band;
    S.ranFor.time = key;
    S.timeRes = res;
    renderTime(res);
  } catch (e) { if (live()) runFailed(e, CLEAR.time); }
}
function svgEl(svg, tag, attrs, text) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  svg.append(e);
  return e;
}
function timeChart(rows, { yKey = "pm", lo = "ci_lo", hi = "ci_hi", fit = "lowess", yLabel = "", status = true, yMax = null, tips = null } = {}) {
  const W = 1100, H = 380, L = 72, R = 20, T = 30, B = 58;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const xs = rows.map(r => r.key);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const step = rows.length > 1 ? (x1 - x0) / (rows.length - 1) : 1;
  const pad = step / 2;
  const x = v => L + (W - L - R) * (v - (x0 - pad)) / ((x1 + pad) - (x0 - pad) || 1);
  const top = yMax ?? Math.max(1e-9, ...rows.map(r => Math.max(r[yKey] ?? 0, r[hi] ?? 0, r[fit] ?? 0))) * 1.08;
  const y = v => T + (H - T - B) * (1 - v / top);
  // bands
  if (rows[0].band !== undefined) {
    let start = 0;
    const colors = {};
    rows.forEach((r, i) => {
      if (i === rows.length - 1 || rows[i + 1].band !== r.band) {
        if (!(r.band in colors)) colors[r.band] = BAND_COLORS[Object.keys(colors).length % BAND_COLORS.length];
        const xa = x(rows[start].key) - (start === 0 ? pad * (W - L - R) / ((x1 + pad) - (x0 - pad)) : (x(rows[start].key) - x(rows[start - 1].key)) / 2);
        const xb = i === rows.length - 1 ? W - R : (x(r.key) + x(rows[i + 1].key)) / 2;
        svgEl(svg, "rect", { x: xa, y: T, width: Math.max(0, xb - xa), height: H - T - B, fill: colors[r.band], class: "band" });
        svgEl(svg, "text", { x: (xa + xb) / 2, y: T - 10, "text-anchor": "middle", class: "band-label" }, r.band);
        start = i + 1;
      }
    });
  }
  // y grid
  const raw = top / 5, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const tick = [1, 2, 2.5, 5, 10].map(m => m * mag).find(t => t >= raw) || raw;
  for (let v = 0; v <= top; v += tick) {
    svgEl(svg, "line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--outline-variant)", "stroke-width": .6 });
    svgEl(svg, "text", { x: L - 8, y: y(v) + 4, "text-anchor": "end" }, v === 0 ? "0" : numFmt(v, tickDec(tick)));
  }
  svgEl(svg, "text", { x: 16, y: (T + H - B) / 2, transform: `rotate(-90 16 ${(T + H - B) / 2})`, "text-anchor": "middle" }, yLabel);
  // x labels
  const every = Math.max(1, Math.ceil(rows.length / 22));
  rows.forEach((r, i) => {
    if (i % every) return;
    const t = svgEl(svg, "text", { x: x(r.key), y: H - B + 18, "text-anchor": rows.length > 12 ? "end" : "middle" }, r.label);
    if (rows.length > 12) t.setAttribute("transform", `rotate(-40 ${x(r.key)} ${H - B + 18})`);
  });
  // raw line
  const pts = rows.filter(r => r[yKey] !== null && r[yKey] !== undefined);
  svgEl(svg, "path", { d: pts.map((r, i) => `${i ? "L" : "M"}${x(r.key)} ${y(r[yKey])}`).join(" "), fill: "none", stroke: "var(--outline)", "stroke-width": 1, "stroke-dasharray": "3 3" });
  // CIs
  for (const r of rows) if (r[lo] !== null && r[lo] !== undefined) {
    svgEl(svg, "line", { x1: x(r.key), x2: x(r.key), y1: y(r[lo]), y2: y(r[hi]), stroke: "var(--on-surface-variant)", "stroke-width": 1.2 });
    for (const v of [r[lo], r[hi]]) svgEl(svg, "line", { x1: x(r.key) - 4, x2: x(r.key) + 4, y1: y(v), y2: y(v), stroke: "var(--on-surface-variant)", "stroke-width": 1.2 });
  }
  // fit
  const fp = rows.filter(r => r[fit] !== undefined && r[fit] !== null);
  if (fp.length > 1) svgEl(svg, "path", { d: fp.map((r, i) => `${i ? "L" : "M"}${x(r.key)} ${y(r[fit])}`).join(" "), fill: "none", stroke: "var(--primary)", "stroke-width": 3, "stroke-linejoin": "round" });
  // points
  pts.forEach(r => {
    const cx = x(r.key), cy = y(r[yKey]);
    let shape;
    if (status && r.status === "peak") shape = svgEl(svg, "path", { d: `M${cx} ${cy - 8} L${cx + 7} ${cy + 5} L${cx - 7} ${cy + 5} Z`, fill: "var(--node)" });
    else if (status && r.status === "trough") shape = svgEl(svg, "path", { d: `M${cx} ${cy + 8} L${cx + 7} ${cy - 5} L${cx - 7} ${cy - 5} Z`, fill: "var(--trough)" });
    else shape = svgEl(svg, "circle", { cx, cy, r: 4.5, fill: "var(--surface-lowest)", stroke: "var(--primary)", "stroke-width": 2 });
    const tip = tips ? tips(r) : `${r.label}: ${fmtNum(r[yKey], 1)}`;
    svgEl(shape, "title", {}, tip);
  });
  return svg;
}
function renderTime(res) {
  S.timeRes = res;
  const ul = unitLabel(res.unit);
  // relative frequencies in the chosen base (the response is per million)
  const rows = res.rows.map(r => ({ ...r, pm: rf(r.pm), ci_lo: rf(r.ci_lo), ci_hi: rf(r.ci_hi), lowess: rf(r.lowess) }));
  const d1 = rfDec(1), d2 = rfDec(2);
  const ta = attrOf(res.time_attr);
  $("#t-summary").replaceChildren(el("b", {}, fmtInt(res.total_hits)), " hits for ", el("code", {}, res.cql), `; ${res._ask.subName}; ${res.rows.length} periods by ${attrLabel(res.time_attr)}${res.granularity !== "year" ? " (" + res.granularity + ")" : ""}`,
    res.excluded_no_time ? `; ${fmtInt(res.excluded_no_time)} documents without a valid ${attrLabel(res.time_attr)} left out` : "");
  const cards = $("#t-stats");
  cards.replaceChildren();
  const card = (k, v, title, warn) => cards.append(el("div", { class: "stat" + (warn ? " warn" : ""), title: title || "" }, el("div", { class: "k" }, k), el("div", { class: "v" }, v)));
  const tr = res.trend;
  const un = unitsNoun(res.units);
  unitsCard(card, res.units, "Bootstrap CIs and Spearman's ρ");
  const unitT = (ta?.type === "date") ? "year" : attrLabel(res.time_attr);
  if (tr) {
    card(`Kendall's τ (periods, n = ${tr.n})`, `τ = ${fmtNum(tr.tau, 2)}; p = ${fmtP(tr.tau_p)}`, "Monotonic trend of the per-period frequency (Mann-Kendall test: Mann 1945; Kendall 1938).");
    card("Theil-Sen slope", `${fmtRf(tr.slope, 2)} ${rfShort()} per ${unitT} ${ivl(fmtRf(tr.slope_lo, 2), fmtRf(tr.slope_hi, 2))}`, `Median of pairwise slopes (Theil 1950; Sen 1968), with a 95% confidence interval; in ${rfLong()} ${ul} per ${unitT}.`);
  }
  const sp = res.spearman_docs;
  if (sp) card(`Spearman ρ (${unitsName(res.units).toLowerCase()}, n = ${fmtInt(sp.n)})`, `ρ = ${fmtNum(sp.rho, 3)}; p = ${fmtP(sp.p)}`, `Text level: time of each ${un} vs its relative frequency (ranks: the same whatever the base).`);
  const peaks = rows.filter(r => r.status === "peak").map(r => r.label), troughs = rows.filter(r => r.status === "trough").map(r => r.label);
  if (res.n_boot) card("Peaks / troughs", `${peaks.length ? "▲ " + peaks.join(", ") : "no peak"}; ${troughs.length ? "▼ " + troughs.join(", ") : "no trough"}`,
    `Periods whose 95% CI lies entirely above (peak) or below (trough) the LOWESS trend. Periods with fewer than 5 ${un} units are not classified.`);
  $("#t-chart-card").hidden = false;
  $("#t-chart").replaceChildren(timeChart(rows, { yLabel: `${rfLong()} ${ul}`,
    tips: r => `${r.label}: ${fmtNum(r.pm, d1)} ${rfShort()} (${fmtInt(r.hits)} hits, ${fmtInt(r.docs)} docs)` + (r.ci_lo !== null ? `\n95% CI ${fmtNum(r.ci_lo, d1)}–${fmtNum(r.ci_hi, d1)}` : "") + `\ntrend ${fmtNum(r.lowess, d1)}` + (r.status ? `\n${r.status}` : "") }));
  $("#t-legend").textContent = `Points: pooled frequency per period. ${res.n_boot ? `Bars: 95% CI (bootstrap, ${unitsName(res.units).toLowerCase()} resampled within each period, widened to the exact Poisson interval of the hit count where that is wider). ` : ""}Thick line: LOWESS trend (Cleveland 1979). ▲ peak / ▼ trough: CI entirely above / below the trend. Dashed line joins the observed values.`;
  renderTable("t-table", [
    { key: "label", label: "Period", sortVal: r => r.key },
    ...(rows[0].band !== undefined ? [{ key: "band", label: res._band === "__subc" ? "Subcorpus" : (attrLabel(res._band) || "band"), fmt: r => r.band + (r.band_mixed ? " *" : "") }] : []),
    { key: "docs", label: "Docs", num: true, fmt: r => fmtInt(r.docs) },
    ...(res.units?.attr ? [{ key: "units", label: res.units.label, num: true, fmt: r => fmtInt(r.units) }] : []),
    { key: "hits", label: "Hits", num: true, fmt: r => fmtInt(r.hits) },
    { key: "size", label: cap(ul), num: true, fmt: r => fmtInt(r.size) },
    { key: "pm", label: rfShort(), num: true, fmt: r => fmtNum(r.pm, d2) },
    { key: "ci", label: `95% CI (${rfShort()})`, num: true, sortVal: r => r.ci_lo ?? 0, fmt: r => r.ci_lo === null ? "–" : `${fmtNum(r.ci_lo, d1)} – ${fmtNum(r.ci_hi, d1)}`, csv: r => r.ci_lo === null ? "" : `${r.ci_lo};${r.ci_hi}` },
    { key: "lowess", label: `Trend (${rfShort()})`, num: true, fmt: r => fmtNum(r.lowess, d1) },
    { key: "status", label: "", fmt: r => r.status === "peak" ? "▲ peak" : r.status === "trough" ? "▼ trough" : "" },
  ], rows);
  $("#t-csv").disabled = false;
}
function ufaClear() {
  S.ufaRes = null; S.ufaKey = null; delete S.tables["u-table"];
  RUN.ufa = (RUN.ufa || 0) + 1;                 // and the one being computed
  for (const x of ["#u-summary", "#u-table", "#u-classes-help"]) $(x).replaceChildren();
  $("#u-chart-card").hidden = true; $("#u-csv").disabled = true;
}
async function runUfa() {
  if (!S.q.text.trim()) { showError("Type a query first."); return; }
  showError("");
  const body = { ...queryBody(), ...timeParams(), attr: $("#u-attr").value, left: +$("#u-left").value, right: +$("#u-right").value,
    stat: $("#u-stat").value, expected: $("#u-exp").value, top_n: +$("#u-top").value || 20, min_fab: +$("#u-minab").value || 1, min_node: +$("#u-minnode").value || 1 };
  const live = latest("ufa"), q = ask(), key = qKey();
  try {
    const res = await api("/api/ufa", body);
    if (!live()) return;
    res._ask = q;
    S.ufaRes = res; S.ufaKey = key;
    renderUfa(res);
  } catch (e) { if (live()) runFailed(e, ufaClear); }
}
function renderUfa(res) {
  const used = res.periods.filter(p => p.enough).length;
  $("#u-summary").replaceChildren(el("code", {}, res.cql), `; ${res._ask.subName}; ${used} of ${res.periods.length} periods have at least ${res.min_node} hits; top ${res.top_n} ${res.attr === "lemma" ? "lemmas" : "forms"} by ${res.stat}; ${res.ms} ms`);
  const rows = res.change.filter(Boolean).map(c => ({ ...c, label: `${c.from}→${c.to}`, y: c.change }));
  $("#u-chart-card").hidden = !rows.length;
  if (rows.length) $("#u-chart").replaceChildren(timeChart(rows.map(r => ({ ...r, key: r.key, label: r.to })), { yKey: "change", lo: "_", hi: "_", fit: "lowess", yLabel: "change (1 − overlap)", status: false, yMax: 1,
    tips: r => `${r.from} → ${r.to}: change ${fmtNum(r.change, 2)}\n+ ${r.new.join(", ") || "–"}\n− ${r.lost.join(", ") || "–"}` }));
  const labels = res.usable_labels;
  renderTable("u-table", [
    { key: "item", label: "Collocate" },
    { key: "class", label: "Profile", fmt: r => el("span", { class: "cls cls-" + r.class }, r.class) },
    { key: "periods", label: "Periods", num: true, fmt: r => `${r.periods} / ${labels.length}` },
    { key: "presence", label: labels.length ? `${labels[0]} → ${labels.at(-1)}` : "", noSort: true,
      fmt: r => el("span", { class: "presence" }, r.presence.map((p, i) => el("span", { class: p ? "on" : "", title: labels[i] }))),
      csv: r => r.presence.map(p => (p ? 1 : 0)).join("") },
  ], res.classes, { empty: "No collocates: lower the minimum hits per period or the minimum co-frequency" });
  $("#u-csv").disabled = !res.classes.length;
  $("#u-classes-help").textContent = "Profiles (over the periods with enough hits): consistent = in the top collocates of at least 80% of the periods; initiating = absent at first, then present up to the last period; terminating = present from the first period, then absent at the end; transient = in 25% of the periods or fewer; intermittent = everything else. These categories follow the idea of UFA's classes but use the definitions given here.";
}

// ------------------------------------------------------------------ relative-frequency base
// static texts that name the base, and the results on screen, follow the base chosen in the top bar
function syncRfLabels() {
  $$(".rf-long").forEach(e => { e.textContent = rfLong(); });
  const ps = $("#ps-show-pm");
  if (ps) ps.textContent = `${rfLong()} tokens`;
}
function rerenderRf() {
  S.keepSort = true;
  try { drawAgain(); } finally { S.keepSort = false; }
}
function drawAgain() {
  if (S.kwic?.res) renderKwic(S.kwic.res);
  if (S.freqRes) renderFreq(...S.freqRes);
  if (S.cmpRes) renderCmp(S.cmpRes);
  if (S.timeRes) renderTime(S.timeRes);
  if (S.kwRes) renderKw(...S.kwRes);
  if (WL.res) renderWl(WL.res, WL.body);
  if (typeof LX !== "undefined" && LX.res && LX.builtFor === S.corpus) renderLex();
  if (typeof PT !== "undefined" && PT.builtFor === S.corpus) { if (PT.comp) renderComp(); if (PT.shell) renderShell(); }
}

// ------------------------------------------------------------------ keywords
async function runKw() {
  showError("");
  const body = {
    focus: $("#kw-focus").value || null, ref_type: $("#kw-reftype").value,
    ref_corpus: $("#kw-refcorpus").value || null,
    ref_id: $("#kw-refsub").value || null, ref_list: $("#kw-reflist").value || null,
    attr: $("#kw-attr").value, direction: $("#kw-dir").value, sort: $("#kw-sort").value,
    min_freq: +$("#kw-min").value || 1, p_max: +$("#kw-p").value, bonferroni: $("#kw-bonf").checked,
    sm_n: +$("#kw-smn").value || 1, item_regex: $("#kw-regex").value.trim(), unit: $("#kw-unit").value,
    basis: $("#kw-basis").value, n: +$("#kw-n").value, skip: +$("#kw-skip").value,
  };
  if (body.n > 1 && body.ref_type === "list") { showError("Key n-grams need a reference made of documents: choose the rest of the corpus, a subcorpus or another corpus."); return; }
  if (body.basis === "texts" && body.ref_type === "list") { showError("Keywords based on texts need a reference made of documents: choose the rest of the corpus, a subcorpus or another corpus."); return; }
  if (body.ref_type === "subcorpus" && !body.ref_id) body.ref_id = "all";
  if (body.ref_type === "corpus") body.ref_id = $("#kw-refcorpus-sub").value || null;
  const live = latest("kw");
  try {
    const res = await api("/api/keywords", body);
    if (live()) renderKw(res, body);
  } catch (e) { if (live()) runFailed(e, CLEAR.kw); }
}
const kwShared = res => (res.shared_docs ? `${fmtInt(res.shared_docs)} document${res.shared_docs > 1 ? "s" : ""} of the reference ${res.shared_docs > 1 ? "are" : "is"} also in the focus, and counted in the focus only: the tests compare two independent samples.` : "");
function renderKw(res, body) {
  S.kwRes = [res, body];
  const ul = res.basis === "texts" ? "documents"
    : res.n > 1 ? `${res.skip ? res.skip + "-skip-" : ""}${res.n}-gram occurrences` : unitLabel(body.unit);
  $("#kw-summary").replaceChildren(res.basis === "texts" ? el("span", { class: "chip" }, "text dispersion") : "", res.basis === "texts" ? " " : "",el("b", {}, res.focus_name), ` (${fmtInt(res.focus_size)} ${ul}) vs `,
    el("b", {}, res.ref_name), ` (${fmtInt(res.ref_size)} ${body.ref_type === "list" ? "in the list" : ul}); `, el("b", {}, fmtInt(res.n_significant)),
    body.p_max < 1 ? ` significant at p ≤ ${fmtP(res.alpha)}` : " items", body.bonferroni && body.p_max < 1 ? ` (Bonferroni, ${fmtInt(res.n_tests)} tests)` : "",
    ...[kwShared(res), res.ref_note].filter(Boolean).map(t => el("div", { class: "hint" }, t)));
  const attr = res.attr;
  const cols = [
    { key: "pn", label: "", noCsv: true, noSort: true, cls: "pn", fmt: r => pnButtons(() => concordanceFor(r.cql || `[${attr}=="${lit(r.item)}"]`, body.focus)) },
    { key: "item", label: "Item" },
    ...semCol(attr, "item"),
    { key: "focus", label: "Freq focus", num: true, fmt: r => fmtInt(r.focus) },
    rfCol("pmw_focus", `${rfShort()} focus`, 1),
    { key: "arf_focus", label: "ARF focus", num: true, fmt: r => fmtNum(r.arf_focus, 1), title: "Average reduced frequency in the focus corpus (Savický & Hlaváčová 2002): low compared with the frequency = the item clusters in a few places" },
    { key: "ref", label: "Freq ref.", num: true, fmt: r => fmtInt(r.ref) },
    rfCol("pmw_ref", `${rfShort()} ref.`, 1),
    { key: "ll", label: "LL", num: true, fmt: r => fmtNum(r.ll, 2), title: "Log-likelihood G² (Dunning 1993); negative = underused in focus" },
    { key: "p", label: "p", num: true, fmt: r => fmtP(r.p) },
    { key: "log_ratio", label: "Log Ratio", num: true, fmt: r => fmtNum(r.log_ratio, 2), title: "Hardie (2014)" },
    { key: "pct_diff", label: "%DIFF", num: true, fmt: r => fmtNum(r.pct_diff, 1), title: "Gabrielatos & Marchi (2012)" },
    { key: "simple_maths", label: "Simple maths", num: true, fmt: r => fmtNum(r.simple_maths, 2), title: `Kilgarriff (2009): (f focus per million + N) / (f ref. per million + N), N = ${body.sm_n}. Always computed on frequencies per million, whatever the display base, so that N keeps its usual meaning (as in Sketch Engine).` },
    { key: "bic", label: "BIC", num: true, fmt: r => fmtNum(r.bic, 1), title: "Wilson (2013): >2 positive, >6 strong, >10 very strong evidence" },
  ];
  if (res.basis === "texts") {
    cols.splice(cols.findIndex(c => c.key === "focus"), 5,
      { key: "focus", label: "Docs focus", num: true, fmt: r => fmtInt(r.focus), title: "Documents of the focus that contain the item" },
      { key: "pct_focus", label: "% docs focus", num: true, fmt: r => fmtNum(r.pct_focus, 1) },
      { key: "ref", label: "Docs ref.", num: true, fmt: r => fmtInt(r.ref) },
      { key: "pct_ref", label: "% docs ref.", num: true, fmt: r => fmtNum(r.pct_ref, 1) },
      { key: "focus_tokens", label: "Freq focus", num: true, fmt: r => fmtInt(r.focus_tokens) },
      { key: "ref_tokens", label: "Freq ref.", num: true, fmt: r => fmtInt(r.ref_tokens) });
    const lr = cols.find(c => c.key === "log_ratio");
    if (lr) lr.title = "log2 of the ratio of the proportions of documents containing the item";
  }
  renderTable("kw-table", cols, res.rows, { empty: "No significant keywords with these settings" });
  $("#kw-csv").disabled = !res.rows.length;
}
function kwNote(res, body) {
  return `# ${S.info.name} | focus: ${res.focus_name} (${res.focus_size}) | reference: ${res.ref_name}${res.shared_docs ? ` without the ${res.shared_docs} documents of the focus` : ""} (${res.ref_size}) | ` +
    (res.basis === "texts" ? "counted: documents" : csvBase(body.unit)) + ` | direction: ${body.direction} | min. frequency ${body.min_freq} | p <= ${body.p_max}` +
    `${body.bonferroni && body.p_max < 1 ? ` (Bonferroni, ${res.n_tests} tests)` : ""}${body.item_regex ? ` | filter: ${body.item_regex}` : ""}\n`;
}
function syncRefType() {
  const t = $("#kw-reftype").value;
  $("#kw-refsub").hidden = t !== "subcorpus";
  $("#kw-reflist-l").hidden = t !== "list";
  $("#kw-refcorpus-l").hidden = t !== "corpus";
  if (t === "corpus") loadRefCorpusSubs();
}
async function loadRefCorpusSubs() {
  const id = $("#kw-refcorpus").value;
  const sel = $("#kw-refcorpus-sub");
  sel.replaceChildren(el("option", { value: "" }, "whole corpus"));
  if (!id) return;
  const live = latest("refSubs");
  try {
    const info = id === S.corpus ? S.info : await api(`/api/info?corpus=${encodeURIComponent(id)}`);
    if (!live()) return;
    sel.append(...(info.subcorpora || []).map(sc => el("option", { value: sc.id }, sc.name)));
  } catch (e) { showError(e.message); }
}

// ------------------------------------------------------------------ corpora
async function loadCorpora() {
  const r = await api("/api/corpora");
  S.corpora = r.corpora;
  S.unreadable = r.unreadable || [];     // folders the drive could not read (Corpora page)
  manualPdfButton(r.manual_pdf);
  const saved = ownStore.get("corpus", null);
  S.corpus = r.corpora.some(c => c.id === saved) ? saved : r.default;
  $("#corpus-chip").classList.toggle("no-corpus", !r.corpora.length);
  if (!r.corpora.length) $("#corpus-size").textContent = S.unreadable.length ? "corpus not readable" : "no corpus yet";
  const opts = () => r.corpora.map(c => el("option", { value: c.id }, c.name));
  $("#corpus").replaceChildren(...opts());
  $("#corpus").value = S.corpus;
  corpusTitle();
  const ref = $("#kw-refcorpus").value;
  $("#kw-refcorpus").replaceChildren(...opts());
  const other = r.corpora.find(c => c.id === ref) || r.corpora.find(c => c.id !== S.corpus);
  $("#kw-refcorpus").value = other ? other.id : S.corpus;
}
// the full name of the corpus on hover (the top bar may cut it)
function corpusTitle() { const o = $("#corpus").selectedOptions[0]; $("#corpus").title = o ? o.textContent : ""; }
async function switchCorpus(id) {
  S.corpus = id;
  const gen = ++S.gen;                 // answers about the corpus left are dropped (see latest)
  corpusTitle();
  ownStore.set("corpus", id);
  S.kwic = null; S.showForm = true; S.filter = null; S.kwicSeq = (S.kwicSeq || 0) + 1; S.ctxLine = null;
  $("#drawer").hidden = true;
  for (const clear of Object.values(CLEAR)) clear();
  wlReset();
  ufaClear();
  if (typeof codingReset === "function") codingReset();
  await loadInfo();
  if (gen !== S.gen) return;           // yet another corpus was opened meanwhile
  const sc = ownStore.get("subc." + S.corpus, "");
  setSubc([...$("#subc").options].some(o => o.value === sc) ? sc : "");
  syncRefType();
  setPage(S.page, false);
}

// ------------------------------------------------------------------ subcorpora: see subcorpora.js

// ------------------------------------------------------------------ info & dashboard
function renderHistory() {
  const h = store.get("history", []);
  const box = $("#history");
  box.replaceChildren(...(h.length ? h.map(x => el("button", { onclick: () => { setQuery(x, { history: false }); S.filter = null; S.view.sort = "none"; runKwic(1); } },
    el("span", { class: "qt" }, QTYPES[x.qtype] || x.qtype), x.qtype === "cql" ? el("code", {}, x.text) : el("span", {}, x.text)))
    : [el("p", { class: "hint" }, "Your searches will appear here.")]));
}
// "Re-annotated from" in Corpus info: the source corpus and its annotation (reannotate.py)
function reannotatedFrom(r) {
  const model = /^[a-z]{2}_core_/.test(r.model || "") ? `spaCy ${r.model}` : (r.model || "unknown annotation");
  return `${r.name} (${model}; ${fmtInt(r.n_tokens)} tokens), ${r.date}` + (r.text === "approximate" ? "; text rebuilt approximately (no spacing in the source)" : "");
}

async function loadInfo() {
  if (!S.corpus) { S.info = null; return; }
  const gen = S.gen;
  let I;
  try { I = await api("/api/info"); if (gen !== S.gen) return; S.info = I; }
  catch (e) { if (gen === S.gen) { S.info = null; showError(e.message); } return; }
  document.title = I.name;
  const ex = I.excluded || { docs: 0, tokens: 0 };
  $("#corpus-size").textContent = `${fmtInt(I.tokens - ex.tokens)} tokens` + (ex.docs ? `; ${fmtInt(ex.docs)} docs excluded` : "");
  refreshSubcLists();
  await semSetup();
  if (gen !== S.gen) return;
  const by = $("#fr-by");
  const prev = by.value;
  by.replaceChildren(
    el("optgroup", { label: "Text types" }, I.doc_attrs.filter(a => !fineDate(a)).map(a => el("option", { value: "doc_attr:" + a.name }, a.label)), el("option", { value: "doc" }, "documents")),
    el("optgroup", { label: "Node" }, [["lc", "word forms"], ["lemma", "lemmas"], ["tag", "tags"], ["pos", "POS"], ["word", "word forms (case)"],
      ...(hasSem() ? [["sem", "semantic tags (USAS)"]] : [])].map(([a, l]) => el("option", { value: "node:" + a }, l))));
  if (prev && [...by.querySelectorAll("option")].some(o => o.value === prev)) by.value = prev;
  else if (I.default_group) by.value = "doc_attr:" + I.default_group;
  fillExamples();
  buildFreqMenu();
  buildDetailOpts();
  buildCmpOptions();
  buildTimeOptions();
  buildCgOptions();
  buildDvOptions();
  caOptions();
  $("#sc-split-attr").replaceChildren(...I.doc_attrs.filter(a => a.values && a.groupable).map(a => el("option", { value: a.name }, a.label)));
  $("#kw-reflist").replaceChildren(...(I.reference_lists.length ? I.reference_lists.map(n => el("option", {}, n)) : [el("option", { value: "" }, "(none: upload one)")]));
  scReset();
  caReset();
  const stat = (n, l) => el("div", {}, el("div", { class: "num" }, n), el("div", { class: "lab" }, l));
  $("#dash-corpus").replaceChildren(el("div", { class: "name" }, I.name), stat(fmtInt(I.tokens - ex.tokens), "tokens"), stat(fmtInt(I.words - (ex.units?.words || 0)), "words"),
    stat(fmtInt(I.docs - ex.docs), "documents"), stat(fmtInt(I.sentences), "sentences"), stat(fmtInt((I.subcorpora || []).length), "subcorpora"));
  const corporaCard = S.corpora.length > 1 ? el("div", { class: "card table-card info-corpora" },
    el("table", { class: "data" }, el("thead", {}, el("tr", {}, el("th", {}, "Corpora"), el("th", { class: "num" }, "Tokens"), el("th", { class: "num" }, "Documents"), el("th", {}, "Built"), el("th", {}, ""))),
      el("tbody", {}, S.corpora.map(c => el("tr", {}, el("td", {}, c.name), el("td", { class: "num" }, fmtInt(c.tokens)), el("td", { class: "num" }, fmtInt(c.docs)),
        el("td", {}, c.built || "–"),
        el("td", {}, c.id === S.corpus ? el("span", { class: "chip" }, "current") : el("button", { class: "btn small", onclick: () => { $("#corpus").value = c.id; switchCorpus(c.id); } }, "Switch"))))))) : null;
  $("#info-body").replaceChildren(
    ...(I.problems?.length ? [el("div", { class: "card pad info-unmatched", role: "alert" }, el("h2", {}, "A file of this corpus is damaged"),
      ...I.problems.map(p => el("p", {}, p + "."))) ] : []),
    metadataTableCard(),
    encodingsCard(),
    ex.docs ? el("p", { class: "hint" }, `${fmtInt(ex.docs)} documents (${fmtInt(ex.tokens)} tokens) are excluded (see Duplicates) and left out of the figures below, except the tables by attribute.`) : "",
    el("div", { class: "info-stats" }, ...[["Tokens", I.tokens - ex.tokens], ["Words (no punctuation)", I.units.words - (ex.units?.words || 0)], ["Words, no numbers", I.units.nopunctnum - (ex.units?.nopunctnum || 0)],
      ["Letter-only words (is_alpha)", I.units.alpha - (ex.units?.alpha || 0)], ["Documents", I.docs - ex.docs], ["Sentences", I.sentences]]
      .map(([k, v]) => el("div", { class: "stat" }, el("div", { class: "k" }, k), el("div", { class: "v" }, fmtInt(v))))),
    ...(corporaCard ? [corporaCard] : []),
    el("div", { class: "card pad info-about" },
      el("div", { class: "meta-grid" }, ...[["Corpus id", I.id], ["Annotation", /^[a-z]{2}_core_/.test(I.model || "") ? `spaCy ${I.model}` : (I.model || "–")], ["Index built", I.built || "–"], ["Hyphenated words", I.hyphenated_words],
        ...(I.reannotated_from ? [["Re-annotated from", reannotatedFrom(I.reannotated_from)]] : []),
        ...(I.semantic_tags ? [["Semantic tags (sem)", `USAS, ${I.semantic_tags.tagger}, model ${I.semantic_tags.model}` +
          (I.semantic_tags.unmatched !== undefined ? `; ${fmtNum(100 * I.semantic_tags.unmatched, 1)}% of tokens unmatched (Z99)` : "")]] : [])]
        .flatMap(([k, v]) => [el("span", { class: "k" }, k), el("span", {}, String(v ?? "–"))])),
      el("p", { class: "hint" }, el("b", {}, "Words"), " = tokens excluding punctuation and symbols (numbers and clitics such as 's, n't included). ",
        el("b", {}, "Letter-only words"), ` = tokens made only of letters, as spaCy's token.is_alpha: excludes 's, n't, Mr., U.S., numbers in digits, but includes number words such as "one".`)),
    sizesCard());
  $("#info-meta").replaceChildren(metadataCard());
  $("#info-export").replaceChildren(el("h2", { class: "info-h" }, "Exports"), exportCard(), matrixCard());
}

// documents left without a row of the metadata table and rows that matched no document, as
// recorded at the build (meta.json metadata_table, annotation/metadata.py match_report)
function metadataTableCard() {
  const t = S.info.metadata_table;
  const docs = t?.documents_without_row || [], rows = t?.rows_without_document || [];
  if (!docs.length && !rows.length) return "";
  const list = (xs, what) => el("details", { open: xs.length <= 20 }, el("summary", {}, what),
    el("ul", { class: "info-unmatched-list" }, xs.map(x => el("li", {}, el("code", {}, x || "(empty)")))));
  return el("div", { class: "card pad info-unmatched", role: "note" },
    el("h2", {}, `Metadata table ${t.name}: some names do not match`),
    el("p", { class: "hint" }, "A row of the table applies to a document only when its ", el("code", {}, "file"),
      " value is the document's file name exactly (with or without its extension, or its path in the folder). Correct the table or the file names and build the corpus again."),
    ...(docs.length ? [list(docs, `${fmtInt(docs.length)} ${docs.length === 1 ? "document has" : "documents have"} no row: their table attributes are empty, shown as (none)`)] : []),
    ...(rows.length ? [list(rows, `${fmtInt(rows.length)} ${rows.length === 1 ? "row matches" : "rows match"} no document (file values)`)] : []));
}

// text files not read as UTF-8 at the build (meta.json encodings, annotation/textio.py)
function encodingsCard() {
  const enc = Object.entries(S.info.encodings || {});
  if (!enc.length) return "";
  return el("div", { class: "card pad info-unmatched", role: "note" }, el("h2", {}, "Files that are not in UTF-8"),
    el("p", { class: "hint" }, "Windows-1252 (Western European) is a guess: check the accents of these documents in the concordance. If they are wrong, save the files as UTF-8 and build the corpus again."),
    ...enc.map(([name, files]) => el("details", { open: files.length <= 20 }, el("summary", {}, `${fmtInt(files.length)} ${files.length === 1 ? "file" : "files"} read as ${name}`),
      el("ul", { class: "info-unmatched-list" }, files.map(x => el("li", {}, el("code", {}, x)))))));
}

// documents and tokens for each value of one attribute at a time: a list of the attributes, then a
// table that wraps its values (no scrolling inside the page) and shows the first rows of a long list
const SIZES_FIRST = 20;
function sizesCard() {
  const I = S.info, attrs = Object.keys(I.sizes || {});
  if (!attrs.length) return "";
  const pick = el("div", { class: "info-attrs", role: "tablist", "aria-label": "Attribute" });
  const box = el("div", { class: "info-sizes", role: "tabpanel" });
  const row = (r, maxShare) => el("tr", {}, el("td", { class: "val" }, r.value || "(none)"), el("td", { class: "num" }, fmtInt(r.docs)),
    el("td", { class: "num" }, fmtInt(r.tokens)),
    el("td", { class: "num share" }, el("span", { class: "bar", style: `--w:${(100 * r.tokens / I.tokens / maxShare).toFixed(1)}%` }), fmtNum(100 * r.tokens / I.tokens, 1)));
  const show = attr => {
    for (const b of pick.children) b.setAttribute("aria-selected", b.dataset.attr === attr);
    const rows = I.sizes[attr], long = rows.length > SIZES_FIRST;
    const maxShare = Math.max(...rows.map(r => r.tokens)) / I.tokens || 1;
    const perDoc = rows.length > 1 && rows.every(r => r.docs === 1);
    const tbody = el("tbody");
    const filt = long ? el("input", { type: "search", class: "info-filter", placeholder: `Find a value among ${fmtInt(rows.length)}`, "aria-label": "Find a value" }) : null;
    const more = long ? el("button", { type: "button", class: "btn small" }) : null;
    let all = false;
    const fill = () => {
      const f = filt ? filt.value.trim().toLowerCase() : "";
      const hit = f ? rows.filter(r => (r.value || "").toLowerCase().includes(f)) : rows;
      const shown = all || f ? hit : hit.slice(0, SIZES_FIRST);
      tbody.replaceChildren(...(shown.length ? shown.map(r => row(r, maxShare)) : [el("tr", {}, el("td", { colspan: 4, class: "hint" }, "No value contains this text."))]));
      if (more) {
        more.hidden = !!f;
        more.textContent = all ? `Show the first ${SIZES_FIRST} only` : `Show all ${fmtInt(rows.length)} values`;
      }
    };
    filt?.addEventListener("input", fill);
    more?.addEventListener("click", () => { all = !all; fill(); });
    box.replaceChildren(
      el("p", { class: "hint" }, `${fmtInt(rows.length)} ${rows.length === 1 ? "value" : "values"}` + (perDoc ? ", one per document" : "")),
      ...(filt ? [filt] : []),
      el("table", { class: "data info-size-table" },
        el("thead", {}, el("tr", {}, el("th", {}, attrLabel(attr)), el("th", { class: "num" }, "Documents"), el("th", { class: "num" }, "Tokens"), el("th", { class: "num" }, "% of tokens"))),
        tbody),
      ...(more ? [el("div", { class: "row" }, more)] : []));
    fill();
  };
  for (const a of attrs) pick.append(el("button", { type: "button", role: "tab", "data-attr": a, onclick: () => show(a) }, attrLabel(a)));
  show(attrs.includes(I.default_group) ? I.default_group : attrs[0]);
  return el("div", { class: "card pad info-sizes-card" }, el("h2", {}, "Documents and tokens by attribute"), pick, box);
}

// ------------------------------------------------------------------ export (app/export.py)
const EXPORT_FORMATS = {
  vert: ["Vertical file (.vert)", "One token per line: word, tag, lemma, then the other attributes; <doc>, <p>, <s> and <g/> (no space). For Sketch Engine, NoSketch Engine, CQPweb (cwb-encode) or a re-import here."],
  xml: ["XML, one file per document (.zip)", "<text> with the metadata, <p>, <s>, and one <w lemma tag pos …> element per token. For #LancsBox (XML with word elements) and other XML-aware tools."],
  txt: ["Plain text, one file per document (.zip)", "The running text rebuilt from the index, one paragraph per line, without annotation."],
  archive: ["Corpus archive (.zip)", "The whole corpus as it is here: annotation, metadata schema, subcorpora, excluded documents (still excluded) and coding projects, to import into Lexidion Lab on another computer (Corpora › From an archive)."],
};
function exportCard() {
  const I = S.info;
  const sub = el("select", { id: "ex-subc" }, el("option", { value: "" }, "Whole corpus"), ...(I.subcorpora || []).map(sc => el("option", { value: sc.id }, sc.name)));
  const fmt = el("select", { id: "ex-format" }, Object.entries(EXPORT_FORMATS).map(([k, [l]]) => el("option", { value: k }, l)));
  const struct = el("select", { id: "ex-struct", title: "Name of the document structure: doc (Sketch Engine) or text (CQPweb)" }, el("option", { value: "doc" }, "<doc>"), el("option", { value: "text" }, "<text>"));
  const help = el("p", { class: "hint", id: "ex-help" });
  const link = el("a", { class: "btn primary", id: "ex-go", download: "" }, "Download");
  const note = el("p", { class: "hint" }, "Excluded documents are left out. Spaces are kept inside paragraphs; a line break inside a sentence becomes a space.");
  const upd = () => {
    help.textContent = EXPORT_FORMATS[fmt.value][1];
    struct.closest("label").hidden = fmt.value !== "vert";
    sub.closest("label").hidden = note.hidden = fmt.value === "archive";
    if (fmt.value === "archive") { link.href = "/api/export/archive?" + new URLSearchParams({ corpus: S.corpus }); return; }
    const q = new URLSearchParams({ corpus: S.corpus, format: fmt.value });
    if (sub.value) q.set("subcorpus", sub.value);
    if (fmt.value === "vert") q.set("struct", struct.value);
    link.href = "/api/export?" + q;
  };
  const card = el("div", { class: "card pad info-export" }, el("h2", {}, "Export the corpus"),
    el("div", { class: "row-inline" }, el("label", {}, "Documents ", sub), el("label", {}, "Format ", fmt), el("label", {}, "Structure ", struct), link),
    help, note);
  [sub, fmt, struct].forEach(x => x.addEventListener("change", upd));
  upd();
  return card;
}

// examples in the dashboard index, from the corpus's own attributes
function fillExamples() {
  const g = groupAttrs().map(a => a.label.toLowerCase());
  const t = (S.info?.time_attrs || []).map(attrLabel).map(x => x.toLowerCase());
  $$(".ex-groups").forEach(e => { e.textContent = g.length ? g.slice(0, 2).join(", ") : "text types"; });
  $$(".ex-group").forEach(e => { e.textContent = g.length ? `e.g. by ${g[0]}` : "text type"; });
  $$(".ex-time").forEach(e => { e.textContent = t.length ? `e.g. ${t[0]}` : "none in this corpus"; });
}

// ------------------------------------------------------------------ metadata schema editor
const TYPE_HELP = { category: "labels: groups, subcorpora, bands", number: "numbers: ranges, numeric axis", date: "YYYY, YYYY-MM or YYYY-MM-DD: time axis", text: "free text or identifiers: shown, never grouped" };
function metadataCard() {
  const I = S.info, sch = I.schema || {};
  if (!I.doc_attrs.length) return el("p", { class: "hint" }, "This corpus has no document metadata.");
  const levels = sch.levels || [];
  const rows = I.doc_attrs.map(a => el("tr", { "data-attr": a.name },
    el("td", {}, el("code", {}, a.name)),
    el("td", {}, el("input", { class: "md-label", value: a.label })),
    el("td", {}, el("select", { class: "md-type", title: TYPE_HELP[a.type] }, ["category", "number", "date", "text"].map(t => el("option", { value: t, selected: t === a.type, title: TYPE_HELP[t] }, t)))),
    el("td", { class: "num" }, fmtInt(a.n_values)),
    el("td", { class: "num", title: "Documents without a value / with a value that does not fit the type (left out of time and numeric analyses)" },
      `${fmtInt(a.n_missing)}${a.n_invalid ? ` / ${fmtInt(a.n_invalid)} invalid` : ""}`),
    el("td", {}, a.precision || ""),
    el("td", {}, el("input", { type: "radio", name: "md-group", value: a.name, checked: I.default_group === a.name, disabled: !a.groupable })),
    el("td", {}, el("input", { type: "radio", name: "md-time", value: a.name, checked: (I.time_attrs || [])[0] === a.name, disabled: !(I.time_attrs || []).includes(a.name) })),
    el("td", {}, el("input", { type: "number", class: "md-level", min: 0, max: 9, style: "width:3.6em", value: levels.includes(a.name) ? levels.indexOf(a.name) + 1 : "",
      title: "Position in the hierarchy of documents (1 = outermost, e.g. author; 2 = work …). Empty = not a level." }))));
  const save = async () => {
    const attributes = {}, lv = [];
    for (const tr of $$("#md-table tbody tr")) {
      const n = tr.dataset.attr, a = attrOf(n);
      const label = tr.querySelector(".md-label").value.trim(), type = tr.querySelector(".md-type").value;
      attributes[n] = { label: label || n, type };
      if (a.bin_origin !== undefined) attributes[n].bin_origin = a.bin_origin;
      const k = tr.querySelector(".md-level").value;
      if (k !== "") lv.push([+k, n]);
    }
    lv.sort((x, y) => x[0] - y[0]);
    const body = { attributes, levels: lv.map(x => x[1]), default_group: $("input[name=md-group]:checked")?.value || null,
      default_time: $("input[name=md-time]:checked")?.value || null, kwic: sch.kwic ?? null };
    try { await api("/api/schema", { schema: body }, "PUT"); subcChanged(); await loadInfo(); $("#md-msg").textContent = "Saved."; }
    catch (e) { showError(e.message); }
  };
  return el("div", { class: "card pad info-meta-card" },
    el("h2", {}, "Metadata"),
    el("p", { class: "hint" }, "What each document attribute is. Types and defaults are guessed from the values; your changes are saved with the corpus (schema.json) and kept when the index is rebuilt. ",
      el("b", {}, "Levels"), " declare how documents are nested (e.g. 1 = author, 2 = work when documents are chapters): text-level tests then use as unit of observation the outermost level nested in the groups compared, instead of treating documents of the same work as independent."),
    el("div", { class: "md-wrap" }, el("table", { class: "data compact", id: "md-table" },
      el("thead", {}, el("tr", {}, ...[["Attribute"], ["Label"], ["Type"], ["Values"], ["Missing", "Documents without a value (and with a value that does not fit the type)"], ["Prec.", "Precision of a date: its least precise value"],
        ["Group", "Default attribute for grouping documents"], ["Time", "Default time axis"], ["Level", "Position in the hierarchy of documents: 1 = outermost"]].map(([h, t]) => el("th", { title: t || "" }, h)))),
      el("tbody", {}, rows))),
    el("div", { class: "row" }, el("button", { type: "button", class: "btn primary", onclick: save }, "Save metadata settings"), el("span", { id: "md-msg", class: "hint" })));
}

// ------------------------------------------------------------------ wiring
function init() {
  paintIcons();
  // the app icon opens the menu over the page when the menu shows only its icons (every page
  // but the dashboard, or a narrow window); with the full menu, it leads to the dashboard
  $("#menu-btn").addEventListener("click", () => {
    if (!document.body.classList.contains("nav-rail") && !matchMedia("(max-width: 1100px)").matches) { setPage("dash"); return; }
    const open = $("#sidebar").classList.toggle("open");
    $("#menu-btn").setAttribute("aria-expanded", String(open));
  });
  // shade alternate lines of concordances, coding tables and result tables (a setting of the app)
  const zebra = on => { document.body.classList.toggle("zebra", on); $$(".zebra-opt").forEach(c => { c.checked = on; }); store.set("zebra", on); };
  zebra(!!store.get("zebra", false));
  $$(".zebra-opt").forEach(c => c.addEventListener("change", () => zebra(c.checked)));
  // the opened menu closes on a click elsewhere
  document.addEventListener("pointerdown", e => {
    if ($("#sidebar").classList.contains("open") && !e.target.closest("#sidebar, #menu-btn")) {
      $("#sidebar").classList.remove("open");
      $("#menu-btn").setAttribute("aria-expanded", "false");
    }
  });
  $$(".sidebar a").forEach(a => { a.title = a.textContent.trim(); });
  window.addEventListener("popstate", () => setPage(location.hash.slice(1) || "dash", false));
  for (const [pg, ch] of Object.entries(HELP_OF)) {
    for (const h of $$(`#page-${pg} h1`)) h.append(el("a", { class: "help-q", href: `#help/${ch}`, title: "Help on this page", "aria-label": `Help: ${h.textContent.trim()}` }, "?"));
  }
  $$("a[href^='#']").forEach(a => a.addEventListener("click", e => {
    const p = a.getAttribute("href").slice(1);
    if ($("#page-" + p.split("/")[0])) {
      e.preventDefault();
      if (p === "kwic" && S.page === "kwic") S.showForm = true;
      setPage(p);
    }
  }));
  // concordance form
  $$("[data-ftab]").forEach(b => b.addEventListener("click", () => setFormTab(b.dataset.ftab)));
  $$("input[name=qtype]").forEach(r => r.addEventListener("change", syncQtype));
  $("#kwic-form").addEventListener("submit", e => { e.preventDefault(); submitForm(); });
  $("#q-cql").addEventListener("keydown", e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); submitForm(); } });
  $("#subc-form").addEventListener("change", () => setSubc($("#subc-form").value));
  const newSeed = () => { $("#smp-seed").value = String(Math.floor(Math.random() * 1e6)); };
  newSeed();
  $("#smp-reseed").addEventListener("click", () => { newSeed(); previewCochran(); });
  $("#smp-apply").addEventListener("click", () => {
    if ($("#smp-seed").value === "") newSeed();
    const cochran = smpMode() === "cochran" ? cochranParams() : null;
    S.sample = { n: cochran ? null : Math.max(1, +$("#smp-n").value || 250), seed: +$("#smp-seed").value, per_doc: +$("#smp-doc").value || 0,
      cochran, key: sampleKey() };
    runKwic(1);
  });
  $("#smp-off").addEventListener("click", () => { S.sample = null; runKwic(1); });
  $$("#smp-mode button").forEach(b => b.addEventListener("click", () => {
    $$("#smp-mode button").forEach(x => x.classList.toggle("on", x === b));
    $("#smp-n-row").hidden = b.dataset.m === "cochran";
    $("#smp-cochran").hidden = b.dataset.m !== "cochran";
    previewCochran();
  }));
  ["#smp-conf", "#smp-margin", "#smp-p", "#smp-deff", "#smp-fpc", "#smp-doc"].forEach(id => $(id).addEventListener("input", previewCochran));
  $("[data-menu=sample]").addEventListener("click", previewCochran);
  const b0 = store.get("rfBase", 1000000);
  $("#rf-base").value = String(rfValid(b0) ? b0 : 1000000);
  syncRfLabels();
  $("#rf-base").addEventListener("change", () => {
    store.set("rfBase", rfBase());
    syncRfLabels();
    rerenderRf();
  });
  $("#unit").value = store.get("unit", "tokens");
  $("#unit").addEventListener("change", () => {
    store.set("unit", unit());
    if (S.page === "kwic" && S.kwic && !S.showForm) runKwic(S.kwicPage);
    else if (["freq", "coll", "cmp", "time", "lex"].includes(S.page)) setPage(S.page, false);
  });
  $("#subc").addEventListener("change", () => {
    setSubc($("#subc").value);
    if (S.page === "div") runDiv();
    if (S.page === "ca") runCa();
    if (S.page === "wl") runWl(1);
    if (S.page === "kwic" && S.kwic && !S.showForm) runKwic(1);
    else if (["freq", "coll", "cmp", "time", "lex", "thes", "pat"].includes(S.page)) setPage(S.page, false);
  });
  // results toolbar
  $$("[data-menu]").forEach(b => b.addEventListener("click", e => { e.stopPropagation(); toggleMenu(b.dataset.menu, b); }));
  $$(".menu").forEach(m => m.addEventListener("click", e => e.stopPropagation()));
  document.addEventListener("click", closeMenus);
  $$("[data-sort]").forEach(b => b.addEventListener("click", () => {
    S.view.sort = b.dataset.sort;
    if (["left1", "right1", "node"].includes(b.dataset.sort)) S.view.sortAttr = "lc";
    runKwic(1);
  }));
  $("#sort-apply").addEventListener("click", () => { S.view.sort = $("#sort-pos").value; S.view.sortAttr = $("#sort-attr").value; runKwic(1); });
  $$("#view-mode button").forEach(b => b.addEventListener("click", () => { S.view.view = b.dataset.v; runKwic(S.kwicPage); }));
  $("#show-attr").addEventListener("change", e => { S.view.show = e.target.value; store.set("view", S.view); renderKwic(S.kwic.res); });
  $("#kwic-layout").addEventListener("change", e => { S.view.layout = e.target.value; store.set("view", S.view); renderKwic(S.kwic.res); });
  $("#ctx").addEventListener("change", e => { S.view.ctx = Math.max(1, Math.min(60, +e.target.value || 10)); runKwic(S.kwicPage); });
  $("#page-size").addEventListener("change", e => { S.view.pageSize = +e.target.value; runKwic(1); });
  $("[data-act=new]").addEventListener("click", () => { S.showForm = true; showKwicView(); });
  $("[data-act=filter]").addEventListener("click", () => {
    const p = $("#filter-panel");
    p.hidden = !p.hidden;
    if (!p.hidden) {
      const f = filterChain(S.filter).filter(x => !x.node).at(-1) || { mode: "pos", attr: "lemma", value: "", left: 5, right: 5 };
      $("#f-mode").value = f.mode; $("#f-attr").value = f.attr; $("#f-value").value = f.value; $("#f-left").value = f.left; $("#f-right").value = f.right;
      $("#f-value").focus();
    }
  });
  const applyFilter = async () => {
    const v = $("#f-value").value.trim(), before = S.filter;
    // the panel edits the last context filter; the others (e.g. the form chosen in Frequency) stay
    const chain = filterChain(before), k = chain.findLastIndex(x => !x.node);
    const own = v ? [{ mode: $("#f-mode").value, attr: $("#f-attr").value, value: v, left: +$("#f-left").value || 0, right: +$("#f-right").value || 0 }] : [];
    chain.splice(k < 0 ? chain.length : k, k < 0 ? 0 : 1, ...own);
    const mine = S.filter = filterOf(chain);
    $("#filter-panel").hidden = true;
    // refused (an invalid expression): the lines shown keep their filter, and this one can be corrected
    if (!await runKwic(1) && S.filter === mine) { S.filter = before; $("#filter-panel").hidden = false; }
  };
  $("#f-apply").addEventListener("click", applyFilter);
  $("#f-value").addEventListener("keydown", e => { if (e.key === "Enter") applyFilter(); });
  $("#f-cancel").addEventListener("click", () => { $("#filter-panel").hidden = true; });
  $("[data-act=coll]").addEventListener("click", () => setPage("coll"));
  $$("[data-dl]").forEach(b => b.addEventListener("click", async () => {
    closeMenus();
    if (!S.kwic) return;
    const ext = b.dataset.dl;
    try { download(await api(`/api/kwic.${ext}`, S.kwic.body), `concordance.${ext}`); } catch (e) { showError(e.message); }
  }));
  // other tools
  $("#fr-run").addEventListener("click", runFreq);
  pgBind();
  $("#fr-by").addEventListener("change", () => { $("#fr-zero-l").hidden = $("#fr-by").value !== "doc"; S.q.text.trim() && runFreq(); });
  $("#fr-zero").addEventListener("change", () => S.q.text.trim() && runFreq());
  $("#c-run").addEventListener("click", runColl);
  $$("#c-view button").forEach(b => b.addEventListener("click", () => setCollView(b.dataset.v)));
  $("#n-reset").addEventListener("click", netInit);
  $("#n-k").addEventListener("change", netInit);
  $("#n-svg").addEventListener("click", netExportSvg);
  $("#cg-run").addEventListener("click", runCollGroups);
  $("#cg-filter").addEventListener("change", renderCollGroups);
  $("#cg-csv").addEventListener("click", exportCollGroups);
  $("#cg-by").addEventListener("change", () => { $("#cg-subcs").hidden = $("#cg-by").value !== "__subc"; });
  $("#kw-run").addEventListener("click", runKw);
  $("#cmp-run").addEventListener("click", runCmp);
  $("#dv-run").addEventListener("click", runDiv);
  $("#dv-csv").addEventListener("click", exportDiv);
  $("#dv-by").addEventListener("change", () => { S.dvByTouched = true; $("#dv-subcs").hidden = $("#dv-by").value !== "__subc"; });
  $$("#dv-metric button").forEach(b => b.addEventListener("click", () => { S.dvMetric = b.dataset.m; renderDiv(); }));
  $("#t-run").addEventListener("click", runTime);
  $("#u-run").addEventListener("click", runUfa);
  $("#t-attr").addEventListener("change", syncTimeOpts);
  $("#t-gran").addEventListener("change", syncTimeOpts);
  $("#t-csv").addEventListener("click", () => { const t = S.tables["t-table"]; if (t) saveCsv(csvNote(S.timeRes, csvBase(S.timeRes.unit), `periods: ${S.timeRes.time_attr}`) + csvOf(t.cols, t.rows), "over_time.csv"); });
  $("#u-csv").addEventListener("click", () => {
    const r = S.ufaRes; if (!r) return;
    const ch = ["from,to,change,overlap,gained,lost", ...r.change.filter(Boolean).map(c => [c.from, c.to, c.change, c.overlap, `"${c.new.join(" ")}"`, `"${c.lost.join(" ")}"`].join(","))].join("\n");
    const cl = csvOf(S.tables["u-table"].cols, S.tables["u-table"].rows);
    saveCsv(`${csvNote(r)}# periods: ${r.usable_labels.join(" ")}\n${cl}\n\n${ch}\n`, "collocate_fluctuation.csv");
  });
  $("#cmp-csv").addEventListener("click", exportCmp);
  $("#cmp-by").addEventListener("change", () => { $("#cmp-subcs").hidden = $("#cmp-by").value !== "__subc"; });
  $("#fr-to-cmp").addEventListener("click", () => {
    const [by, attr] = $("#fr-by").value.split(":");
    if (by === "doc_attr" && [...$("#cmp-by").options].some(o => o.value === "attr:" + attr)) $("#cmp-by").value = "attr:" + attr;
    $("#cmp-subcs").hidden = $("#cmp-by").value !== "__subc";
    setPage("cmp");
  });
  $("#kw-reftype").addEventListener("change", syncRefType);
  $("#kw-upload-btn").addEventListener("click", () => $("#kw-upload").click());
  $("#kw-upload").addEventListener("change", async e => {
    const f = e.target.files[0];
    if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    try { const r = await api("/api/reference", fd); S.info.reference_lists = r.reference_lists;
      $("#kw-reflist").replaceChildren(...r.reference_lists.map(n => el("option", {}, n))); $("#kw-reflist").value = f.name;
      showError(r.skipped ? `${f.name}: ${fmtInt(r.read)} items read, ${fmtInt(r.skipped)} lines without a frequency left out.` : ""); }
    catch (err) { showError(err.message); }
    e.target.value = "";
  });
  for (const [btn, tbl, name] of [["#fr-csv", "fr-table", "frequency.csv"], ["#c-csv", "c-table", "collocations.csv"], ["#kw-csv", "kw-table", "keywords.csv"]]) {
    $(btn).addEventListener("click", () => {
      const t = S.tables[tbl];
      if (!t) return;
      const head = tbl === "c-table" ? csvNote(S.collRes, csvBase(S.collRes._ask.unit), `CPN (Brezina, McEnery & Wattam 2015): ${S.collRes.cpn}`)
        : tbl === "fr-table" ? csvNote(S.freqRes[0], csvBase(S.freqRes[0]._ask.unit)) : kwNote(...S.kwRes);
      saveCsv(head + csvOf(t.cols, t.rows), name);
    });
  }
  subcBind();
  wlBind();
  caBind();
  $("#drawer-close").addEventListener("click", () => { $("#drawer").hidden = true; });
  $("#ctx-more").addEventListener("click", () => S.ctxLine && openContext(S.ctxLine, S.ctxWidth * 2));
  document.addEventListener("keydown", e => { if (e.key === "Escape") { $("#drawer").hidden = true; closeMenus(); } });

  $("#corpus").addEventListener("change", () => switchCorpus($("#corpus").value));
  $("#kw-refcorpus").addEventListener("change", loadRefCorpusSubs);
  // setPage and loadInfo use the scripts after this one: a quick answer of the server must wait for them
  const scripts = document.readyState === "complete" ? null : new Promise(done => document.addEventListener("DOMContentLoaded", done, { once: true }));
  loadCorpora().then(() => scripts).then(loadInfo).then(() => {
    if (S.info) {
      const sc = ownStore.get("subc." + S.corpus, "");
      if ([...$("#subc").options].some(o => o.value === sc)) setSubc(sc);
      syncRefType();
      fillForm();
    }
    setPage(location.hash.slice(1) || "dash", false);
    const lost = S.unreadable.find(u => u.id && u.id === ownStore.get("corpus", null));
    if (lost) showError(`The corpus “${lost.id}” cannot be read at the moment (${lost.error}). See the Corpora page.`);
  }).catch(e => { showError(e.message); setPage("corpora", false); });
}
init();
