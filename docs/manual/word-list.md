# Word list

## What it does

**Word list** lists every item of the corpus or of a subcorpus (word forms, lemmas, tags or POS),
or every sequence of 2 to 6 items (*n-grams*), with its frequency, its relative frequency, its
range, its dispersion (DP) and its average reduced frequency (ARF). N-grams can also be counted
with gaps (*skip-grams*). Unlike [Frequency](frequency.md), it needs no query: it describes the
whole vocabulary at once.

The same n-grams can be compared between two corpora on the [Keywords](keywords.md#key-n-grams)
page (*key n-grams*).

## When to use it

- To get to know a corpus: its most frequent words, lemmas or tags, and how evenly they are spread
  over the documents.
- To find lexical bundles and other recurrent sequences (*I want to*, *the united states*,
  *make sure that*) ([Biber et al. 1999: ch. 13](references.md#biber1999)), with a minimum range
  so that one speaker's habit does not count as a bundle.
- To find sequences with variable slots (*make … that*, *the … of the*) with skip-grams
  ([Guthrie et al. 2006](references.md#guthrie2006)).
- To export a frequency list (**CSV**), for example as a reference list for the keywords of
  another corpus.

## Step by step

1. Choose the **Subcorpus** in the top bar (the whole corpus by default).
2. Open **Word list**. The list of word forms is computed when the page opens.
3. Choose the **Items**, the **N-gram size** and, for n-grams, the **Skipped tokens**, then the
   filters, and click **Go**.
4. Page through the list with the buttons below the table; **CSV** downloads the whole list (all
   pages). **P** opens the concordance of an item or n-gram in the subcorpus.

![Word list of the demo corpus](../../app/static/manual/img/word-list.webp)

## Options

| Option | Values |
|---|---|
| **Items** | word forms (lowercased; default), word forms (case-sensitive), lemmas, tags, POS |
| **N-gram size** | 1 = single items (default); 2 to 6 = sequences of that many items |
| **Skipped tokens** | n-grams only: 0 = contiguous (default); up to 1, 2 or 3 tokens may separate the items of an n-gram, in total (see [Skip-grams](#skip-grams)) |
| **within sentence** | n-grams only: an n-gram may not cross a sentence boundary (on by default). N-grams never cross a document boundary |
| **Count** | which tokens are listed and counted in the size $N$: all tokens, words (no punctuation; default), words without numbers, letters only. A token outside this choice is not listed, and an n-gram cannot contain it or skip over it. This setting is independent of the top bar |
| **Min. frequency** | items or n-grams less frequent are not listed (default 1; at least 2 for n-grams: a 1 becomes 2, and 1 again when you return to single items) |
| **Min. range** | items or n-grams found in fewer documents are not listed (default 1) |
| **Sort by** | frequency (default), range, DP (most even first), Juilland's D (most even first), ARF, or item (alphabetical). Ties are sorted by frequency, then alphabetically |
| **Item filter** | a regular expression that the whole item must match; for an n-gram, the items separated by one space: `of .*` lists the n-grams that start with *of*, `.* fear .*` those with *fear* neither first nor last |

The table shows 100 rows per page.

## Reading the results

The summary line gives the subcorpus, its size $N$ in the tokens counted and its number of
documents, the number of distinct items (or n-grams, with their number of occurrences) and the
number of rows listed after the filters.

| Column | Meaning |
|---|---|
| **#** | rank in the order chosen |
| **Item** / **N-gram** | the item, or the items of the n-gram separated by spaces |
| **Frequency** | $f$, the number of occurrences |
| **per million** | $f / N \times 10^6$ (or per 100,000 or 10,000: see [Settings](settings.md#relative-frequencies)) |
| **Range**, **Range %** | number and percentage of the documents in which it occurs |
| **DP**, **DPnorm** | deviation of proportions over the documents: 0 = spread in proportion to document sizes, close to 1 = concentrated in a few documents (see [Frequency › Dispersion](frequency.md#dispersion)) |
| **CV**, **D** | coefficient of variation of the relative frequencies in the documents, and Juilland's D: 1 = the same relative frequency in every document, 0 = all in one document (see [Frequency › Dispersion](frequency.md#dispersion)). The CSV also gives the standard deviation, per million |
| **ARF** | average reduced frequency: the frequency discounted for clustering (see [Frequency › Average reduced frequency](frequency.md#average-reduced-frequency)) |

In the demo corpus (198,146 words in 83 documents), *the* occurs 9,858 times, in every document,
with DP = 0.095 and D = 0.971. *Freedom* occurs 269 times in 38 documents (DP = 0.525,
D = 0.794, ARF = 98.9): its uses gather in some speeches. Among the words seen at least 50 times, *iraqi* is the least evenly
spread (59 occurrences in 15 documents, DP = 0.847).

![Trigrams found in at least 10 documents](../../app/static/manual/img/word-list-ngrams.webp)

With **N-gram size** 3 and **Min. range** 10, 523 trigrams are listed, led by *the united states*
(291 occurrences in 68 documents), *i want to* (246 in 62) and *we 've got* (200 in 41): spaCy
splits *we've* into *we* and *'ve*.

## How it is counted

### Items and n-grams

Only the tokens of the **Count** choice are taken into account, in the documents of the
subcorpus (excluded documents never are: see [Duplicates](duplicates.md#exclusions)). $N$ is their
number; a hyphenated word kept whole by the annotation (*God-fearing*) counts once. With $n = 1$,
the frequencies of all the items sum to $N$, and they are the same counts as those of
[Keywords](keywords.md).

An n-gram is $n$ consecutive tokens of that choice, in one document and, with **within sentence**,
in one sentence. A token outside the choice breaks the sequence: with *words*, *freedom , and*
gives no bigram *freedom and*, since the comma is not a word. The relative frequency of an n-gram
is still given per million tokens of the choice ($f / N$), as for lexical bundles
([Biber et al. 1999: ch. 13](references.md#biber1999)).

N-grams seen only once are counted in the summary line but not listed: there are too many of them
to be useful (106,041 distinct trigrams in the demo corpus, most of them seen once).

### Skip-grams

A *k*-skip-*n*-gram is a sequence of $n$ items in text order whose gaps sum to at most $k$ tokens
([Guthrie et al. 2006](references.md#guthrie2006)); the contiguous n-gram is the case of no gap.
In *Insurgents killed in ongoing fighting*, the 2-skip-bigrams are the 9 pairs *insurgents
killed*, *insurgents in*, *insurgents ongoing*, *killed in*, *killed ongoing*, *killed fighting*,
*in ongoing*, *in fighting* and *ongoing fighting*. The skipped tokens must themselves be tokens of
the **Count** choice in the same sentence: a skip-gram does not jump over punctuation when only
words are counted.

A skip-gram is counted **once at each position where it starts**, however many ways of skipping
give it there. In *I want to go to*, with up to 2 skipped tokens, *I want to* can be read with the
first or the second *to*: it is counted once. The frequency of a skip-gram is therefore the number
of places where it occurs, and the number of lines of its concordance.

The list shows the items of a skip-gram without its gaps: *make sure that* with up to 1 skipped
token includes *make sure that* and *make sure, that* is not one (the comma breaks it), but
*make very sure that* is.

### Dispersion

The parts are the documents searched that contain at least one token of the **Count** choice; the
size of a part is its number of such tokens, for n-grams too. DP and DPnorm are those of
[Gries (2008)](references.md#gries2008) and [Lijffijt & Gries (2012)](references.md#lijffijt2012).
They are computed for every item at once from the documents where it occurs ($v_i > 0$), since the
other documents each add their share $s_i$ and all the shares sum to 1:

$$\sum_{i=1}^{p}\left|\frac{v_i}{f} - s_i\right| = 1 + \sum_{i:\,v_i > 0}\left(\left|\frac{v_i}{f} - s_i\right| - s_i\right)$$

CV and Juilland's D ([Juilland & Chang-Rodríguez 1964](references.md#juilland1964)) are computed
the same way: the relative frequency $r_i$ is 0 in the documents without the item, so its mean over
the $p$ documents is $\sum_{i:\,v_i>0} r_i / p$ and its variance $\sum_{i:\,v_i>0} r_i^2 / p - \bar{r}^2$.

ARF is that of [Savický & Hlaváčová (2002)](references.md#savicky2002), with the positions of the
tokens of the choice; an n-gram is at the position of its first item. For a query that finds the
same occurrences, **Frequency** gives the same DP, CV, D and ARF when its **counted on** setting is the
same (with *letters only*, Frequency counts each letter-only part of a hyphenated word in the
document sizes, so its DP can differ slightly).

### The concordance of a row

**P** searches the item, or the n-gram as a sequence of items (`[lc=="the"] [lc=="united"]
[lc=="states"] within s`). For a skip-gram, up to $k$ tokens other than punctuation (and numbers,
when they are not counted) are allowed between the items, and a condition on the distance between
the first and the last item limits the total gap:

```
1:[lc=="make"] [pos!="PUNCT|SYM|SPACE"]{0,1} 2:[lc=="sure"] [pos!="PUNCT|SYM|SPACE"]{0,1} 3:[lc=="that"] & distance(1, 3) <= 3 within s
```

An item can also have tokens that **Count** leaves out: *may* is a word, and in some places it may be
tagged as a number or a symbol. The query of such an item says which of its tokens are counted:

| **Count** | Condition added |
|---|---|
| words | `pos!="PUNCT|SYM|SPACE"` |
| words without numbers | `pos!="PUNCT|SYM|SPACE|NUM"` |
| letters only | `word="([^-]+-)*[^\W\d_]+(-[^-]+)*"` (at least one part between hyphens is made of letters) |

The concordance then has as many lines as the frequency. One exception: characters such as *²* and
*½* are not letters, but the condition for *letters only* cannot tell them from letters.

## Limits and pitfalls

- **Frequent n-grams are not units.** Most frequent trigrams are fragments (*in the of* is a
  skip-gram of *in the middle of*, *in the face of*…). Combine a minimum frequency and a minimum
  range, read the concordance, and compare corpora with [key n-grams](keywords.md#key-n-grams).
- **Overlapping n-grams share their occurrences**: *the united states* and *united states of* come
  from the same places; their frequencies are not independent.
- **Tokenisation decides what an n-gram is**: *we 've got* is a trigram with spaCy and Sketch
  Engine, a bigram with a tokeniser that keeps *we've* whole.
- **Skip-grams multiply the number of n-grams**: with 3 skipped tokens, a 4-gram list counts up to
  20 gap patterns. The computation is refused above 60 million occurrences: choose a subcorpus,
  fewer skipped tokens or a smaller $n$. On a corpus of 10 million words, a list of contiguous
  n-grams takes a few seconds, a list of skip-grams up to about ten seconds, and the next pages
  and sorts are immediate.
