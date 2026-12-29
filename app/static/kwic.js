// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// ------------------------------------------------------------------ KWIC tables (Concordance, Coding)
// Columns are resized by dragging the edge of their header (double-click restores the default
// widths); the widths are kept per kind of table. Contexts wrap over several lines: the left
// context is right-aligned and its last line is the line of the node, where the right context
// begins (kwicAlign moves the node and the right context down to that line).
// Depends on app.js globals: el, store.

// cols: [{ key, label, w: default width ("52px", "16%"; null = a share of the rest), cls }]
function kwicHead(table, kind, cols) {
  table._cols = cols;
  table._kind = kind;
  table.append(el("colgroup", {}, cols.map(c => el("col", { "data-k": c.key }))),
    el("thead", {}, el("tr", {}, cols.map((c, i) => el("th", { class: c.cls || "", scope: "col" }, c.label,
      el("span", { class: "col-grip", title: "Drag to resize the column; double-click to restore the default widths",
        onpointerdown: ev => kwicResize(ev, table, i),
        ondblclick: () => { store.set("cols." + kind, null); kwicWidths(table); kwicAlign(table); } }))))));
  kwicWidths(table);
  kwicWatch(table);
}

// The saved widths (in px) or the defaults. Saved widths fix the table's width to their sum.
function kwicWidths(table) {
  const saved = store.get("cols." + table._kind, null);
  const cols = [...table.querySelectorAll("colgroup > col")];
  if (saved) {
    const w = table._cols.map(c => saved[c.key] || (c.w && c.w.endsWith("px") ? parseFloat(c.w) : 150));
    cols.forEach((col, k) => { col.style.width = w[k] + "px"; });
    table.style.width = w.reduce((a, b) => a + b, 0) + "px";
  } else {
    cols.forEach((col, k) => { col.style.width = table._cols[k].w || ""; });
    table.style.width = "";
    kwicFitNode(table);
  }
}

// Concordance (default widths only): the node column is as wide as its longest node (at most 30 %
// of the table), and the left and right contexts share the rest equally, so that the node stays
// close to both contexts.
function kwicFitNode(table) {
  if (!(table._kind || "").startsWith("kwic") || !table.tBodies[0] || !table.offsetWidth) return;
  const nodes = [...table.tBodies[0].querySelectorAll("td.node > .kx")];
  if (!nodes.length) return;
  const pad = 20;   // the cell's padding, and a little air
  const r = document.createRange();
  const text = x => { r.selectNodeContents(x); return r.getBoundingClientRect().width; };
  const w = Math.min(Math.max(...nodes.map(text)) + pad, table.offsetWidth * 0.3);
  const col = k => table.querySelector(`colgroup > col[data-k="${k}"]`);
  col("node").style.width = Math.max(64, Math.ceil(w)) + "px";
  col("left").style.width = col("right").style.width = "";
}

// Concordance, one line per hit: the left context is cut before its first word that does not fit
// whole, and an ellipsis shows the cut (no letters half cut off).
function kwicTrim(table) {
  if (!table.classList.contains("kwic") || table.classList.contains("sentence")) return;
  const cells = [...table.tBodies[0].querySelectorAll("td.left > .kx")].filter(kx => kx.firstElementChild);
  for (const kx of cells) {
    kx.classList.remove("cut");
    for (const t of kx.firstElementChild.children) t.hidden = false;
  }
  // measure everything first, then hide: the context is right-aligned, so hiding its first words
  // does not move the others
  const hide = cells.map(kx => {
    const span = kx.firstElementChild;
    if (span.offsetWidth <= kx.clientWidth) return null;
    const lim = kx.getBoundingClientRect().left + parseFloat(getComputedStyle(kx).fontSize) * 1.2;   // room for the ellipsis
    const out = [];
    for (const t of span.children) { if (t.getBoundingClientRect().left < lim) out.push(t); else break; }
    return out;
  });
  cells.forEach((kx, k) => { if (hide[k]) { kx.classList.add("cut"); for (const t of hide[k]) t.hidden = true; } });
}

function kwicResize(ev, table, i) {
  ev.preventDefault();
  const grip = ev.currentTarget;
  const cols = [...table.querySelectorAll("colgroup > col")];
  const w = [...table.tHead.rows[0].cells].map(th => th.getBoundingClientRect().width);
  const apply = () => {
    cols.forEach((col, k) => { col.style.width = w[k] + "px"; });
    table.style.width = w.reduce((a, b) => a + b, 0) + "px";
  };
  apply();
  const x0 = ev.clientX, w0 = w[i];
  let frame = 0;
  grip.classList.add("on");
  grip.setPointerCapture(ev.pointerId);
  const move = e => {
    w[i] = Math.max(36, w0 + e.clientX - x0);
    apply();
    if (!frame) frame = requestAnimationFrame(() => { frame = 0; kwicAlign(table); });
  };
  const up = () => {
    grip.classList.remove("on");
    grip.removeEventListener("pointermove", move);
    grip.removeEventListener("pointerup", up);
    grip.removeEventListener("pointercancel", up);
    if (w[i] === w0) { kwicWidths(table); kwicAlign(table); return; }   // a click, not a drag: nothing to keep
    store.set("cols." + table._kind, Object.fromEntries(table._cols.map((c, k) => [c.key, Math.round(w[k])])));
    kwicAlign(table);
  };
  grip.addEventListener("pointermove", move);
  grip.addEventListener("pointerup", up);
  grip.addEventListener("pointercancel", up);
}

// Top of the first (or last) character of a box's text, leaving out <sub> annotations.
function kwicEdge(box, last) {
  const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT,
    { acceptNode: n => n.data.trim() && !n.parentElement.closest("sub") ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT });
  let t = walk.nextNode();
  if (!t) return null;
  if (last) for (let x = walk.nextNode(); x; x = walk.nextNode()) t = x;
  const i = last ? t.data.trimEnd().length - 1 : t.data.length - t.data.trimStart().length;
  const r = document.createRange();
  r.setStart(t, i);
  r.setEnd(t, i + 1);
  return r.getBoundingClientRect().top;
}

// Put the end of the left context, the start of the node and the start of the right context of
// every row on the same line.
function kwicAlign(table) {
  if (!table.isConnected || !table.offsetWidth || !table.tBodies[0]) return;
  kwicTrim(table);
  const rows = [...table.tBodies[0].rows].map(tr => ["left", "node", "right"].map(k => tr.querySelector(`td.${k} > .kx`)))
    .filter(r => r.every(Boolean));
  for (const r of rows) for (const box of r) box.style.marginTop = "";
  const tops = rows.map(([l, n, rt]) => [kwicEdge(l, true), kwicEdge(n, false), kwicEdge(rt, false)]);
  rows.forEach((r, k) => {
    const known = tops[k].filter(x => x !== null);
    if (!known.length) return;
    const line = Math.max(...known);
    r.forEach((box, j) => { const t = tops[k][j]; if (t !== null && line - t > 0.5) box.style.marginTop = (line - t) + "px"; });
  });
  if (typeof placePicker === "function") placePicker();   // the coding page's open menu of categories
}

// Align again whenever the table's width changes (window resized, page shown again) and once the
// fonts are loaded.
const KWIC_RO = typeof ResizeObserver === "function" ? new ResizeObserver(entries => {
  for (const e of entries) {
    const t = e.target, w = Math.round(e.contentRect.width);
    if (t._w !== w) { t._w = w; requestAnimationFrame(() => kwicAlign(t)); }
  }
}) : null;
function kwicWatch(table) {
  if (KWIC_RO && !table._watched) { table._watched = true; KWIC_RO.observe(table); }
  requestAnimationFrame(() => kwicAlign(table));
  document.fonts?.ready.then(() => {
    if (!table.classList.contains("sentence") && !store.get("cols." + table._kind, null)) kwicFitNode(table);
    kwicAlign(table);
  });
}
