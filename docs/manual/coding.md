# Coding

## What it does

**Coding** turns concordance lines into data. It draws a reproducible random sample of the hits of
a query, lets you (and other coders) assign each line to categories on dimensions you define (the
sense of the word, the type of agent, the evaluation…), and analyses the codes: proportions with
confidence intervals, estimates for all the hits, cross-tabulations with document attributes or
with another dimension, trends over time, and agreement between coders. A **reading project** codes
passages of whole documents instead, while reading them (see
[Reading projects](#reading-projects-coding-whole-documents)).

## When to use it

Whenever a question cannot be answered by a query alone: which sense of *freedom* is meant, whether
a *that* after a noun introduces a complement or a relative clause, whether a shell noun's content
is spelled out. The usual workflow is to search, sample, code, then estimate and compare.

## Step by step

### Creating a project

1. Run a search in the [Concordance](concordance.md). The project uses this query, subcorpus and
   filter. (On the Patterns page, **Code** creates a project from a pattern's lines.)
2. Open **Coding** and click **New project**.
3. Fill in:

| Field | Meaning |
|---|---|
| **Name** | the project's name |
| **Lines to sample** | the sample size (default 300; 0 = every hit). If the concordance sample was set with Cochran's formula, its size is proposed and the parameters are recorded with the project |
| **Seed** | the seed of the random order; leave empty for a random seed, which is recorded. The same query, seed and size always give the same lines |
| **Max. lines per document** | at most this many lines from one document (0 = no limit) |
| **First coder** | the name of the first coder (default *A*) |

4. Define the **coding scheme**: one card per dimension (**+ dimension**), one category per line.
   Each line receives at most one category per dimension. To reuse a dimension saved earlier,
   choose it under **Saved dimensions** and click **Add** (see below).
5. Click **Create**.

**Scheme & sample** later lets you rename the project, rename, add or remove categories and
dimensions (renaming keeps the codes; removing a category removes its codes), **enlarge the
sample** (the lines already drawn stay, and new ones come from the same seeded order) and
**change the query** (below). The sample is the first $n$ hits of a seeded random permutation, the
same order as the concordance's random sample (see [Sample](concordance.md#sample)).

### Saved dimensions

**Save** on a dimension's card keeps the dimension and its categories for later, in the data
folder of the app, so that it can be added to any project, on any corpus, without typing it again:
choose it under **Saved dimensions**, below the cards, and click **Add** (it takes the place of an
empty card). Saving a dimension under a name already saved replaces it. **Delete saved** removes it
from the saved dimensions; projects that use it keep it.

### Changing the query

To code the lines of another query (to leave out false positives, add forms that were missed, or
search another subcorpus), run the new query in the [Concordance](concordance.md), with its
subcorpus and filter, then open **Scheme & sample** and click **Use the current Concordance
search**. Before anything changes, the app counts the lines that **stay** with their codes, the
lines that **leave** (and how many of them were coded) and the **new lines** drawn; **Lines in the
sample** sets the size of the new sample. **Save** applies the change; **Keep the current query**
cancels it.

The new sample is still a simple random sample of the new query's hits, drawn so as to keep as many
of the lines already drawn as that allows. The hits of the new query that were also hits of the old
one keep their place in the old random order (the order of a uniformly random permutation
restricted to a subset is a uniformly random order of that subset); the new hits are put in a
random order and interleaved with them at random places; both draws are seeded with the project's
seed and the number of the change. Every order of the new hits is then equally likely, so the first
$n$ hits are a simple random sample of them. In particular, when the new query only narrows the old
one, every line of the old sample that is still a hit stays, and new lines fill the sample up to
its size. This holds provided the new query is chosen for linguistic reasons, not to keep or drop
particular lines of the sample. The earlier queries are listed in the exports and on the project's
line (**query changed once**: hover it).

### Removing lines from the sample

**✕** next to a line's number (or the key **X**) removes the line from the sample, for instance a
false positive that the query cannot exclude; **Show** › *removed from the sample* lists the removed
lines, and **↺** (or **X**) puts one back. A removed line keeps its codes, but every count, progress
bar and analysis leaves it out. Since the hits of the query also include lines like the removed
ones, the Overview then gives no estimate for all the hits (see [Overview](#overview)); changing the
query to exclude them is the better choice when a query can.

### Coding

![Coding the lines of freedom (codes entered for illustration)](../../app/static/manual/img/coding.webp)

Each line shows its context, its document, and one cell per dimension with the category chosen
(*choose* when none is). Click a cell to open the list of its categories, then click one; or use
the keyboard:

| Key | Action |
|---|---|
| ↑ ↓ | previous / next line |
| ← → or Tab | previous / next dimension |
| 1–9 | choose the category with that number |
| Space | open the list of categories of the current cell (↑ ↓ to move, Enter to choose, Esc to close) |
| 0 | clear the code |
| N | add or edit a note on the line |
| X | remove the line from the sample, or put it back |
| Enter | open the wider context |

**Context** sets the number of tokens on each side of the node (5 to 40). As in the
[Concordance](concordance.md#reading-the-results), the columns can be resized by dragging the edge
of their header, and long contexts wrap over several lines with the node on the line where the
left context ends. **Shade alternate lines** puts a light background on every other line (the same
setting as in the Concordance's View menu). **Line details** chooses what is shown about the source
of each line (document number, file name, position in the document, metadata) and whether above
the line or in the first column: the same settings as in the Concordance's
[View](concordance.md#view) menu.

With **Next line when done** checked, the cursor moves on once every dimension of a line is coded.
**Show** filters the lines: all, not fully coded, fully coded, with a note, removed from the
sample, a given category, or (with several coders) the disagreements with another coder, whose
choice is then shown under each cell. The list is made when the filter is chosen: a line that you
code stays in its place until you choose the filter again, so that the pages do not shift while you
work. **Order** shows the lines in the order
of the sample (random) or of the corpus. The bar on the right shows progress.

Every code, note and removed line is saved at once, in the background: you can go on typing without
waiting. A note is saved with Enter or by clicking elsewhere (Esc cancels it). If something could
not be saved, a message names the line and the page takes the change back.

### Several coders

Click **+ coder** to add a coder; the menu **Coder** chooses who is coding. Each coder's codes are
kept separately. To code on another computer, export the project with **Project** (a `.json` file),
send it, and have the second coder **Import** it, code, and export it again; importing it back merges
that coder's codes into the original project (same project and lines; the sample may have been
enlarged in one of the two copies). When a coder has different codes in the project and in the file
(for instance because both of you kept the default name *A*), the app asks what to do with those of
the file: give another name to keep both, keep the name to replace the codes of the project, or leave
the name empty to leave them out. If one copy only has more codes than the other, the fuller one is
kept without a question.

## Analyses

Open the **Analyse** tab, choose an **Analysis** and click **Go**.

### Overview

For each dimension: the number of lines and the percentage in each category, with a 95% Wilson
interval ([Wilson 1927](references.md#wilson1927)):

$$\frac{\hat p + \frac{z^2}{2n} \pm z\sqrt{\frac{\hat p(1-\hat p)}{n} + \frac{z^2}{4n^2}}}{1 + \frac{z^2}{n}}, \qquad z = 1.96$$

where $n$ is the number of lines coded on that dimension. When the sample is a simple random sample
of the hits (no maximum per document, not every hit), the last column estimates the number of
hits in each category among all $H$ hits of the query: $\hat p H$, with the interval $[L H, U H]$
from the Wilson bounds. No finite-population correction is applied, so these intervals are
slightly conservative when the sample is a large share of the hits. When every hit is in the sample
and coded on the dimension, the counts are exact and no estimate is shown; with a maximum per document, the sample is not a simple
random sample of the hits and no estimate is given. When lines were removed from the sample by hand,
the counts and percentages describe the lines kept, and no estimate for all the hits is given
either: the hits also contain lines like the removed ones, in an unknown number.

These figures assume that the coded lines are themselves a random part of the sample. This holds when
the lines are coded in the order of the sample, even if you stop before the end: the first $m$ lines
of a random order are a simple random sample. It does not hold when coding stops midway in corpus
order, or when hard lines are passed over. The Overview warns when lines without a code come before the
last coded line in the order of the sample.

### Category × document attribute, Category × category

![Cross-tabulation of the codes by president (codes entered for illustration)](../../app/static/manual/img/coding-analyse.webp)

A contingency table of the categories of one dimension against a document attribute (president,
genre…) or against another dimension (same coder, same lines). Each cell shows the number of lines
and the row percentage; green and red cells have an adjusted residual beyond ±1.96; the tooltip gives
the residual, the expected count and the Wilson interval of the row percentage. A stacked bar chart
shows the row percentages. The **Docs** column gives the number of documents behind the lines of
each row.

Figures above the table: Pearson's χ² test of independence with its p, a **Monte Carlo p** from 10,000 random
permutations of the codes (seed 12345; $p = (b+1)/(B+1)$; [Hope 1968](references.md#hope1968)),
**Cramér's V**, and for 2×2 tables **Fisher's exact test** with the odds ratio
([Agresti 2013](references.md#agresti2013)). The formulas are those of the
[pattern test](patterns.md#the-test-across-groups). A warning recommends the Monte Carlo p when
cells expect fewer than 5 lines.

### Over time

The categories of a dimension across periods of a date or number attribute (**Bins of** 1 to 100
years or units, or less than 1 for numbers with decimals), with the same table and tests, and for each category the Cochran–Armitage test for
a linear trend in its proportion ([Cochran 1954](references.md#cochran1954);
[Armitage 1955](references.md#armitage1955)), Bonferroni-corrected over the categories. With $k_t$
lines of the category among $n_t$ lines in period $t$ of score $s_t$ (its start), $N = \sum n_t$ and
$\bar p = \sum k_t / N$:

$$z = \frac{\sum_t s_t (k_t - n_t \bar p)}{\sqrt{\bar p(1-\bar p)\left[\sum_t n_t s_t^2 - \left(\sum_t n_t s_t\right)^2 / N\right]}}$$

A positive $z$ means a rising proportion. At least three periods are needed.

### Agreement between coders

For each dimension, over the lines coded by both coders: the observed agreement, Cohen's κ
([Cohen 1960](references.md#cohen1960)) and Krippendorff's α for nominal data
([Krippendorff 2004](references.md#krippendorff2004)), with 95% bootstrap intervals (1,000
resamples of the lines, seed 12345; with at least 10 lines), and the confusion matrix. With $p_o$
the observed and $p_e$ the chance agreement (from the two coders' marginal distributions):

$$\kappa = \frac{p_o - p_e}{1 - p_e}, \qquad \alpha = 1 - (n - 1)\frac{\sum_{c \ne k} o_{ck}}{\sum_{c \ne k} n_c n_k}$$

where, for α, $o_{ck}$ counts the pairs of values (c, k) given to the same line (each line contributes
both orders), and $n_c$ is the number of values c among all $n$ values (two per line). A common
reading treats values above about .80 as reliable and .67–.80 as allowing tentative conclusions
([Artstein & Poesio 2008](references.md#artstein2008)). **Review the disagreements** opens the lines
on which the coders differ.

## Reading projects: coding whole documents

A **reading project** codes passages of whole documents instead of concordance lines: you read
each document and code any run of consecutive words, from one word to several paragraphs. Choose
**New project › Whole documents**, then the documents: all the documents of the corpus or of a
subcorpus (for instance documents ticked one by one on the [Subcorpora](subcorpora.md) page), in
corpus order, or a random sample of *n* of them (drawn without replacement with a recorded seed, and
read in the order drawn). The dimensions and categories are defined as for concordance lines, and a
passage gets at most one category per dimension, on as many dimensions as the project has.

### Reading and coding

The page shows the list of documents (✓ once marked as read), the text, and a panel with the
passage being coded and the list of the passages of the document.

| To select | Do |
|---|---|
| any words | drag over them, or click the first word and <kbd>Shift</kbd>+click the last |
| a sentence / a paragraph | double-click / triple-click a word |
| a long passage | click its first word and press <kbd>[</kbd>, scroll, click its last word and press <kbd>]</kbd> |
| one sentence more or less | <kbd>Shift</kbd>+<kbd>↓</kbd> / <kbd>Shift</kbd>+<kbd>↑</kbd> |

A selection is coded with a category button or the keys <kbd>1</kbd>–<kbd>9</kbd> (the dimension in
the frame; <kbd>Tab</kbd> or <kbd>←</kbd> <kbd>→</kbd> moves to the next one). **Keep as passage**
saves it with no category yet. Clicking a coded word, a bar in the margin or an item of the list
opens its passage: its categories can then be changed (clicking the chosen category again, or
<kbd>0</kbd>, removes it), a note added (<kbd>N</kbd>), or the passage deleted (<kbd>Del</kbd>).
<kbd>Alt</kbd>+<kbd>↑</kbd> <kbd>↓</kbd> moves to the previous or next document. Every change is
saved at once; clicks made while the previous change is being saved are applied in turn, to the
same passage.

**Find a document**, above the list, keeps the documents whose file name or metadata contain every
word typed (case and accents ignored); <kbd>Enter</kbd> opens the first one, <kbd>Esc</kbd> shows
the whole list again.

**Passages may overlap**, also within one coder and one category: a long passage can contain
shorter ones. Coded words are underlined, and the margin shows one bar per passage, in as many
columns as there are passages over the same lines; the bar has the colour of its category on the
first dimension coded (hatched: no category yet).

**Highlights** (<kbd>H</kbd>, or a colour in the panel) mark a passage to come back to, in one of five
colours, with an optional note. They carry no category and never enter the analyses. **Code this
passage** turns a highlight into a passage.

**Read** (next to the title) marks the document as read by the current coder.

![A reading project: overlapping passages in the margin, a highlight, and the passage being coded on two dimensions (codes entered for illustration)](../../app/static/manual/img/coding-reading.webp)

### Analyses of a reading project

The analyses count the documents the coder has marked as read, or every document of the project as
long as none is marked (the page says which). Passages are chosen by the reader, not drawn at
random from a population of passages: the figures describe the documents read, so **no confidence
interval and no estimate for other documents** is given. (When the documents themselves are a
random sample, the per-document rates below are a random sample of documents.)

- **Overview**: for each category, the number of passages, their share of all passages, the rate per
  1,000 words of the documents counted (words = tokens without punctuation), the number of
  documents with at least one, the tokens covered and their share of the text. Tokens covered by
  several passages of the category are counted once.
- **Category × document attribute**: for each group of documents (e.g. per speaker), the pooled rate
  per 1,000 words, and the mean and median of the documents' rates. Each document is one
  observation, its rate being its passages of the category per 1,000 words; the groups are compared
  with a Kruskal–Wallis test on these rates ([Kruskal & Wallis 1952](references.md#kruskal1952)),
  one test per category, with a Bonferroni correction over the categories of the dimension
  ($p_{adj} = \min(1, Kp)$ for $K$ categories), and the effect size
  $\varepsilon^2 = H/(n - 1)$ ([Tomczak & Tomczak 2014](references.md#tomczak2014)). The pooled
  rate is not tested: it gives long documents more weight.
- **Agreement between coders**: over the documents both coders marked as read, for each category,
  every token is *in* (inside at least one passage of the category) or *out* for each coder.
  Krippendorff's α for nominal data ([Krippendorff 2004](references.md#krippendorff2004)), the
  formula above with two values, is computed on these binary decisions, with the tokens marked by
  each coder, by both, the Jaccard index (tokens marked by both / tokens marked by either) and the
  share of tokens with the same decision. Adjacent tokens are not independent, so no interval is
  given. This **token-level α** measures agreement on where a category applies; it is not the
  unitizing α of [Krippendorff (1995)](references.md#krippendorff1995), which compares the
  boundaries of segments and does not allow one coder's segments to overlap.

### Reading passages in a concordance-line project

A concordance-line project of the same corpus shows, under the right context of a line, the
passages of reading projects that contain the whole hit, e.g. *In a passage: Stance: fear (Speeches,
coder A)* (all the passage's categories, the project and the coder; the note in the tooltip). The
line's own codes are not changed. With **Suggest from reading projects** on, each dimension of the
line also proposes the category of such a passage when the reading project has a dimension of the
same name with a category of the same name (case ignored); a click on the proposal codes the line,
one line at a time. Proposals are a reading aid: the decision on each line stays the coder's.

## Exporting

- **CSV**: one row per line, with the line number, the file, the document's attributes, the
  position, the left context, the node, the right context, and for each coder one column per
  dimension and a note column (see [Exporting](exporting.md#coding-projects)). The earlier queries
  of the project and the lines removed by hand are recorded too.
- **Excel**: the same rows in an Excel workbook, with a second sheet recording the query, the
  sample and the coding scheme.
- **Project**: the whole project as JSON (query, seed, sample, scheme, every coder's codes), to back
  it up, archive it with a publication, or send it to a second coder.

A reading project's CSV and Excel exports have one row per passage or highlight and coder: the
type, the file and the document's attributes, the start and end of the passage (token positions
within the document, counted from 0; the end is exclusive), the number of tokens, the text, one column per dimension, the colour of a highlight, the
note, and whether the coder marked the document as read.

Projects are saved automatically, in the corpus's folder (`coding/`).

## Limits and pitfalls

- **Lines from the same document are not independent.** When a few documents supply many lines, the
  intervals are too narrow and the p-values too small. Look at the **Docs** column, and use **Max.
  lines per document** to limit the weight of a document (at the cost of the estimates for all
  hits).
- **A project is tied to its index.** If the corpus is rebuilt differently, the positions of the
  lines may no longer hold the same words; the page then warns how many lines no longer match.
- **κ is sensitive to the distribution of categories**: with one very frequent category, κ can be
  low despite high agreement. Report the observed agreement and the confusion matrix with it.
- **Category × category tables cross two decisions of the same coder** on the same lines: an
  association there may come from the coder's reading as much as from the data.
- **A reading project's analyses describe what was read**: a passage's boundaries are the reader's
  decision, so two coders rarely mark the same words; compare them with the token-level agreement,
  and define in the coding guide where a passage starts and ends (sentence, clause, paragraph).
