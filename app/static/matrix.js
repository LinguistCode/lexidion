// SPDX-License-Identifier: GPL-3.0-or-later
// Corpus info › Export a lexical matrix (/api/export/matrix, app/matrix.py): items × parts of the
// corpus, as wide and long CSV/TSV tables in a zip with the parts and the parameters.
// Functions only: loaded before app.js; loadInfo's Corpus info page calls matrixCard().
const MX_ATTRS = [["lemma", "lemmas"], ["lc", "word forms (lowercased)"], ["word", "word forms (case-sensitive)"], ["pos", "POS"], ["tag", "tags"]];

function matrixCard() {
  const I = S.info;
  const lab = (text, input, title) => el("label", { title: title || "" }, text + " ", input);
  const sub = el("select", { id: "mx-subc" }, el("option", { value: "" }, "Whole corpus"), ...(I.subcorpora || []).map(sc => el("option", { value: sc.id }, sc.name)));
  const by = el("select", { id: "mx-by" });
  fillGroupSelect(by, Infinity, { keep: false });
  by.insertBefore(el("option", { value: "__doc" }, "each document"), by.querySelector("option[value=__subc]"));
  const subcs = el("div", { id: "mx-subcs", class: "vchips", hidden: true });
  subcTicks(subcs);
  const attr = el("select", { id: "mx-attr" }, ...MX_ATTRS.map(([v, l]) => el("option", { value: v }, l)),
    ...(hasSem() ? [el("option", { value: "sem" }, "semantic tags (USAS)")] : []));
  const unitSel = el("select", { id: "mx-unit" }, ...Object.entries({ tokens: "all tokens", words: "words (no punctuation)", nopunctnum: "words, no numbers", alpha: "letters only (is_alpha)" })
    .map(([v, l]) => el("option", { value: v, selected: v === "words" }, l)));
  const minf = el("input", { id: "mx-min", type: "number", min: 1, value: 1 });
  const minr = el("input", { id: "mx-range", type: "number", min: 1, value: 1 });
  const maxr = el("input", { id: "mx-max", type: "number", min: 0, value: 0 });
  const rx = el("input", { id: "mx-regex", placeholder: "regex", spellcheck: "false" });
  const values = el("select", { id: "mx-values" }, el("option", { value: "raw" }, "raw counts"), el("option", { value: "relative" }, "relative frequencies"));
  const base = el("select", { id: "mx-base" }, ...[[1000000, "per million"], [100000, "per 100,000"], [10000, "per 10,000"], [1, "proportion"]]
    .map(([v, l]) => el("option", { value: v, selected: v === rfBase() }, l)));
  const layout = el("select", { id: "mx-layout" }, el("option", { value: "items_parts" }, "items × parts"), el("option", { value: "parts_items" }, "parts × items (document-term)"));
  const fmt = el("select", { id: "mx-fmt" }, el("option", { value: "csv" }, "CSV (comma)"), el("option", { value: "tsv" }, "TSV (tab)"));
  const go = el("button", { type: "button", class: "btn primary", id: "mx-go" }, "Download");
  const status = el("span", { class: "dim", id: "mx-status" });
  const sync = () => { subcs.hidden = by.value !== "__subc"; };
  by.addEventListener("change", sync);
  go.addEventListener("click", async () => {
    const cols = by.value === "__subc" ? { group_subcorpora: $$("#mx-subcs input:checked").map(i => i.value) }
      : by.value === "__doc" ? { by_doc: true } : { group_attr: by.value.replace(/^attr:/, "") };
    if (cols.group_subcorpora && cols.group_subcorpora.length < 2) { showError("Tick at least two subcorpora."); return; }
    showError("");
    status.textContent = "Preparing…";
    try {
      const blob = await api("/api/export/matrix", { subcorpus: sub.value || null, attr: attr.value, unit: unitSel.value, ...cols,
        min_freq: Math.max(1, +minf.value || 1), min_range: Math.max(1, +minr.value || 1), max_rows: Math.max(0, +maxr.value || 0),
        item_regex: rx.value.trim(), values: values.value, base: +base.value, layout: layout.value, fmt: fmt.value });
      download(blob, `${attr.value}-matrix.zip`);
      status.textContent = "";
    } catch (e) { status.textContent = ""; showError(e.message); }
  });
  return el("div", { class: "card pad info-export", id: "mx-card" }, el("h2", {}, "Export a lexical matrix"),
    el("div", { class: "row-inline" }, lab("Documents", sub), lab("Columns", by, "Parts of the corpus: the values of a document attribute, each document, or chosen subcorpora"),
      lab("Rows", attr), lab("Count", unitSel, "Which tokens are counted; the size of each part is the number of these tokens")),
    subcs,
    el("div", { class: "row-inline", style: "margin-top:8px" },
      lab("Min. frequency", minf, "Total frequency of an item over the parts"), lab("Min. parts", minr, "An item must occur in at least this many parts"),
      lab("Max. rows", maxr, "The most frequent items only (0 = all)"), lab("Item filter", rx, "A regular expression that the whole item must match")),
    el("div", { class: "row-inline", style: "margin-top:8px" },
      lab("Values", values, "In the wide table; the long table has both"), lab("Relative to", base, "f / size of the part × this base"),
      lab("Layout", layout), lab("Format", fmt), go, status),
    el("p", { class: "hint" }, "A zip with the wide table (", el("code", {}, "matrix"), "), the long table with one line per non-zero cell (",
      el("code", {}, "matrix_long"), ": item, part, f, part size, relative frequency), the parts with their sizes (and each document's metadata), the parameters (",
      el("code", {}, "parameters.json"), ") and a README with the definitions. For R (e.g. stylo, quanteda, FactoMineR) or Python (pandas, scikit-learn). Excluded documents are left out."));
}
