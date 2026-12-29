# Subcorpora

A subcorpus is a named set of documents of the corpus: the speeches of one president, the novels
published between 1850 and 1870, the chapters of a given author, or documents ticked one by one.
Subcorpora restrict searches and analyses, and serve as focus and reference in
[Keywords](keywords.md) and as groups in [Compare groups](compare-groups.md),
[Collocations › By group](collocations.md#by-group), [Lexical diversity](lexical-diversity.md),
[Correspondence analysis](correspondence-analysis.md), [Patterns](patterns.md),
[Similar words](similar-words.md) and [Lexicons](lexicons.md), and as bands in
[Over time](over-time.md).

A subcorpus is made of two kinds of definition, as in Sketch Engine:

- **Text types**: a rule on the documents' metadata (attribute values, number ranges, date
  ranges). The rule is kept, not the documents: it follows the corpus when it is rebuilt.
- **Documents**: a list of documents, ticked one by one or taken from a concordance. The list is
  kept as it is.

![The Subcorpora page: the saved subcorpora on the left, the editor on the right](../../app/static/manual/img/subcorpora.webp)

## Creating a subcorpus

Open **Subcorpora** in the sidebar, or click **+** next to the **Subcorpus** selector of the top
bar, or **Subcorpus** in the concordance toolbar ([below](#from-a-concordance)). The editor on the
right shows **New subcorpus**:

1. Type a **Name** (unique in the corpus, case ignored).
2. Choose **Text types** or **Documents** and make the selection (see the next sections).
3. Read its size under the selection: *Selection: 20 documents · 71,199 tokens · 32% of the
   corpus*. It is updated as you tick, and it is the size of what will be saved.
4. Click **Create subcorpus**. The message under the editor offers **Use it now**, which selects
   the new subcorpus in the top bar.

### By text types

There is one field per document attribute, according to its type (see
[Metadata](metadata.md#types)):

| Attribute | Selection |
|---|---|
| **category** | tick values; each value shows its number of documents. Above 12 values, a box filters the list, and **Tick shown** / **Untick shown** act on the values shown |
| **text** (more than 300 values: titles, identifiers) | type part of a value (case ignored) in the search box, then tick values among those that contain it (the 60 found in the most documents are listed); ticked values stay above the box |
| **number** | **from … to …**, both ends included, either end may be left empty |
| **date** | **from … to …** as YYYY, YYYY-MM or YYYY-MM-DD; for a date or number attribute with at most 300 values, **or tick values** also lists them |

Documents without a value appear as *(no value)* among the values of a category, where they can be
ticked. They are never inside a range.

**How the conditions combine.** A document belongs to the subcorpus when it matches every
attribute you set (*and*); the values ticked for one attribute are alternatives (*or*); attributes
left empty are ignored. With *President* = {Bush} and *Date* from 2001 to 2004-12, the subcorpus
holds Bush's speeches of 2001–2004. Ticked values and a range on the same attribute are two
conditions, so both apply.

**Date ranges.** A bound stands for a whole period: *from* is the first day of its period, *to*
the last day of its period. *From* 2001 *to* 2004-12 is 1 January 2001 to 31 December 2004. A
document is inside when the whole period of its own date is inside, which matters when dates have
different precisions:

| Range | 2001 | 2001-06 | 2001-06-30 |
|---|---|---|---|
| from 2001 to 2001 | in | in | in |
| from 2001-06 to 2001-06 | **out** (the year is not inside June) | in | in |
| from 2001-06-30 | **out** | **out** (June starts before the 30th) | in |

Years are compared in the proleptic Gregorian calendar; a value that is not a valid date (*c.
1850*, *n.d.*) is never inside a date range.

### By documents

![Documents ticked one by one](../../app/static/manual/img/subcorpora-documents.webp)

**Documents** lists every document of the corpus with up to two of its attributes and its number
of tokens:

- The search box keeps the documents whose file name or metadata contain every word typed (case
  ignored); **all documents / ticked / not ticked** narrows the list further.
- Tick documents one by one (a click anywhere on the row does it), or use **Tick all shown** and
  **Untick all shown**, which act on every document that the search and the menu keep, including
  those below **Show more**.
- **Tick the text-type selection** ticks the documents selected in the **Text types** tab: start
  from a rule, then add or remove documents by hand.

Documents excluded on the [Duplicates](duplicates.md) page are greyed out and cannot be ticked.

### From a concordance

In the [Concordance](concordance.md), **Subcorpus** (toolbar) opens the editor in **Documents**
with the documents that contain at least one line of the concordance ticked: those of the
subcorpus searched, after the filter and within the sample, if any. A note recalls the query.
Untick or add documents, give a name, and create the subcorpus.

Unlike Sketch Engine, which can also keep only the paragraphs or sentences of the hits, a
subcorpus is always made of whole documents.

**Note on circularity.** Documents chosen because they contain a word are not a neutral sample:
the frequency of that word, of its collocates and of the topics it goes with is higher in them by
construction. Such a subcorpus suits a closer reading of those documents; it does not show that the
word is *characteristic* of them, and the keywords of this subcorpus against the rest of the corpus
will usually rank the word itself high.

## Managing subcorpora

The table on the left lists the subcorpora with their definition, number of documents, tokens and
share of the corpus's tokens. The subcorpus selected in the top bar is marked *in use*; **Use**
selects another one.

- **Edit**: click a name. The editor shows the definition; change it and click **Save changes**,
  or **Save as a new subcorpus** to keep the original. Changing only the name renames the
  subcorpus without touching its definition.
- **Delete**: open the subcorpus and click **Delete**, after a confirmation. Only the definition is
  deleted, never documents of the corpus.
- **Clear** empties the editor for a new subcorpus.
- **One subcorpus per value.** **Create one subcorpus per value of** *attribute* creates, in one
  click, a subcorpus for each value (named *president: Bush*, *president: Obama*…), except names
  that already exist.

## Using a subcorpus

- **The top bar.** The **Subcorpus** selector applies to Concordance, Frequency, Collocations,
  Patterns, Compare groups, Over time, Lexical diversity, Lexicons and Similar words. The choice is
  remembered for each corpus.
- **The concordance form.** **Advanced › Text types › Search in** sets the same selector.
- **Keywords** has its own **Focus corpus** and **Reference corpus** selectors.
- **Groups.** In Compare groups, Collocations › By group and Lexical diversity, **Groups ›
  chosen subcorpora…** lets you tick the subcorpora to compare; in Patterns, Similar words and
  Lexicons, **Compare by › chosen subcorpora…** does the same. Documents in none of the ticked
  subcorpora are left out of the groups.
- **Bands.** In Over time, **Bands › chosen subcorpora…** colours each period by the ticked
  subcorpus that holds most of its documents (*(none)* when most are in none of them).

Every count and statistic on a subcorpus is computed on its documents only: relative frequencies
use the size of the subcorpus (in the counting unit chosen in the top bar), not that of the whole
corpus. The way a subcorpus was made does not matter: a rule and a list that select the same
documents give the same results in every tool. Results already computed on a subcorpus are
computed again after its definition changes.

## Points to know

- **After a rebuild** of the corpus, a text-type subcorpus follows the documents (a new document
  with a matching attribute joins it); a list keeps its documents, identified by their file names,
  and the table counts those that are *no longer in the corpus*. Where several documents share a
  file name (chapters of one vertical file), a document is identified by its file name and its
  rank among them.
- A selection with no document cannot be saved.
- Documents excluded on the [Duplicates](duplicates.md) page are left out of every subcorpus; the
  table and the size show how many of the selected documents this leaves out.
- **Subcorpora used as groups should not overlap.** A document in two subcorpora is counted in
  both groups, so the groups are no longer independent samples, which every test between groups
  assumes. The rule is the same everywhere: frequencies and effect sizes are always given, but no
  test is computed on samples that share documents.

  | Tool | Subcorpora that share documents |
  |---|---|
  | Patterns (*What follows a word*) | percentages per group, without the χ² test |
  | Collocations › By group | the collocates are shown side by side, but none is tested as *key for* a group (the group and the other groups pooled would share co-occurrences) |
  | Compare groups, Lexical diversity | the pairs that share documents are not tested, nor is Kruskal–Wallis; the other pairs are |
  | Keywords | the shared documents count in the focus only ([why](keywords.md#overlapping-subcorpora)) |
  | Correspondence analysis | run, since it is descriptive, but without the χ² of the table and with a warning ([details](correspondence-analysis.md#limits)) |
  | Shell nouns, Similar words, Lexicons | descriptive only: a shared document counts in each group, and the summary says how many there are |

- **Groups must not be defined by what is measured.** A subcorpus made from a concordance (the
  documents that contain the hits of a query) and then compared with the rest on the frequency of
  the same query, or of a correlated one, is a circular analysis: the groups differ by
  construction, and the test is significant whatever the language does (“double dipping”,
  [Kriegeskorte et al. 2009](references.md#kriegeskorte2009)). Such a subcorpus is fine for
  studying something else in those documents.
- **Hand-picked lists.** A subcorpus of documents ticked one by one is a valid group, but the
  tests then generalise only to the population those documents represent; they say nothing about
  documents that would have been picked on other grounds.
- Subcorpora are saved in `subcorpora.json` in the corpus's folder (see
  [Advanced](advanced.md)).
