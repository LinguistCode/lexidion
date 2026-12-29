# Correspondence analysis

## What it does

**Correspondence analysis** (CA; in French *analyse factorielle des correspondances*, AFC) draws a
map of a lexical table: the items of the corpus (lemmas, word forms, tags or semantic tags) in
rows, and parts of the corpus (the values of a document attribute, each document, or chosen
subcorpora) in columns. Columns whose vocabulary is distributed alike are close on the map; items
are placed according to the columns in which they are over-represented. The map is read with
numerical aids (eigenvalues, contributions, squared cosines) that say which points make each axis
and which points the map represents well
([Benzécri 1973](references.md#benzecri1973); [Lebart, Piron & Morineau 2006](references.md#lebart2006);
[Greenacre 2017](references.md#greenacre2017)).

The page also groups the columns (or the rows) by **hierarchical clustering** (in French
*classification ascendante hiérarchique*, CAH) with Ward's method on the factor coordinates, and
draws the dendrogram.

## When to use it

Use it to explore how three or more parts of a corpus differ in their vocabulary at once: several
speakers, genres or periods. [Keywords](keywords.md) and [Compare groups](compare-groups.md)
compare two groups, or one query across groups; CA summarises all the contrasts of a whole table in
a few dimensions. It is descriptive: it shows structure, it does not test it.

## Step by step

1. Open **Correspondence analysis** (under *Compare*). The analysis runs with the default
   settings: lemmas × the values of the corpus's default grouping attribute (or of the first
   attribute with at least three values).
2. Choose **Rows**, **Count**, **Columns** and the row filters, and click **Go**.
3. To project parts or items without letting them shape the axes, tick **supplementary columns**
   or type **supplementary rows**, and click **Go** again.
4. Change the axes and the kind of map under **Factor map**: this needs no new computation.

![Correspondence analysis of the demo corpus: lemmas × years](../../app/static/manual/img/correspondence-analysis.webp)

## Options

| Option | Meaning |
|---|---|
| **Rows** | lemmas (default), word forms (lowercased or case-sensitive), POS, tags, or semantic tags (USAS) when the corpus has them |
| **Count** | which tokens are counted (default: words, without punctuation); other tokens are left out of the table |
| **Columns** | the values of a document attribute (documents without a value form *(none)*), **each document** (at most 500), or **chosen subcorpora** (tick at least two). Top bar: the **Subcorpus** restricts the documents |
| **Min. frequency** | an item is a row only if its frequency in the active columns is at least this (default 10) |
| **Max. rows** | at most this many rows: the most frequent items that pass the filters (default 200, at most 5,000). Ties are broken alphabetically |
| **Item filter** | a regular expression that the whole item must match (e.g. `[a-z]+` keeps lowercase words) |
| **Supplementary rows** | items, separated by commas, projected on the map after the analysis (they do not need to pass the frequency filters) |
| **Supplementary columns** | parts ticked in the box under the options: projected, not analysed. Shown when the columns have at least three values, *(none)* included |
| **Clustering** | Ward's clustering of the columns (default), of the rows, or none |
| **Clusters** | the number of clusters; empty = the suggested number (see [Clustering](#clustering)) |
| **Clustering axes** | the factor axes on which the points are clustered: all (default), or the first 2, 3, 5 or 10 |

## Reading the results

**Figures.** The total inertia $\phi^2 = \chi^2/n$ measures how far the column profiles are, on
average, from the average profile: 0 means that every column has the same distribution of the
rows. The χ² of the table is given as a descriptive figure only, without a p-value: its test
assumes independent observations, which the tokens of a text are not
([Kilgarriff 2005](references.md#kilgarriff2005)). *Rows* gives how many items passed the filters
and how many of them were kept. Warnings appear when active columns share documents (overlapping
subcorpora; the χ² is then not given), when a column contains none
of the rows (it is left out), and when a supplementary item is not in the corpus.

**Eigenvalues.** Each axis summarises a share of the total inertia (its eigenvalue, or principal
inertia, divided by the total). The bar chart shows how quickly these shares fall: the first two
axes of the demo corpus (lemmas × years, defaults) show 29.0% and 16.1% of the inertia, 45.1%
together. The percentages of a lexical table are typically low, because hundreds of rows spread the
inertia over many dimensions: a low percentage does not mean that the first axes show no structure.

**Factor map.** Squares are columns, dots are rows; hollow marks are supplementary points. Both
axes have the same scale, as distances on the map require. By default only the rows whose
contribution exceeds the average (100 / number of rows) on one of the two axes are drawn
(**Rows shown**); labels that would overlap are left out, and every point shows its values when
hovered.

> [!WARNING]
> On the default **symmetric map**, rows and columns are both in principal coordinates. The
> distances between columns, and between rows, approximate their χ² distances, but **the distance
> between a row and a column has no direct meaning**. Read a row's position by its direction from
> the origin compared with the columns' directions: an item far from the origin in the direction of
> a group of columns is over-represented in them ([Greenacre 2017](references.md#greenacre2017):
> chs. 8–9). The **asymmetric maps** (rows principal and columns standard, or the reverse) give
> row–column relations an exact meaning: a point in principal coordinates is at the weighted
> average of the other side's points in standard coordinates, weighted by its profile; the
> standard coordinates are often far from the origin, which makes the principal ones look crowded
> ([Greenacre 2017](references.md#greenacre2017): chs. 9, 13).

**Tables.** For every active and supplementary column and row, the tables give:

| Column | Meaning |
|---|---|
| Frequency | the total of the point in the active table |
| Mass | its share of the table's total |
| Inertia % | its share of the total inertia: mass × squared χ² distance to the average profile |
| Coord | its principal coordinate on the axis |
| Ctr % | its contribution to the axis (sums to 100 over the active rows, and over the active columns); bold when above the average. Supplementary points have none |
| cos² | the squared cosine of the angle between the point and the axis: the share of the point's inertia that the axis shows |
| Quality | the sum of the cos² of the two axes of the map: below about 0.5, the point is badly represented and its position on the map must not be interpreted |
| Cluster | the cluster of the point, with its colour on the map and the dendrogram |

To interpret an axis, start from the points with the largest contributions on it, then check the
quality of every point you comment on ([Greenacre 2017](references.md#greenacre2017): ch. 11). On
the demo corpus, axis 1 is made mostly by 2005 (34% of the columns' contribution), 2014 and 2012
on the opposite side; among the rows, *freedom*, *must*, *free*, *Iraq* and *democracy* lie
towards 2005. The 2017 column (3 speeches) has a quality of 0.10 on this map: its position says
little.

![Ward clustering of the years](../../app/static/manual/img/correspondence-clustering.webp)

## Clustering

The clustering groups the columns (or the rows) whose profiles are close. It uses **Ward's
method** ([Ward 1963](references.md#ward1963)) on the principal coordinates, each point weighted by
its mass. Merging two clusters $a$ and $b$, of masses $w_a$, $w_b$ and centroids $g_a$, $g_b$,
increases the within-cluster inertia by

$$\Delta(a, b) = \frac{w_a w_b}{w_a + w_b}\,\lVert g_a - g_b\rVert^2$$

and each step merges the two clusters with the smallest increase (updated with the formula of
[Lance & Williams 1967](references.md#lance1967)). The height of a merge on the dendrogram is
this increase; the heights sum to the inertia of the clustered points. With **all** the axes, the
distance between two points is the χ² distance between their profiles and the heights sum to the
total inertia. Clustering on the first axes only leaves out the variation of the last axes, often
regarded as noise ([Husson, Josse & Pagès 2010](references.md#husson2010)).

Up to 5,000 points can be clustered (the maximum of **Max. rows**). Above 1,000, the drawing shows only the
top of the tree: its leaves are groups of rows, with their number and most frequent items, and the table
of the rows and the CSV give the cluster of each row. The computation keeps the nearest neighbour of each point to
avoid searching all the distances at each merge ([Müllner 2011](references.md#mullner2011)); it is exact.

The dashed line cuts the tree into the chosen number of clusters $k$; the figure **Clusters of the rows** gives the share of
the inertia that lies between the clusters, $1 - W(k)/W(1)$, where $W(k)$ is the within-cluster
inertia with $k$ clusters. The **suggested number** is the one of FactoMineR's HCPC
([Husson, Josse & Pagès 2010](references.md#husson2010)): the $k$ between 3 and
$\min(10, n/2)$ ($n$ points, halves rounded to even) that minimises $W(k)/W(k-1)$, i.e. after which
one more cluster gains comparatively little; 2 when $n < 6$. Unlike HCPC, the partition is not
consolidated by k-means. On the demo corpus the years fall into three clusters: 2001–2004 and
2006–2008; 2005 alone; 2009–2017 (35.1% of the inertia between the clusters).

## Statistics

Let $N$ be the $I \times J$ table of counts, $n$ its total, $P = N/n$, $r_i$ and $c_j$ the row and
column masses (sums of $P$). CA is the singular value decomposition of the matrix of standardised
residuals ([Greenacre 2017](references.md#greenacre2017): appendix A):

$$S = D_r^{-1/2}\,(P - r c^{\top})\,D_c^{-1/2} = U D_\sigma V^{\top}, \qquad s_{ij} = \frac{p_{ij} - r_i c_j}{\sqrt{r_i c_j}}$$

The eigenvalues (principal inertias) are $\lambda_k = \sigma_k^2$; their sum is the total inertia
$\sum_{ij} s_{ij}^2 = \chi^2/n$. There are at most $\min(I, J) - 1$ axes. The standard
coordinates are $A = D_r^{-1/2} U$ (rows) and $B = D_c^{-1/2} V$ (columns), the principal
coordinates $F = A D_\sigma$ and $G = B D_\sigma$. For row $i$ and axis $k$:

$$d_i^2 = \sum_j \frac{(p_{ij}/r_i - c_j)^2}{c_j}, \qquad \text{ctr}_{ik} = \frac{r_i f_{ik}^2}{\lambda_k}, \qquad \cos^2_{ik} = \frac{f_{ik}^2}{d_i^2}$$

and the same for the columns. A supplementary row of counts $h$ on the active columns is placed by
the transition formula $f = (h / \textstyle\sum_j h_j)\,B$
([Greenacre 2017](references.md#greenacre2017): chs. 12, 14), and a supplementary column
likewise, with the rows' standard coordinates $A$ in place of $B$. The signs of the axes are arbitrary; Lexidion Lab orients each axis so that the column that
contributes most to it is on the positive side.

**Validation.** The test suite compares every figure with FactoMineR 2.9
([Lê, Josse & Husson 2008](references.md#le2008)) and the ca package 0.71
([Nenadić & Greenacre 2007](references.md#nenadic2007)) on two published tables, the *smoke* table
of [Greenacre (1984)](references.md#greenacre1984) and the *children* table of
[Lebart, Morineau & Warwick (1984)](references.md#lebart1984) with its supplementary rows and
columns: eigenvalues, coordinates, contributions, squared cosines, inertias, supplementary points,
and the Ward hierarchy, partition and suggested number of clusters of HCPC agree to $10^{-10}$
(tests/test_ca.py; the R script that computed the reference values is tests/fixtures/ca_reference.R).

## Limits

- **Rare items.** An item's χ² distance grows as its frequency falls, so rare items have extreme
  profiles and can make an axis by themselves. Keep the frequency threshold high enough, and check
  whether an axis is due to a handful of rows.
- **Function words.** With lemmas or word forms, the most frequent items are function words; they
  often make the first axes (on the demo corpus, *the*, *that* and *of*), reflecting register and
  genre more than topic. Use **Count** or **Item filter**, or POS tags as rows, depending on the
  question.
- **Documents as columns.** Short documents have unstable profiles and large χ² distances. Group
  them by an attribute when you can.
- **Overlapping subcorpora** are allowed, because CA describes any table of non-negative counts. Placing
  side by side the columns of several partitions of the same texts (periods, then genres) is even an established
  use, that of *stacked tables* ([Greenacre 2017](references.md#greenacre2017): ch. 17). But the shared
  documents weigh in each of their columns and pull them together, $n$ counts their tokens several times, and
  the table is no longer a contingency table: its χ² is not given. If one subcorpus contains
  others (*2001–2008* and *2001*), make it a **supplementary column**: it is then placed on the map
  without shaping the axes, at the weighted average of the columns it contains.
- CA describes the table; it does not say whether a difference would recur in another sample.
  Test specific contrasts with [Keywords](keywords.md) or [Compare groups](compare-groups.md).

## Exporting

**CSV** saves `correspondence_analysis.csv`: the settings, the eigenvalues, then every active and
supplementary column and row with its frequency, mass, inertia, and its coordinates, contributions
(%) and squared cosines on the first 10 axes, and its cluster. See also
[Exporting](exporting.md#tables). The table itself, with every item if you wish, can be exported for
R or Python from **Corpus info › Export a lexical matrix** (see
[Exporting › Lexical matrices](exporting.md#lexical-matrices)).
