// SPDX-License-Identifier: GPL-3.0-or-later
// Correspondence analysis of a lexical table (items × parts of the corpus) and Ward clustering of
// its factor coordinates (/api/ca; maths in app/ca.py). Functions only: loaded before app.js,
// bound by caBind() from init(); caOptions() fills the column choices when a corpus is loaded.
const CA = { res: null, key: null, touched: false };
const CA_ATTRS = { lemma: "lemmas", lc: "word forms", word: "word forms (case)", pos: "POS", tag: "tags", sem: "semantic tags" };
const CA_CATS = 8;   // cluster colours: CSS variables --cat1 … --cat8 (style.css, light and dark)
const caCat = c => `var(--cat${((c - 1) % CA_CATS) + 1})`;

function caCols() {
  const v = $("#cor-by").value;
  if (v === "__subc") return { group_subcorpora: $$("#cor-subcs input:checked").map(i => i.value) };
  if (v === "__doc") return { by_doc: true };
  return { group_attr: v.replace(/^attr:/, "") };
}
function caBody() {
  const k = +$("#cor-k").value;
  return {
    subcorpus: $("#subc").value || null, attr: $("#cor-attr").value, unit: $("#cor-unit").value, ...caCols(),
    min_freq: Math.max(1, +$("#cor-min").value || 1), max_rows: Math.max(2, Math.min(5000, +$("#cor-max").value || 200)),
    item_regex: $("#cor-regex").value.trim(),
    row_sup: $("#cor-rowsup").value.split(",").map(s => s.trim()).filter(Boolean),
    col_sup: $$("#cor-colsup input:checked").map(i => i.value),
    cluster: $("#cor-cluster").value, cluster_axes: +$("#cor-caxes").value, k: k > 0 ? Math.floor(k) : 0,
  };
}
const caKey = () => JSON.stringify([S.defs, S.corpus, caBody()]);

// the parts that the chosen columns will have, for the choice of supplementary columns
function caParts() {
  const v = $("#cor-by").value;
  if (v === "__subc") return (S.info?.subcorpora || []).filter(sc => $$("#cor-subcs input:checked").some(i => i.value === sc.id)).map(sc => sc.name);
  if (v === "__doc" || !v) return [];
  const a = attrOf(v.replace(/^attr:/, ""));
  return [...(a?.values || []).map(String), ...(a?.n_missing ? ["(none)"] : [])];
}
function caSyncParts() {
  $("#cor-subcs").hidden = $("#cor-by").value !== "__subc";
  const parts = caParts();
  const prev = new Set($$("#cor-colsup input:checked").map(i => i.value));
  $("#cor-colsup").replaceChildren(...parts.map(p => el("label", {}, el("input", { type: "checkbox", value: p, checked: prev.has(p) }), p)));
  $("#cor-colsup-card").hidden = parts.length < 3;
}
function caOptions() {
  const sel = $("#cor-by");
  fillGroupSelect(sel, 500, { keep: CA.touched });
  // a map needs at least three columns: prefer an attribute with three values or more
  if (!CA.touched) {
    const cur = attrOf(sel.value.replace(/^attr:/, ""));
    const three = groupAttrs(500).find(a => a.values.length >= 3);
    if (cur && cur.values.length < 3 && three) sel.value = "attr:" + three.name;
  }
  sel.insertBefore(el("option", { value: "__doc" }, "each document"), sel.querySelector("option[value=__subc]"));
  subcTicks($("#cor-subcs"));
  const a = $("#cor-attr"), opt = a.querySelector("option[value=sem]");
  if (hasSem() && !opt) a.append(el("option", { value: "sem" }, "semantic tags (USAS)"));
  if (!hasSem() && opt) { if (a.value === "sem") a.value = "lemma"; opt.remove(); }
  caSyncParts();
}
function caReset() {
  CA.res = null; CA.key = null;
  $("#cor-results").hidden = true;
  $("#cor-summary").replaceChildren(); $("#cor-stats").replaceChildren();
  $("#cor-csv").disabled = true;
}
function caEnter() {
  if (S.info && CA.key !== caKey()) runCa();
}

async function runCa() {
  const body = caBody();
  if (body.group_subcorpora && body.group_subcorpora.length < 2) { showError("Tick at least two subcorpora."); return; }
  showError("");
  $("#cor-summary").replaceChildren("Computing…");
  const live = latest("ca"), q = ask(), key = caKey();
  try {
    const res = await api("/api/ca", body);
    if (!live()) return;
    res._ask = q;
    CA.res = res; CA.key = key; CA.body = body;
    caAxisSelects(res);
    renderCa();
  } catch (e) { if (live()) { $("#cor-summary").replaceChildren(); showError(e.message); } }
}

function caAxisSelects(res) {
  const n = res.rows[0].coord.length;
  const fill = (sel, def) => {
    const prev = +sel.value;
    sel.replaceChildren(...Array.from({ length: n }, (_, i) => el("option", { value: i }, `Axis ${i + 1} (${fmtNum(res.eig[i].pct, 1)}%)`)));
    sel.value = String(prev >= 0 && prev < n && sel.dataset.touched ? prev : Math.min(def, n - 1));
  };
  fill($("#cor-x"), 0);
  fill($("#cor-y"), 1);
  $("#cor-y").disabled = n < 2;
}
const caAxes = () => [+$("#cor-x").value || 0, +$("#cor-y").value || 0];

function renderCa() {
  const res = CA.res;
  if (!res) return;
  const [ax, ay] = caAxes();
  const cl = res.clustering;
  const what = CA_ATTRS[res.attr] || res.attr;
  $("#cor-summary").replaceChildren(el("b", {}, res._ask.subName), ` · ${fmtInt(res.I)} ${what} × ${fmtInt(res.J)} columns · `,
    el("b", {}, fmtInt(res.n)), ` ${unitLabel(res.unit)} in the table (${fmtNum(100 * res.n / Math.max(1, res.tokens_in_parts), 1)}% of the ${fmtInt(res.tokens_in_parts)} of the columns) · ${res.ms} ms`);
  const cards = $("#cor-stats");
  cards.replaceChildren();
  const card = (k, v, title, warn) => cards.append(el("div", { class: "stat" + (warn ? " warn" : ""), title: title || "" }, el("div", { class: "k" }, k), el("div", { class: "v" }, v)));
  card("Total inertia", `φ² = ${fmtNum(res.total_inertia, 4)}`, "Sum of the eigenvalues = χ² / n: how far the profiles are, on average, from the average profile");
  if (res.chi2 !== null) card("χ² of the table", `${fmtNum(res.chi2, 1)} (n = ${fmtInt(res.n)})`, "Descriptive only: tokens are not independent observations, so no p-value is given (Kilgarriff 2005)");
  card("Rows", `${fmtInt(res.I)} of ${fmtInt(res.candidates)} ${what} with f ≥ ${res.min_freq}`, "The most frequent items that pass the filters are the active rows");
  if (cl) card(`Clusters of the ${cl.of === "cols" ? "columns" : "rows"}`, `${cl.k}${cl.k === cl.suggested ? " (suggested)" : ` (suggested: ${cl.suggested})`} · ${fmtNum(cl.between_pct, 1)}% of the inertia between clusters`,
    `Ward on ${cl.axes === res.K ? "all the axes (χ² distances)" : `the first ${cl.axes} axes`}`);
  if (res.overlap) card("Warning", `Active columns share documents: ${res.overlap_pairs.slice(0, 3).map(p => p.join(" and ")).join("; ")}${res.overlap_pairs.length > 3 ? "…" : ""}. Those documents count in each and pull the columns together, and the table has no χ². To place a column without letting it shape the axes, make it supplementary.`,
    "The table juxtaposes several partitions (Greenacre 2017: ch. 17, stacked tables) instead of being one", true);
  if (res.empty_parts.length) card("Left out", `Columns without any of the rows: ${res.empty_parts.join(", ")}`, "", true);
  if (res.absent_sup.length) card("Not found", `Supplementary columns without documents here: ${res.absent_sup.join(", ")}`, "", true);
  if (res.unknown_items.length) card("Not found", `Supplementary rows not in the corpus: ${res.unknown_items.join(", ")}`, "", true);
  $("#cor-results").hidden = false;
  $("#cor-csv").disabled = false;
  $("#cor-scree").replaceChildren(caScree(res));
  renderTable("cor-eig", [
    { key: "axis", label: "Axis", num: true },
    { key: "eigenvalue", label: "Eigenvalue", num: true, fmt: r => fmtNum(r.eigenvalue, 5) },
    { key: "pct", label: "% of inertia", num: true, fmt: r => fmtNum(r.pct, 2) },
    { key: "cum", label: "Cumulative %", num: true, fmt: r => fmtNum(r.cum, 2) },
  ], res.eig.slice(0, 10));
  caMap();
  caDendro();
  const clusterOf = side => (cl && cl.of === side ? i => cl.clusters[i] : null);
  caTable("cor-cols", res.cols, res.cols_sup, res.J, ax, ay, clusterOf("cols"), true);
  caTable("cor-rows", res.rows, res.rows_sup, res.I, ax, ay, clusterOf("rows"), false);
}

function caTable(id, pts, sup, nAct, ax, ay, clusterOf, isCol) {
  const avg = 100 / nAct;
  const rows = [...pts.map((p, i) => ({ ...p, _i: i, cluster: clusterOf ? clusterOf(i) : null })), ...sup.map(p => ({ ...p, _sup: true }))];
  const v = (p, key, a) => (p[key] ? p[key][a] : null);
  const ctrCell = a => r => { const x = v(r, "ctr", a); return x === null || x === undefined ? "" : el("span", { class: x > avg ? "cor-hi" : "" }, fmtNum(x, 2)); };
  const axisCols = a => [
    { key: `c${a}`, label: `Coord ${a + 1}`, num: true, sortVal: r => v(r, "coord", a) ?? -Infinity, fmt: r => fmtNum(v(r, "coord", a), 3), csv: r => v(r, "coord", a) },
    { key: `t${a}`, label: `Ctr ${a + 1} %`, num: true, sortVal: r => v(r, "ctr", a) ?? -Infinity, fmt: ctrCell(a), csv: r => v(r, "ctr", a),
      title: `Contribution to axis ${a + 1}, in %; bold: above the average (${fmtNum(avg, 2)}%)` },
    { key: `q${a}`, label: `cos² ${a + 1}`, num: true, sortVal: r => v(r, "cos2", a) ?? -Infinity, fmt: r => fmtNum(v(r, "cos2", a), 3), csv: r => v(r, "cos2", a) },
  ];
  const cols = [
    { key: "label", label: isCol ? "Column" : "Item", fmt: r => r._sup ? el("span", {}, r.label, " ", el("i", { class: "dim" }, "sup.")) : r.label, csv: r => r.label + (r._sup ? " (sup.)" : "") },
    ...(!isCol ? semCol(CA.res.attr, "label") : []),
    ...(isCol ? [{ key: "docs", label: "Documents", num: true, fmt: r => fmtInt(r.docs) }] : []),
    { key: "f", label: "Frequency", num: true, fmt: r => fmtInt(r.f), title: isCol ? "Occurrences of the active rows in the column" : "Frequency in the active columns" },
    { key: "mass", label: "Mass", num: true, sortVal: r => r.mass ?? -Infinity, fmt: r => fmtNum(r.mass, 4) },
    { key: "inertia_pct", label: "Inertia %", num: true, sortVal: r => r.inertia_pct ?? -Infinity, fmt: r => fmtNum(r.inertia_pct, 2) },
    ...axisCols(ax), ...(ay !== ax ? axisCols(ay) : []),
    { key: "quality", label: "Quality", num: true, sortVal: r => caQuality(r, ax, ay) ?? -Infinity, fmt: r => fmtNum(caQuality(r, ax, ay), 3), csv: r => caQuality(r, ax, ay),
      title: "cos² on the two axes of the map: the share of the point's inertia that the map shows" },
    ...(clusterOf ? [{ key: "cluster", label: "Cluster", num: true, fmt: r => r.cluster ? el("span", { class: "cor-cl", style: `color:${caCat(r.cluster)}` }, String(r.cluster)) : "" }] : []),
  ];
  renderTable(id, cols, rows);
}
const caQuality = (p, ax, ay) => (p.cos2 ? p.cos2[ax] + (ay !== ax ? p.cos2[ay] : 0) : null);

// coordinates of a point on the map: principal, or standard (principal / singular value)
// (one axis only: every point on the horizontal axis)
function caXY(p, standard, ax, ay) {
  if (!p.coord) return null;
  const sv = a => Math.sqrt(CA.res.eig[a].eigenvalue);
  const at = a => (!standard ? p.coord[a] : p.std ? p.std[a] : p.coord[a] / sv(a));
  return [at(ax), ay === ax ? 0 : at(ay)];
}

function caScree(res) {
  const eig = res.eig.slice(0, 10);
  const W = 340, H = 170, L = 38, R = 6, T = 14, B = 26;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Percentage of inertia of each axis");
  const top = Math.max(...eig.map(e => e.pct)) * 1.12 || 1;
  const bw = (W - L - R) / eig.length;
  const y = v => T + (H - T - B) * (1 - v / top);
  const tick = [1, 2, 5, 10, 20, 25, 50].find(t => top / t <= 5) || 50;
  for (let v = 0; v <= top; v += tick) {
    svgEl(svg, "line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--surface-container)" });
    svgEl(svg, "text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, `${v}%`);
  }
  eig.forEach((e, i) => {
    const x = L + i * bw;
    svgEl(svg, "rect", { x: x + bw * 0.15, y: y(e.pct), width: bw * 0.7, height: Math.max(0, y(0) - y(e.pct)), rx: 2, fill: "var(--bar)" });
    svgEl(svg, "text", { x: x + bw / 2, y: H - B + 16, "text-anchor": "middle" }, String(e.axis));
    if (i < 4) svgEl(svg, "text", { x: x + bw / 2, y: y(e.pct) - 4, "text-anchor": "middle", class: "lab" }, fmtNum(e.pct, 1));
  });
  return svg;
}

function caMap() {
  const res = CA.res;
  const [ax, ay] = caAxes();
  const mode = $("#cor-maptype").value, show = $("#cor-show").value;
  const rowStd = mode === "colp", colStd = mode === "rowp";
  const cl = res.clustering;
  const avgR = 100 / res.I;
  const pts = [];
  res.cols.forEach((p, i) => pts.push({ p, kind: "col", xy: caXY(p, colStd, ax, ay), cluster: cl && cl.of === "cols" ? cl.clusters[i] : null, w: 1e9 + (p.ctr[ax] + p.ctr[ay]) }));
  res.cols_sup.forEach(p => pts.push({ p, kind: "col", sup: true, xy: caXY(p, colStd, ax, ay), w: 5e8 }));
  let hiddenRows = 0;
  res.rows.forEach((p, i) => {
    const big = p.ctr[ax] > avgR || p.ctr[ay] > avgR;
    if (show === "none" || (show === "ctr" && !big)) { hiddenRows++; return; }
    pts.push({ p, kind: "row", xy: caXY(p, rowStd, ax, ay), cluster: cl && cl.of === "rows" ? cl.clusters[i] : null, w: p.ctr[ax] + p.ctr[ay] });
  });
  if (show !== "none") res.rows_sup.forEach(p => pts.push({ p, kind: "row", sup: true, xy: caXY(p, rowStd, ax, ay), w: 4e8 }));
  const drawn = pts.filter(q => q.xy && Number.isFinite(q.xy[0]) && Number.isFinite(q.xy[1]));
  const one = ax === ay;
  const W = 760, H = one ? 340 : 600, M = 46;
  let x0 = Math.min(0, ...drawn.map(q => q.xy[0])), x1 = Math.max(0, ...drawn.map(q => q.xy[0]));
  let y0 = Math.min(0, ...drawn.map(q => q.xy[1])), y1 = Math.max(0, ...drawn.map(q => q.xy[1]));
  const padX = (x1 - x0) * 0.08 || 0.1, padY = (y1 - y0) * 0.08 || 0.1;
  x0 -= padX; x1 += padX; y0 -= padY; y1 += padY;
  // one scale for both axes: distances on a CA map are only meaningful with equal units
  const s = one ? (W - 2 * M) / (x1 - x0) : Math.min((W - 2 * M) / (x1 - x0), (H - 2 * M) / (y1 - y0));
  const cx = (W - s * (x1 + x0)) / 2, cy = (H + s * (y1 + y0)) / 2;
  const X = v => cx + s * v, Y = v => cy - s * v;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "cor-map");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Correspondence analysis map, axes ${ax + 1} and ${ay + 1}`);
  svgEl(svg, "line", { x1: M / 2, x2: W - M / 2, y1: Y(0), y2: Y(0), stroke: "var(--outline-variant)", "stroke-dasharray": "4 4" });
  svgEl(svg, "line", { x1: X(0), x2: X(0), y1: M / 2, y2: H - M / 2, stroke: "var(--outline-variant)", "stroke-dasharray": "4 4" });
  svgEl(svg, "text", { x: W - M / 2, y: H - 8, "text-anchor": "end", class: "axis" }, `Axis ${ax + 1} (${fmtNum(res.eig[ax].pct, 1)}%)`);
  if (!one) svgEl(svg, "text", { x: X(0) + 6, y: M / 2 + 10, class: "axis" }, `Axis ${ay + 1} (${fmtNum(res.eig[ay].pct, 1)}%)`);
  // labels: the most contributing points first; a label that would overlap one already placed is left out
  const placed = [];
  const fits = b => !placed.some(o => b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1 && b.y1 > o.y0);
  let hiddenLabels = 0;
  const marks = svgEl(svg, "g", {}), labels = svgEl(svg, "g", {});
  for (const q of [...drawn].sort((a, b) => b.w - a.w)) {
    const px = X(q.xy[0]), py = Y(q.xy[1]);
    const color = q.cluster ? caCat(q.cluster) : q.kind === "col" ? "var(--primary)" : "var(--node)";
    const title = `${q.p.label}${q.sup ? " (supplementary)" : ""}: (${fmtNum(q.xy[0], 3)}${NUM.locale === "fr-FR" ? " ; " : ", "}${fmtNum(q.xy[1], 3)})` +
      (q.p.ctr ? ` · ctr ${fmtNum(q.p.ctr[ax], 1)}% / ${fmtNum(q.p.ctr[ay], 1)}%` : "") + ` · quality ${fmtNum(caQuality(q.p, ax, ay), 2)}`;
    const m = q.kind === "col"
      ? svgEl(marks, "rect", { x: px - 5, y: py - 5, width: 10, height: 10, rx: 1.5, fill: q.sup ? "none" : color, stroke: color, "stroke-width": q.sup ? 2 : 1 })
      : svgEl(marks, "circle", { cx: px, cy: py, r: 3.6, fill: q.sup ? "none" : color, stroke: color, "stroke-width": q.sup ? 1.8 : 1 });
    svgEl(m, "title", {}, title);
    const fs = q.kind === "col" ? 13 : 12, wTxt = q.p.label.length * fs * 0.58;
    // candidate positions: right, left, above, below (and, on a single axis, further up or down)
    const cand = [[8, 4, "start"], [-8, 4, "end"], [0, -9, "middle"], [0, 17, "middle"]];
    if (one) for (const d of [1, 2, 3, 4, 5, 6, 7, 8]) cand.push([0, -9 - 14 * d, "middle"], [0, 17 + 14 * d, "middle"]);
    let spot = null;
    for (const [dx, dy, anchor] of cand) {
      const lx = px + dx, ly = py + dy;
      const bx0 = anchor === "start" ? lx : anchor === "end" ? lx - wTxt : lx - wTxt / 2;
      const b = { x0: bx0 - 1, x1: bx0 + wTxt + 1, y0: ly - fs * 0.8, y1: ly + fs * 0.3 };
      if (b.x0 < 2 || b.x1 > W - 2 || b.y0 < 2 || b.y1 > H - 2 || !fits(b)) continue;
      spot = { lx, ly, anchor, b };
      break;
    }
    if (!spot) { hiddenLabels++; continue; }
    placed.push(spot.b);
    if (Math.abs(spot.ly - py) > 20) svgEl(marks, "line", { x1: px, x2: px, y1: py + (spot.ly < py ? -4 : 4), y2: spot.ly < py ? spot.ly + 3 : spot.ly - fs * 0.8, stroke: "var(--outline-variant)" });
    const t = svgEl(labels, "text", { x: spot.lx, y: spot.ly, "text-anchor": spot.anchor,
      class: `pt ${q.kind}${q.sup ? " sup" : ""}`, ...(q.cluster ? { style: `fill:${caCat(q.cluster)}` } : {}) }, q.p.label);
    svgEl(t, "title", {}, title);
  }
  $("#cor-map").replaceChildren(svg);
  const notes = [];
  if (one) notes.push(el("b", {}, "One axis only: "), `with ${res.J} columns the table has min(rows, columns) − 1 = ${res.K} dimension; the points are placed on it. `);
  if (mode === "sym") notes.push(el("b", {}, "Symmetric map: "), "rows and columns are both in principal coordinates. Distances between rows, and between columns, approximate χ² distances; the distance between a row and a column has no direct meaning. Interpret a row's position by its direction from the origin relative to the columns' (Greenacre 2017: chs. 8–9). ");
  else notes.push(el("b", {}, "Asymmetric map: "), `${mode === "rowp" ? "rows" : "columns"} in principal coordinates, ${mode === "rowp" ? "columns" : "rows"} in standard coordinates (the vertices of the profile space). A ${mode === "rowp" ? "row" : "column"} lies at the weighted average of the other side's points, weighted by its profile (Greenacre 2017: chs. 9, 13). `);
  notes.push("Squares: columns; dots: rows; hollow: supplementary. ");
  if (show === "ctr" && hiddenRows) notes.push(`${fmtInt(hiddenRows)} rows whose contribution is below the average (${fmtNum(avgR, 2)}%) on both axes are not drawn. `);
  if (hiddenLabels) notes.push(`${fmtInt(hiddenLabels)} labels are left out so as not to overlap: hover the points. `);
  notes.push("Look at each point's quality (tables below) before reading its position.");
  $("#cor-map-note").replaceChildren(...notes);
}

// The tree to draw. Above 1,000 points only its top is: the groups left by the first merges become
// the leaves, so that the drawing stays readable (and the page light).
function caTree(pts, cl) {
  const n = pts.length, keep = Math.max(60, cl.k);
  if (n <= 1000) return { pts, n, h: cl.heights, order: cl.order, merges: cl.merges, clusters: cl.clusters, cutAt: n - cl.k };
  const first = n - keep, members = pts.map((_, i) => [i]);
  cl.merges.slice(0, first).forEach(([a, b], t) => { members[n + t] = members[a].concat(members[b]); members[a] = members[b] = null; });
  const id = {}, groups = [];
  members.forEach((m, node) => { if (m) { id[node] = groups.length; groups.push(m); } });
  for (let t = first; t < n - 1; t++) id[n + t] = keep + t - first;
  const groupOf = {};
  groups.forEach((m, g) => m.forEach(i => { groupOf[i] = g; }));
  const leaves = groups.map(m => {
    const names = [...m].sort((a, b) => pts[b].f - pts[a].f).map(i => pts[i].label);
    const short = names.slice(0, 3).join(", ");
    return { label: `${short.length > 26 ? short.slice(0, 25) + "…" : short} (${fmtInt(m.length)})`, title: names.slice(0, 40).join(", ") + (m.length > 40 ? "…" : "") };
  });
  return { pts: leaves, n: keep, h: cl.heights.slice(first), order: [...new Set(cl.order.map(i => groupOf[i]))],
    merges: cl.merges.slice(first).map(p => p.map(x => id[x])), clusters: groups.map(m => cl.clusters[m[0]]), cutAt: keep - cl.k };
}
function caDendro() {
  const res = CA.res, cl = res.clustering;
  $("#cor-dendro-card").hidden = !cl;
  if (!cl) return;
  const { pts, n, h, order, merges, clusters, cutAt } = caTree(cl.of === "cols" ? res.cols : res.rows, cl);
  const rowH = n > 60 ? 13 : 18;
  const labW = Math.min(260, 24 + 7 * Math.max(...pts.map(p => p.label.length)));
  const W = 900, T = 10, B = 40, H = T + n * rowH + B, L = labW, R = 24;
  const hmax = Math.max(...h) || 1;
  const X = v => L + (W - L - R) * (v / hmax);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "cor-dendro");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Dendrogram of Ward's hierarchical clustering");
  const pos = {}, clusterOfNode = {};
  order.forEach((leaf, i) => { pos[leaf] = T + i * rowH + rowH / 2; clusterOfNode[leaf] = clusters[leaf]; });
  const cut = cutAt;   // merges before this index are inside clusters
  const xs = {};
  for (let i = 0; i < n; i++) xs[i] = X(0);
  merges.forEach(([a, b], t) => {
    const id = n + t, xm = X(h[t]);
    const same = t < cut && clusterOfNode[a] === clusterOfNode[b];
    const color = same ? caCat(clusterOfNode[a]) : "var(--outline)";
    svgEl(svg, "path", { d: `M${xs[a]} ${pos[a]}H${xm}V${pos[b]}H${xs[b]}`, fill: "none", stroke: color, "stroke-width": same ? 2 : 1.4 });
    pos[id] = (pos[a] + pos[b]) / 2; xs[id] = xm;
    clusterOfNode[id] = same ? clusterOfNode[a] : null;
  });
  if (cl.k > 1 && cl.k <= n) {
    const xc = cl.k < n ? (X(h[cut - 1] ?? 0) + X(h[cut])) / 2 : X(0);
    svgEl(svg, "line", { x1: xc, x2: xc, y1: T, y2: T + n * rowH, stroke: "var(--error)", "stroke-dasharray": "5 4" });
  }
  order.forEach(leaf => {
    const t = svgEl(svg, "text", { x: L - 8, y: pos[leaf] + 4, "text-anchor": "end", class: "pt", style: `fill:${caCat(clusters[leaf])}` }, pts[leaf].label);
    svgEl(t, "title", {}, `${pts[leaf].title || pts[leaf].label}: cluster ${clusters[leaf]}`);
  });
  const step = Math.pow(10, Math.floor(Math.log10(hmax / 4)));
  const tick = [1, 2, 2.5, 5, 10].map(m => m * step).find(t => hmax / t <= 6) || step * 10;
  const axisY = T + n * rowH + 6;
  svgEl(svg, "line", { x1: L, x2: W - R, y1: axisY, y2: axisY, stroke: "var(--outline-variant)" });
  for (let v = 0; v <= hmax + 1e-15; v += tick) svgEl(svg, "text", { x: X(v), y: axisY + 15, "text-anchor": "middle" }, numFmt(v, tickDec(tick)));
  svgEl(svg, "text", { x: (L + W - R) / 2, y: H - 4, "text-anchor": "middle" }, "Increase in within-cluster inertia (Ward)");
  $("#cor-dendro").replaceChildren(svg);
  const sizes = Array.from({ length: cl.k }, (_, c) => cl.clusters.filter(x => x === c + 1).length);
  $("#cor-dendro-title").textContent = `Hierarchical clustering of the ${cl.of === "cols" ? "columns" : "rows"} (Ward)`;
  $("#cor-dendro-note").replaceChildren(
    n < cl.clusters.length ? `Top of the tree only: its last ${fmtInt(n - 1)} merges. Each leaf is a group of points, named by its most frequent ones, with their number; the tables and the CSV give the cluster of every point. ` : "",
    `Ward's method (Ward 1963) on ${cl.axes === res.K ? "all the factor axes, i.e. on the χ² distances between profiles," : `the first ${cl.axes} factor axes`} with the points weighted by their masses. `,
    `A merge's height is the increase in within-cluster inertia it causes; the heights sum to the inertia of the points (${fmtNum(cl.inertia, 4)}). `,
    `Cut into ${cl.k} clusters (sizes ${sizes.join(", ")}), ${fmtNum(cl.between_pct, 1)}% of that inertia lies between the clusters. `,
    `Suggested number: ${cl.suggested}, the k between 3 and min(10, n/2) that minimises W(k)/W(k−1), W = within-cluster inertia (FactoMineR's HCPC criterion; Husson, Josse & Pagès 2010); no k-means consolidation.`);
}

function caCsv() {
  const res = CA.res, b = CA.body;
  if (!res) return;
  const esc = v => { const s = v === null || v === undefined ? "" : String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  const line = a => a.map(esc).join(",");
  const q = res.rows[0].coord.length;
  const ax = Array.from({ length: q }, (_, i) => i + 1);
  const head = ["label", "supplementary", "f", "mass", "inertia_pct", ...ax.map(a => `coord${a}`), ...ax.map(a => `ctr${a}_pct`), ...ax.map(a => `cos2_${a}`), "cluster"];
  const cl = res.clustering;
  const pt = (p, sup, c) => line([p.label, sup ? 1 : 0, p.f, p.mass ?? "", p.inertia_pct ?? "", ...ax.map((_, i) => p.coord ? p.coord[i] : ""),
    ...ax.map((_, i) => p.ctr ? p.ctr[i] : ""), ...ax.map((_, i) => p.cos2 ? p.cos2[i] : ""), c ?? ""]);
  const out = [
    `# correspondence analysis (app/ca.py): rows = ${CA_ATTRS[res.attr] || res.attr}, counted on ${unitLabel(res.unit)}; columns = ${b.by_doc ? "documents" : b.group_attr ? `values of ${b.group_attr}` : "subcorpora"}; subcorpus = ${res._ask.subName}`,
    `# active rows: ${res.I} most frequent of ${res.candidates} items with f >= ${res.min_freq}${res.item_regex ? ` matching ${res.item_regex}` : ""}; n = ${res.n}; total inertia = ${res.total_inertia}; chi2 = ${res.chi2 ?? "none (columns share documents)"}`,
    cl ? `# Ward clustering of the ${cl.of === "cols" ? "columns" : "rows"} on ${cl.axes} axes; k = ${cl.k} (suggested ${cl.suggested})` : "# no clustering",
    "# eigenvalues", line(["axis", "eigenvalue", "pct", "cum_pct"]), ...res.eig.map(e => line([e.axis, e.eigenvalue, e.pct, e.cum])), "",
    "# columns", line(head), ...res.cols.map((p, i) => pt(p, false, cl && cl.of === "cols" ? cl.clusters[i] : null)), ...res.cols_sup.map(p => pt(p, true)), "",
    "# rows", line(head), ...res.rows.map((p, i) => pt(p, false, cl && cl.of === "rows" ? cl.clusters[i] : null)), ...res.rows_sup.map(p => pt(p, true)), "",
  ];
  saveCsv(out.join("\n"), "correspondence_analysis.csv");
}

function caBind() {
  $("#cor-run").addEventListener("click", runCa);
  $("#cor-csv").addEventListener("click", caCsv);
  $("#cor-by").addEventListener("change", () => { CA.touched = true; caSyncParts(); });
  $("#cor-subcs").addEventListener("change", caSyncParts);
  for (const id of ["#cor-x", "#cor-y"]) $(id).addEventListener("change", e => { e.target.dataset.touched = "1"; renderCa(); });
  $("#cor-maptype").addEventListener("change", caMap);
  $("#cor-show").addEventListener("change", caMap);
  for (const id of ["#cor-regex", "#cor-rowsup"]) $(id).addEventListener("keydown", e => { if (e.key === "Enter") runCa(); });
}
