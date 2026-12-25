// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// Frequency page, dispersion plot card: the barcode view (one lane per group of documents, dispPlot
// in app.js), and the progression of one or more queries along the selection (POST
// /api/progression, Corpus.progression): cumulative frequency, or a kernel estimate of the local
// relative frequency. Uses $, el, api, queryBody, showError, fmtInt, fmtNum, fmtRf, rf, rfLong,
// unitLabel, tickDec, attrLabel, dispPlot and download from app.js.

const PG = { res: null, key: null, plot: null };
const PG_HINT = {
  barcode: "Each lane is a text made of its documents laid end to end in corpus order, cut into 1,000 equal parts; a mark is a part with at least one hit, darker for more hits. Thin grey lines: document starts (lanes of at most 300 documents).",
  cumulative: "x: position in the selection (its documents laid end to end in corpus order), in tokens of the counting unit; y: number of hits before that position, or their percentage of the query's hits. An even spread gives a straight line (dashed diagonal in percentages); steep stretches are passages where the query is frequent, flat ones passages without it. Thin grey lines: document starts (at most 300 documents).",
  density: "Kernel estimate of the local relative frequency along the selection: a Gaussian kernel of standard deviation h (the bandwidth, in tokens), reflected at both ends of the text. h is given by Silverman's rule of thumb for each query unless you set it; set the same h for all queries to compare their curves. A larger h smooths more. Dashed lines: each query's relative frequency in the whole selection, the mean of its curve.",
};

const pgView = () => $("#fr-pview").value;

function pgSync() {
  const v = pgView();
  $("#fr-pq-l").hidden = $("#fr-pgo").hidden = v === "barcode";
  $("#fr-pscale-l").hidden = v !== "cumulative";
  $("#fr-bw-l").hidden = v !== "density";
  $("#fr-pcsv").hidden = v === "barcode";
  $("#fr-plot-hint").textContent = PG_HINT[v];
}

// called by renderFreq (app.js) with the barcode data of the frequency result
function freqPlot(plot, by, attr) {
  PG.plot = plot;
  $("#fr-plot-title").textContent = pgView() !== "barcode" ? "Progression" : by === "doc_attr" ? `Dispersion plot by ${attrLabel(attr)}` : "Dispersion plot";
  pgSync();
  if (pgView() === "barcode") { $("#fr-plot").replaceChildren(dispPlot(plot)); return; }
  if (PG.res && PG.key === pgKey(pgBody())) pgDraw(); else pgRun();
}

function pgBody() {
  const bw = +$("#fr-bw").value;
  return { ...queryBody(), queries: $("#fr-pq").value.split("\n").map(s => s.trim()).filter(Boolean),
    bandwidth: bw > 0 ? bw : null };
}

const pgKey = body => JSON.stringify([S.corpus, S.defs, body]);

async function pgRun() {
  showError("");
  const body = pgBody();
  if (body.queries.length > 7) { showError("At most 7 other queries."); return; }
  const live = latest("pg"), key = pgKey(body), q = ask();
  try {
    const res = await api("/api/progression", body);
    if (!live()) return;
    res._ask = q; PG.res = res; PG.key = key;
  } catch (e) {
    if (!live()) return;
    PG.res = PG.key = null;                 // not the curves of another query under this one
    $("#fr-plot").replaceChildren();
    showError(e.message);
    return;
  }
  pgDraw();
}

// number of hits before position x (exact from the positions, else from the grid)
function pgCum(s, N, G, x) {
  if (s.positions) {
    let lo = 0, hi = s.positions.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (s.positions[m] < x) lo = m + 1; else hi = m; }
    return lo;
  }
  const k = Math.round(x * G / N);
  return s.cumulative[Math.max(0, Math.min(G, k))];
}

function niceTick(max, n = 5) {
  const raw = max / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  return [1, 2, 2.5, 5, 10].map(m => m * mag).find(t => t >= raw) || raw;
}

function pgDraw() {
  const r = PG.res, view = pgView(), share = $("#fr-pscale").value === "share";
  if (!r || view === "barcode") return;
  $("#fr-plot-title").textContent = view === "cumulative" ? "Progression: cumulative frequency" : "Progression: density";
  const N = r.size, G = r.grid, series = r.series;
  const W = 1100, H = 390, L = 76, R = 18, T = 14, B = 48;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "boxplot prog-plot");
  const add = (tag, attrs, text) => svgEl(svg, tag, attrs, text);
  const x = p => L + (W - L - R) * p / Math.max(1, N);
  let top, yLabel;
  if (view === "cumulative") {
    top = share ? 100 : Math.max(1, ...series.map(s => s.hits));
    yLabel = share ? "% of the query's hits" : "hits (cumulative)";
  } else {
    top = Math.max(1e-12, ...series.flatMap(s => s.density ? s.density.values.map(rf) : [0]));
    yLabel = `hits ${rfLong()} ${unitLabel(r.unit)}`;
  }
  const tick = niceTick(top);
  top = Math.ceil(top / tick - 1e-9) * tick;
  const y = v => H - B - (H - B - T) * v / top;
  for (const d of r.doc_starts || []) add("line", { x1: x(d), x2: x(d), y1: T, y2: H - B, stroke: "var(--outline-variant)", "stroke-width": .5 });
  for (let v = 0; v <= top + tick / 2; v += tick) {
    add("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--outline-variant)", "stroke-width": .6 });
    add("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end" }, v === 0 ? "0" : numFmt(v, tickDec(tick)));
  }
  const xt = niceTick(Math.max(1, N));
  for (let p = 0; p <= N; p += xt) {
    add("line", { x1: x(p), x2: x(p), y1: H - B, y2: H - B + 5, stroke: "var(--outline)" });
    add("text", { x: x(p), y: H - B + 19, "text-anchor": p === 0 ? "start" : "middle" }, fmtInt(p));
  }
  add("line", { x1: L, x2: W - R, y1: H - B, y2: H - B, stroke: "var(--outline)" });
  add("text", { x: L + (W - L - R) / 2, y: H - 6, "text-anchor": "middle" }, `position in the selection (${fmtInt(N)} ${unitLabel(r.unit)}, documents in corpus order)`);
  add("text", { x: 16, y: (T + H - B) / 2, transform: `rotate(-90 16 ${(T + H - B) / 2})`, "text-anchor": "middle" }, yLabel);
  if (view === "cumulative" && share) add("line", { x1: x(0), y1: y(0), x2: x(N), y2: y(100), stroke: "var(--outline)", "stroke-dasharray": "5 4" });
  series.forEach((s, i) => {
    const col = `var(--cat${i % 8 + 1})`;
    let d = "";
    if (view === "cumulative") {
      if (!s.hits) return;
      const k = share ? 100 / s.hits : 1;
      if (s.positions) {
        d = `M${x(0)},${y(0)}`;
        s.positions.forEach((p, j) => { d += `H${x(p).toFixed(2)}V${y((j + 1) * k).toFixed(2)}`; });
        d += `H${x(N)}`;
      } else d = s.cumulative.map((c, j) => `${j ? "L" : "M"}${x(j * N / G).toFixed(2)},${y(c * k).toFixed(2)}`).join("");
    } else {
      if (!s.density) return;
      add("line", { x1: L, x2: W - R, y1: y(rf(s.pm)), y2: y(rf(s.pm)), stroke: col, "stroke-dasharray": "5 4", "stroke-opacity": .7 });
      d = s.density.values.map((v, j) => `${j ? "L" : "M"}${x((j + .5) * N / G).toFixed(2)},${y(rf(v)).toFixed(2)}`).join("");
    }
    const path = add("path", { d, fill: "none", stroke: col, "stroke-width": 2, "stroke-linejoin": "round" });
    svgEl(path, "title", {}, `${s.query}: ${fmtInt(s.hits)} hits`);
  });
  const legend = el("div", { class: "prog-legend" }, ...series.map((s, i) => {
    const bits = [`${fmtInt(s.hits)} hits, ${fmtRf(s.pm, 2)} ${rfLong()}`];
    if (view === "density") {
      bits.push(s.density ? `h = ${fmtInt(Math.round(s.density.bandwidth))} tokens (${s.density.rule === "fixed" ? "given" : "Silverman's rule of thumb"}` +
        (s.density.clamped ? `, raised from ${fmtNum(s.density.requested, 1)} to 3 grid steps` : "") + ")" : "fewer than 2 hits: no density");
    }
    return el("span", { class: "prog-key" }, el("span", { class: "prog-swatch", style: `background:var(--cat${i % 8 + 1})` }), el("b", {}, s.query), ` (${bits.join("; ")})`);
  }));
  $("#fr-plot").replaceChildren(svg, legend);
}

function pgCsv() {
  const r = PG.res, view = pgView();
  if (!r) return;
  const N = r.size, G = r.grid, q = s => `"${s.query.replace(/"/g, '""')}"`;
  const head = [csvNote(r).trimEnd(), `# progression along the selection: ${fmtInt(N)} ${unitLabel(r.unit)}; ${r.docs} documents in corpus order`];
  let rows;
  if (view === "cumulative") {
    head.push("# cumulative frequency: hits before the position");
    rows = [["position", ...r.series.map(q)].join(",")];
    for (let k = 0; k <= G; k++) {
      const p = k * N / G;
      rows.push([p.toFixed(1), ...r.series.map(s => pgCum(s, N, G, p))].join(","));
    }
  } else {
    head.push(`# density: Gaussian kernel reflected at both ends, ${rfLong()} ${unitLabel(r.unit)}`);
    r.series.forEach(s => head.push(`# ${s.query}: ` + (s.density ? `h = ${s.density.bandwidth} tokens (${s.density.rule})` : "no density")));
    rows = [["position", ...r.series.map(q)].join(",")];
    for (let k = 0; k < G; k++) rows.push([((k + .5) * N / G).toFixed(1), ...r.series.map(s => s.density ? rf(s.density.values[k]) : "")].join(","));
  }
  saveCsv(head.join("\n") + "\n" + rows.join("\n") + "\n", `progression_${view}.csv`);
}

function pgBind() {
  $("#fr-pview").addEventListener("change", () => { if (S.freqRes && PG.plot) freqPlot(PG.plot, S.freqRes[1], S.freqRes[2]); else pgSync(); });
  $("#fr-pscale").addEventListener("change", pgDraw);
  $("#fr-pgo").addEventListener("click", pgRun);
  $("#fr-bw").addEventListener("keydown", e => { if (e.key === "Enter") pgRun(); });
  $("#fr-pcsv").addEventListener("click", pgCsv);
  pgSync();
}
