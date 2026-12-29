# Creating corpora

A corpus is a set of documents, each made of tokens annotated with a lemma, a fine-grained tag and
a Universal part of speech, and divided into sentences. The application creates corpora on the
**Corpora** page, in five ways: by annotating document files (plain text, Word, PowerPoint, Excel,
PDF, HTML), by annotating web pages downloaded for the purpose, by annotating the rows of a table
(CSV or TSV), by importing a corpus annotated by Sketch Engine, or by importing a corpus archive
written by Lexidion Lab on another computer.

![The Corpora page](../../app/static/manual/img/corpora.webp)

## The list of corpora

The table at the top lists your corpora: number of tokens and documents, annotation (for example
*spaCy en_core_web_sm*), language, date of the build, size on disk and **Fast search** (whether the
corpus has an inverted index). For each corpus:

- **Open** makes it the current corpus (the corpus selector in the top bar does the same). In a
  browser, each window or tab keeps its own corpus, subcorpus and query, so two of them can show
  two corpora; a new one starts with those used last.
- **Archive** downloads the corpus as one `.zip` file, to import it on another computer (see
  [From an archive](#from-an-archive)).
- **Rename** changes the name shown in the application. The folder on disk keeps its name.
- **Re-annotate…** annotates the corpus again with the other pipeline (spaCy, or unitok +
  TreeTagger), as a new corpus (see [Re-annotating a corpus](#re-annotating-a-corpus)).
- **Delete** removes the corpus, its subcorpora, metadata settings and coding projects, after a
  confirmation. This cannot be undone.
- **Fast search › Add** builds the inverted index of a corpus that does not have one (see
  [below](#fast-search)).
- **Semantic tags › Add** adds USAS semantic tags to an English or French corpus (see
  [Semantic tags](#semantic-tags-usas)).

## Preparing your texts

- **One file per document** (speech, chapter, letter, article…). The files can be in sub-folders,
  and in any of the formats below, mixed.
- **Paragraphs.** A sentence never runs across two paragraphs: the annotation segments sentences
  inside each paragraph.
- **What to remove.** Everything that is read from a file is annotated and counted: headers, page
  numbers, notes, speaker names. Remove what you do not want to analyse before building the
  corpus.

| Format | What is read | Paragraphs |
|---|---|---|
| `.txt` | the whole file, in any encoding [described below](#encodings) (UTF-8 is the safest) | each non-empty line; a text whose lines are broken in mid-sentence should be re-flowed first |
| `.docx` (Word) | the main text, tables included, in document order; text boxes after the paragraph they are anchored to | each paragraph, each cell paragraph of a table; a manual line break starts a new one |
| `.pptx` (PowerPoint) | the text of the slides' shapes, slide by slide in the presentation's order | each text paragraph |
| `.xlsx` (Excel) | every cell that holds text, sheet by sheet in the workbook's order, row by row (for example a column of survey answers); numbers, dates and numeric results of formulas are left out | each cell |
| `.pdf` | the text layer of each page, in page order | a block of lines separated from the next by a vertical gap larger than the line spacing; the lines of a block are joined with a space |
| `.html`, `.htm` | a saved web page, read as described in [From web pages](#from-web-pages) | each block element (`<p>`, `<li>`, `<h1>`…) |

Left out of Word files: headers, footers, footnotes, endnotes, comments and deleted text (tracked
changes; inserted text is kept). Left out of PowerPoint files: speaker notes. In a PDF, running
headers and footers, page numbers and footnotes are part of the text layer and are kept; a scanned
PDF without a text layer gives no text (there is no optical character recognition), and a word
hyphenated at the end of a line stays in two parts (*infor- mation*). Check a PDF's text by copying
it from a PDF reader: what you get is what is annotated. A file that cannot be read (damaged, or
protected by a password) becomes an empty document, and the task's log names it. The older binary
formats `.doc`, `.ppt` and `.xls` are not read: save them as `.docx`, `.pptx` or `.xlsx` first.
- **File names** identify documents in the application (concordance lines, tables). A date in
  the file name can become metadata (see below).

### Where metadata comes from

Document attributes (metadata) come from three sources, combined in this order (a later source
overrides an earlier one):

| Source | Becomes | Example |
|---|---|---|
| The sub-folders a file is in | one attribute per folder level, named in **Names of the sub-folder levels** | `hugo\miserables\ch01.txt` with `author,work` gives author = hugo, work = miserables |
| A date in the file name | `date` (YYYY-MM-DD) and `year`, or `year` only | `1862-04-03_preface.txt`, `18620403.txt`, `Balzac_1835.txt` |
| A metadata table (CSV) | any attributes | see below |

**Folder levels.** The names are given outermost first, separated by commas. If you leave the field
empty, the first folder level is called `folder`.

**Dates in file names.** A year is a number from 1000 to 2099 that is not glued to a preceding
letter or digit: `Balzac_1835.txt` gives 1835, `ch2003.txt` gives nothing. A full date is a year
followed by a month and a day, with `-`, `_`, `.` or nothing in between (`1862-04-03`,
`1862_04_03`, `18620403`), and must exist in the calendar. Untick **Read dates and years in file
names** if your file names contain numbers that are not dates.

**The metadata table** is a CSV file with a header line and a column
named `file`. Its columns may be separated by commas, semicolons (as Excel writes them in French) or tabs,
and its encoding is recognised as for texts. The `file` column holds the file name (with or without its extension, or its path relative to
the folder). Every other column becomes an attribute. A `date` column in the form YYYY, YYYY-MM or
YYYY-MM-DD also sets `year`. Empty cells are ignored.

A row whose `file` value contains a folder (`1862/speech.txt`) applies to that document only; a value
without a folder applies to every document of that name that has no row of its own.
It must be the document's name exactly, apart from the extension: `pickman_s_model` does not match `pickmans_model.txt`, nor `Abc` `abc.txt`. The only
tolerance is Unicode normalisation (NFC), so that a letter typed precomposed (`ï`) matches the same
letter stored as a base letter plus a combining accent (`i` + `¨`), as macOS writes file names. After
the build, **Corpus info** lists the documents that found no row (their table attributes are empty,
shown as *(none)*) and the rows that found no document; the task's log names them too. Correct the
table or the file names, then build the corpus again (**Re-annotate…** keeps the documents'
metadata and does not read the table again).

```
file,author,work,year,genre
ch01.txt,Hugo,Les Misérables,1862,novel
ch02.txt,Hugo,Les Misérables,1862,novel
```

After the build, you can rename attributes, set their types (category, number, date, text) and
declare how documents are nested (chapters in works, works in authors): see
[Document metadata](metadata.md).

### Encodings

A byte-order mark at the start of a `.txt`, `.csv` or vertical file decides (UTF-8,
UTF-16 or UTF-32). Without one, the file is read as UTF-8 if all its bytes are valid UTF-8, as UTF-16 if it has
the zero bytes of that encoding, and otherwise as Windows-1252, the encoding of older Western European Windows
programs. That last choice is a guess, since every byte means something in Windows-1252: a text in another old
encoding (Windows-1251 for Russian, Mac Roman) would come out with wrong letters. So every file
not read as UTF-8 is named in the task's log and under **Corpus info**: open one and check its accents. A file that is
nearly all UTF-8 with a few invalid bytes is kept as UTF-8, each invalid byte is shown as �, and the file is
listed too. Web pages follow their declared encoding, unless their bytes contradict it.

## From files

1. On the **Corpora** page, choose the tab **From files**.
2. **Folder of documents**: click **Browse…** and choose the folder (or type its path). The line
   below shows how many documents were found, of which type, their total size, how many
   sub-folder levels they are in and how many have a date or a year in their name. The corpus
   name is filled in with the folder's name.
3. **Names of the sub-folder levels** (optional): for example `author,work`.
4. **Metadata table** (optional): **Browse…** to a CSV file. The line below shows its number of rows
   and its columns, with the separator and encoding when they are not commas and UTF-8, or warns if there is no `file` column.
5. **Corpus name**: the name shown in the application. A new name creates a new corpus; the name
   of an existing corpus replaces it, after a confirmation (its subcorpora and metadata settings
   are kept, since they are defined by metadata, not by document numbers).
6. **Language**: English or French.
7. **Annotation**: spaCy (included), or unitok + TreeTagger (available once you have added them,
   see [below](#treetagger-and-unitok)).
8. **Keep hyphenated words as one token**: ticked by default (see below).
9. Click **Create the corpus**. The build runs as a task (see [Tasks](#tasks)).

## From web pages

1. Choose the tab **From web pages**.
2. **Addresses of the pages**: one address per line (`https://` may be left out).
3. **Also the pages they link to on the same site (depth 1)** (optional), and the **maximum number
   of pages** in all (200 by default).
4. **Corpus name**, **Language**, **Annotation** and **Keep hyphenated words as one token**, as for
   files; then **Create the corpus**.

The task first downloads the pages, then annotates them. Each page is one document, with the
metadata `url` (its address after any redirection), `site` (the host name), `title` (the page's
`<title>`, or else its first `<h1>`), `date` (the publication date, when the page declares one in a
`<meta>` element such as `article:published_time`, or in a `<time datetime>` element; `year` is
derived from it), `lang` (the `lang` attribute of `<html>`), `depth` (0 for a listed page, 1 for a
linked one) and `fetched` (the time of the download, UTC). The pages' text and this table are kept
in the corpus's folder (`index/sources/pages`), so that the corpus can be documented and built
again as it was.

**The text of a page.** Scripts, styles, forms, buttons, navigation menus (`<nav>`), headers
(`<header>`), footers (`<footer>`), sidebars (`<aside>`) and hidden elements are left out. When the
page marks its main content (`<main>`, or else `<article>`), only that content is kept: on most
news sites and blogs, this removes menus, banners, related links and comments. Otherwise the text
of the whole page body is kept, and boilerplate may remain. Each block element (paragraph, list
item, heading, table cell) is a paragraph.

**Which pages.** With depth 1, the links of each listed page (menus included) to pages of the same
site (same scheme, host and port) are followed once each, in the order they appear in the page;
links to other sites, to files that are not web pages (PDF, images…) and pages linked from linked
pages (depth 2) are not. A page reached twice (the same address after redirection, or the same
text) is kept once. The program identifies itself as `Lexidion` and follows the site's
`robots.txt` for the linked pages (the listed pages are downloaded as a browser would download
them), and waits one second between two requests to the same site.

> [!NOTE]
> Downloading pages for a corpus is subject to the sites' terms of use and to copyright law (in the
> European Union, the text and data mining exceptions of Directive (EU) 2019/790, articles 3 and
> 4). Keep the `url` and `fetched` metadata to document the corpus.

### spaCy annotation

spaCy ([Honnibal et al. 2020](references.md#honnibal2020)) is included with its small models
`en_core_web_sm` 3.8.0 (English) and `fr_core_news_sm` 3.8.0 (French). It gives each token:

| Attribute | English | French |
|---|---|---|
| `word` | the form as in the text | same |
| `lc` | the form in lower case | same |
| `lemma` | spaCy's lemma | same |
| `tag` | Penn Treebank tag (`NN`, `VBD`, `JJ`…) | the Universal POS (the French model has no finer tagset) |
| `pos` | Universal POS (`NOUN`, `VERB`…; [Petrov et al. 2012](references.md#petrov2012)) | same |

Sentences come from the models' sentence segmenter, within each line. Morphological features are
not indexed. With English texts, spaCy splits contractions (*don't* → *do* + *n't*) and
possessives (*America's* → *America* + *'s*).

**Hyphenated words.** By default, words joined by a hyphen (*God-fearing*, *faith-based*) stay one
token, as in Sketch Engine, and their lemma is their own form in lower case (proper nouns keep
their capitals), because spaCy's lemmatiser gives odd results on them (*god-feare*). Dashes between
words (*Government—we*) are still split. Untick the box to get spaCy's default behaviour, which
splits *God-fearing* into *God*, *-*, *fearing*.

**Speed and memory.** The build uses several worker processes (**Settings › spaCy worker
processes**: 0 = half of the logical processors, between 1 and 4). Each worker needs about
0.3–0.5 GB of memory. Expect roughly 10–20 minutes for 8–9 million words.

### unitok + TreeTagger annotation

This pipeline approximates the annotation that Sketch Engine applies to its own English corpora:
unitok tokenisation ([Michelfeit et al. 2014](references.md#michelfeit2014)) and TreeTagger
([Schmid 1994](references.md#schmid1994)), with Sketch Engine's modifications of the English
tagset (possessive tags `NNZ`, `NPZ`…, lemma *a* for *an*, lemma `[number]` for tokens with a
digit, among others). The `pos` attribute is derived from the tags by a fixed table. The full
list of rules, the tag-to-POS tables and a measure of the agreement with Sketch Engine are in the
repository's `docs/sketch-engine.md`.

For French, Sketch Engine's current corpora are tagged with FreeLing
([Padró & Stanilovsky 2012](references.md#padro2012)), not TreeTagger: the French TreeTagger
tagset is a different tagset, and only an import from Sketch Engine gives Sketch Engine's French
tags and lemmas.

## From a table

When the documents are the rows of a table (survey answers, articles exported from a press
database, posts collected by a script), the table itself can be the source: one row per document,
one column holding its text, the other columns holding its metadata.

```
id;author;year;text
a1;Hugo;1862;"First paragraph.
Second paragraph; with a semicolon."
a2;Sand;1832;A short text.
```

1. Choose the tab **From a table**.
2. **Table of documents**: **Browse…** to a CSV or TSV file. The line below shows its number of rows,
   its encoding, its separator, its columns, and how many rows have no text.
3. **Text column**: proposed is the column named `text`, `texte`, `content`, `contenu` or `body`
   (case ignored), or else the column whose cells are the longest on average.
4. **Document names**: proposed is a column named `file`, `filename`, `id`, `doc`, `doc_id` or
   `document` whose values are all filled in and all different; otherwise **row numbers**.
5. **Corpus name**, **Language**, **Annotation** and **Keep hyphenated words as one token**, as for
   files; then **Create the corpus**.

**How the table is read.**

- **Encoding.** UTF-8, with or without a byte-order mark; a file that is not valid UTF-8 is read as
  Windows-1252, the encoding of Excel's *CSV* format on Western European versions of Windows
  (Excel's *CSV UTF-8* format is UTF-8).
- **Separator.** A `.tsv` or `.tab` file is tab-separated. Otherwise the separator is the tab, the
  semicolon or the comma, whichever splits the first 50 rows into as many cells as the first row,
  with the most columns. Excel uses the semicolon where the comma is the decimal separator (French
  versions, for example).
- **Quotes.** As in RFC 4180 ([Shafranovich 2005](references.md#shafranovich2005)): a cell that
  contains the separator, a double quote or a line break is enclosed in double quotes, and a double
  quote inside it is doubled. Spreadsheet programs write cells this way.
- **Columns.** The first row names the columns. An empty name becomes `column 4` (its position);
  a repeated name becomes `id (2)`. A row with more filled cells than there are columns is an error,
  reported with its line number: a cell that contains the separator is probably not in quotes.
  Missing cells at the end of a row are empty.
- **Text.** The paragraphs of a document are the non-empty lines of its text cell, without spaces
  at their ends, as for a `.txt` file. Rows whose text cell is empty are skipped; the task's log gives
  their row numbers. Entirely empty rows are ignored.
- **Metadata.** Every other column becomes a document attribute, the names column included; empty
  cells are ignored. A `date` column in the form YYYY, YYYY-MM or YYYY-MM-DD also sets `year`. Dates
  are not read from document names. A column named `file` that is not the names column is renamed
  `file (table)`, since `file` is the document's file name.
- **Names.** Characters that file names cannot contain (`< > : " / \ | ? *`) become `_`; a name that
  Windows reserves for a device (`CON`, `NUL`, `COM1`…) gets a leading `_`; a repeated name gets
  ` (2)`, ` (3)`… (case is ignored when comparing names). Row numbers are a spreadsheet's: the first
  row (the column names) is row 1, so the first document is `row0002`. The `file` attribute is the
  name followed by `.txt`.
- **Order.** The documents keep the table's order.

Each text and a metadata table are written to the corpus's folder (`index/sources/table`), and the
corpus is built from them as from files. A separate metadata table cannot be added: the table's
columns are the metadata.

## From Sketch Engine

If your corpus is in Sketch Engine, you can download it with its tokens, tags and lemmas
(**Manage corpus › Download › vertical** in Sketch Engine; this works for your own corpora, not for
the preloaded ones) and import that file. The tokens, tags and lemmas are then exactly Sketch
Engine's.

1. Choose the tab **From Sketch Engine**.
2. **Vertical file**: **Browse…** to the downloaded file (or a folder of them). The line below shows
   the columns and the tagset detected.
3. **Names of the folder levels in the documents' file names** (optional): if you uploaded a folder
   structure to Sketch Engine (for example `Bush/2001/speech.txt`), `president,year` turns the
   levels into attributes.
4. **Structure that is the document** (optional): by default each `<doc>` is a document,
   or each `<text>` when the file has no `<doc>`. If it has neither, the line under the field names the structures
   found, and without a choice the whole file becomes one document. With
   `chapter`, each `<chapter>` becomes a document, and inherits the attributes of the structures
   around it (see [Document metadata](metadata.md)).
5. **Metadata table** and **Read dates in file names**: as for files, matched against the
   documents' `filename` (or `id`). An `id` made only of digits (`1850`) is a number in a series, not a
   year: it gives no date, and its type is *text*.
6. **Corpus name**, then **Create the corpus**.

Attribute values may be in double or single quotes (`<text id='a1'>`).

**What is copied, what is derived.** `word`, `tag` and `lemma` are copied (the lemma is the
*lempos* column without its final `-x` suffix: `nation-n` → *nation*). `lc` is the lower-cased
form. `pos` is derived from the tag with the same tables as the TreeTagger pipeline, unless a fourth
column holds Universal POS tags only, as in Lexidion Lab's own vertical export
([Exporting](exporting.md#the-corpus)): it is then copied. XML entities (`&amp;`, `&lt;`…) are
decoded when the file contains them and no bare `&`, `<` or `>` (Sketch Engine's exports are not
escaped). `<s>`
structures are sentences; `<g/>` (glue) means no space between two tokens. When Sketch Engine put
each file of an uploaded archive in an `<archive_file>` inside `<doc>`, each `<archive_file>` is a
document.

> [!NOTE]
> Sketch Engine's lemmas are not lower-cased (*American*, *I*), possessives are one token
> (*America's* is one token tagged `NPZ` with lemma *America*), and in French the lemmas of
> contracted forms contain `+` (*du* → *de+le*). In CQL, `+` is a regular-expression operator, so
> search such lemmas with `[lemma=="de+le"]` (literal comparison).

## From an archive

A **corpus archive** is a whole corpus in one `.zip` file: its index (tokens, annotation,
sentences, paragraphs, documents and their metadata), its metadata schema, its subcorpora, its
excluded documents and its coding projects. It moves a corpus to another computer, or keeps it as
it was analysed, for example with a publication. Download it with **Archive** in the list of corpora,
or with **Corpus info › Export the corpus › Corpus archive**.

To import an archive:

1. Choose the tab **From an archive**.
2. **Corpus archive**: **Browse…** to the `.zip` file. The line below shows the corpus's name, its
   numbers of documents and tokens, its attributes and language, what it contains besides the
   index, the version of Lexidion Lab that wrote it, and its size once unpacked.
3. **Corpus name**: filled in with the archive's corpus name. It must not be the name of an existing
   corpus: an import never replaces a corpus.
4. Click **Import the corpus**. The import runs as a task (see [Tasks](#tasks)).

The corpus is not annotated again: its tokens, tags, lemmas, sentences and document numbers are
those of the original, so its queries give the same results, and its coding projects, whose lines
are token positions, remain valid. The inverted index (see [Fast search](#fast-search)) is not in
the archive: the import computes it again. The pages of a corpus built from the web and the texts of
a corpus built from a table (`index/sources`) are not in the archive either.

**Checks.** An archive is a file that may come from someone else, so nothing in it is used before
it has been checked:

- the archive holds a manifest (`lexidion.json`; `corpus-workbench.json` in archives written before version 1.3.2) that lists every file with its size and
  SHA-256 checksum, and the version numbers of its layout (*archive format*) and of the index
  (*index format*). An archive whose formats are newer than this version of Lexidion Lab reads
  is refused, with a message to update the application. This version writes and reads archive
  format 1 and index format 1;
- every name in the archive must be a relative path to one of the files listed above: absolute
  paths, drive letters, backslashes, `..` (which would write outside the corpus's folder, the attack
  known as *zip slip*), symbolic links, encrypted files, repeated names and files that the manifest
  does not list are refused, and every file of the manifest must be present;
- the files must fit on the disk; each file is read no further than its size in the manifest (an
  archive that unpacks to far more than it declares, a *zip bomb*, cannot fill the disk), and its
  size and checksum must match the manifest's;
- the index must be consistent: one value per token in each attribute, values within the
  attribute's list of values, documents that cover all the tokens, metadata for each document.
  Numeric arrays are read without Python's *pickle* format, so a file cannot run code.

If a check fails, the task stops with the reason and nothing is added. The imported corpus's
`meta.json` records the archive's file name, the version that wrote it, the dates of writing and
import, and the corpus's original name.

## Re-annotating a corpus

**Re-annotate…** in the list of corpora annotates an existing corpus again, for example a corpus
annotated with spaCy with unitok + TreeTagger, or the reverse, without going back to the text
files. The text of each document is rebuilt from the corpus itself (its tokens, and what separated
each token from the next: nothing, a space or a line break), then tokenised, tagged and lemmatised
again. The result is a **new corpus**; the corpus you started from is not changed.

![Re-annotating a corpus](../../app/static/manual/img/reannotate.webp)

1. Click **Re-annotate…** on the corpus's row. The form shows its current annotation and counts,
   and **Start of the rebuilt text** lets you check the text that will be annotated.
2. **Name of the new corpus**: by default the name followed by *(spaCy)* or *(TreeTagger)*. It
   must differ from the names of the existing corpora.
3. **Language**: that of the corpus, by default.
4. **New annotation**: by default the pipeline the corpus does not have yet. unitok + TreeTagger
   is available once you have added them (see [below](#treetagger-and-unitok)); for spaCy, the
   option **Keep hyphenated words as one token** is the same as for files.
5. Click **Re-annotate**. The task (see [Tasks](#tasks)) ends with the number of tokens and of
   sentences before and after, and in [Corpus info](metadata.md) the new corpus says which corpus
   it was made from (*Re-annotated from*).

**What the new corpus keeps.** The documents, in the same order and with the same metadata; the
metadata settings (types, labels, levels); the subcorpora; the excluded documents
([Duplicates](duplicates.md)). Coding projects are not copied: their lines are positions of tokens,
which change with the tokenisation.

**What changes.** Everything that depends on the annotation: the tokenisation (spaCy splits
possessives, *America* + *'s*, where Sketch Engine's conventions keep *America's*, and the two
tokenisers differ elsewhere too), the sentence boundaries, the tags
(Penn Treebank for spaCy in English, Sketch Engine's TreeTagger tagset for unitok + TreeTagger),
and the lemmas. The number of tokens therefore changes, and with it every frequency and every
statistic computed on the corpus. **Compare two annotations** (see
[below](#comparing-two-annotations)) measures how far the two corpora agree.

**How exact is the rebuilt text?** It depends on how the corpus was made.

- **Built with spaCy from text files.** The text is the one spaCy annotated: each non-empty line,
  without its leading and trailing spaces. Only one detail is lost: white space other than a single
  space inside a line (two spaces, a tab) is rebuilt as two spaces, and is taken for a line break
  when a sentence starts right after it. Re-annotating such a corpus with spaCy on the computer
  that built it gives exactly the same index. On the demo corpus, built on another computer, the
  words, spaces, sentences and documents come out identical, and 11 tags of 222,252 differ.
- **Built with unitok + TreeTagger.** The tokens are glued as unitok found them, so the text is the
  original one, except for the characters that uninorm, run before unitok, normalised (it turns
  every dash into the en dash –, for example).
- **Imported from Sketch Engine.** Sketch Engine's exports mark the absence of space between two
  tokens (`<g/>`), so the spacing is exact. They usually have no paragraph marks (`<p>`): each
  document is then annotated as one paragraph (cut at the end of a sentence every 100,000
  characters or so), and the new annotation finds its own sentence boundaries.
- **Imported from a vertical file without `<g/>`.** The file does not say where the spaces were.
  The text is then rebuilt with punctuation rules (no space before a comma or a full stop, after
  an opening bracket, before *'s* or *n't*; in French, a space before *; : ! ?* and inside
  *« »*, none after *l'* or *qu'*), and the form warns that it is only an approximation of the
  original.

## Semantic tags (USAS)

The UCREL Semantic Analysis System (USAS; [Rayson et al. 2004](references.md#rayson2004)) assigns
each word a semantic field. Its tagset has 21 major discourse fields expanding into 232 category
labels ([Archer, Wilson & Rayson 2002](references.md#archer2002)): *E5-* Fear/shock,
*A5.1+* Evaluation: Good, *Z2* Geographical names, and so on. The application adds these tags with
PyMUSAS ([Moore et al. 2026](references.md#moore2026)) and its rule-based models for English and
French, as a sixth token attribute, `sem`. To add them:

- to a new corpus: tick **Add semantic tags** before **Create the corpus** (files, web pages or
  Sketch Engine import);
- to an existing corpus: **Semantic tags › Add** in the list of corpora. The corpus is not
  rebuilt: only `sem` is added to its index.

The corpus's language must be English or French. Tagging reads the word form, the lemma and the
Universal POS of each token, so it works with any annotation (spaCy, unitok + TreeTagger, Sketch
Engine). It runs at roughly 20,000 tokens per second with 4 worker processes (spaCy's setting is
used), i.e. about 8 minutes for 10 million tokens.

**How a token is tagged.** The tagger looks each token up in the model's lexicon. The English model
looks up the lemma, then the form, in single-word entries labelled with a Universal POS, and also
has a lexicon of multi-word expressions (*in front of*, *fear nothing*); the French model has a
single-word lexicon only. When several entries match, the longest expression wins, then an entry
with the token's POS over one without, then the lemma over the form. All the tokens of a
multi-word expression receive the expression's tag. Expressions never cross a sentence boundary.

**Departures from PyMUSAS.** Three changes, recorded in the corpus's `meta.json`
(`semantic_tags.adjustments`), correct errors found in the demonstration corpus:

1. *Deterministic choice* (both languages). When two matches have the same rank, PyMUSAS takes
   whichever comes first in a Python set, whose order changes from one run to the next: *Middle
   East* was `Z2` (template *Middle\_\* East\_\**) or `Z1mf` (template *\*\_PROPN \*\_PROPN*, any two
   proper nouns) depending on the run. The template that gives more words literally now wins, so
   the same corpus always gets the same tags.
2. *POS backoff* (English). spaCy follows Universal Dependencies, where *be*, *have* and *do* are
   `AUX`, possessive and relative words (*our*, *what*, relative *that*) are `PRON`, and *more*,
   *many*, *few* are often `ADJ`; the lexicon lists these words as `VERB`, `DET` and `DET`. With no
   entry for its own POS, PyMUSAS falls back on entries without POS, which may come from any part
   of speech: relative *that* became `A13.3` (Degree: Boosters, from *that* the adverb) and
   auxiliary *do* `S1.1.3+` (Participating, from *do* the noun, a party). A token without an entry
   for its POS now first takes the entry of the corresponding category (`AUX`→`VERB`,
   `PRON`→`DET`, `DET`→`PRON`, `ADP`→`SCONJ`, `SCONJ`→`ADP`/`ADV`, `CCONJ`→`SCONJ`/`ADV`,
   `ADJ`→`DET`): relative *that* is `Z5` (grammatical bin), as with CLAWS-based USAS, *do* `A1.1.1`,
   *more jobs* `N5++`.
3. *One template left out* (English). *\*\_VERB \*\_PRON* (any verb followed by any pronoun) is
   tagged `A5.4+` (Evaluation: Authentic) in the lexicon: it gave that tag to *let me*,
   *tell you*, *protect our*, *fear nothing*… 7,162 tokens (3.2%) of the demonstration corpus. It is
   not used.

Together they change 9,867 tags (4.4%) of the demonstration corpus.

**What `sem` holds.** A lexicon entry lists the token's possible tags, most likely first; `sem` holds
the first one only, without disambiguation in context (the other tags are discarded). Its values:

| Value | Meaning |
|---|---|
| a USAS tag | `E5-`, `A5.1+`, `S2.1f`… |
| a portmanteau tag | `W3/M4`: the word belongs to both categories (Geographical terms / Sailing, swimming) |
| `+`, `-` | the positive or negative pole of a scale: `A5.1+` Good, `A5.1-` Bad; doubled and tripled for comparatives and superlatives (`A5.1+++` *best*) |
| suffixes `m`, `f`, `n` | male, female, neuter (`Z1mf` personal name, male or female) |
| suffixes `c`, `i`, `%`, `@` | potential antecedent of conceptual anaphor; semantic idiom; rarity markers 1 and 2 |
| `Z99` | not in the lexicon (unmatched) |
| `PUNCT`, `NUM` | punctuation; a number not in the lexicon |

Tables and tooltips show the meaning of each tag (from UCREL's list of
[subcategories](https://ucrel.lancs.ac.uk/usas/semtags_subcategories.txt)). A few tags of the
English multi-word lexicon are not in that list (`Df`): they are shown as *not in the USAS tagset*.

**Using the tags.** `sem` works everywhere an attribute is accepted:

- in CQL: `[sem="E5-"]` (fear, shock), `[sem="A5\.1\+.*"]` (good, with any intensity or suffix),
  `[sem="E5.*" & pos="ADJ"]`;
- as the Show attribute of the concordance (**View › Show › word + semantic tag**), in sorting and frequency
  breakdowns, word lists and collocations (collocates by semantic tag);
- in [Keywords](keywords.md#key-semantic-domains), where **Items › semantic tags** gives key
  semantic domains ([Rayson 2008](references.md#rayson2008)).

**Corpus info** gives the tagger, the model and the share of unmatched tokens (`Z99`): about 1% on
the demonstration corpus.

> [!WARNING]
> The tags are assigned without word sense disambiguation: *war* is always `G3` (Warfare), never
> `S7.3` (Competition), and *come* always `M1` (Moving, coming and going). Precision is therefore
> lower for polysemous words. Words with no entry for their part of speech, even after the
> backoff above, take an entry without POS, which may belong to another sense. Some multi-word
> matches are spurious (*front of the house* is read as one expression
> in *in front of the house*). Check the concordance of a tag before interpreting its frequency.

> [!NOTE]
> The models (pymusas-models 0.3.3, by the UCREL Research Centre, Lancaster University) are
> distributed under the Creative Commons licence
> [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): non-commercial use, with
> attribution. PyMUSAS itself is under the Apache 2.0 licence.

## Tasks

A build runs in the background as a **task**, listed at the top of the page with its progress
(documents annotated, for spaCy), the current step, the elapsed time and a **Cancel** button.
**Details** shows the full output of the build. If it fails, the error is shown in red.

- The new index is written next to the old one and replaces it only when the task has succeeded:
  a failed or cancelled rebuild leaves the corpus as it was, and a failed new corpus leaves
  nothing behind.
- One task runs at a time; the others wait their turn.
- You can keep working with other corpora while a task runs. Closing the window asks for a
  confirmation and cancels the task.

## Fast search

The **inverted index** (*Fast search*) stores, for each value of each attribute, the positions of
its tokens. A query then reads only the positions of the values it needs instead of scanning the
whole corpus. It never changes the results, only the speed, and it takes about 4 bytes per token
and attribute on disk (about 200 MB for 10 million tokens). New corpora get it automatically;
**Add** builds it for an older corpus. Corpora of a few million tokens are fast enough without it;
it matters for queries with gaps (`[]{3,10}`) on large corpora.

## TreeTagger and unitok

TreeTagger and unitok cannot be included in the application: TreeTagger's licence does not allow
redistribution (it allows research, teaching and evaluation; commercial use needs a licence from
its author), and unitok is distributed by its authors only. To use them:

1. Download, without unpacking anything:
   - from the [TreeTagger page](https://www.cis.uni-muenchen.de/~schmid/tools/TreeTagger/): the
     Windows package (`tree-tagger-windows-3.2.3a.zip` at the time of writing) and the parameter
     files `english.par.gz` and/or `french.par.gz`;
   - from [corpus.tools](https://corpus.tools/wiki/Downloads): `unitok-4.0.tar.gz`.
2. In **Settings**, click **Add downloaded files…** and select all the files at once. The
   application unpacks TreeTagger into `%LOCALAPPDATA%\Lexidion\tools\TreeTagger`, the
   parameter files into its `lib` folder and unitok into `…\tools\unitok`, and fills in both
   folders. The lines under the folders say which languages are ready.

If you already have them unpacked (for example in `C:\TreeTagger` and `C:\tools\unitok-4.0`), give
these folders instead and click **Save settings**.

> [!WARNING]
> The Python package called `unitok` on PyPI is an unrelated project. Use the archive from
> corpus.tools.

## Comparing two annotations

**Compare two annotations** (bottom right of the page) measures how far two annotations of the
same texts agree: for example your unitok + TreeTagger corpus and the Sketch Engine export of the
same files. Choose the corpus, then the reference (another corpus, or a vertical file), and click
**Compare**. Documents are matched by file name and their tokens aligned; the report gives the
proportion of identical tokens, the agreement of tags and lemmas on aligned tokens, the precision
and recall of sentence boundaries, and the most frequent differences.

## Limits

- Languages: English and French for annotation in the application. Corpora in other languages can
  be imported from Sketch Engine; the [Patterns](patterns.md) tool is defined for English only.
- The annotation is automatic and has errors. spaCy's small models are fast but less accurate than
  larger ones; tags and lemmas of rare words, proper nouns and non-standard spelling are the least
  reliable. Check a sample of the concordance before relying on a tag or a lemma in a query.
- Counts depend on tokenisation: spaCy and Sketch Engine do not split the same strings (*don't*,
  *America's*), so frequencies of some items differ between the two (see
  [Glossary: token](glossary.md#token)).
