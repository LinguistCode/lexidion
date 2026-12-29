# Keywords

## What it does

**Keywords** compares the vocabulary of a *focus* corpus with that of a *reference* corpus, and
lists the items (word forms or lemmas) that are significantly more frequent in the focus (positive
keywords) or less frequent (negative keywords), with five keyness measures. It can compare
frequencies of occurrence (classic keyness) or numbers of documents (text dispersion keyness), of
single items or of n-grams and skip-grams (key n-grams).

## When to use it

- To characterise a text type, a period or an author against the rest of the corpus (*Obama vs
  Bush*).
- To compare your corpus with a general reference corpus or a published frequency list.
- To find candidate items for a closer study, which you then examine in the concordance and test at
  the text level in [Compare groups](compare-groups.md).

## Step by step

1. Open **Keywords**.
2. **Focus corpus**: the whole corpus or a subcorpus (create subcorpora first: see
   [Subcorpora](subcorpora.md)).
3. **Reference corpus**: the *rest of the corpus*, *another subcorpus*, *another corpus* (and
   optionally one of its subcorpora), or an *imported frequency list* (**Upload**).
4. Set the options and click **Go**. **P** opens the concordance of an item in the focus corpus,
   with the tokens that **Count** takes ([Word list](word-list.md#the-concordance-of-a-row)).

![Keywords of Obama against Bush](../../app/static/manual/img/keywords.webp)

## Options

| Option | Values |
|---|---|
| **Based on** | *occurrences* (default): frequencies; *texts (dispersion)*: numbers of documents that contain the item ([Egbert & Biber 2019](references.md#egbert2019)) |
| **Items** | word forms (lowercased; default), word forms (case-sensitive), lemmas; semantic tags, when the corpus has them (see [Key semantic domains](#key-semantic-domains)) |
| **N-gram size** | 1 = keywords (default); 2 to 6 = key n-grams (see [Key n-grams](#key-n-grams)) |
| **Skipped tokens** | key n-grams only: 0 = contiguous (default); up to 1, 2 or 3 tokens in total between the items (skip-grams) |
| **Show** | positive keywords (default), negative keywords, or both |
| **Sort by** | log-likelihood (default), Log Ratio, %DIFF, simple maths, BIC |
| **Count** | which tokens are listed and counted in the sizes $c$ and $d$: all tokens, words (no punctuation), words without numbers (default), letters only. This setting is independent of the top bar |
| **Min. frequency** | an item is tested if its frequency (or number of documents) reaches this value in the focus or in the reference (default 5); a positive keyword must reach it in the focus, a negative one in the reference |
| **p ≤** | 0.05 (default), 0.01, 0.001, 0.0001, or no threshold |
| **Bonferroni** | divide the threshold by the number of items tested (on by default) |
| **More options › Simple maths N** | the constant $n$ of simple maths (default 1, per million) |
| **More options › Item filter** | a regular expression that the whole item must match (e.g. `[a-z]+` for lowercase alphabetic words) |

The table lists at most 500 keywords.

## Reading the results

The summary line gives the focus and reference with their sizes, the number of significant
keywords, the threshold actually used (after the Bonferroni correction) and the number of tests.

| Column | Meaning |
|---|---|
| **Freq focus**, **Freq ref.** | frequencies $a$ and $b$ |
| **per million focus**, **per million ref.** | relative frequencies (in the base chosen in the top bar) |
| **ARF focus** | average reduced frequency in the focus ([Savický & Hlaváčová 2002](references.md#savicky2002); see [Frequency](frequency.md#average-reduced-frequency)): much lower than the frequency = the item clusters in a few places |
| **LL** | log-likelihood G², negative for negative keywords |
| **p** | p-value of G² ($\chi^2$, 1 df) |
| **Log Ratio**, **%DIFF**, **Simple maths** | effect sizes (see below) |
| **BIC** | approximate Bayes factor: above 2 positive, above 6 strong, above 10 very strong evidence |

With **Based on › texts**, the frequency columns are replaced by the number and percentage of
documents containing the item in the focus and the reference, followed by the frequencies.

In the demo corpus, Obama's speeches (94,976 words without numbers) against Bush's (101,385) give,
after Bonferroni correction over 2,518 items ($\alpha$ = 0.05/2,518 ≈ 0.00002), 91 positive
keywords: *that* (G² = 339.9, Log Ratio 0.84), *everybody* (139.3; 3.30), *'ve*, *just*,
*companies* (82.0; 4.66), *class*, *tpp*, *even*, *so*, *college*… Many of them are features of
style (*that*, *'ve*, *just*, *so*), not of topic: keyword lists show both.

## Statistics

With $a$ and $b$ the frequencies of an item in the focus and the reference, and $c$ and $d$ the
sizes of the focus and the reference (in the unit chosen in **Count**):

### Log-likelihood

The full G² of the 2×2 table ([Dunning 1993](references.md#dunning1993)):

| | focus | reference |
|---|---|---|
| **item** | $a$ | $b$ |
| **other items** | $c - a$ | $d - b$ |

$$E_1 = \frac{c\,(a+b)}{c+d}, \qquad E_2 = \frac{d\,(a+b)}{c+d}$$

$$G^2 = 2\left[a\ln\frac{a}{E_1} + b\ln\frac{b}{E_2} + (c-a)\ln\frac{c-a}{c-E_1} + (d-b)\ln\frac{d-b}{d-E_2}\right]$$

with $0 \ln 0 = 0$, and the sign of $a/c - b/d$. This is the four-cell statistic, not the two-cell
formula $2\,[a\ln(a/E_1) + b\ln(b/E_2)]$ used by some tools ([Rayson & Garside
2000](references.md#rayson2000)); the two give close values when $a \ll c$ and $b \ll d$.

### Log Ratio

$$\text{Log Ratio} = \log_2\frac{a/c}{b/d}$$

with a zero frequency replaced by 0.5 ([Hardie 2014](references.md#hardie2014)). +1 means twice as
frequent in the focus, +2 four times, −1 half as frequent.

### %DIFF

$$\%\text{DIFF} = 100\,\frac{\text{pm}_a - \text{pm}_b}{\text{pm}_b}$$

where $\text{pm}$ are frequencies per million. A zero reference frequency is replaced by $10^{-18}$
([Gabrielatos & Marchi 2012](references.md#gabrielatos2012)), so an item absent from the reference
gets an astronomically large %DIFF (*tpp*, the Trans-Pacific Partnership: $5 \times 10^{22}$).

### Simple maths

$$\text{simple maths} = \frac{\text{pm}_a + n}{\text{pm}_b + n}$$

([Kilgarriff 2009](references.md#kilgarriff2009)), always on frequencies **per million**, whatever
the base chosen in the top bar, so that $n$ keeps its usual meaning (as in Sketch Engine). A small
$n$ (1) favours rare items, a large $n$ (100, 1000) favours frequent ones. With **Show › both**,
items are ordered by $|\ln(\text{simple maths})|$.

### BIC

$$\text{BIC} = G^2 - \ln(c + d)$$

an approximation of the Bayes factor for one degree of freedom ([Wilson 2013](references.md#wilson2013)),
read on the scale of [Raftery (1995)](references.md#raftery1995): 0–2 weak, 2–6 positive, 6–10
strong, above 10 very strong evidence.

### Significance threshold

An item is tested if $a \ge m$ or $b \ge m$ ($m$ = **Min. frequency**) and, if given, it matches
the item filter. With **Bonferroni**, the threshold is $\alpha / k$, where $k$ is the number of
items tested ([Dunn 1961](references.md#dunn1961)).

### Text dispersion keyness

With **Based on › texts**, $a$ and $b$ are the numbers of documents of the focus and the reference
that contain the item, and $c$ and $d$ the numbers of documents, and the same statistics are
computed ([Egbert & Biber 2019](references.md#egbert2019)). An item used many times in one speech
then counts once: the keywords are those that are *widespread* in the focus. In the demo corpus
(43 Obama documents, 40 Bush documents), 7 items are significant: *crisis*, *everybody*,
*extraordinary*, *ideas*, *michelle*… Simple maths then applies to the proportions of documents
×10⁶. This basis needs a reference made of documents (not a frequency list).

### Key n-grams

With **N-gram size** 2 to 6, the items are n-grams (or, with **Skipped tokens**, skip-grams),
counted as in [Word list](word-list.md#how-it-is-counted): tokens of the **Count** choice only,
never across a sentence or a document boundary, a skip-gram once at each position where it starts.
$a$ and $b$ are the occurrences of the n-gram in the focus and the reference, and $c$ and $d$ the
occurrences of all the n-grams of the same size (and number of skipped tokens) in each; with
**Based on › texts**, they are numbers of documents, as above. Against another corpus, the n-grams
are matched by their items' strings; n-grams with an item that does not occur in the focus count
in $d$ but are not listed, as for single items. A frequency list cannot be the reference of key
n-grams.

In the demo corpus, the trigrams of Obama against Bush (72,374 and 76,732 trigram occurrences,
2,061 tested) give 24 significant key trigrams: *all of you* (33 against 0), *the middle class*
(24 against 0), *have a seat*, *make sure that* (86 against 31)… **P** opens the concordance of the
n-gram in the focus (see [Word list › The concordance of a row](word-list.md#the-concordance-of-a-row)).

### Key semantic domains

With **Items › semantic tags (key domains)** (corpora with USAS tags, see
[Creating corpora › Semantic tags](corpora.md#semantic-tags-usas)), the items are the values of
`sem`, and the test is the same: this is Rayson's key semantic domain analysis
([Rayson 2008](references.md#rayson2008)), which compares the frequencies of semantic fields
rather than of words, so that words too rare to be keywords on their own can make a field key
together. A **Meaning** column gives the description of each tag.

Two points of method:

- Every token of a multi-word expression carries the expression's tag and counts as one
  occurrence of it: the 56 occurrences of *tax relief* (`G1.1/I1.1`) in Bush's speeches count 112.
  A count by expression would give smaller frequencies for tags frequent in multi-word
  expressions.
- Each token has one tag, the first of its lexicon entry, without disambiguation in context, and
  tags are counted as strings: `A5.1+`, `A5.1++` and the portmanteau `A5.1+/A2.1` are three items.
  Use the **Item filter** to restrict the list (`G.*` for the government and war fields).

In the demo corpus, Bush against Obama (101,385 and 94,976 counted tokens, 588 tags tested) gives
`Z2` Geographical names (2,462 against 1,348), `G1.1/I1.1` (*tax relief*), `S1.2.1-/S2mfc`
(*enemy*, *enemies*; 108 against 8), `G3` Warfare (*war*, *military*, *weapons*; 431 against 196)
and `E5-` Fear/shock (135 against 34) among its key domains; Obama's first are `Z8/N5.1+c`
(*everybody*, *everyone*; 163 against 22) and `A14` Exclusivizers/particularizers (*just*, *only*;
434 against 204). Open the concordance of a key domain before interpreting it: before the
corrections described in [Semantic tags](corpora.md#semantic-tags-usas), Obama's first key domain
was `A13.3` Degree: Boosters, because the relative pronoun *that* was tagged `A13.3`.

## Reference corpora

- **Rest of the corpus**: the documents of the corpus outside the focus. The focus must be a
  subcorpus.
- **Another subcorpus** of the same corpus. Documents that are in both count in the focus only
  ([Overlapping subcorpora](#overlapping-subcorpora)).
- **Another corpus**: items are matched by their string (*freedom* = *freedom*); its size is all its
  tokens in the **Count** unit, including items that do not occur in the focus. Both corpora should
  be annotated in the same way (same tokeniser and lemmatiser): see
  [Comparing annotations](corpora.md#comparing-two-annotations).
- **Imported frequency list**: a `.csv`, `.tsv` or `.txt` file, one item per line. If its first line
  names a frequency column (`freq`, `frequency`, `count`…), that column is read, and the item is
  in the column named `item`, `word`, `lemma`…, or else in the first one. Without such a line, the
  item is in the first column and its frequency in the last numeric column. Thousands separators
  (`1,234`) are accepted. The message after the upload gives the number of items read and of lines
  skipped. A line `#total,1000000` (or
  `#size`, or `total:`) declares the size of the reference corpus; otherwise the size is the sum of
  the frequencies in the list. Items are
  matched as they are written; for *word forms (lowercased)* they are lowercased first, and the
  frequencies of the forms that become the same (*Fear*, *fear*) are added.

> [!WARNING]
> With an imported list, the size $d$ must be counted in the same way as $c$: if the list counts
> punctuation and numbers but **Count** excludes them, every word looks less frequent in the
> reference. Declare the total that corresponds to the **Count** setting. The items of the list must
> also be of the same kind as **Items**: with a list of lowercased forms, choose *word forms
> (lowercased)*. If you choose lemmas or case-sensitive forms, *America* is absent from such a list
> and looks like a keyword; a message says so when the list has no capital letter at all.

### Overlapping subcorpora

G² compares two independent samples ([Dunning 1993](references.md#dunning1993)). When documents belong to
both the focus and the reference, their tokens are on both sides, and the difference between the
two relative frequencies varies less than the test supposes. With $m$ shared tokens, and $p$ the relative
frequency of the item under the null hypothesis, its variance is

$$p(1-p)\left(\frac{1}{c} + \frac{1}{d} - \frac{2m}{cd}\right) \quad\text{instead of}\quad p(1-p)\left(\frac{1}{c} + \frac{1}{d}\right)$$

so that G² is too small and keywords are missed. For example, a focus of 20,000 tokens inside a reference
of 50,000 gives a true null hypothesis p ≤ .05 in 0.2% of simulated samples instead of 5% (20,000 samples,
$p$ = .01).

The app therefore counts the shared documents in the focus only, and the summary and the CSV say how many
there are. The null hypothesis is unchanged: if the item has the same relative frequency in the focus and in the
whole reference, it has it in the rest of the reference too. The whole corpus as reference thus gives the
same result as *Rest of the corpus*. If every document of the reference is in the focus, nothing is left to
compare and the app says so. Two *different* corpora built from the same texts are not detected.

## Limits and pitfalls

- **Token-level tests are liberal.** G² treats every occurrence as independent; a word repeated in
  one speech can become a "keyword" of a whole president. Look at **ARF focus**, use **Based on ›
  texts**, or test the item in [Compare groups](compare-groups.md), whose text-level tests take
  documents as observations ([Lijffijt et al. 2016](references.md#lijffijt2016)).
- **Significance is not importance.** With large corpora, many small differences are significant:
  sort by an effect size (Log Ratio) and set a minimum frequency.
- **%DIFF and Log Ratio are unstable for rare items**; simple maths with a large $n$ is not.
- **Tokenisation matters**: *'ve* and *n't* are separate tokens in spaCy and Sketch Engine but not
  in every tool; compare only corpora tokenised the same way.
