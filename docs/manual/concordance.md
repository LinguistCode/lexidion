# Concordance

## What it does

The concordance lists every match of a query (a *hit*) with its context, one line per hit, in the
KWIC format (keyword in context: the node in the middle, its left and right contexts on either
side) or as whole sentences. From the results you can sort, filter, draw a random sample, read a
wider context, download the lines and move on to the frequency, collocation and comparison tools
with the same query.

## When to use it

Always, first. Counts and statistics are only as good as the query: read a sample of the lines to
check that the query finds what you mean (and nothing else) before counting. The concordance is
also where qualitative analysis starts, and the source of the lines of a [coding
project](coding.md).

## Step by step

1. Open **Concordance**. Type a query in **Basic**, or choose a query type in **Advanced**
   ([Query types](queries.md), [CQL](cql.md)).
2. Press **Enter** or **Search**.
3. Read the results. Click a node (or the document label on the left) to read its wider context.
4. Use the toolbar to sort, filter, sample, count, make a subcorpus of the documents, or download.

![Concordance of freedom in the demo corpus](../../app/static/manual/img/concordance-results.webp)

## Reading the results

- **Chips** above the lines recall the query type and text, the subcorpus searched, the query as
  CQL, and any filter, sample or sort applied. The × on a chip removes that filter, sample or sort.
- **On the right**: the number of hits, the relative frequency (per million in the unit of the top
  bar), the number of documents with at least one hit, and the time the search took.
- **Each line**: its number, the document label (the first two attributes of the document, such as
  *Bush · 2001-02-12*; hover over it to see all its metadata), the left context, the node and the
  right context. Hover over a word to see its lemma, tag and Universal POS.
- **Columns**: drag the edge of a column's header to make it wider or narrower; double-click the
  edge to go back to the default widths. The widths are remembered. Each hit takes one line: a
  left context longer than its column is cut at its start, before the first word that does not
  fit whole (…), a right context at its end (…), so the words next to the node are always visible. To read whole lines,
  widen the columns, choose **View › Lines › paragraph**, or click the node for the wider context.
- **Pages**: 50 lines per page by default; the pager at the bottom moves between pages.

## The toolbar

### New search

Returns to the search form, filled in with the current query.

### Sort

| Choice | Order |
|---|---|
| **Left context** | by the first word to the left of the node (1L), then 2L, 3L, then the node |
| **Right context** | by the first word to the right (1R), then 2R, 3R, then the node |
| **Node** | by the first token of the node, then the second (or 1R for a one-token node), then 1R |
| **Shuffle** | a random order (always the same one: the seed is fixed) |
| **Corpus order** | document by document, in the order of the text (the default) |

The form below the choices sorts by any position from **3L** to **3R**, by **word form** (lower
case), **word (case)**, **lemma**, **tag** or **POS**. Sorting by 1L or 1R groups the lines by
their immediate context, which makes recurrent patterns visible (*fight for freedom*, *freedom
and democracy*). Positions outside the document sort first.

### Filter

Keeps, or removes, the lines that have a given item near the node (Sketch Engine's positive and
negative filters):

- **Keep lines containing** or **Remove lines containing**;
- the attribute: **lemma**, **word form**, **tag** or **POS**;
- the value, a regular expression on the whole value (`terror|terrorism`, `N.*` for tags);
- the window: up to 20 tokens to the **left** and to the **right** of the node, within the same
  document (the node itself is not searched).

The filter applies to everything computed from the query afterwards: frequency, collocations,
groups, time, coding. A chip shows it; × removes it. The **P** buttons of
[Frequency](frequency.md) add a second filter to it when they need one (the lines of one form of the
node), with its own chip; both apply. The **P** and **N** buttons of the
[Collocations](collocations.md) table set such a filter for you.

### Sample

Draws a reproducible random sample of the lines: to read a manageable number of lines, or to
estimate a proportion among the hits.

![The Sample menu, Cochran mode](../../app/static/manual/img/concordance-sample.webp)

- **Fixed size**: the number of **Lines** to draw.
- **Cochran**: the number of lines is computed from the precision you want for a proportion among
  the hits (for example the share of a sense): see [below](#cochrans-sample-size).
- **Seed**: the same seed always gives the same lines (**New seed** draws another). Note it in your
  research log to make the sample reproducible.
- **Max. per document**: 0 = no limit; 1 = at most one line per document, and so on.
- **Sample** applies; **All lines** returns to all the hits.

The sample applies to the lines shown and to the download, and is dropped when you run a new
search. The lines are drawn in the same order as in a [coding project](coding.md): the same seed
and maximum give the same lines there (**Coding › New project** picks up the current sample's
settings). Relative frequencies shown with a sample still refer to all the hits.

**How the sample is drawn.** The hits are put in a random order (a permutation from NumPy's
`default_rng(seed)`); with a maximum per document, a hit is dropped when its document already has
that many hits earlier in that order; the sample is the first *n* lines of the order, shown in
corpus order. Without a maximum per document, this is a simple random sample without replacement
of the hits, and a larger sample with the same seed contains the lines of a smaller one.

### Frequency

Opens [Frequency](frequency.md) on the current query, by a document attribute, by document, over
time, or by the form, lemma, tag or POS of the node.

### Collocations

Opens [Collocations](collocations.md) on the current query.

### Subcorpus

Opens the [Subcorpora](subcorpora.md#from-a-concordance) editor with the documents that contain
the lines (after the filter, within the sample) ticked, to save them as a subcorpus.

### View

- **KWIC** or **Sentence** (the whole sentence of each hit, as far as the document goes).
- **Show**: the words only, or each word with its lemma, tag or POS underneath.
- **Context**: the number of tokens on each side in KWIC view (1–60; 10 by default). It is also
  the context of the download.
- **Lines**: *one line, columns* (default: left context, node and right context in three aligned
  columns, cut at the edges; see [Reading the results](#reading-the-results)) or *paragraph* (the
  left context, the node and the right context run on as one wrapped text, the node in colour:
  no column is aligned, and nothing is cut).
- **Shade alternate lines**: a light background on every other line, here and in the other tables
  of the app (also on the Coding page). The setting is remembered.
- **Source**: where the source of each line is shown: *above each line* (default: a small line of
  details over the contexts, as in Sketch Engine) or *in a column* (the **Source** column, left of
  the contexts). **Details** chooses what is shown: the **document number** (`doc #N`, the
  document's rank in the corpus, counted from 1), the **file name**, the **position in the
  document** (`token N`, the rank of the node's first token in its document, counted from 1), and
  any of the corpus's metadata attributes (shown as *Attribute: value*). Clicking the details opens
  the document around the hit. The same settings apply to the Coding page.
- **Lines per page**: 20, 50, 100 or 250.

The view settings are remembered.

### Download

Downloads all the lines (up to 200,000) as a **CSV** file or an **Excel** workbook (`.xlsx`): see
[Exporting](exporting.md#concordance).

## The wider context

Clicking a node or a document label opens a panel with the document's metadata and the text around
the hit (120 tokens on each side, with paragraph breaks); the hit is highlighted. **Wider context**
doubles the width. Hover over a word for its lemma and tag.

![The wider context of a hit](../../app/static/manual/img/context.webp)

## Cochran's sample size

**Sample › Cochran** sets the number of lines so that a proportion estimated on the sample (the
share of a sense, of a construction, of an evaluation among the hits) is within a margin of error
of its value among all the hits, with a given confidence ([Cochran 1977: ch. 4](references.md#cochran1977)).

| Option | Meaning |
|---|---|
| **Confidence** | $1 - \alpha$: 90%, 95% or 99% |
| **Margin of error ±** | $d$, in percentage points: ±5 means that an estimate of 40% stands for 35–45% |
| **Expected proportion** | $P$, the share you expect; 0.5, the most conservative value, when you do not know |
| **This corpus only** | ticked: the estimate is about the hits of this corpus (finite population correction) |
| **Design effect** | only when generalising beyond the corpus (see below) |

The size is

$$n_0 = \text{deff}\cdot\frac{z^2 P(1-P)}{d^2}, \qquad z = \Phi^{-1}(1 - \alpha/2)$$

and, with **This corpus only**, for the $N$ hits of the query (finite population correction)

$$n = \left\lceil \frac{n_0}{1 + (n_0 - 1)/N} \right\rceil$$

which follows from the variance of a proportion in a simple random sample without replacement,
$V(\hat p) = \frac{N-n}{N-1}\cdot\frac{P(1-P)}{n}$. For example, at 95% (z = 1.960), ±5 points and
P = 0.5: $n_0 = 384.1$, so 290 lines for 1,164 hits, and never more than 385 whatever the number of
hits. The menu shows $n$, $n_0$ and the margin actually reached with $n$ lines; the download's
first line and coding projects record every parameter.

**Points to keep in mind**

- The precision holds for **one proportion at a time**, under the normal approximation. It is not
  simultaneous for all the categories of a coding scheme
  ([Thompson 1987](references.md#thompson1987) gives sizes for that). The exact coverage,
  $P(|\hat p - P| \le d)$ under the hypergeometric distribution, was checked on a grid
  (N = 50–100,000; 90, 95, 99%; d = 2–10 points): with P = 0.5 planned, it is at most 1.9 points
  below the nominal level whatever the true P (N ≥ 200). It falls further below when $nP$ is small
  (−3.5 points for n = 13, P = 0.05) and when nearly every hit is sampled (−13.5 points for 47 of
  50 hits at 90%, ±3 points), because $\hat p$ then takes few values.
- **This corpus only** (default): the estimate is about the hits of this corpus. Drawing hits at
  random is then a valid design even though hits cluster in documents, and no design effect is
  needed.
- **Generalising beyond the corpus** (untick **This corpus only**): the texts are taken as a sample
  of a larger population of texts, and hits from one text are correlated. The finite population
  correction is dropped and a **design effect** $\text{deff} = 1 + (m-1)\rho$
  ([Kish 1965](references.md#kish1965)) multiplies $n_0$, with $m$ the mean number of sampled lines
  per text and $\rho$ the intra-text correlation of the category, both to be guessed beforehand.
  If the query has fewer hits than needed, every hit is taken and the menu says that the margin is
  not reached.
- **Maximum per document.** With a maximum, the lines are no longer a simple random sample of the
  hits: the precision is not guaranteed, and the sample proportion is biased for the share among
  the hits whenever that share differs between documents. Inclusion probabilities are unequal in
  both directions: a hit of a document with many hits is less likely to be drawn than a hit of a
  document with few, but a document with many hits is more likely to contribute a line. The sample
  is therefore not an equal-probability sample of documents either.
- "Representative" means only this: the estimate of a proportion is within $\pm d$ of its value
  among the hits with probability $1-\alpha$. It says nothing about whether the corpus represents a
  language or a genre.

## Limits and pitfalls

- A query finds strings and tags, not meanings: always read lines before counting, and use a
  [coding project](coding.md) to sort out senses and uses.
- Tags and lemmas are automatic and contain errors; a query on a tag inherits them.
- Hits of a variable-length query can overlap ([CQL](cql.md#how-matching-works)).
- The download is limited to 200,000 lines; use a sample or a subcorpus for larger results.
