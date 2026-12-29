# Document metadata, time axes and nested documents

Lexidion Lab makes no assumption about what the documents are (speeches, chapters, letters,
articles) or which attributes describe them. This page says how attributes are read and typed,
how time periods are formed, and how text-level statistics take into account documents that are
nested in larger units (chapters in works, works in authors).

## 1. Where attributes come from

| Source | Becomes |
|---|---|
| sub-folder levels (`--folder-attr author,work`) | one attribute per level |
| a date in the file name | `date` (YYYY-MM-DD) and `year`, or `year` only |
| a CSV (`--metadata`, column `file` + any columns) | any attributes; overrides the two above |
| attributes of `<doc>` in a vertical file | any attributes |
| `--doc-struct chapter` (vertical files) | the chapter's attributes, plus those of the structures around it (`author`, `title`, …) |

**File-name dates.** A year is any number 1000–2099 that is not glued to a preceding letter or
digit (`Balzac_1835.txt` → 1835; `ch2003.txt` → nothing). A full date is a year followed by a
month and a day (`1862-04-03`, `1862_04_03`, `18620403`) that exists in the calendar.
`--no-filename-dates` turns this off. The `id` of a vertical file is not read this way when it is only digits. A `date` from the CSV or the vertical file in the form
YYYY, YYYY-MM or YYYY-MM-DD sets `year`.

**`--doc-struct`.** In `<doc author="Hugo" title="Les Misérables"> <chapter n="1"> … </chapter> … </doc>`,
`--doc-struct chapter` makes each chapter a document. A chapter inherits the attributes of the
structures that contain it under their own names; when the chapter has an attribute of the same
name (or the name is `id`, `file` or `filename`), the inherited one is prefixed with the
structure's name (`doc.title`). Tokens outside any chapter (a title page) form documents of
their own; the import reports how many.

## 2. The schema

Each attribute has a **type**, inferred from its values when the corpus is loaded:

| Type | Inferred when | Used for |
|---|---|---|
| `date` | every value is YYYY, YYYY-MM or YYYY-MM-DD (years 0001–9999, a valid calendar date) | time axis; grouping when its precision is the year |
| `number` | every value is a number | numeric order, ranges, time axis |
| `category` | at most 300 distinct values | groups, subcorpora, colour bands |
| `text` | more than 300 distinct values | shown only |

A date attribute's **precision** is that of its least precise value: a corpus where some
documents have only a year cannot be divided into months or quarters (the request is refused
rather than silently dropping those documents).

The inference is a guess. *Corpus info → Metadata* lets the user change, per corpus: labels,
types, the default grouping attribute, the default time axis, and the **levels** of the
hierarchy. The choices are saved in `data/corpora/<id>/schema.json` and survive an index
rebuild (entries for attributes that no longer exist are ignored). Without `schema.json`, the
defaults are: the first `category` attribute for grouping, and dates (most precise first) then
numbers for time. A value that does not fit a type set by the user (e.g. `c. 1850` in a `date`
attribute) is counted as invalid and the document is left out of time analyses; the number of
documents left out is shown.

## 3. Time periods

A period is a bin of `b` years (dates) or `b` units (numbers; `b` may be below 1, e.g. 0.1). Bins start at
`origin + k·b`, with `origin = 0` by default, so that 10-year bins are 1850–1859, 1860–1869…
The `bin_origin` of an attribute in `schema.json` moves them: the presidential demo corpus
sets 2001, so that 4-year bins are 2001–2004, 2005–2008 (terms of office), as before this
version. A document's exact time, used for Spearman's ρ, is year + fraction of the year elapsed
(year-only dates at mid-year, year-month dates at mid-month).

## 4. Nested documents and the unit of observation

### The problem

Text-level tests (Mann-Whitney U, Welch's t, Kruskal-Wallis, the bootstrap test of Lijffijt et
al. 2016, Spearman's ρ over documents) treat each document as an independent observation. When
documents are chapters, the chapters of one work share its author, subject, style and narrative
situation: they are correlated, and a test that counts them as independent underestimates the
variance of group means and rejects the null hypothesis far too often. This is pseudo-replication
in the sense of Hurlbert (1984); in corpus linguistics see Gries (2015).

### What Lexidion Lab does

The schema's `levels` list attributes that contain documents, outermost first: `["author", "work"]`.
For each analysis, the **unit of observation** is, by default (*Units: automatic*), the
outermost level that

1. is not the grouping attribute itself,
2. is nested in the groups (each of its units has all its documents in one group), and
3. has more units than there are groups.

If no level qualifies, documents are the units; when a level cuts across the groups (its units
fall in several groups and some group contains several of its units), a note says so. The
user can also choose *documents* or any attribute; a chosen attribute that crosses the groups is
pooled within each group and flagged, since the groups are then not independent samples.

With a unit other than the document:

- **Pooled values per unit.** A unit's relative frequency is Σ hits / Σ size over its documents
  (its pooled frequency, i.e. the size-weighted mean of its documents' frequencies). For lexical
  diversity, a unit's MATTR is the mean number of types over all the windows of its documents,
  divided by the window size (windows never cross documents; longer documents weigh more, as in
  the group values), and its Über index is the mean of its documents' indices.
- **Tests.** Kruskal-Wallis, Mann-Whitney U (rank-biserial r), Welch's t (Cohen's d) and, in *Over
  time*, Spearman's ρ (a unit's time = mean time of its documents) are computed on one value
  per unit.
- **Bootstrap.** Units are resampled with replacement within each group (or period), and each
  resampled unit keeps all its documents; the statistic is the pooled frequency of the
  resample, as in Lijffijt et al. (2016). Resampling at the highest level only, without
  resampling within units, is the strategy recommended for hierarchical data by Davison &
  Hinkley (1997: §3.8, pp. 100–103) and Ren et al. (2010), who show that also resampling
  within units overstates the variance; Field & Welsh (2007) study its properties under
  different models of the clustering.
- **Permutation test.** For each pair of groups, the units are relabelled between the two groups
  and the same pooled frequencies are compared: T = (r_A − r_B)/√(v_A + v_B), with r = Σh/Σz over
  a group's units and v = n/(n − 1) · Σ(h_i − r z_i)²/(Σz)², the linearisation variance of a ratio
  estimator over n units (Cochran 1977: ch. 6). When the number of relabellings C(n_A + n_B, n_A)
  does not exceed the number of bootstrap replicates (2,000 by default), all are enumerated and p
  is exact; otherwise that many random relabellings are drawn and p = (1 + b)/(1 + B) (Phipson &
  Smyth 2010). Under H0 that the units of the two groups are exchangeable, the level is exact
  whatever the number of units; studentizing keeps this property and makes the test asymptotically
  valid for the weaker H0 of equal pooled frequencies when the groups differ in variance or size
  (Janssen 1997; Chung & Romano 2013). A group with a single unit gives an unstudentized test.
- **Unchanged.** Token-level statistics (log-likelihood, Log Ratio and its CI), pooled group
  values, dispersion (DP, over documents) and the tables per document.

Without levels, results are identical to those of earlier versions (checked on the former
3,326-speech presidential sample corpus, which is no longer in the repository).

### Simulation

Two groups with no true difference: each group has *w* works, each work *c* chapters of
2,000–6,000 tokens; a work's rate is Gamma-distributed (shape 2, mean 2,000 per million) and its
chapters' counts are Poisson with that rate. Rejection rates at α = .05, 4,000 runs per design
(Monte Carlo standard error ≈ 0.35 points at 5%, 0.5 at 10%), bootstrap with 2,000 replicates;
*perm.* is the studentized permutation test above. These figures come from an independent
re-implementation of the simulation (December 2026 audit); the first run, with other code and
seeds, gave the same rates within Monte Carlo error (bootstrap over works: 0.111, 0.077, 0.063,
0.066). `tests/test_hierarchy.py` runs a smaller version.

| works × chapters per group | MW, chapters | bootstrap, chapters | MW, works | Welch, works | bootstrap, works | perm., works |
|---|---|---|---|---|---|---|
| 6 × 8 | 0.448 | 0.476 | 0.041 | 0.037 | 0.104 | 0.050 |
| 12 × 8 | 0.450 | 0.470 | 0.047 | 0.045 | 0.083 | 0.049 |
| 24 × 4 | 0.270 | 0.280 | 0.045 | 0.044 | 0.066 | 0.047 |
| 20 × 1 (no nesting) | 0.055 | 0.065 | 0.055 | 0.046 | 0.067 | 0.045 |

Treating chapters as independent multiplies the false-positive rate by about six to nine. With
works as units, Mann-Whitney, Welch's t and the permutation test keep their nominal level. The
bootstrap test is liberal when there are few units, even without nesting (last row). It
behaves like a z-test with an underestimated variance: the bootstrap variance of a mean over n
units is (n − 1)/n times the unbiased one, and the replicates are compared as if the
standardised difference were normal rather than Student-distributed. With n units per group
this predicts a rejection rate of P(|t_{2n−2}| > 1.96·√((n − 1)/n)): 0.104 for 6, 0.074 for 12,
0.064 for 20, against 0.104, 0.083 and 0.067 simulated (the skewness of the ratio adds the rest). The page therefore warns when the smallest group has fewer than 20 units
and points to the permutation test, which compares the same pooled frequencies; Mann-Whitney
tests a different hypothesis (that a unit of one group tends to have a higher frequency than a
unit of the other) and is not a substitute for it. The bootstrap CI of the log ratio is too
narrow for the same reason, and so are the per-period CIs of *Over time* when a period has few
units.

Power, same design with a true difference (pooled frequency × 1.6 in one group, 6 × 8): MW 0.14,
Welch 0.12, permutation 0.17; × 1.4 with 12 × 8: 0.16, 0.17, 0.18. The permutation test is not
less powerful than the rank test here.

**Unequal dispersion.** When the two groups differ in the spread of their units (same mean,
Gamma shape 0.5 vs 2), no test is exact with few units: with 18 works against 6 more dispersed
ones, the permutation test rejects 13%, Welch 14%, the bootstrap 19%; with the roles reversed
(6 against 18 more dispersed), 2.5%, 3.8% and 8.3%. The Behrens-Fisher problem has no exact
solution; with so few units, a significant result should be read with the box plot.

**Weighting.** A unit's value is its pooled frequency (the unit read as one text). Between units,
the bootstrap and permutation tests weight units by their size (ratio of sums, the same estimand
as the token-level pooled frequency), whereas Mann-Whitney and Welch weight units equally. The
size-weighted estimator is the more efficient when the variation within units (Poisson
sampling of hits) dominates, the equal-weighted one when the variation between units dominates;
inverse-variance weights 1/(τ² + μ/z_i), with τ² the between-unit variance, interpolate between
them (DerSimonian & Laird 1986). In the simulated design, where between-work variation dominates,
the permutation test on equal-weighted means had the same level and power (0.050; 0.17) as on
pooled frequencies, so the estimator is kept consistent with the token-level figures.

### Limits

- The approach handles nesting, not crossed random effects (e.g. author × decade, when the
  same authors write in several periods): the unit is then a level nested in the periods
  (works), and the author effect is not modelled. Mixed-effects models (Gries 2015) are the
  general solution; they are not implemented.
- Few units per group mean little power: three works per author give a Mann-Whitney test whose
  smallest possible two-sided p is 0.1.
- Coding projects still treat concordance lines as independent (see *Max. lines per document*).

## References

- Chung, E. & Romano, J. P. (2013). Exact and asymptotically robust permutation tests. *The Annals of Statistics* 41(2), 484–507.
- Cochran, W. G. (1977). *Sampling Techniques* (3rd ed.). New York: Wiley.
- Davison, A. C. & Hinkley, D. V. (1997). *Bootstrap Methods and their Application*. Cambridge: Cambridge University Press.
- DerSimonian, R. & Laird, N. (1986). Meta-analysis in clinical trials. *Controlled Clinical Trials* 7(3), 177–188.
- Field, C. A. & Welsh, A. H. (2007). Bootstrapping clustered data. *Journal of the Royal Statistical Society, Series B* 69(3), 369–390.
- Gries, S. Th. (2015). The most under-used statistical method in corpus linguistics: multi-level (and mixed-effects) models. *Corpora* 10(1), 95–125.
- Hurlbert, S. H. (1984). Pseudoreplication and the design of ecological field experiments. *Ecological Monographs* 54(2), 187–211.
- Janssen, A. (1997). Studentized permutation tests for non-i.i.d. hypotheses and the generalized Behrens-Fisher problem. *Statistics & Probability Letters* 36(1), 9–21.
- Lijffijt, J., Nevalainen, T., Säily, T., Papapetrou, P., Puolamäki, K. & Mannila, H. (2016). Significance testing of word frequencies in corpora. *Digital Scholarship in the Humanities* 31(2), 374–397.
- Phipson, B. & Smyth, G. K. (2010). Permutation p-values should never be zero: Calculating exact p-values when permutations are randomly drawn. *Statistical Applications in Genetics and Molecular Biology* 9(1), article 39.
- Ren, S., Lai, H., Tong, W., Aminzadeh, M., Hou, X. & Lai, S. (2010). Nonparametric bootstrapping for hierarchical data. *Journal of Applied Statistics* 37(9), 1487–1498.
