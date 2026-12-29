# Frequency

## What it does

**Frequency** breaks down the hits of the current query:

- **by a document attribute** (*Text types*): the frequency in each category (each president,
  genre, decade…), with a goodness-of-fit test of the differences;
- **by document**: the documents with the most hits, each with a small plot of where its hits
  fall, and optionally the documents without hits;
- **by node** (*word forms*, *lemmas*, *tags*, *POS*, *word forms (case)*): which forms, lemmas or
  tags the query matched, with their dispersion.

It also gives, for the query as a whole, its dispersion over documents (range, DP, Juilland's D),
its average reduced frequency (ARF), and a **dispersion plot** of the positions of the hits in the
text.

## When to use it

- To see how a word or construction is distributed across text types, before testing the
  differences properly in [Compare groups](compare-groups.md).
- To check what a broad query found: `[lemma="fear.*"]` by *lemmas* lists *fear*, *fearful*,
  *fearless*…; `[pos="ADJ"] [lemma="freedom"]` by *word forms* lists the adjectives.
- To find the documents that use a word most, and see whether a few of them account for most of
  the hits, or whether the hits cluster in one passage of a document.

## Step by step

1. Run a search (in the concordance, or in the query bar at the top of the page).
2. In **Frequency of**, choose an attribute, *documents*, or a node attribute. The concordance's
   **Frequency** menu does the same.
3. Click **Go**. Click a column header to sort; **P** opens the concordance of a row.

![Frequency of freedom by president](../../app/static/manual/img/frequency.webp)

## Options

| Option | Values |
|---|---|
| **Frequency of › Text types** | each category or numeric attribute of the corpus, or *documents* (dates by day or month are not offered: use *Over time*) |
| **Frequency of › Node** | word forms (lower case), lemmas, tags, POS, word forms (case-sensitive) |
| **documents without hits** | with *documents* only: list every document searched, those without hits last (relative frequency 0) |
| Top bar: **Subcorpus**, **per …**, **counted on** | the part of the corpus and the size $N$ ([Settings](settings.md)) |

**Compare groups** sends the same query and grouping to [Compare groups](compare-groups.md);
**CSV** downloads the table.

## Reading the results

The first line of the results gives the number of hits, the relative frequency and the size of the
(sub)corpus searched.

**Figures** (query as a whole):

| Figure | Meaning |
|---|---|
| **Range (documents)** | number of documents with at least one hit / number of documents searched |
| **DP / DPnorm** | Gries's deviation of proportions over documents: 0 = hits spread exactly in proportion to document sizes, close to 1 = all in one small part of the corpus (see [below](#dispersion)) |
| **Juilland's D / CV** | the coefficient of variation of the relative frequencies in the documents, and Juilland's D computed from it: 1 = the same relative frequency in every document, 0 = all the hits in one document. The tooltip gives the standard deviation (see [below](#dispersion)) |
| **ARF** | average reduced frequency: the frequency discounted for clustering, and its percentage of $f$ |
| **χ²**, **G** | goodness-of-fit tests of the distribution over the categories (by attribute only) |
| **Cohen's w** | effect size of that difference: 0.1 small, 0.3 medium, 0.5 large ([Cohen 1988](references.md#cohen1988)) |
| **Warning** | shown when an expected frequency is below 5 |

**Table by attribute.** For each value: the hits (**Frequency**), the relative frequency in that
category (with a bar), the size of the category, the documents with hits out of the documents of
the category, the **Expected** frequency if the query were spread in proportion to the sizes of
the categories, and the **Std. residual** (Pearson residual). Residuals beyond ±1.96 are coloured:
green above, red below expectation. Documents without a value form the category *(none)*.

**Dispersion plot.** One lane per category (by attribute, up to 60 categories), or one lane for
all the documents searched (by document or by node). A lane is the text made of its documents laid
end to end in the order of the index, cut into 1,000 equal parts; each part that holds at least
one hit is marked, darker for more hits. Thin grey lines show where documents start, in lanes of
at most 300 documents. The number after the label is the lane's number of hits; hover a mark for
its hits and position. For *freedom* by president in the demo corpus, Bush's lane (237 hits in 30
of his 40 speeches) is marked in 161 of its 1,000 parts and Obama's (39 hits in 8 of 43 speeches)
in 35.

![Dispersion plot of freedom by president](../../app/static/manual/img/frequency-plot.webp)

**Progression.** **View**, above the plot, switches from this barcode to two views of the
progression of the query through the whole selection, like the *progression* graphs of TXM. The
documents searched (the subcorpus, and any `within <doc …/>` of the query) are laid end to end in
the order of the index, as for ARF, and $x$ is the position of a hit's first token among the
selection's $N$ tokens of the counting unit. **Other queries**, one per line and of the same query
type as the query bar (up to 7), are drawn with it, each in its colour, after **Draw**. The
concordance's filter, if any, applies to the query of the query bar only. Thin grey lines mark the
document starts (at most 300 documents), and **CSV** downloads the curves.

- **Cumulative frequency**: the number of hits before each position, $F(x) = \#\{i : p_i < x\}$, a
  step that rises by one at each hit. With **Scale › % of each query's hits**, $100\,F(x)/f$: queries
  of different frequencies can then be compared, and the dashed diagonal is an even spread
  (hits in proportion to the text read). A steep stretch is a passage where the query is frequent, a
  flat one a passage without it. In the demo corpus, Bush's speeches come first and end at token
  114,978 (51.7% of the text): 237 of the 276 hits of *freedom* and 113 of the 115 of *terror* are
  before that point.
- **Density**: a smoothed estimate of the query's relative frequency at each position (see
  [Density along the text](#density-along-the-text)), in the base of the top bar. The dashed line
  in the same colour is the query's relative frequency in the whole selection, which is the mean of
  its curve. The legend gives each bandwidth $h$; **Bandwidth** sets one $h$ (in tokens) for every
  query, which is what curves to be compared should share. With the default bandwidth, *freedom*
  ($h$ = 10,388 tokens) peaks at 3,744 per million in Bush's second term, three times its mean of
  1,242.

![Progression of freedom, terror and hope, cumulative frequency](../../app/static/manual/img/frequency-progression.webp)

**Table by document.** The documents with at least one hit, most hits first (up to 1,000), with
their first attributes, hits, relative frequency and size, and in **Dispersion** a small plot of
the positions of the hits in the document, cut into 100 equal parts. With **documents without
hits**, the other documents follow, with a frequency of 0. Documents that have the same file name
are listed as *name #1*, *name #2*… in corpus order, and **P** opens the lines of that one. In the demo corpus, the Brussels speech
of 21 February 2005 has the most hits of *freedom* (25, 6,185 per million).

![Frequency of freedom by document](../../app/static/manual/img/frequency-documents.webp)

**Table by node.** Each form (or lemma, tag, POS) of the matches, its frequency, its share of the
hits, its ARF and ARF / f (100% = evenly spread, low = bursty). For queries of several tokens, each
row is a sequence (*freedom and democracy*).

## Statistics

### Goodness of fit

With $k$ categories of sizes $s_i$ (in the counting unit of the top bar) and $o_i$ hits each, the
expected frequencies under the hypothesis that the query is spread in proportion to the sizes are

$$e_i = n\,\frac{s_i}{\sum_j s_j}, \qquad n = \sum_i o_i$$

and

$$\chi^2 = \sum_i \frac{(o_i - e_i)^2}{e_i}, \qquad G = 2\sum_i o_i \ln\frac{o_i}{e_i}, \qquad w = \sqrt{\chi^2/n}$$

with $k-1$ degrees of freedom ([Pearson 1900](references.md#pearson1900);
[Agresti 2013](references.md#agresti2013); [Cohen 1988](references.md#cohen1988)). The Pearson
residual of a category is $(o_i - e_i)/\sqrt{e_i}$. Categories of size 0 are left out.

> [!WARNING]
> These tests treat every token as an independent observation. Occurrences of a word cluster in
> documents (a speech about freedom uses *freedom* many times), so the tests are far too liberal:
> with large corpora almost every difference is "significant". Use them to describe, and test
> differences between groups of documents in [Compare groups](compare-groups.md), whose text-level
> tests take the documents as observations ([Lijffijt et al. 2016](references.md#lijffijt2016)).

### Dispersion

Over the $p$ documents searched, with $v_i$ hits in document $i$, $f = \sum_i v_i$, and $s_i$ the
share of document $i$ in the size of the documents searched
([Gries 2008](references.md#gries2008); [Lijffijt & Gries 2012](references.md#lijffijt2012)):

$$DP = \frac{1}{2}\sum_{i=1}^{p}\left|\frac{v_i}{f} - s_i\right|, \qquad DP_{\text{norm}} = \frac{DP}{1 - \min_i s_i}$$

**Range** is the number of documents with $v_i > 0$.

The **coefficient of variation** and **Juilland's D** ([Juilland & Chang-Rodríguez 1964](references.md#juilland1964))
are computed on the relative frequencies $r_i = v_i / n_i$ of the documents, with $n_i$ the size of
document $i$, since documents differ in size ([Gries 2008](references.md#gries2008);
[Brezina 2018](references.md#brezina2018)). With $\bar{r}$ the mean of the $r_i$ and $\sigma$ their
population standard deviation over the $p$ documents (documents without hits included, with
$r_i = 0$):

$$\sigma = \sqrt{\frac{1}{p}\sum_{i=1}^{p}(r_i - \bar{r})^2}, \qquad CV = \frac{\sigma}{\bar{r}}, \qquad D = 1 - \frac{CV}{\sqrt{p - 1}}$$

$CV$ is at most $\sqrt{p-1}$, reached when all the hits are in one document, so $D$ lies between 0
and 1. The tooltip of the figure gives $\sigma$ in the relative-frequency base of the top bar. For *freedom* in the
demo corpus (83 documents), $D$ = 0.794 and $CV$ = 1.87, against DP = 0.518.

### Average reduced frequency

The documents searched are read as one continuous text of $N$ positions (in the counting unit). For
an item with $f$ occurrences at positions $p_1 < \dots < p_f$, let $v = N/f$ and $d_i$ the distance
from occurrence $i$ to the previous one, the first wrapping round from the end
($d_1 = p_1 + N - p_f$). Then ([Savický & Hlaváčová 2002](references.md#savicky2002))

$$\text{ARF} = \frac{1}{v}\sum_{i=1}^{f}\min(d_i, v)$$

ARF equals $f$ when the occurrences are evenly spaced, and approaches 1 when they all occur
together. It is the frequency measure that Sketch Engine shows as ARF.

### Density along the text

With the hits at $x_i = p_i + \tfrac{1}{2}$ (the middle of their token) in a text of length $N$,
the estimate is a sum of Gaussian kernels of standard deviation $h$, reflected at both ends of the
text ([Schuster 1985](references.md#schuster1985)) so that no hit loses part of its weight beyond
the start or the end, the reflections repeated so that this holds whatever $h$:

$$\hat\lambda(x) = \sum_{i=1}^{f}\sum_{k\in\mathbb{Z}}\Big[\varphi_h(x - x_i - 2kN) + \varphi_h(x + x_i - 2kN)\Big], \qquad 0 \le x \le N$$

with $\varphi_h$ the normal density of mean 0 and standard deviation $h$. $\hat\lambda$ is a number
of hits per token, and $\int_0^N \hat\lambda(x)\,dx = f$; the plot shows $10^6\,\hat\lambda(x)$
(rescaled to the base of the top bar), whose mean over the text is the relative frequency
$10^6 f / N$. Without the reflection, the curve would fall to half its value at the two ends of
the text.

The default bandwidth is Silverman's rule of thumb ([Silverman 1986](references.md#silverman1986),
eq. 3.31, p. 48), computed on each query's positions, as R's `bw.nrd0` (the default of
`density()`):

$$h = 0.9\,\min\!\left(s, \frac{IQR}{1.34}\right) f^{-1/5}$$

with $s$ the standard deviation of the $x_i$ (denominator $f - 1$) and $IQR$ their interquartile
range (quartiles interpolated linearly); when the $IQR$ is 0, $s$ is used. The rule is derived for
positions that are roughly normally distributed: for a query that clusters in several passages,
a smaller bandwidth set by hand shows them better. There is no density below 2 hits.

The sum is computed on a grid of $\min(N, 262{,}144)$ points: the hits are shared between the two
nearest grid points (linear binning, [Wand 1994](references.md#wand1994)), and the grid, extended
by its mirror image, is convolved with the Gaussian through its Fourier transform, which adds up
all the reflections at once. Up to 262,144 tokens there is one grid point per token and the result
is the exact sum; beyond, $h$ is at least 3 grid steps ($N$ / 87,381 tokens), which keeps the error
of the binning below 1% of the curve's maximum (the legend says when a bandwidth was raised to
that minimum). The curve is drawn at 1,000 points.

## Limits and pitfalls

- χ² and G are descriptive here (see the warning above).
- **ARF depends on the order of the documents**, since they are concatenated: here, the order of
  the index (folders and file names in alphabetical order).
- DP depends on the number and size of the parts: compare DP values only between corpora divided
  in comparable ways. Juilland's D depends even more on the number of parts: with many documents
  it is close to 1 for most words, and [Gries (2008)](references.md#gries2008) recommends DP for
  that reason.
- The dispersion plot, like ARF, depends on the order of the documents. Its 1,000 parts are equal
  shares of the lane's text, so lanes of different sizes have parts of different lengths: compare
  the shape of the lanes, not the number of marks.
- An expected frequency below 5 makes the χ² approximation unreliable (a warning says so).
- The progression views depend on the order of the documents too, and on their sizes: a long
  document takes more of the $x$ axis. The density is descriptive (it comes with no test), and its
  shape depends on $h$: compare curves drawn with the same bandwidth.
