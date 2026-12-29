# Compare groups

## What it does

**Compare groups** tests whether the frequency of the current query differs between groups of
documents (presidents, genres, decades, or subcorpora), in two ways:

- at the **token level**: all the hits of each group pooled, as in most corpus tools
  (log-likelihood, Log Ratio);
- at the **text level**: the relative frequency in each document (or each unit of observation) is
  one observation, so that a few documents that use the word heavily do not decide the result
  (Mann–Whitney U, Welch's t, Kruskal–Wallis, bootstrap and permutation tests).

The two levels often disagree, and the disagreement is informative: a difference significant at the
token level only is usually driven by a few texts ([Lijffijt et al. 2016](references.md#lijffijt2016)).

## When to use it

Use it to report a difference in frequency between groups of texts. It is the page to use after
[Frequency](frequency.md) or [Keywords](keywords.md) has suggested a difference, because their tests
take tokens as independent observations.

## Step by step

1. Type a query in the query bar (any query type).
2. Open **Compare groups** (or click **Compare groups** on the Frequency page, which carries over
   the grouping).
3. Choose **Groups**: a document attribute (at most 12 values in the documents searched), or
   **subcorpora** (tick at least two).
4. Set the options and click **Go**.

![Compare groups: freedom, Bush vs Obama](../../app/static/manual/img/compare-groups.webp)

## Options

| Option | Meaning |
|---|---|
| **Groups** | an attribute (each value is a group; documents without a value form *(none)*) or a set of subcorpora |
| **Min. document size** | documents smaller than this, in the unit of the top bar, are left out of the comparison (default 0: none). Very short documents have extreme relative frequencies (1 hit in 50 words = 20,000 per million) |
| **Units** | the unit of observation of the text-level tests: *automatic* (default), *documents*, or a level of the hierarchy declared in the metadata settings (see [Nested documents](metadata.md#nested-documents-and-the-unit-of-observation)) |
| **Bootstrap / permutations** | the number of bootstrap replicates and of random relabellings of the permutation test: off, 1,000, 2,000 (default), 5,000 |
| Top bar: **Subcorpus**, **per …**, **counted on**, filter | the documents searched, the display base and the size of each document |

Only the documents that the query can match are grouped: a query restricted to
`<doc president="Bush">` leaves the other groups empty.

## Reading the results

**Figures.** *Text-level tests* names the unit of observation (documents, or the level chosen
automatically). With more than two groups, **Kruskal–Wallis** tests whether the groups differ at
all at the text level. A **warning** appears when documents belong to more than one group (possible
with overlapping subcorpora). The tests assume independent samples, so the pairs that share documents
are not tested: their row gives the frequencies, the Log Ratio and the effect sizes ($r$, $d$) without p-values
or confidence intervals, and the tooltip of *not tested* the number of shared documents. Kruskal–Wallis, which concerns all the
groups, is left out. The other pairs are tested as usual, and the Bonferroni correction counts only the
pairs tested.

**Box plot.** One box per group: quartiles of the relative frequency per unit, median (line), mean
(◆), whiskers at 1.5 × the interquartile range, and the corpus-level (pooled) frequency of the
group (▲). A box squashed at zero with a high ▲ means that most texts do not use the query and a
few use it heavily.

**Group table.** Documents, documents with hits, (units and units with hits), hits, size, the
pooled relative frequency, and the mean, median and standard deviation of the relative frequency
per unit.

**Pairwise table** (*Pairwise comparisons: significance of each difference*, right under the
summary figures, above the plot). It answers whether the difference between two groups, for
example two subcorpora, is statistically significant. For each pair of groups A vs B:

| Column | Level | Meaning |
|---|---|---|
| **per million A**, **B** | — | pooled relative frequencies |
| **LL**, **p (Bonf.)** | token | signed log-likelihood (+ = more frequent in A) and its p |
| **Log Ratio [95% CI]** | token | $\log_2$ of the ratio of pooled frequencies, with a confidence interval |
| **U**, **p (Bonf.)**, **r** | text | Mann–Whitney U on the frequencies per unit, its p, and the rank-biserial correlation |
| **Welch p (Bonf.)**, **d** | text | Welch's t-test on the frequencies per unit, and Cohen's d |
| **Δ mean** | text | difference of the mean frequencies per unit |
| **Bootstrap log2 CI**, **Boot. p (Bonf.)** | text | bootstrap over units: 95% interval of the log ratio of pooled frequencies, and the test of Lijffijt et al. (2016) |
| **Perm. p (Bonf.)** | text | permutation test over units |

p-values in bold are at most .05 after Bonferroni correction (each p multiplied by the number of
pairs, capped at 1).

**Notes** under the table flag three situations: few units per group (see the warning below), a
pair significant at the token level only, and a pair in which the pooled frequency and most texts
go in opposite directions.

For *freedom* in the demo corpus (counted on tokens), Bush has 237 hits in 40 documents (30 with
hits; 2,061 per million) and Obama 39 in 43 (8 with hits; 364 per million). Token level: G² = 144.5,
Log Ratio = 2.50 [2.01, 2.99]. Text level: the median Obama speech has no *freedom* at all;
Mann–Whitney r = 0.63, Welch p = .0001 (d = 0.98), bootstrap interval of the log ratio
[1.51, 4.07], bootstrap and permutation p = .0005 (the smallest value possible with 2,000
relabellings). The difference holds at both levels.

## Statistics

Let group A have hits $H_A$ in a total size $Z_A$ (in the unit of the top bar) and units
$i = 1, \dots, n_A$ with hits $h_i$ and sizes $z_i$; likewise for B.

### Token level

G² is the four-cell log-likelihood of the 2×2 table (hits / other tokens × A / B), computed as in
[Keywords](keywords.md#log-likelihood) with $a = H_A$, $b = H_B$, $c = Z_A$, $d = Z_B$
([Dunning 1993](references.md#dunning1993)). The Log Ratio and its 95% interval use the Poisson
approximation of the variance of a log rate ratio (Log Ratio: [Hardie 2014](references.md#hardie2014);
interval: [Rothman, Greenland & Lash 2008](references.md#rothman2008)):

$$LR = \log_2\frac{H_A/Z_A}{H_B/Z_B}, \qquad SE = \frac{1}{\ln 2}\sqrt{\frac{1}{H_A} + \frac{1}{H_B}}, \qquad LR \pm 1.96\,SE$$

with a zero count replaced by 0.5.

### Text level

Each unit has the relative frequency $r_i = h_i / z_i$ (shown per million or in the base chosen).

- **Mann–Whitney U** ([Mann & Whitney 1947](references.md#mann1947)), two-sided: exact for small
  groups without ties, otherwise the normal approximation with tie and continuity corrections. The rank-biserial correlation
  $r = 2U_A/(n_A n_B) - 1$ ([Wendt 1972](references.md#wendt1972)) ranges from −1 to 1: + when the
  units of A tend to have higher frequencies.
- **Welch's t-test** ([Welch 1947](references.md#welch1947)) on the $r_i$, with
  $d = (\bar r_A - \bar r_B)/s_p$, $s_p$ the pooled standard deviation
  ([Cohen 1988](references.md#cohen1988)). The $r_i$ are skewed (many zeros), so the t-test is
  approximate with small groups; Mann–Whitney and the permutation test do not assume normality.
- **Kruskal–Wallis** ([Kruskal & Wallis 1952](references.md#kruskal1952)) for more than two groups,
  with $\varepsilon^2 = H/(n-1)$ ([Tomczak & Tomczak 2014](references.md#tomczak2014)): about .01
  small, .08 medium, .26 large.

### Bootstrap

Within each group, the units are resampled with replacement $B$ times (seed 12345), and the pooled
frequency $\sum h_i^* / \sum z_i^*$ of each replicate is computed. The test of
[Lijffijt et al. (2016](references.md#lijffijt2016), section 3.7) compares the replicates of A and B
pairwise:

$$p_1 = \frac{1}{B}\sum_{b=1}^{B} H\!\left(r_A^{*b} - r_B^{*b}\right), \quad H(x) = \begin{cases}1 & x > 0\\ 0.5 & x = 0\\ 0 & x < 0\end{cases}, \qquad p_2 = 2\min(p_1, 1-p_1), \qquad p = \frac{p_2 B + 1}{B + 1}$$

The 95% interval is the 2.5th and 97.5th percentiles of $\log_2(r_A^{*b}/r_B^{*b})$; a bound that
falls on a replicate with zero frequency is infinite (shown as −∞ or ∞).

### Permutation test

The group labels are reassigned at random among the $n_A + n_B$ units ($B$ times, or every possible
assignment when there are at most $B$ of them, which gives an exact p). The statistic is the
difference of the pooled frequencies divided by its standard error, the linearisation variance of a
ratio estimator ([Cochran 1977](references.md#cochran1977), ch. 6):

$$T = \frac{R_A - R_B}{\sqrt{V_A + V_B}}, \qquad R_A = \frac{\sum_i h_i}{\sum_i z_i}, \qquad V_A = \frac{n_A}{n_A - 1}\,\frac{\sum_i (h_i - R_A z_i)^2}{Z_A^2}$$

and $p = (1 + \#\{|T^*| \ge |T|\})/(1 + B)$ for random relabellings
([Phipson & Smyth 2010](references.md#phipson2010)). Studentizing keeps the test exact when the
units are exchangeable, and asymptotically valid when the groups differ in variance or size
([Janssen 1997](references.md#janssen1997); [Chung & Romano 2013](references.md#chung2013)). With
one unit in a group, the unstudentized difference is used.

> [!WARNING]
> **Few units per group.** With fewer than about 20 units in a group, the bootstrap test rejects a
> true null hypothesis too often (in simulations at α = .05: about 10% with 6 units per group, 8%
> with 12; see [How much it matters](metadata.md#how-much-it-matters)) and its interval is too
> narrow. The page then says so: use the permutation p.

### Units of observation

When documents are parts of larger units (chapters of novels, speeches of the same event), they are
not independent. With **Units › automatic**, the app uses the outermost level of the declared
hierarchy whose units each fall in a single group: the hits and sizes of its documents are pooled,
and the pooled units are the observations of every text-level test. The reasons and a simulation
are in [Nested documents](metadata.md#nested-documents-and-the-unit-of-observation).

## Limits and pitfalls

- **Bonferroni is conservative** with many groups: 12 groups make 66 pairs. Compare fewer groups, or
  read the Kruskal–Wallis test first.
- **Relative frequencies of short texts are noisy.** Set **Min. document size** when the corpus
  mixes very short and long documents, and report it.
- **Overlapping groups** (subcorpora sharing documents) are described but not tested against each other.
  To compare a subcorpus with a larger one that contains it, make a subcorpus of the rest.
- **The token-level tests are shown for comparison** with other tools; base conclusions about text
  types on the text-level tests.
