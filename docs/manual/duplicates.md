# Duplicate documents

## What it does

**Duplicates** finds documents that are copies or near-copies of each other (a speech posted twice,
the same text with a different header, an excerpt of a longer text), groups them, and lets you
**exclude** documents from the corpus without deleting any file. Excluded documents are left out of
every search, count and statistic until you restore them.

## When to use it

Before any quantitative analysis of a corpus collected from the web or from archives. Duplicates
inflate frequencies, make words look clustered, and break the independence of documents that
text-level tests assume.

## Step by step

1. Open **Duplicates** (in the sidebar, under *Corpus*).
2. Set the options and click **Find duplicates**.
3. Check each group: **Open** shows the beginning of a document. The documents suggested for
   exclusion are ticked.
4. Click **Exclude checked documents**. The corpus reloads without them.
5. **Excluded documents** lists them with the reason recorded; **Restore** puts one back, **Restore
   all** puts every one back.

![The duplicates page](../../app/static/manual/img/duplicates.webp)

## Options

| Option | Meaning |
|---|---|
| **Sequence length** | $k$, the length of the word sequences compared: 4, 5 (default), 6 or 8 words |
| **Min. similarity** | pairs whose Jaccard index or containment reaches this value are listed: 0.3, 0.5 (default), 0.7, 0.9 |
| **Ignore sequences in more than … documents** | sequences that occur in more than this many documents (default 20) are ignored: formulas such as *God bless the United States of America* would otherwise link every speech |

## How documents are compared

Each document is reduced to the set $S$ of its distinct word sequences of length $k$ (*shingles*;
[Broder 1997](references.md#broder1997)), on lowercased word forms, punctuation left out, excluding
the sequences found in too many documents. For two documents $A$ and $B$ sharing at least 10 such
sequences:

$$J(A,B) = \frac{|S_A \cap S_B|}{|S_A \cup S_B|}, \qquad C(A,B) = \frac{|S_A \cap S_B|}{\min(|S_A|, |S_B|)}$$

- **Jaccard** $J$ close to 1: the two documents are the same text.
- **Containment** $C$ close to 1: the shorter document is contained in the longer one (an excerpt,
  or the same speech with extra material).
- **Exact**: the two documents have exactly the same sequence of words (compared through a hash of
  the whole sequence and its length).

Documents linked by such pairs form groups (connected components), each labelled:

| Group | Meaning |
|---|---|
| **Exact copies** | every pair is exact |
| **Near-identical** | the most similar pair has $J \ge 0.9$ |
| **Overlap** | the rest: the documents share a large part of their text |

In each group, the **kept** document is the longest one (on a tie, the one with the shortest file
name, so *speech.txt* rather than *speech-1.txt*) among those that are not excluded already. The other documents are ticked when they are exact
copies or near-identical to it ($J \ge 0.9$). Overlaps are never ticked: repeated material can be
legitimate (a stump speech delivered in several places is several speeches), so decide case by case.

## Exclusions

Excluding a document does not delete or move its file. The list of excluded documents and the
reasons are saved with the corpus (`excluded.json` in its folder) and survive restarts. While a
document is excluded, it is left out of every page, the whole corpus included; coding projects keep
the lines already sampled from it.

> [!NOTE]
> The demo corpus contains no duplicates. In a corpus built from a website, expect speeches
> published on two pages, transcripts with and without a header, and remarks that are a section of
> a longer address.

## Limits and pitfalls

- **Short documents** have few sequences; they are compared only when they share at least 10, so a
  very short excerpt may go unnoticed (exact copies are always found).
- **Lowering the similarity or the sequence length** finds more overlaps, many of them legitimate
  shared passages: read before excluding.
- **Raising "Ignore sequences in more than"** makes common formulas count, which links documents
  that merely share boilerplate.
