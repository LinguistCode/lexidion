// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// Settings page: appearance (colour scheme, theme, text size: applied by prefs.js), numbers (format
// and decimals: NUM in app.js), default analysis options, reset of the display preferences. All
// kept per app in localStorage, like the other display settings. The annotation tools, data folder
// and updates cards of the same page are run by manage.js and update.js.
// Uses $, $$, store, S, NUM, loadNumPrefs, fmtNum, fmtP, fmtInt, rerenderRf from app.js and
// appearance, applyAppearance from prefs.js.

const ST_DEFAULTS = { exp: "ske", measure: "logdice", ctx: 10 };
// display preferences that "Reset display preferences" forgets (localStorage corpus.<key>);
// cols.* are the column widths of the concordance and coding tables
const ST_DISPLAY_KEYS = ["zebra", "details", "view", "code.ctx"];

function stDefaults() {
  const d = { ...ST_DEFAULTS, ...(store.get("defaults", {}) || {}) };
  if (!["ske", "span"].includes(d.exp)) d.exp = ST_DEFAULTS.exp;
  if (![...$("#c-sort").options].some(o => o.value === d.measure)) d.measure = ST_DEFAULTS.measure;
  d.ctx = Math.max(1, Math.min(60, Math.round(+d.ctx) || ST_DEFAULTS.ctx));
  return d;
}

// puts the defaults in the forms of the Collocations, Over time and Concordance pages
function stApplyDefaults() {
  const d = stDefaults();
  $("#c-exp").value = d.exp;
  $("#u-exp").value = d.exp;
  $("#c-sort").value = d.measure;
  if ([...$("#u-stat").options].some(o => o.value === d.measure)) $("#u-stat").value = d.measure;
  S.view.ctx = d.ctx;
  store.set("view", S.view);
  $("#ctx").value = d.ctx;
}

function stNumExample() {
  $("#st-num-example").textContent = `Shown as: ${fmtInt(12345)} hits; log-likelihood ${fmtNum(1234.56789)}; p = ${fmtP(0.0123456)}; p = ${fmtP(0.0000123)}`;
}

function stFill() {
  const check = (name, v) => $$(`input[name=${name}]`).forEach(r => { r.checked = r.value === String(v); });
  check("st-scheme", appearance("scheme"));
  check("st-mode", appearance("mode"));
  $("#st-text").value = String(appearance("textSize"));
  check("st-num", NUM.locale === "fr-FR" ? "fr" : "en");
  $("#st-dec").value = String(NUM.dec);
  $("#st-pdec").value = String(NUM.pdec);
  stNumExample();
  const d = stDefaults();
  $("#st-exp").value = d.exp;
  $("#st-measure").value = d.measure;
  $("#st-ctx").value = d.ctx;
}

function stNumbersChanged() {
  loadNumPrefs();
  stNumExample();
  // the results already shown, in the new format: pages redrawn for a change of relative-frequency
  // base, and every sortable table
  rerenderRf();
  for (const [id, t] of Object.entries(S.tables)) if ($("#" + id)) renderTable(id, t.cols, t.rows, t.opts);
}

function stInit() {
  // the association measures are those of the Collocations page
  $("#st-measure").innerHTML = $("#c-sort").innerHTML;
  $$("input[name=st-scheme]").forEach(r => r.addEventListener("change", () => { store.set("scheme", r.value); applyAppearance(); }));
  $$("input[name=st-mode]").forEach(r => r.addEventListener("change", () => { store.set("mode", r.value); applyAppearance(); }));
  $("#st-text").addEventListener("change", e => { store.set("textSize", +e.target.value); applyAppearance(); });
  $$("input[name=st-num]").forEach(r => r.addEventListener("change", () => { store.set("numFormat", r.value); stNumbersChanged(); }));
  $("#st-dec").addEventListener("change", e => { store.set("decScore", +e.target.value); stNumbersChanged(); });
  $("#st-pdec").addEventListener("change", e => { store.set("decP", +e.target.value); stNumbersChanged(); });
  const saveDefaults = () => {
    store.set("defaults", { exp: $("#st-exp").value, measure: $("#st-measure").value, ctx: Math.max(1, Math.min(60, +$("#st-ctx").value || ST_DEFAULTS.ctx)) });
    stApplyDefaults();
    $("#st-ctx").value = stDefaults().ctx;
  };
  ["#st-exp", "#st-measure", "#st-ctx"].forEach(id => $(id).addEventListener("change", saveDefaults));
  $("#st-reset").addEventListener("click", () => {
    try {
      for (const k of Object.keys(localStorage)) {
        if (k.startsWith("corpus.cols.") || ST_DISPLAY_KEYS.includes(k.slice("corpus.".length))) localStorage.removeItem(k);
      }
    } catch { /* storage unavailable */ }
    location.reload();     // every page drawn again with the defaults
  });
  stApplyDefaults();
  const v = document.querySelector("meta[name=app-version]")?.content;
  if (v) $("#st-version").textContent = `Lexidion Lab ${v}`;
}
stInit();
