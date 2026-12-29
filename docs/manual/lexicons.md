# Lexicons

## What it does

**Lexicons** measures how often the words of a category occur: the words of a list you make (your
"fear lexemes"), or a category of a published lexicon such as the NRC Word-Emotion Association
Lexicon (*anger*, *fear*, *joy*…). For a category, it gives its frequency in the corpus and in each
group of documents, and the words that actually make up its hits, so that you can exclude those
that do not express the category in your corpus.

## When to use it

- To measure a semantic field (security, the economy, emotions) across text types or over time.
- To check a published lexicon against your corpus before using its scores.

## Step by step

1. Open **Lexicons**.
2. Make a list with **New list** (name, category, one word per line), or **Upload…** a file.
3. Choose the **Category**, what to **Match** (lemmas or word forms), and optionally **Compare by**
   an attribute or *chosen subcorpora…*, then click **Go**.
4. Read the **Words that make up the hits**. Tick the words that do not belong (a homonym, an
   idiom) and click **Exclude checked words from this category**. The analysis runs again.
5. Open the hits in the **Concordance**, or send the category to **Compare groups** (for text-level
   tests) or **Over time**: these buttons put the category's CQL query in the query bar.

![The Security words list by president](../../app/static/manual/img/lexicons.webp)

## Word lists

In a list, a word ending in `*` matches any ending: `terror*` matches *terror*, *terrorist*,
*terrorism*. Words are lowercased, and matching ignores case. Multi-word entries (*ice cream*) are
left out, since the list matches single tokens, and a message gives their number. **Edit words**
changes the words of the current category and its name (its excluded words follow); **Delete** removes the lexicon.

Uploaded files (`.txt`, `.csv`, `.tsv`; separated by tabs, commas or semicolons; lines starting with
`#` ignored) may have one of these formats:

| Format | Example | Result |
|---|---|---|
| one word per line | `fear` | all words in one category, named after the file |
| word, category | `fear,emotion` | one category per value of the second column |
| word, number | `fear,0.83` | a scored list: all words in one category (the scores are ignored) |
| word, category, 0/1 | `fear<TAB>fear<TAB>1` | the NRC word-level format: only rows with a positive last number are kept |

A first line whose first column is *word*, *term*, *lemma*, *English* or *English word* is taken
as a header and skipped.

> [!NOTE]
> The NRC Word-Emotion Association Lexicon ([Mohammad & Turney 2013](references.md#mohammad2013))
> is free for research use but cannot be shipped with the app. Download it from its author's site,
> unzip it, and upload the word-level file (`NRC-Emotion-Lexicon-Wordlevel-v0.92.txt`); its ten
> categories (anger, anticipation, disgust, fear, joy, sadness, surprise, trust, negative,
> positive) are read automatically.

## Reading the results

The summary line gives the number of words in the category, how many occur in the (sub)corpus, the
hits, their relative frequency, and the number of documents with hits.

**Figures.** **Share of the 5 most frequent words**: the proportion of the hits made by the five most
frequent words of the category, flagged when it exceeds 50%: the category then mostly measures
those few words. **Excluded words** counts the words you excluded.

**Groups table** (with **Compare by**): for each group, documents, hits, size, the pooled
relative frequency (with a bar), and the mean and median relative frequency per document.

**Words that make up the hits.** The 60 most frequent words of the category in the hits (case
variants merged), with their share of the category's hits, relative frequency and number of
documents; **P** opens their lines.

The *Security words* list of the screenshot (11 entries: *security, threat, terror\*, danger,
attack, enemy, fear, safe, safety, defend, protect*) has 1,174 hits in the demo corpus, 7,906 per
million tokens in Bush's speeches against 2,470 in Obama's. Its five most frequent words (*security,
terrorist, protect, enemy, terror*) make 64.6% of the hits.

## How it is counted

A category becomes one CQL query, which you can see and reuse in the query bar:

```
[lemma="attack|danger|defend|enemy|fear|protect|safe|safety|security|threat|terror.*"%c]
```

Excluded words are left out of the query. Relative frequencies use the size of the (sub)corpus in
the unit of the top bar.

## Limits and pitfalls

- **Words, not meanings.** A lexicon counts word forms or lemmas, whatever their sense in context:
  *fear* as a noun and as a verb, *safe* in *a safe*, *attack* in *heart attack*. Read a sample of
  lines before interpreting a density, and exclude the words that do not fit.
- **NRC associations are out of context.** They were collected by crowdsourcing for words in
  isolation; their validity for a given corpus, genre or period must be checked
  ([Mohammad & Turney 2013](references.md#mohammad2013)).
- **A few words can dominate** a category (see this figure): report which words make up the hits.
- **The groups table is descriptive.** For a test of a difference between groups, use
  **Compare groups**.
