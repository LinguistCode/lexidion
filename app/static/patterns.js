// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// ------------------------------------------------------------------ patterns and duplicates
// Depends on app.js / coding.js globals.

const PT = { comp: null, shell: null, dup: null, builtFor: null };

function patEnter(p) {
  if (PT.builtFor !== S.corpus) {
    PT.builtFor = S.corpus;
    compClear(); shellClear(); dupClear();
  }
  const attrs = groupAttrs(40), def = S.info?.default_group;
  for (const id of ["#pt-by", "#ps-by"]) {
    const sel = $(id), prev = sel.value;
    sel.replaceChildren(el("option", { value: "" }, "none"), ...attrs.map(a => el("option", { value: a.name }, a.label)));
    sel.value = [...sel.options].some(o => o.value === prev) && prev !== "" ? prev : (attrs.some(a => a.name === def) ? def : (attrs[0]?.name || ""));
    subcChoice(sel, prev);
  }
  if (p === "pat" && !$("#pt-lemma").value && S.q?.text && /^[\w'-]+$/.test(S.q.text.trim())) $("#pt-lemma").value = S.q.text.trim();
  if (p === "dup") renderExclusions(null);
  if (p === "pat" && outdated(PT.comp) && $("#pt-lemma").value.trim()) runComp();
  if (p === "pat" && outdated(PT.shell) && $("#ps-nouns").value.trim()) runShell();
}

// ------------------------------------------------------------------ what follows a word
function compClear() {
  PT.comp = null;
  emptied("pt-table", "pt-summary", "pt-stats"); $("#pt-csv").disabled = true;
}
function shellClear() {
  PT.shell = null;
  emptied("ps-table", "ps-summary"); $("#ps-csv").disabled = true;
}
function dupClear() {
  PT.dup = null;
  emptied("du-out", "du-summary"); $("#du-actions").hidden = true;
}
async function runComp() {
  const lemma = $("#pt-lemma").value.trim();
  if (!lemma) { showError("Type a lemma."); return; }
  const g = groupChoice($("#pt-by"));
  if (!g) return;
  showError("");
  const live = latest("pat"), q = ask();
  try {
    const res = await api("/api/patterns", { lemma, subcorpus: $("#subc").value || null, ...g, min_freq: +$("#pt-min").value || 1 });
    if (!live()) return;
    res._ask = q;
    PT.comp = res;
    renderComp();
  } catch (e) { if (live()) runFailed(e, compClear); }
}
function renderComp() {
  const res = PT.comp, G = res.groups || [];
  const posName = { N: "noun", V: "verb", ADJ: "adjective" };
  $("#pt-summary").replaceChildren(el("b", {}, fmtInt(res.total)), ` uses of the lemma `, el("b", {}, res.lemma), ` in ${res._ask.subName}: `,
    Object.entries(res.by_pos).sort((a, b) => b[1] - a[1]).map(([p, n]) => `${posName[p] || p} ${fmtInt(n)} (${fmtNum(100 * n / res.total, 1)}%)`).join("; "), `; ${res.ms} ms`);
  $("#pt-stats").replaceChildren();
  const card = (k, v, title, warn) => $("#pt-stats").append(el("div", { class: "stat" + (warn ? " warn" : ""), title: title || "" }, el("div", { class: "k" }, k), el("div", { class: "v" }, v)));
  if (res.test?.chi2 !== undefined && res.test.chi2 !== null) {
    card(`Patterns × ${res.grouped_by}: χ² (df = ${res.test.df})`, `${fmtNum(res.test.chi2, 2)}; p = ${fmtP(res.test.p)}`, "Do the groups use the lemma in different patterns? (all parts of speech together; rows below the minimum frequency left out)");
    if (res.test.p_sim !== null && res.test.p_sim !== undefined) card("Monte Carlo p", fmtP(res.test.p_sim));
    card("Cramér's V", fmtNum(res.test.cramers_v, 3));
    if (res.test.small_expected) card("Warning", `${res.test.small_expected} of ${res.test.cells} cells expect < 5: use the Monte Carlo p`, "", true);
  }
  if (G.length) {
    if (res.overlap_docs) card("Warning", overlapWarn(res.overlap_docs), "The χ² test needs each use of the lemma in one group only", true);
    if (res.ungrouped) card("Outside the subcorpora", `${fmtInt(res.ungrouped)} uses`, "Uses of the lemma in documents that are in none of the chosen subcorpora: counted in the frequencies, left out of the test and the group columns");
  }
  const t = $("#pt-table");
  const head = el("tr", {}, el("th", {}, "Pattern"), el("th", { class: "num" }, "Freq."), el("th", { class: "num", title: "Share of the uses of the lemma with this part of speech" }, "% of POS"),
    el("th", { class: "num" }, `${rfLong()} tokens`), ...G.map(g => el("th", { class: "num", title: `${fmtInt(g.n)} uses` }, g.label)), el("th", {}, ""));
  const body = [];
  let cur = null;
  for (const r of res.rows) {
    if (r.node_pos !== cur) {
      cur = r.node_pos;
      body.push(el("tr", { class: "grp-row" }, el("td", { colspan: 5 + G.length }, `${cap(posName[cur] || cur)}: ${fmtInt(res.by_pos[cur])} uses`)));
    }
    body.push(el("tr", {},
      el("td", {}, el("b", {}, r.pattern)),
      el("td", { class: "num" }, fmtInt(r.n)),
      el("td", { class: "num" }, el("span", { class: "bar", style: `width:${Math.round(70 * r.pct_pos)}px` }), " ", fmtNum(100 * r.pct_pos, 1) + "%"),
      el("td", { class: "num" }, fmtRf(r.pm, 1)),
      ...(r.groups || []).map(g => {
        const cls = g.res === null || g.res === undefined ? "" : g.res > 1.96 ? "res-pos" : g.res < -1.96 ? "res-neg" : "";
        return el("td", { class: "num " + cls, title: `${fmtInt(g.n)} uses; ${fmtRf(g.pm, 1)} ${rfShort()}; adjusted residual ${fmtNum(g.res, 2)}` }, g.pct === null ? "–" : fmtNum(100 * g.pct, 1) + "%");
      }),
      el("td", { class: "pn nowrap" }, r.cql ? el("span", {}, pnButtons(() => concordanceFor(r.cql, res._ask.sub)),
        el("button", { class: "pn-btn", title: "Code a sample of these lines", onclick: () => { setSubc(res._ask.sub || ""); codingNewFrom(r.cql, `${res.lemma}: ${r.pattern}`); } }, "Code")) : "")));
  }
  t.replaceChildren(el("thead", {}, head), el("tbody", {}, body));
  $("#pt-csv").disabled = false;
}
function exportComp() {
  const r = PT.comp;
  if (!r) return;
  const G = r.groups || [];
  const head = ["pattern", "node_pos", "freq", "pct_of_pos", rfTag() === "pm" ? "per_million" : rfTag(), ...G.flatMap(g => [`${g.label}_freq`, `${g.label}_pct`, `${g.label}_adj_residual`]), "cql"];
  const q = v => /[",\n]/.test(String(v ?? "")) ? `"${String(v).replace(/"/g, '""')}"` : (v ?? "");
  const lines = r.rows.map(x => [x.pattern, x.node_pos, x.n, x.pct_pos, rf(x.pm), ...(x.groups || []).flatMap(g => [g.n, g.pct, g.res]), x.cql].map(q).join(","));
  saveCsv(csvNote(r, `lemma: ${r.lemma}; ${r.total} uses`) + [head.join(","), ...lines].join("\n"), `patterns_${r.lemma}.csv`);
}

// ------------------------------------------------------------------ shell nouns
async function runShell() {
  const nouns = $("#ps-nouns").value.split(/[,;\n]/).map(x => x.trim()).filter(Boolean);
  if (!nouns.length) { showError("Type one or more noun lemmas."); return; }
  const g = groupChoice($("#ps-by"));
  if (!g) return;
  showError("");
  const live = latest("shell"), q = ask();
  try {
    const res = await api("/api/shell", { nouns, subcorpus: $("#subc").value || null, ...g });
    if (!live()) return;
    res._ask = q;
    PT.shell = res;
    renderShell();
  } catch (e) { if (live()) runFailed(e, shellClear); }
}
function renderShell() {
  const res = PT.shell, G = res.groups || [];
  const show = $("#ps-show").value;
  $("#ps-show-l").hidden = !G.length;
  $("#ps-summary").replaceChildren(`${res.nouns.length} noun${res.nouns.length > 1 ? "s" : ""}; ${res._ask.subName} (${fmtInt(res.size)} tokens); ${res.ms} ms${overlapNote(res.overlap_docs)}`);
  const head = el("tr", {}, el("th", {}, "Noun"), el("th", {}, "Pattern"), el("th", { class: "num" }, "Freq."),
    el("th", { class: "num", title: "Share of all the uses of the lemma as a noun" }, "% of the noun"), el("th", { class: "num" }, `${rfLong()} tokens`), el("th", { class: "num" }, "Docs"),
    ...G.map(g => el("th", { class: "num" }, g.label)), el("th", {}, ""));
  const body = [];
  let cur = null;
  for (const r of res.rows) {
    if (r.noun !== cur) {
      cur = r.noun;
      body.push(el("tr", { class: "grp-row" }, el("td", { colspan: 7 + G.length }, `${r.noun}: ${fmtInt(r.noun_total)} uses as a noun`)));
    }
    const gv = g => show === "pct" ? (g.pct_noun === null ? "–" : fmtNum(100 * g.pct_noun, 1) + "%") : show === "pm" ? fmtRf(g.pm, 1) : fmtInt(g.n);
    body.push(el("tr", { class: r.n ? "" : "zero" },
      el("td", {}, r.noun), el("td", { title: r.example }, el("b", {}, r.pattern), el("span", { class: "ex" }, " " + r.example)),
      el("td", { class: "num" }, fmtInt(r.n)), el("td", { class: "num" }, r.pct_noun === null ? "–" : fmtNum(100 * r.pct_noun, 1) + "%"),
      el("td", { class: "num" }, fmtRf(r.pm, 2)), el("td", { class: "num" }, fmtInt(r.docs)),
      ...(r.groups || []).map(g => el("td", { class: "num", title: `${fmtInt(g.n)}; ${fmtRf(g.pm, 2)} ${rfShort()}; ${g.pct_noun === null ? "–" : fmtNum(100 * g.pct_noun, 1) + "% of the noun's uses"}` }, gv(g))),
      el("td", { class: "pn nowrap" }, r.n ? el("span", {}, pnButtons(() => concordanceFor(r.cql, res._ask.sub)),
        el("button", { class: "pn-btn", title: "Code a sample of these lines", onclick: () => { setSubc(res._ask.sub || ""); codingNewFrom(r.cql, `${r.noun}: ${r.pattern}`); } }, "Code")) : "")));
  }
  $("#ps-table").replaceChildren(el("thead", {}, head), el("tbody", {}, body));
  $("#ps-csv").disabled = false;
}
function exportShell() {
  const r = PT.shell;
  if (!r) return;
  const G = r.groups || [];
  const head = ["noun", "pattern", "family", "freq", "noun_total", "pct_of_noun", rfTag() === "pm" ? "per_million" : rfTag(), "docs", ...G.flatMap(g => [`${g.label}_freq`, `${g.label}_${rfTag()}`, `${g.label}_pct_of_noun`]), "cql"];
  const q = v => /[",\n]/.test(String(v ?? "")) ? `"${String(v).replace(/"/g, '""')}"` : (v ?? "");
  const lines = r.rows.map(x => [x.noun, x.pattern, x.family, x.n, x.noun_total, x.pct_noun, rf(x.pm), x.docs, ...(x.groups || []).flatMap(g => [g.n, rf(g.pm), g.pct_noun]), x.cql].map(q).join(","));
  saveCsv(csvNote(r) + [head.join(","), ...lines].join("\n"), "shell_noun_patterns.csv");
}

// ------------------------------------------------------------------ duplicates
async function runDup() {
  showError("");
  $("#du-summary").replaceChildren("Comparing documents…");
  const live = latest("dup");
  try {
    const res = await api("/api/duplicates", { k: +$("#du-k").value, min_sim: +$("#du-min").value, max_df: +$("#du-df").value || 20 });
    if (!live()) return;
    PT.dup = res;
    renderDup();
  } catch (e) { if (live()) runFailed(e, dupClear); }
}
const KIND = { exact: "Exact copies", near: "Near-identical", overlap: "Overlap" };
function renderDup() {
  const res = PT.dup;
  renderExclusions(res.excluded);
  const bk = res.by_kind;
  $("#du-summary").replaceChildren(res.clusters.length ? el("span", {}, el("b", {}, fmtInt(res.clusters.length)), ` groups: ${bk.exact} exact, ${bk.near} near-identical, ${bk.overlap} overlapping; ${fmtInt(res.docs_involved)} documents; ${res.ms} ms`)
    : `No duplicates found at these settings (${res.ms} ms).`);
  const meta = m => kwicKeys(m).slice(0, 3).map(k => m[k]).filter(Boolean).join(", ");
  $("#du-out").replaceChildren(...res.clusters.map((cl, ci) => {
    const keeper = cl.docs.find(d => d.keeper);
    return el("div", { class: "card table-card du-cluster" },
      el("div", { class: "du-head" }, el("span", { class: "chip du-" + cl.kind }, KIND[cl.kind]), ` ${cl.docs.length} documents; max. Jaccard ${fmtNum(cl.max_jaccard, 3)}; max. containment ${fmtNum(cl.max_containment, 3)}`),
      el("table", { class: "data" },
        el("thead", {}, el("tr", {}, el("th", {}, "Exclude"), el("th", {}, "Document"), el("th", {}, ""), el("th", { class: "num" }, "Words"),
          el("th", { class: "num", title: `vs. ${keeper.key}` }, "Jaccard"), el("th", { class: "num", title: `vs. ${keeper.key}` }, "Containment"), el("th", {}, ""), el("th", {}, ""))),
        el("tbody", {}, cl.docs.map(d => el("tr", { class: d.excluded ? "excl" : "" },
          el("td", {}, d.excluded ? el("span", { class: "hint" }, "excluded")
            : el("input", { type: "checkbox", class: "du-cb", "data-file": d.key, "data-reason": d.keeper ? "copies of it are kept" : `duplicate of ${keeper.key} (${d.exact ? "exact" : `Jaccard ${fmtNum(d.jaccard, 2)}, containment ${fmtNum(d.containment, 2)}`})`, checked: d.suggest_exclude, onchange: countChecked })),
          el("td", {}, el("b", {}, d.key)), el("td", { class: "hint" }, meta(d.meta)), el("td", { class: "num" }, fmtInt(d.words)),
          el("td", { class: "num" }, d.keeper ? "–" : fmtNum(d.jaccard, 3)), el("td", { class: "num" }, d.keeper ? "–" : fmtNum(d.containment, 3)),
          el("td", {}, d.keeper ? el("span", { class: "chip" }, "kept") : d.exact ? el("span", { class: "chip du-exact" }, "exact") : ""),
          el("td", {}, el("button", { class: "btn small", onclick: () => openContext({ start: d.start, end: d.start + 1 }, 250) }, "Open")))))));
  }));
  countChecked();
}
function countChecked() {
  const n = $$(".du-cb:checked").length;
  $("#du-actions").hidden = !PT.dup || !PT.dup.clusters.length;
  $("#du-count").textContent = `${n} document${n === 1 ? "" : "s"} checked`;
  $("#du-exclude").disabled = !n;
}
async function renderExclusions(list) {
  const live = latest("excl");
  if (!list) {
    try { list = (await api("/api/exclusions")).excluded; } catch (e) { if (live()) showError(e.message); return; }
    if (!live()) return;
  }
  $("#du-excl-card").hidden = !list.length;
  $("#du-excl-title").textContent = `Excluded documents (${list.length})`;
  $("#du-excl").replaceChildren(el("thead", {}, el("tr", {}, el("th", {}, "Document"), el("th", { class: "num" }, "Tokens"), el("th", {}, "Reason"), el("th", {}, ""))),
    el("tbody", {}, list.map(x => el("tr", {}, el("td", {}, x.file), el("td", { class: "num" }, fmtInt(x.tokens)), el("td", { class: "hint" }, x.reason),
      el("td", {}, el("button", { class: "btn small", onclick: () => changeExclusions({ remove: [x.file] }) }, "Restore"))))));
}
async function changeExclusions(body) {
  showError("");
  try {
    const gen = S.gen;
    await api("/api/exclusions", body);
    if (gen !== S.gen) return;
    const hadDup = !!PT.dup;
    PT.builtFor = null;               // results of this page are stale too
    await switchCorpus(S.corpus);     // reload info and reset every cached result
    if (S.page === "dup" && hadDup) await runDup();
  } catch (e) { showError(e.message); }
}

// ------------------------------------------------------------------ wiring
(function initPatterns() {
  if (!$("#page-pat")) return;
  $$("#pt-tabs button").forEach(b => b.addEventListener("click", () => {
    $$("#pt-tabs button").forEach(x => x.classList.toggle("on", x === b));
    $("#pt-comp").hidden = b.dataset.t !== "comp";
    $("#pt-shell").hidden = b.dataset.t !== "shell";
  }));
  $("#pt-run").addEventListener("click", runComp);
  $("#pt-lemma").addEventListener("keydown", e => { if (e.key === "Enter") runComp(); });
  $("#pt-csv").addEventListener("click", exportComp);
  $("#ps-run").addEventListener("click", runShell);
  $("#ps-nouns").addEventListener("keydown", e => { if (e.key === "Enter") runShell(); });
  $("#ps-show").addEventListener("change", () => PT.shell && renderShell());
  $("#ps-csv").addEventListener("click", exportShell);
  $("#du-run").addEventListener("click", runDup);
  $("#du-exclude").addEventListener("click", () => {
    const add = {};
    $$(".du-cb:checked").forEach(cb => { add[cb.dataset.file] = cb.dataset.reason; });
    if (Object.keys(add).length) changeExclusions({ add });
  });
  $("#du-restore-all").addEventListener("click", () => { if (confirm("Put every excluded document back into the corpus?")) changeExclusions({ clear: true }); });
})();
