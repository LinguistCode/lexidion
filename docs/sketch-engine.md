# Sketch Engine tokenisation, tags and lemmas

There are two ways to give a corpus the tokenisation, tags and lemmas of Sketch Engine (SkE):

| | `import_vertical.py` (recommended) | `build_corpus.py --pipeline treetagger` |
|---|---|---|
| Source | the corpus exported from SkE as a vertical file | your `.txt` files, annotated on your machine |
| Tokens, tags, lemmas | **identical** to SkE (copied) | approximation (see §3.4) |
| Languages | any language SkE annotates | English, French |
| Needs | a SkE account; the corpus compiled in SkE | TreeTagger and unitok installed locally |

spaCy remains the default of `build_corpus.py`.

## 1. What Sketch Engine uses (checked 2026-12-15)

- **Pipeline.** Normalisation (uninorm), tokenisation (unitok), sentence segmentation, then a
  language-specific tagger and lemmatiser (Kostka & Medveď 2023).
- **English.** enTenTen21 and the other current English corpora use the "TreeTagger pipeline
  version 3.1" ([enTenTen page](https://www.sketchengine.eu/ententen-corpus/)). The tagset is
  TreeTagger's Penn-based English tagset with SkE modifications
  ([tagset page](https://www.sketchengine.eu/?p=11808)):
  - possessive tags `NNZ`, `NNSZ`, `NPZ`, `NPSZ`, `CDZ`, and `Z` for `POS`;
  - `PPZ` for `PP$` and `WPZ` for `WP$`;
  - *a*/*an* → lemma *a*, and *would* → lemma *would*.

  The SkE parameter file is not distributed.
- **French.** frTenTen17, frTenTen20 and frTenTen23 are annotated with **FreeLing** (pipeline v2,
  then v3), using FreeLing's EAGLES-based positional tags (`NCFS000`, `VMIP3S0`, `Fc`, …). Only
  frTenTen12 used TreeTagger ([frTenTen page](https://www.sketchengine.eu/frtenten-french-corpus/);
  [French FreeLing tagset](https://www.sketchengine.eu/french-freeling-part-of-speech-tagset/)).
- **Export.** User corpora, but not preloaded corpora, can be downloaded as a vertical file with
  tags and lemmas: *Manage corpus › Download › vertical*
  ([SkE guide](https://www.sketchengine.eu/?p=13959)).

## 2. Importing a Sketch Engine export

```bash
python import_vertical.py --input corpus.vert --data data --name "Presidents (SkE)" \
    [--metadata metadata.csv] [--folder-attr president,year] [--doc-struct chapter] [--no-filename-dates]
```

`--doc-struct` makes another structure than `<doc>` the document (e.g. chapters inside works);
see [metadata.md](metadata.md) for this option, file-name dates and the metadata schema.

### 2.1 Format

Observed in two exports (English, French), 2026-12-15:

- **English token lines.** Three columns: `word`, `tag`, `lempos`.
- **French token lines.** Eight columns. The first three are again `word`, `tag`, `lempos`; the
  other five are ignored.
- **Lempos.** A lempos is a lemma followed by `-` and one letter (`nation-n`, `the-x`,
  `de+le-i`). The columns and the lempos suffix are detected automatically. `--columns`
  overrides the detection, for example `--columns word,lemma,tag`.
- **Structures.**
  - `<doc>` is the document unit (`<text>` if the file has no `<doc>`). Its attributes become metadata.
  - `<archive_file>`: SkE puts one inside `<doc>` for each file of an uploaded `.zip`. In that
    case each `<archive_file>` is a document, and the outer attributes are kept with a `doc.`
    prefix.
  - `<s>` is the sentence unit.
  - `<g/>` (glue) means no space between two tokens.
  - `<p>` and `<head>` end a line.
- **Metadata.** A date in the document's `filename` gives `date` and `year`. `--metadata` and
  `--folder-attr` work as in `build_corpus.py`, and are matched against `filename` (or `id`).

### 2.2 What is copied, what is derived

| Attribute | Source |
|---|---|
| `word`, `tag`, `lemma` | copied verbatim; the lemma is the lempos minus its last `-x` |
| `lc` | `word.lower()` (Python's Unicode lower-casing) |
| `pos` | Universal POS derived from `tag` (§4); the app needs it for punctuation, numbers and word classes |

### 2.3 Validation on the English export

The export is `corpus_these_v3.vert`: 177 MB, the three presidents, built 2026-12-15.

- **Size.** 3,326 documents and 10,037,548 tokens: the 1,796 `<doc>` and 1,540 `<archive_file>`
  structures give 3,326 documents, and every token line is imported. The import takes 24 s.
- **Sentences.** 574,243, against 574,241 `<s>`. In two places an `<s>` in the export runs across
  an `</archive_file><archive_file>` boundary, so it spans two speeches. The importer splits it
  there, because a sentence cannot span documents.
- **App.** Every API endpoint answers on this index. The pattern analyses give the same counts
  through the Python path and through the CQL they display (for example *decision* N to-inf:
  302 and 302).

### 2.4 Points to know

- **Lemma rules are SkE's.**
  - Lemmas are not lower-cased: *American* JJ → *American*, *I* → *I*.
  - Unknown words keep their form as lemma.
  - Tokens containing a digit have the lemma `[number]`. Roman numerals keep TreeTagger's
    `@card@`.
- **Possessives are one token.** *America's* is one token tagged `NPZ`, with lemma *America*.
  A query for the lemma *nation* therefore also finds *nation's*, while `[word="'s"]` finds only
  clitic *'s* (*it 's*, 86,994 × `VBZ`) and 863 `Z` tokens.
- **`+` in French lemmas.** FreeLing lemmas of contracted forms contain `+` (*du* → *de+le*). In
  CQL, `=` is a regular expression, so use `[lemma=="de+le"]` (literal match) or
  `[lemma="de\+le"]`.

## 3. Local pipeline: unitok + TreeTagger

```bash
python build_corpus.py --input ~/corpus --data data --name "Corpus (TT)" \
    --pipeline treetagger --language en --treetagger ~/treetagger --unitok ~/unitok-4.0
```

### 3.1 Installation (on the laptop; the NAS is not involved)

- **TreeTagger** ([download page](https://www.cis.uni-muenchen.de/~schmid/tools/TreeTagger/)):
  the package for your system, plus the parameter files, which are downloaded separately:
  - `english.par.gz` (Penn tagset, UTF-8) and/or `french.par.gz` (UTF-8);
  - unpack each into the package's `lib/` folder as `english.par` and `french.par`.

  The licence allows research, teaching and evaluation; commercial use needs a licence from the
  author. TreeTagger cannot be redistributed, so it is not bundled here.
- **unitok 4.0** (`unitok-4.0.tar.gz` from [corpus.tools](https://corpus.tools/wiki/Downloads),
  Mozilla Public License 2.0):
  - It contains `uninorm.py`, `unitok.py` and `configs/` (`english.py`, `french.py`, …).
  - The pipeline runs `python uninorm.py | python unitok.py --trim 100 configs/<language>.py`.
    This is the usage given in unitok's README.
  - **The PyPI package named `unitok` is an unrelated project: do not `pip install unitok`.**

**Windows app**: no command line is needed. Download the TreeTagger package, the parameter files
and unitok, and add the downloaded files on the *Corpora* page (Settings › *Add downloaded
files…*); the app unpacks them and sets the folders. Then choose *unitok + TreeTagger* when
creating a corpus. See [windows-app.md](windows-app.md) §5.

**Windows, from the source code** (the Linux TreeTagger binary does not run there):

1. Download `tree-tagger-windows-3.2.3a.zip` from the TreeTagger page and unpack it to
   `C:\TreeTagger`, so that `C:\TreeTagger\bin\tree-tagger.exe` exists. Whatever `INSTALL.txt` says
   about `PATH` is optional here, because the folder is passed with `--treetagger`.
2. Download `english.par.gz` and `french.par.gz`, decompress them with 7-Zip (Windows' built-in `tar`
   cannot open a lone `.gz` file), and put `english.par` and
   `french.par` in `C:\TreeTagger\lib\`.
3. Unpack unitok in a terminal (`tar` is built into Windows 10 and 11):
   `mkdir C:\tools` then `tar -xzf unitok-4.0.tar.gz -C C:\tools`. This gives `C:\tools\unitok-4.0\unitok.py`.
4. In the app folder, with the environment created by `build_index_windows.bat`
   (`uv pip install -r requirements-build.txt` is enough: spaCy is not used by this pipeline):

   ```bat
   .venv\Scripts\python build_corpus.py --input C:\corpus --data data --name "Corpus (TT)" ^
       --folder-attr president --pipeline treetagger --language en ^
       --treetagger C:\TreeTagger --unitok C:\tools\unitok-4.0
   ```

   Use `--language fr` for French. unitok and uninorm are run with `PYTHONUTF8=1`. Without it,
   Python reads and writes the pipes in the Windows ANSI code page, and non-ASCII characters
   fail.

**Linux and macOS:** unpack the TreeTagger package and the parameter files the same way, then
pass the folders with `--treetagger ~/treetagger --unitok ~/unitok-4.0`.

### 3.2 Steps

1. Each text becomes `<doc>`, with one `<p>` per non-empty line, as in the spaCy pipeline.
   `<` and `>` in the text are escaped as entities.
2. The text goes through `uninorm | unitok`.
3. Clitics that unitok left attached are split, glued to the previous token:
   - English: *it's* → *it* *'s*, *don't* → *do* *n't*, *can't* → *ca* *n't*, *taxpayers'* →
     *taxpayers* *'*.
   - French: *l'homme* → *l'* *homme*, *qu'il* → *qu'* *il*.

   unitok 4.0 already splits English clitics and French elisions, so this step only matters
   with a configuration that does not. In French, *aujourd ' hui* (three tokens from unitok's
   French configuration) is re-joined as *aujourd'hui*.
4. Tagging runs `tree-tagger -quiet -token -lemma -sgml -no-unknown <language>.par`.
5. SkE conventions are applied (table below). For both languages, an unknown lemma becomes the
   word form, and an ambiguous lemma `a|b` becomes `a`.
6. A sentence ends after `SENT` and at each paragraph end. A closing quote or bracket glued to the
   final mark (*said so."*), and the dots of a spaced ellipsis (*. . .*), stay in the sentence they
   close, as in SkE's segmentation.

| Rule (English) | Evidence |
|---|---|
| noun/number + glued possessive `'s`/`'` tagged `POS` → one token, tag `NNZ`, `NNSZ`, `NPZ`, `NPSZ`, `CDZ`, lemma of the noun | tagset page (tags); in the export, 22,943 such tokens, e.g. *Nation's* NNZ *nation*, *taxpayers'* NNSZ *taxpayer*, *Let's* NPZ *Let* (a TreeTagger NP error merged the same way) |
| other `POS` → `Z`; `PP$` → `PPZ`; `WP$` → `WPZ` | tagset page (2016 changelog) |
| lemma of *an* (DT) → *a* | tagset page; in the export, 21,496/21,496 *an* → *a*, but *An* → *an* (324), so the rule is case-sensitive |
| lemma of *would*, *'d* (MD) → *would* | tagset page; in the export, 13,326 and 4,287 tokens |
| lemma of the en dash *–* → *-* | in the export, 38,804/38,804 tokens (uninorm maps every dash to the en dash) |
| lemma `@card@`/`@ord@` → `[number]` when the token has a digit | in the export, all 56,487 `[number]` lemmas are on tokens with a digit, and the 15 Roman numerals tagged CD keep `@card@` |

### 3.3 Verification with the real tools (2026-12-15)

The tools were unitok 4.0 and TreeTagger 3.2.5 for Linux, with the copies supplied by the user.
`english.par` and `french.par` were not available. To run the real tagger, a test model was
trained with `train-tree-tagger` on the user's own Sketch Engine export:

- the training data were the export's tokens with SkE's tags, converted back to TreeTagger's
  form (NNZ → NN + POS, Z → POS, PPZ → PP$, `[number]` → `@card@`);
- the model was trained on about 3 M tokens taken from 90 % of the documents;
- the other 10 % (333 documents, 1,018,386 tokens) were held out for evaluation;
- for each held-out document, the text was rebuilt from the export (tokens joined according to
  `<g/>`), annotated with `build_corpus.py --pipeline treetagger`, and aligned token by token
  with the export (`difflib`).

| | English (333 documents) | French (5 documents) |
|---|---|---|
| Tokens identical to SkE | 99.92 % of 1,018,386 | 99.69 % of 44,079 |
| Sentence boundaries in common (precision / recall) | 99.60 % / 99.92 % | |
| Tags identical, on aligned tokens | 97.14 % | (not meaningful, see below) |
| Lemmas identical, on aligned tokens | 99.39 % | (not meaningful) |

How to read these figures:

- **Tokenisation is the figure that holds** for the real `english.par`, since it does not depend
  on the tagger.
- **English differences.** The remaining English token differences are almost all possessives
  (*Nation's* vs *Nation 's*): the merge depends on the tagger tagging *'s* as `POS`.
- **French differences.** The remaining French differences follow FreeLing's tokenisation, not
  unitok's: *« »* kept (uninorm turns them into `"`), *l'on*, *jusqu'à*, *est-il* kept whole.
- **Tags and lemmas are an optimistic bound.** The test model was trained on SkE annotation of
  the same genre and speakers, so these figures overestimate what the public `english.par` will
  give.
- **French tags and lemmas are not measured.** The French export is tagged with FreeLing, so the
  French test model is not a TreeTagger French model.

Before the rule on closing quotes (§3.2, step 6), about 3 % of the English sentence boundaries
differed: SkE ends *said so."* after the quote, the pipeline ended it before. On the full
corpus built on Windows with the public `english.par` (2026-12-15, before that rule), the counts
were 10,037,261 tokens and 583,447 sentences, against 10,037,548 and 574,241 in the export.

To measure agreement on your own texts, build them with the pipeline and compare with the SkE
export of the same files:

```bash
python compare_indexes.py data/corpora/corpus-tt corpus.vert
```

This matches documents by file name, aligns the tokens of each pair (`difflib.SequenceMatcher`),
and reports token identity, tag and lemma agreement on aligned tokens, sentence-boundary precision
and recall, and the most frequent differences.

Also tested:

- `tests/test_annotation.py` covers the plumbing (markup, glue, document order, metadata), the
  clitic splitting and every post-processing rule, using stand-ins for the tools
  (`tests/fake_tools`).
- `test_real_unitok` checks the tokens produced by the real unitok. It runs when
  `CORPUS_TEST_UNITOK` points to an unpacked unitok-4.0, and is skipped in CI.

Not verified: the Windows build of TreeTagger. Its options are the same as on Linux, but no
Windows machine was available.

### 3.4 Known differences from SkE

- **English.**
  - The SkE parameter file was retrained ("updated model", 2020 changelog) and is not public.
    With the public `english.par`, tags and lemmas therefore differ on some tokens. The
    proportion is not measured yet: `compare_indexes.py` (§3.3) gives it for your corpus.
  - In SkE, *to* is `IN` when it is a preposition and `TO` only before an infinitive. The public
    parameter file tags every *to* `TO`.
- **French.** SkE's current French corpora use FreeLing, so the TreeTagger French tagset (Stein)
  is a different tagset (`NOM`, `VER:pres`, `DET:ART`, …), not an approximation of it.
  Tokenisation also differs slightly (§3.3). For French, the import (§2) is the only way to
  obtain SkE's tags and lemmas.
- **Sentence segmentation.** SkE has its own sentence-segmentation step. Here, a sentence ends
  after `SENT` and at paragraph ends.

## 4. Universal POS derived from the tags (`annotation/tagsets.py`)

UPOS values follow Universal Dependencies (Petrov, Das & McDonald 2012; de Marneffe et al. 2021).
The mapping uses tags only, with closed-class lemmas and the next tokens for auxiliaries. It is
therefore an approximation of what a UD annotator would assign.

### English TreeTagger tagset (public and SkE)

| Tags | UPOS |
|---|---|
| NN, NNS, NNZ, NNSZ | NOUN |
| NP, NPS, NPZ, NPSZ | PROPN |
| VV* | VERB |
| VB* (*be*) | AUX |
| VH* (*have*) | AUX before a past participle (VVN, VBN, VHN), up to 3 adverbs, pronouns or EX in between; otherwise VERB |
| MD | AUX |
| JJ* | ADJ |
| RB*, WRB | ADV |
| DT, PDT | DET |
| PP, PPZ, PP$, WP, WPZ, WP$, WDT, EX | PRON |
| IN | ADP |
| IN/that | SCONJ |
| RP | ADP |
| TO, Z, POS | PART |
| CC | CCONJ |
| CD, CDZ | NUM |
| UH | INTJ |
| SYM, $, # | SYM |
| SENT and punctuation tags | PUNCT |
| FW, LS | X |

Departures from the automatic Penn → UPOS table of UD (Zeman 2008):

- MD and *be* are AUX, as in the UD English guidelines ([AUX](https://universaldependencies.org/en/pos/AUX_.html)).
- PP$ and WDT are PRON, as in UD English (possessive and relative pronouns).
- Auxiliary *do* cannot be told from main *do* by the tag (both VV), so it is VERB.

### French TreeTagger tagset

| Tags | UPOS |
|---|---|
| NOM | NOUN |
| NAM | PROPN |
| VER:* | VERB |
| *être* (VER:*) | AUX |
| *avoir* (VER:*) | AUX before VER:pper (adverbs and personal pronouns may intervene); otherwise VERB |
| KON | CCONJ for *et, ou, mais, ni, car, or*; otherwise SCONJ |
| DET:* | DET |
| PRO:* | PRON |
| PRP, PRP:det | ADP |
| ADJ | ADJ |
| ADV | ADV |
| NUM | NUM |
| INT | INTJ |
| PUN, PUN:cit, SENT | PUNCT |
| SYM | SYM |
| ABR | X |

*donc* is not in the CCONJ list: UD French treats it as an adverb.

### French FreeLing tagset (positional; first letter, then type)

| Tags | UPOS |
|---|---|
| NC | NOUN |
| NP | PROPN |
| VM | VERB |
| VS (*être*) | AUX |
| VA (*avoir*) | AUX before a participle (V?P), otherwise VERB, because FreeLing tags main-verb *avoir* VA too (*a un rôle*) |
| A | ADJ |
| R | ADV |
| D | DET |
| P | PRON |
| S (also SP+D, SP+DA, SP+PR) | ADP |
| CC | CCONJ |
| CS | SCONJ |
| Z, W (dates) | NUM |
| I | INTJ |
| Ft (%), Fz | SYM |
| other F* | PUNCT |

## 5. Effects in the app

- **Corpus information.** It shows the tagset and the language.
- **Pattern profile (Hunston & Francis 2000) and shell-noun patterns (Schmid 2000).** These are
  defined for English. On a corpus with `tagset: tt-en` they use the TreeTagger equivalents of
  the Penn tags they need:
  - *that* as subordinator `IN/that|WDT`;
  - base-form verbs `VB|VH|VV`;
  - *-ing* forms `VBG|VHG|VVG`.

  On a French corpus they return an error instead of counts that would be meaningless.
- **Counting units.** "Words" excludes PUNCT and SYM. Possessives are one token in SkE corpora,
  so token and word counts are slightly lower than with spaCy's tokenisation of the same texts.

## References

- de Marneffe, M.-C., Manning, C. D., Nivre, J. & Zeman, D. (2021). Universal Dependencies. *Computational Linguistics*, 47(2), 255–308.
- Hunston, S. & Francis, G. (2000). *Pattern Grammar: A Corpus-Driven Approach to the Lexical Grammar of English*. Amsterdam: John Benjamins.
- Kilgarriff, A., Baisa, V., Bušta, J., Jakubíček, M., Kovář, V., Michelfeit, J., Rychlý, P. & Suchomel, V. (2014). The Sketch Engine: ten years on. *Lexicography*, 1(1), 7–36.
- Kostka, M. & Medveď, M. (2023). *Sketch Engine pre-processing pipelines: towards on-the-fly tokenization of user queries*. Presentation, eLex 2023, Brno. https://elex.link/elex2023/wp-content/uploads/14_00-Sketch-Engine-pre-processing-pipelines-towards-on-the-fly-tokenization-of-user-queries.pdf
- Michelfeit, J., Pomikálek, J. & Suchomel, V. (2014). Text tokenisation using unitok. In A. Horák & P. Rychlý (Eds.), *Proceedings of Recent Advances in Slavonic Natural Language Processing, RASLAN 2014* (pp. 71–75). Brno.
- Padró, L. & Stanilovsky, E. (2012). FreeLing 3.0: Towards wider multilinguality. In *Proceedings of the Eighth International Conference on Language Resources and Evaluation (LREC 2012)* (pp. 2473–2479). Istanbul: ELRA.
- Petrov, S., Das, D. & McDonald, R. (2012). A universal part-of-speech tagset. In *Proceedings of the Eighth International Conference on Language Resources and Evaluation (LREC 2012)* (pp. 2089–2096). Istanbul: ELRA.
- Schmid, H. (1994). Probabilistic part-of-speech tagging using decision trees. In *Proceedings of the International Conference on New Methods in Language Processing* (pp. 44–49). Manchester.
- Schmid, H. (1995). Improvements in part-of-speech tagging with an application to German. In *Proceedings of the ACL SIGDAT-Workshop* (pp. 47–50). Dublin.
- Schmid, H.-J. (2000). *English Abstract Nouns as Conceptual Shells: From Corpus to Cognition*. Berlin: Mouton de Gruyter.
- Zeman, D. (2008). Reusable tagset conversion using tagset drivers. In *Proceedings of the Sixth International Conference on Language Resources and Evaluation (LREC 2008)* (pp. 213–218). Marrakech: ELRA.
