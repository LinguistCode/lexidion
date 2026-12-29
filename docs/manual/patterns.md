# Patterns

**Patterns** has two tabs, both for English corpora:

- **What follows a word**: every use of a lemma, labelled by what follows it, in the notation of
  pattern grammar (*N that*, *V to-inf*, *ADJ about n*);
- **Shell nouns**: the four lexico-grammatical patterns of shell nouns (*the fear that…*,
  *the fear is that…*, *this fear*, *this is the fear…*).

Both are surface pattern-matching on the part-of-speech tags, not a syntactic parse: they find
candidates quickly, and each row opens its concordance lines and can start a coding project to sort
them by hand.

> [!NOTE]
> Patterns are defined for English only. They work with spaCy's tags (Penn Treebank) and with the
> English TreeTagger tagset of Sketch Engine; for a corpus annotated in another language the page
> shows an error.

## What follows a word

### What it does

For every occurrence of the lemma, the app notes its part of speech (**N**, **V**, **ADJ**, or
another POS) and labels the first element that follows it in the same sentence, skipping up to two
adverbs (*afraid not only of…* is *ADJ of n*):

| Label | What follows | Example |
|---|---|---|
| **that** | *that* tagged as a complementizer (`IN`) or relative (`WDT`) | *the fear that they…* |
| **wh** | *whether, if, why, how, what, when, where, who, whom, which* | *the question whether…* |
| **to-inf** | *to* + a base-form verb | *the decision to leave* |
| **-ing** | an *-ing* form | *afraid of losing* is *of n*; *keep fighting* is *-ing* |
| **of n**, **about n**… | a preposition (any), or *to* not followed by a verb | *the fear of terror* |
| **n** | a noun group: noun, pronoun, determiner, number or adjective | *fear terror* (V n) |
| **+ verb** | a verb (e.g. the node is a subject) | *fear grips…* |
| **(end)** | punctuation, a coordinating conjunction, or the end of the sentence | *…our fear.* |
| **other (POS)** | anything else, with its POS | *other (SCONJ)* |

The adverbs skipped exclude *not* and the *wh*-words. Pattern labels follow
[Hunston & Francis (2000)](references.md#hunston2000).

### Step by step

1. Open **Patterns**, tab **What follows a word**.
2. Type a lemma (*fear*, *afraid*, *decision*). The word of the query bar is copied in if it is a
   single word.
3. Choose **Compare by** (a document attribute, *chosen subcorpora…*, or *none*) and **Min. frequency** (default 2:
   patterns seen once are hidden), and click **Go**.
4. **P** opens the concordance of a pattern; **Code** starts a [coding project](coding.md) on those
   lines.

![What follows decision, by president](../../app/static/manual/img/patterns.webp)

### Reading the results

The summary gives the number of uses of the lemma and their split by part of speech. The table is
grouped by part of speech, most frequent first:

| Column | Meaning |
|---|---|
| **Pattern** | part of speech of the node + label (*N to-inf*) |
| **Freq.** | number of uses with this pattern |
| **% of POS** | share of the uses of the lemma with this part of speech |
| **per million tokens** | frequency of the pattern relative to the size of the (sub)corpus in tokens (or per 100,000 / 10,000, as chosen in the top bar) |
| one column per group | the share of the group's uses that have this pattern (among the uses counted in the test: patterns shown, all parts of speech together), coloured when the adjusted residual is beyond ±1.96 (green above, red below expectation); the tooltip gives the frequency and the residual |

In the demo corpus, *decision* has 64 uses, all nouns: *N (end)* 11, *N n* 10, *N + verb* 8,
*N to-inf* 7, *N that* 6… By president, *N that* is more frequent with Obama (5 of his uses) than
expected (adjusted residual 3.15), and *N to-inf* occurs only with Bush.

### The test across groups

With **Compare by**, the figures above the table test whether the groups use the lemma in different patterns. The
table crosses the groups ($r$ rows) with the patterns shown ($c$ columns; patterns below the minimum
frequency are left out, all parts of speech together). With $O_{ij}$ the counts, $R_i$, $C_j$ the
margins and $n$ the total, $E_{ij} = R_i C_j / n$ and

The test needs each use of the lemma in one group only. When the *chosen subcorpora* share documents, the
group columns are given without the test and without coloured cells, and a warning says so. Uses in documents outside the ticked subcorpora are counted in the
frequencies but left out of the test, and the figure **Outside the subcorpora** gives their number.

$$\chi^2 = \sum_{i,j}\frac{(O_{ij}-E_{ij})^2}{E_{ij}}, \quad df = (r-1)(c-1), \qquad V = \sqrt{\frac{\chi^2}{n\,(\min(r,c)-1)}}$$

([Pearson 1900](references.md#pearson1900); Cramér's V: [Cramér 1946](references.md#cramer1946)).
The adjusted residual of a cell is
([Haberman 1973](references.md#haberman1973); [Agresti 2013](references.md#agresti2013))

$$\frac{O_{ij} - E_{ij}}{\sqrt{E_{ij}\,(1 - R_i/n)(1 - C_j/n)}}$$

which follows approximately a standard normal distribution under independence.

The **Monte Carlo p** permutes the pattern labels among the uses 2,000 times (fixed seed 12345, so
the result is reproducible) and counts the permuted tables whose χ² is at least the observed one:
$p = (b + 1)/(B + 1)$ ([Phipson & Smyth 2010](references.md#phipson2010)). It is computed when there
are at most 20,000 uses. When cells expect fewer than 5 uses, a warning asks you to use it
instead of the χ² p. For *decision* by president: χ² = 22.52, df = 11, p = .021, Monte Carlo
p = .0075, V = 0.61, with 20 of 24 cells expecting fewer than 5.

> [!WARNING]
> The test treats each use of the lemma as an independent observation. Uses from the same speech
> are not independent (a speaker repeats a formula), so the p-values are too small when a few
> documents contribute many uses. Check the lines, and prefer [Compare groups](compare-groups.md)
> on the pattern's CQL for a text-level test.

## Shell nouns

### What it does

Shell nouns (*fact, idea, fear, decision, problem*…) are abstract nouns whose content is supplied by
a clause or by the context ([Schmid 2000](references.md#schmid2000)). Schmid identifies them by four
lexico-grammatical patterns, which this tab counts for each noun:

| Pattern | Family | Example | CQL (simplified) |
|---|---|---|---|
| **N-cl (that)** | N-cl | *the fear that…* | noun + *that* (complementizer or relative) |
| **N-cl (to)** | N-cl | *the decision to…* | noun + *to* + base verb |
| **N-cl (wh)** | N-cl | *the question whether…* | noun + *whether, if, why, how, what, when, where, who* |
| **N-be-cl** | N-be-cl | *the fear is that…* | noun + *be* + up to two adverbs/particles + *that, to, whether, why, how, what, when, where* |
| **th-N** | th-N | *this fear* | *this, that, these, those, such* (not a complementizer) + up to two adjectives/adverbs + noun |
| **th-be-N** | th-be-N | *this is the fear…* | *this, that, these, those, it* + *be* + optional determiner + up to two adjectives/adverbs + noun |

Each pattern is a CQL query within the sentence; **P** shows its exact text in the query bar.

### Step by step

1. Open **Patterns**, tab **Shell nouns**.
2. Type one or more noun lemmas, separated by commas.
3. Optionally choose **Compare by** and what each group column shows (**Per group**: % of the
   noun's uses, per million tokens, or frequency), and click **Go**.

![Shell-noun patterns of decision, threat and hope](../../app/static/manual/img/shell-nouns.webp)

### Reading the results

For each noun, the header row gives its number of uses as a noun; each pattern row gives its
frequency, its share of the noun's uses (**% of the noun**), its frequency per million tokens, the
number of documents, and the group columns. In the demo corpus, *decision* (64 uses) has
*N-cl (to)* 7 times (10.9%) and *N-cl (that)* 6 times; *hope* (65 uses) has *N-cl (that)* 5 times.

> [!WARNING]
> The queries are approximations. *N-cl (that)* also catches relative clauses (*the decision that
> he made*); *th-N* catches non-anaphoric *that* + noun when the tagger reads *that* as a
> determiner; *th-be-N* with *it* includes clefts and extraposition. Schmid counts a noun as a shell
> use only when its content is spelled out in the clause or the context. Code a sample of each
> pattern (**Code**, see [Coding](coding.md)) before reporting figures, and report the precision you
> found.

## Limits and pitfalls

- The labels depend on the tagger: a mistagged *that* or *-ing* form changes the pattern.
- *V n* includes adverbial noun groups (*fear every day*), and *N that* includes relative clauses:
  pattern grammar makes these distinctions, a tag sequence cannot.
- Only the first element after the node is labelled: *V n to-inf* (*ask them to leave*) is
  counted as *V n*.
- Percentages for small groups are unstable; look at the frequencies in the tooltips.
