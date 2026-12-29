# Lexical diversity

## What it does

**Lexical diversity** measures how varied the vocabulary of each document is, with three indices
(TTR, Dugast's Über index and MATTR), and compares groups of documents with text-level tests. It
does not use the query bar: it works on all the documents of the (sub)corpus.

## When to use it

- To compare the lexical richness of authors, genres, periods or speakers.
- To check whether a group's texts are more repetitive (formulaic speeches, children's books).
- To find unusual documents (very low or very high diversity), for instance lists or tables that
  slipped into the corpus.

## Step by step

1. Open **Lexical diversity**.
2. Choose **Types**, **Tokens** and the **MATTR window**.
3. Optionally choose **Groups** (an attribute or subcorpora) and click **Go**.
4. Switch the box plot between **MATTR** and **Über**. The **Documents** table lists every
   document; click a header to sort.

![Lexical diversity by president](../../app/static/manual/img/lexical-diversity.webp)

## Options

| Option | Meaning |
|---|---|
| **Types** | what counts as the same type: word forms (lowercased; default), word forms (case-sensitive) or lemmas |
| **Tokens** | which tokens are counted: words (no punctuation; default), words without numbers, letter-only words, or all tokens. This setting is independent of the top bar |
| **MATTR window** | the window size $W$, in tokens of the chosen kind (default 500). Documents shorter than the window get no MATTR |
| **Groups** | none, a document attribute (up to 40 groups) or subcorpora |
| **Min. document size** | documents with fewer tokens (of the chosen kind) are left out entirely |
| **Units** | the unit of observation of the tests (see [Nested documents](metadata.md#nested-documents-and-the-unit-of-observation)) |

## Reading the results

**Group table.** For the whole selection (*All*) and each group: documents (and those long enough
for MATTR), tokens, types, TTR, Über index and MATTR of the group, and the median and spread of the
per-document values. The group values pool all the group's documents: TTR and Über on all its tokens
together; MATTR as the mean over all the windows of its documents.

**Box plot.** The per-document (or per-unit) MATTR or Über values of each group, with quartiles,
median, mean (◆), whiskers at 1.5 × IQR, and the pooled group value (▲).

**Tests.** With more than two groups, Kruskal–Wallis on the per-unit values; for up to 12 groups,
pairwise Mann–Whitney U with the rank-biserial $r$ and Bonferroni-corrected p
([Compare groups](compare-groups.md#text-level) gives the formulas). Above 12 groups (more than 66
pairs) a warning says that the pairs are not shown. Groups that share documents are not tested against each
other. When the groups are the values
of a date or number attribute, a figure gives Spearman's ρ between that value and MATTR.

**Documents table.** Each document's tokens, types, TTR, Über and MATTR, and its group.

In the demo corpus (words, lowercased forms, $W$ = 500), MATTR is 0.466 for Bush's 40 speeches and
0.481 for Obama's 43 (medians 0.477 and 0.485); Mann–Whitney p = .39, $r$ = −0.11: no evidence of a
difference. Two documents are shorter than 500 words and have no MATTR.

![MATTR per document by president](../../app/static/manual/img/lexical-diversity-plot.webp)

## Statistics

For a text of $N$ tokens and $V$ types:

$$\text{TTR} = \frac{V}{N}, \qquad U = \frac{(\log_{10} N)^2}{\log_{10} N - \log_{10} V}$$

$U$ is Dugast's Über index ([Dugast 1979](references.md#dugast1979), in the form given by
[Tweedie & Baayen 1998](references.md#tweedie1998)); it is undefined when $V = N$ (every token
different). Its value depends on the base of the logarithm: compare it only with values computed
with base 10.

MATTR, the moving-average type–token ratio ([Covington & McFall 2010](references.md#covington2010)),
is the mean TTR of every window of $W$ consecutive tokens of a document:

$$\text{MATTR} = \frac{1}{N - W + 1}\sum_{s=1}^{N-W+1}\frac{V_{s..s+W-1}}{W}$$

Windows never cross document boundaries. With units of observation larger than documents, a unit's
MATTR is the mean over all the windows of its documents, and its Über index the mean of its
documents' indices.

## Which index?

- **TTR** falls as texts get longer, because frequent words recur: compare it only between texts of
  similar length ([Tweedie & Baayen 1998](references.md#tweedie1998)).
- **Über** is less dependent on length than TTR, but not independent of it.
- **MATTR** is close to independent of text length once texts are longer than the window, and is
  the safest choice for texts of different lengths. Choose $W$ well below the length of the
  shortest texts you want to keep; 500 is a common choice for texts of a few thousand words, 100
  for short texts.

> [!NOTE]
> All three indices depend on the tokenisation and on what counts as a type: lowercasing, lemmas,
> numbers. Keep these settings constant when comparing with published figures.

## Limits and pitfalls

- **Documents shorter than the window** have no MATTR and are left out of the MATTR tests; the
  summary says how many.
- **Lexical diversity reflects topic and genre** as much as style: speeches on one topic repeat its
  vocabulary.
- **Names and numbers** add types: use *letter-only words* or *words (no numbers)* when they are
  not of interest.
