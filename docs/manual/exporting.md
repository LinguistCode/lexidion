# Exporting

Every results table has a **CSV** button (or **Download** in the concordance). The concordance and
coding projects can also be downloaded as Excel workbooks (see below). In the Windows app, a
download opens a Save dialog; in a browser, the file goes to the browser's download folder.

CSV files are UTF-8, comma-separated, with values containing commas, quotes or line breaks quoted
(`"…"`, with inner quotes doubled). They start with a byte-order mark, so that Excel shows accents
correctly; the files of a [lexical matrix](#lexical-matrices), made for R and Python, have none. The
first line of the tables of an analysis begins with `#` and records what the table was computed from: the corpus, the query, the
subcorpus, the filter and the settings. They are those of the table shown, even if you have changed a menu since. Tell your spreadsheet or statistics software to treat them as comments (in R,
`read.csv(file, skip = 1, fileEncoding = "UTF-8-BOM")`; in Python, `pandas.read_csv(file, skiprows=1)`). Skip that one line instead of declaring `#` a comment character:
a word of the table may contain a `#`. A file that holds several tables (Compare groups, Lexical
diversity, Correspondence analysis) introduces each of them with its own `#` line.

Relative frequencies are written in the base chosen in the top bar (per million, per 100,000 or per
10,000), and the column names say which; a lexical matrix has its own choice of base.

## The corpus

**Corpus info › Export the corpus** downloads the annotated corpus, or one subcorpus, for another
tool. Excluded documents (see [Duplicates](duplicates.md)) are left out, except from the corpus
archive.

| Format | File | For |
|---|---|---|
| Vertical file | `<corpus>.vert` | Sketch Engine and NoSketch Engine, CQPweb (through `cwb-encode`), or a new import here |
| XML, one file per document | `<corpus>-xml.zip` | #LancsBox ("XML with word elements") and other XML-aware tools |
| Plain text, one file per document | `<corpus>-txt.zip` | any tool that annotates its own texts |
| Corpus archive | `<corpus>-archive.zip` | Lexidion Lab on another computer |

**Vertical file.** One token per line, its attributes in tab-separated columns: `word`, `tag`,
`lemma` (Sketch Engine's order), then `pos` and any other attribute of the index (such as `sem`, see
[Creating corpora](corpora.md)); `lc` is derived from the word and is left out. Each document is a
`<doc>` element (or `<text>`, CQPweb's name, chosen in **Structure**) whose attributes are `id`
(`d1`, `d2`… in corpus order), the file name (`file`) and the metadata; a metadata name that is not
a valid XML name is changed (`date of birth` → `date_of_birth`), while accented and non-Latin letters are kept
(`année`, `жанр`), as XML allows. The IMS Open Corpus Workbench accepts only ASCII letters, digits, `-` and `_` in attribute
names: for CQPweb, rename such attributes in the metadata table first. Paragraphs are `<p>`, sentences
`<s>`, and `<g/>` ("glue") stands between two tokens with no space between them, inside a sentence
or between two sentences. `&`, `<` and `>` are written `&amp;`, `&lt;` and `&gt;` (and `"` in
attributes `&quot;`), the escaping that `cwb-encode -x` decodes. In Sketch Engine, declare the
attributes `word`, `tag`, `lemma`, `pos`… in this order and the structures `doc`, `p`, `s` and `g`.

**XML.** One file per document, named after the document's file (`speeches/2001.txt` →
`speeches/2001.xml`): a `<text>` element with the same attributes as `<doc>`, `<p>` and
`<s n="1">` elements, and one `<w>` element per token, the word as its content and the annotation as
attributes, e.g. `<w lemma="nation" tag="NNS" pos="NOUN">nations</w>`. Between two `<w>` elements
the text is the original spacing (a space or nothing); each sentence starts a new line, unless it
was glued to the previous one.

**Corpus archive.** The whole corpus as it is in the application (all its documents, the excluded
ones still marked as excluded), with its metadata schema, subcorpora and coding projects, to import
with **Corpora › From an archive**; see [Creating corpora](corpora.md#from-an-archive) for its
contents and the checks made on import. The same file is downloaded by **Archive** in the list of
corpora.

**Plain text.** The text rebuilt from the index, as for [re-annotation](corpora.md#re-annotating-a-corpus):
one paragraph per line.

What the formats keep of the spacing: the vertical and XML files keep, inside each paragraph, whether
there was a space between two tokens; a line break inside a sentence (a run of spaces or line breaks
in the source text) becomes one space. A corpus exported as a vertical file and imported again
(**Corpora › From Sketch Engine**) has the same tokens, tags, lemmas, POS, sentences, paragraphs and
documents, and the metadata plus `id`; the columns, the escaping and the glue are detected.

## Lexical matrices

**Corpus info › Export a lexical matrix** downloads a table of counts with the items of the corpus
(lemmas, word forms, POS, tags or semantic tags) on one side and parts of the corpus on the other:
the values of a document attribute, each document, or chosen subcorpora. It is the table that
[Correspondence analysis](correspondence-analysis.md) analyses, made for work in R or Python
(stylometry, clustering, topic models, other multivariate methods) without re-annotating the corpus.

![Export a lexical matrix](../../app/static/manual/img/matrix-export.webp)

| Option | Meaning |
|---|---|
| **Documents** | the whole corpus or a subcorpus; excluded documents are left out |
| **Columns** | the parts: the values of a document attribute (documents without a value form *(none)*), **each document**, or **chosen subcorpora** (tick at least two; overlapping subcorpora are allowed and flagged) |
| **Rows** | the token attribute counted |
| **Count** | which tokens are counted (default: words, without punctuation); the **size** of a part is its number of these tokens |
| **Min. frequency**, **Min. parts** | an item is kept if its total frequency is at least this and it occurs in at least this many parts (default 1 and 1: every item) |
| **Max. rows** | the most frequent items only, ties in alphabetical order (0 = all) |
| **Item filter** | a regular expression that the whole item must match |
| **Values** | in the wide table: raw counts or relative frequencies |
| **Relative to** | the base of relative frequencies: per million, 100,000 or 10,000 (default: the base of the top bar), or a proportion |
| **Layout** | items in rows and parts in columns (the *lexical table* of textometry), or parts in rows and items in columns (a *document-term matrix*) |
| **Format** | CSV (comma) or TSV (tab) |

The zip `<corpus>[-<subcorpus>]-<rows>-matrix.zip` holds:

| File | Content |
|---|---|
| `matrix.csv` | the wide table; first column: the item (or the part), then one column per part (or item) |
| `matrix_long.csv` | the long ("tidy") table, one line per non-zero cell: `item`, `part`, `f` (raw count), `part_size`, `relative` (in the chosen base); cells with $f = 0$ are not listed |
| `parts.csv` | each part with its number of documents and its size; for documents, also the file name and the metadata |
| `parameters.json` | every setting, the number of items kept and of items that passed the filters, the total of the table and the size of the parts, and the version of Lexidion Lab |
| `README.txt` | the same in words, the definitions, and how to read the files in R and Python |

With $f_{ij}$ the frequency of item $i$ in part $j$ and $N_j$ the size of part $j$ (every token of
the counting unit, not only those of the exported rows), the relative frequency is
$f_{ij}/N_j \times \text{base}$. With every item kept (min. frequency 1, no filter), each column of
the raw table sums to $N_j$.

To read the wide table with the items as row names, in R:
`read.delim("matrix.csv", sep = ",", row.names = 1, check.names = FALSE, na.strings = character(0), encoding = "UTF-8")`;
in Python: `pandas.read_csv("matrix.csv", index_col=0, keep_default_na=False)`. The
`na.strings` and `keep_default_na` arguments keep items such as *NA* or *null* as text.

## Concordance

**Download** in the concordance toolbar writes `concordance.csv`: every line of the current
search (up to 200,000), in the current sort order, with the current filter and sample:

| Column | Content |
|---|---|
| `line` | the line's number in the export (1 = first) |
| `file` | the document's file name |
| `id` | the document's `id` attribute (for example `file34053888` in a Sketch Engine vertical file); empty when the corpus has none |
| `left`, `node`, `right` | the left context, the hit, the right context (as many tokens as the view's context) |

The file is in UTF-8 with a byte order mark, so that Excel shows accents correctly; in Python, read it
with `encoding="utf-8-sig"` (R's `readr` and pandas skip the mark by themselves).

The other metadata of a line are in the line details of the KWIC view and in the wider context.

When the lines are a sample, a first line records it: the number of lines drawn and of hits,
Cochran's parameters when used, the seed, the maximum per document, the query and the subcorpus,
so that the sample can be drawn again.

**Download › Excel (.xlsx)** writes `concordance.xlsx`, the same lines in the same order, in a
workbook of two sheets:

- **Concordance**: the columns of the CSV. The left context is right-aligned and the node is bold
  and centred, so that the nodes line up as in the KWIC view; the header row stays in place when
  scrolling and has filter buttons. The line number is a number; every other value is text.
- **Parameters**: what is needed to report or repeat the search: the query as typed, its type and
  its CQL, whether case was matched, the default attribute of a bare string, the corpus (name, id,
  size, annotation model and tagset, date of the index), the subcorpus, the filter, the number of
  hits (and of hits the filter keeps), the sample (as in the CSV's first line), the number of
  lines exported, the sort, the context, what each column holds, and the date of the export and
  the version of Lexidion Lab.

Every text is stored as text: a token or context beginning with `=`, `+`, `-` or `@` is never
read as a formula. Characters that an Excel file cannot hold (control characters other than tab and
line break) are replaced by `�`. A workbook takes longer to write than a CSV file: in our tests,
about 15 seconds for 200,000 lines, against under 2 seconds for the CSV.

## Tables

| Page | File | Content |
|---|---|---|
| Frequency | `frequency.csv` | the table as shown (by attribute, document or node) |
| Collocations › Table | `collocations.csv` | the collocates with all their counts and scores |
| Collocations › Network | `collocation_network.svg` | the drawing, as a vector image for publications |
| Collocations › By group | `collocates_by_group.csv` | per group: f, the statistic, G², p and Log Ratio; the key group; first line: query and Bonferroni α |
| Keywords | `keywords.csv` | the keywords with all their measures |
| Compare groups | `compare_groups.csv` | the group table, then the pairwise tests with raw and Bonferroni-adjusted p-values, the confidence intervals, and whether the permutation p is exact |
| Correspondence analysis | `correspondence_analysis.csv` | the settings, the eigenvalues, then each column and row (active and supplementary) with frequency, mass, inertia, and coordinates, contributions and squared cosines on the first 10 axes, and its cluster |
| Over time | `over_time.csv` | the periods with frequency, interval and trend (the interval as `low;high`) |
| Over time › Collocate fluctuation | `collocate_fluctuation.csv` | the collocate classes with their presence profile (`1` = in the top list of that period), then the change between periods |
| Lexical diversity | `lexical_diversity.csv` | the group table, the pairwise tests of the metric shown, and every document's values |
| Patterns | `patterns_<lemma>.csv`, `shell_noun_patterns.csv` | the patterns with their counts, group values and the CQL of each pattern |
| Similar words | `similar_<lemma>.csv` | group, rank, word, part of speech, similarity, frequency, shared collocates |

Tables are exported in their current sort order. Columns of buttons (P/N, Code) are not exported.

## Coding projects

**CSV** on the Coding page writes a first line with the project's name, query, subcorpus, sample
size, number of hits, seed and maximum per document (and Cochran's parameters, the earlier queries
of the project and the number of lines removed by hand), then one row per sampled line:

| Column | Content |
|---|---|
| `line` | the line's number in the sample (1 = first drawn) |
| `removed` | *yes* for a line removed from the sample by hand (only when there is one) |
| `file`, document attributes | the document and its metadata |
| `position` | the position of the hit's first token in the corpus, counted from 0 |
| `left`, `node`, `right` | the left context, the hit, the right context (10 tokens each) |
| `A:Sense`, `A:Agent`… | for each coder and each dimension, the category chosen (empty if not coded) |
| `A:note` | the coder's note on the line |

**Excel** writes the same rows to an Excel workbook (`<project>.xlsx`, sheet **Coding**), laid
out as the concordance's, with the values of number attributes as numbers. Its sheet **Parameters**
records the project's name, the query, the corpus and subcorpus, the filter, the number of hits,
the sample, the coding scheme (each dimension with its categories), the coders and what each
column holds, and under **Changes** the earlier queries and the lines removed by hand.

**Project** writes the whole project as JSON: query, subcorpus, filter, seed, sample size,
Cochran's parameters if any, the coding scheme, the lines (positions and text), and every coder's
codes. Keep it with your data: with the same corpus, it lets anyone check or extend the coding.
**Import** reads such a file (see [Several coders](coding.md#several-coders)).

A **reading project** ([Reading projects](coding.md#reading-projects-coding-whole-documents)) is
exported with one row per passage or highlight and coder, after a first line with the project's
name and its documents:

| Column | Content |
|---|---|
| `coder`, `type` | the coder; *segment* (a coded passage) or *highlight* |
| `file`, document attributes | the document and its metadata |
| `start`, `end`, `tokens` | token positions within the document (from 0, end exclusive), and the length |
| `text` | the words of the passage |
| `Stance`, `Agent`… | for each dimension, the category of the passage (empty if none) |
| `colour`, `note` | the colour of a highlight; the coder's note |
| `document read` | *yes* if the coder marked the document as read |

Its **Project** file holds the documents (selection, seed), the scheme and every coder's passages,
highlights and documents read.

## Reporting

For a reproducible analysis, report with your results:

- the corpus (name, number of documents and tokens, annotation pipeline and model, shown in
  **Corpus info**), and any excluded documents;
- the query (in CQL, as shown in the query bar or the summary lines), the subcorpus and any filter;
- the counting unit (tokens, words) and the base of relative frequencies;
- the options of the analysis (range, thresholds, statistics, counting model);
- for samples and coding: the seed, the sample size and how it was chosen.

The summary lines of each page give most of this; the CSV files record it in their first lines,
the Excel workbooks in their **Parameters** sheet.
