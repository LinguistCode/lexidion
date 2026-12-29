# Document metadata

Document attributes (author, date, genre, work…) define subcorpora, groups to compare and time
axes. The application makes no assumption about what your documents are or which attributes
describe them: it guesses what each attribute is, and you correct the guess on the **Corpus
info** page. This chapter also explains how to declare documents that are nested in larger units
(chapters in works, works in authors), which changes how the text-level tests count observations.

## Corpus info

**Corpus info** shows the size of the corpus in each counting unit (tokens, words, words without
numbers, letter-only words), the number of documents and sentences, the annotation, the date of
the build, and whether hyphenated words were kept whole. If you have several corpora, a table lists
them with a **Switch** button.

**Documents and tokens by attribute** shows one attribute at a time: click its name above the
table. For each value, the table gives the number of documents, the number of tokens and their
share of the corpus, with a bar. A long list shows its first 20 values (**Show all** lists the
others) and has a field to find a value. Then come the **Metadata** table (below) and, under
**Exports**, two cards that export the corpus for other tools and a lexical matrix for R or Python
(see [Exporting](exporting.md#the-corpus)).

![Corpus info](../../app/static/manual/img/corpus-info.webp)

## The metadata settings

In **Corpus info**, the **Metadata** table has one row per attribute:

![The metadata settings of the demo corpus](../../app/static/manual/img/metadata-editor.webp)

| Column | Meaning |
|---|---|
| **Attribute** | the attribute's name in the index |
| **Label** | the name shown everywhere in the application |
| **Type** | category, number, date or text (see below) |
| **Values** | number of distinct values |
| **Missing** | documents without a value, and documents whose value does not fit the type ("invalid") |
| **Prec.** | for a date, its precision: that of its least precise value (year, month, day) |
| **Group** | the default attribute for grouping documents (Frequency, Compare groups…) |
| **Time** | the default time axis of **Over time** |
| **Level** | the position of the attribute in the hierarchy of documents: 1 = outermost |

Click **Save metadata settings**. The settings are saved with the corpus (in its `schema.json`
file) and kept when the corpus is rebuilt.

### Types

| Type | Guessed when | Used for |
|---|---|---|
| **date** | every value is YYYY, YYYY-MM or YYYY-MM-DD (a valid calendar date, years 0001–9999) | time axis, date ranges in subcorpora; grouping when its precision is the year |
| **number** | every value is a number | numeric order, from/to ranges in subcorpora, time axis |
| **category** | at most 300 distinct values | groups, subcorpora, colour bands |
| **text** | more than 300 distinct values | shown only (titles, identifiers) |

The guess can be wrong: an identifier made of digits is guessed as a number, a year as a date.
Set the type yourself. A value that does not fit a type you set (for example `c. 1850` in a date
attribute) is counted as invalid, and the document is left out of the time analyses; the number of
documents left out is shown.

A date attribute whose documents are dated only by year cannot be divided into months or quarters:
the application refuses rather than silently leave out the documents that have only a year.

## Time periods

**Over time** and the coding analyses group documents into periods of a date or numeric attribute:

- **Dates** by year, quarter or month (quarters and months only when every document has a month),
  and years grouped in bins of 1 to 100 years.
- **Numbers** in bins of 1 to 100 units, or of less than 1 when the values have decimals. A bin such as
  `[0.2, 0.3)` contains 0.2 but not 0.3.

Bins start at multiples of their size: 10-year bins are 1850–1859, 1860–1869… An attribute can
have its own origin (`bin_origin` in `schema.json`): the demo corpus sets 2001, so that 4-year bins
are 2001–2004, 2005–2008 (terms of office).

The exact time of a document, used by the rank correlations of **Over time** and **Lexical
diversity**, is its year plus the fraction of the year elapsed: documents dated by year only are
placed at mid-year, those dated by month at mid-month.

## Nested documents and the unit of observation

### The problem

Text-level tests (Mann-Whitney U, Welch's t, Kruskal-Wallis, the bootstrap and permutation tests
of [Compare groups](compare-groups.md), Spearman's ρ in [Over time](over-time.md)) treat each
document as an independent observation. When documents are chapters, the chapters of one work
share its author, subject, style and narrative situation: they are correlated. A test that counts
them as independent underestimates the variance of the group means and rejects the null
hypothesis far too often. This is pseudo-replication
([Hurlbert 1984](references.md#hurlbert1984); in corpus linguistics see
[Gries 2015](references.md#gries2015)).

### Declaring the hierarchy

Give a **Level** to each attribute that contains documents, outermost first: for a corpus of
chapters with `author` and `work` attributes, author = 1, work = 2. Then, in **Compare groups**,
**Lexical diversity** and **Over time**, **Units › automatic** chooses as unit of observation the
outermost level that

1. is not the grouping attribute itself,
2. is nested in the groups (each of its units has all its documents in one group), and
3. has more units than there are groups.

If no level qualifies, documents are the units; if a level cuts across the groups (its units fall
in several groups), a note says so. You can also choose **documents** or any category attribute
under **Units**. A chosen attribute that crosses the groups is pooled within each group and
flagged, since the groups are then not independent samples.

### What changes

With a unit other than the document:

- **One value per unit.** A unit's relative frequency is the sum of its documents' hits divided by
  the sum of their sizes (the unit read as one text). For lexical diversity, a unit's MATTR is the
  mean number of types over all the windows of its documents divided by the window size, and its
  Über index is the mean of its documents' indices.
- **Tests on units.** Kruskal-Wallis, Mann-Whitney U, Welch's t and Spearman's ρ (a unit's time is
  the mean time of its documents) are computed on one value per unit.
- **Bootstrap.** Units are resampled with replacement within each group or period, each with all
  its documents. Resampling at the highest level only is the strategy recommended for hierarchical
  data by [Davison & Hinkley (1997: §3.8)](references.md#davison1997) and
  [Ren et al. (2010)](references.md#ren2010).
- **Permutation test.** Whole units are relabelled between the two groups.
- **Unchanged.** Token-level statistics (log-likelihood, Log Ratio), pooled group values,
  dispersion (DP, over documents) and the tables per document.

### How much it matters

A simulation of two groups with no true difference (each group made of *w* works of *c* chapters;
a work's rate drawn from a gamma distribution, its chapters' counts from a Poisson distribution;
4,000 runs per design, α = .05) gave these rejection rates:

| works × chapters per group | Mann-Whitney on chapters | Mann-Whitney on works | permutation on works | bootstrap on works |
|---|---|---|---|---|
| 6 × 8 | 0.448 | 0.041 | 0.050 | 0.104 |
| 12 × 8 | 0.450 | 0.047 | 0.049 | 0.083 |
| 24 × 4 | 0.270 | 0.045 | 0.047 | 0.066 |
| 20 × 1 (no nesting) | 0.055 | 0.055 | 0.045 | 0.067 |

Treating chapters as independent multiplies the false-positive rate by six to nine. With works as
units, Mann-Whitney and the permutation test keep the nominal 5%. The bootstrap test is liberal
with few units, even without nesting, which is why [Compare groups](compare-groups.md) warns when a
group has fewer than 20 units. The full simulation, with Welch's t, power and unequal dispersion,
is in the repository's `docs/metadata.md`.

### Limits

- Only nesting is handled, not crossed factors (for example author × decade, when the same authors
  write in several periods). Mixed-effects models
  ([Gries 2015](references.md#gries2015)) are the general solution; they are not implemented.
- Few units mean little power: three works per author give a Mann-Whitney test whose smallest
  possible two-sided p is 0.1.
- Coding projects still treat concordance lines as independent (see [Coding](coding.md)).

## Metadata from Sketch Engine files

In a vertical file, the attributes of `<doc>` become metadata. With **Structure that is the
document** set to another structure (for example `chapter` in
`<doc author="Hugo" title="Les Misérables"> <chapter n="1"> … </chapter> … </doc>`), each chapter is
a document and inherits the attributes of the structures that contain it under their own names;
when the chapter has an attribute of the same name (or the name is `id`, `file` or `filename`), the
inherited one is prefixed with the structure's name (`doc.title`). Tokens outside any chapter (a
title page) form documents of their own; the import reports how many.
