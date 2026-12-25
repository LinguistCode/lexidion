# Running from the source code, building corpora and serving on a NAS

Developer and power-user notes on running Lexidion Lab from the source code, building corpora from
the command line and deploying it on a NAS (moved from the README; the user manual's
[appendix](manual/advanced.md) is the shorter, user-facing version).

```
corpusapp/
├── build_corpus.py          # laptop: documents or web pages -> index
├── import_vertical.py       # laptop: Sketch Engine vertical export -> index
├── compare_indexes.py       # token/tag/lemma/sentence agreement between two annotations
├── reannotate.py            # an existing corpus annotated again (spaCy <-> unitok + TreeTagger)
├── annotation/              # vertical reader, TreeTagger pipeline, tag -> UPOS mapping
├── packaging/               # Windows app: build script, installer, demo corpus script
├── build_index_*.{bat,sh}   # one-click index build (Windows / Linux)
├── run_*.{bat,sh}           # one-click local start (Windows / Linux)
├── requirements-build.txt   # laptop: spaCy + numpy
├── app/                     # server (FastAPI + static web page); desktop.py = Windows app launcher
├── requirements.txt         # server dependencies
├── docker-compose.yml       # NAS: no image to build
├── docker-compose.build.yml # alternative: build from Dockerfile
├── Dockerfile
└── data/
    ├── corpora/<id>/        # one folder per corpus, created by build_corpus.py
    │                        # (us-presidents-demo: the demo corpus, 83 speeches)
    │   ├── index/
    │   └── subcorpora.json  # created by the app
    └── reference/           # external frequency lists for keywords (shared)
```


## Local install with uv

If you don't want the installer, you can also install Lexidion using Powershell on Windows. 

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.12 and everything else into a `.venv` folder inside `corpusapp`; nothing is installed system-wide.

**Windows**
1. Double-click `build_index_windows.bat`. It asks for the folder of `.txt` files (you can drag the folder into the window), the names of the sub-folder attributes (e.g. `author,work`), an optional metadata CSV and a corpus name, then builds `data\index`.
2. Double-click `run_windows.bat`. It starts the app and opens http://localhost:8765. Close the window to stop it.

**Linux**
```bash
./build_index_linux.sh ~/corpus author,work ~/corpus/metadata.csv # metadata.csv is optional
./run_linux.sh                                                    # opens http://localhost:8765
```

The app only listens on `127.0.0.1`, so nobody else on your network can reach it. When the NAS arrives, copy the whole folder (with `data/`) and follow step 3 below; your subcorpora and reference lists come along.

## Several corpora

Each corpus lives in its own folder, `data/corpora/<id>/` (index + its subcorpora). The *Corpora* page lists them; when the server runs with `CORPUS_JOBS=1` (always in the Windows app; never by default, so a NAS deployment stays read-only), it also creates corpora from text files or vertical files, adds the inverted index, compares annotations, renames and deletes corpora, by running the scripts below as background tasks (see [docs/windows-app.md](windows-app.md) §4). Building with a new **name** creates a new corpus; building with an existing name replaces that corpus's index and keeps its subcorpora. Switch corpus with the selector in the top bar, or in *Corpus info*. In **Keywords**, *Reference → another corpus* compares the current corpus (or one of its subcorpora) with another corpus (or one of its subcorpora); items are matched by their form or lemma string. Up to 3 corpora are kept in memory at once (`CORPUS_MAX_LOADED`). Reference frequency lists (`data/reference/`) are shared by all corpora.

The repository contains one small demo corpus, `data/corpora/us-presidents-demo/` (83 speeches, 222,252 tokens, spaCy `en_core_web_sm`): 5 speeches per year drawn at random with a fixed seed (numpy `default_rng(2026)`; all of them when a year has fewer), G. W. Bush 2001–2008 and B. Obama 2009–2017. Its `index/meta.json` records the rule. Every other folder in `data/corpora/` is ignored by git, so your own corpora stay on your machine.

An index built before this version (`data/index`) still appears, as "… (old index)". Once you have rebuilt it into `data/corpora/`, you can move `data/subcorpora.json` into the new corpus folder and delete `data/index`.

## 1. Prepare the files (laptop)

One `.txt` file per document (speech, chapter, letter, article…), preferably in UTF-8 (UTF-16 and Windows-1252 are recognised and reported). Metadata can come from three places, combined:

| Source | Becomes |
|---|---|
| sub-folder names, e.g. `corpus/hugo/miserables/ch01.txt` | attributes named with `--folder-attr` (e.g. `author,work`) |
| a date in the file name, e.g. `1862-04-03_preface.txt`, `20090120.txt` or `Balzac_1835.txt` | `date` and `year` (or just `year` if only a year is present; years 1000–2099 not glued to a letter, so `ch2003` is not a year; `--no-filename-dates` turns this off) |
| optional CSV, `--metadata metadata.csv` | any columns; needs a `file` column (file name, with or without `.txt`); separated by commas, semicolons or tabs |

Example `metadata.csv`:

```
file,author,work,year,genre
ch01.txt,Hugo,Les Misérables,1862,novel
```

The app guesses each attribute's type (category, number, date, text) and lets you correct it, rename it, choose the default grouping and time attributes and declare how documents are nested (e.g. author › work when documents are chapters) in *Corpus info → Metadata*; see [docs/metadata.md](metadata.md). In the subcorpus editor, numbers get a from/to range, dates a from/to range in YYYY, YYYY-MM or YYYY-MM-DD, categories a list of values to tick, and attributes with many values a search box; a subcorpus can also be a list of documents ticked one by one or taken from a concordance (see the manual's *Subcorpora* chapter). The sample corpus (21st-century US presidential speeches: `president`, `year`, `date`) is one example; nothing in the app depends on these names.

## 2. Build the index (laptop)

With uv (Ubuntu):

```bash
cd corpusapp
uv venv && source .venv/bin/activate
uv pip install -r requirements-build.txt
uv pip install "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"

python build_corpus.py --input ~/corpus --data data \
    --folder-attr author,work --metadata ~/corpus/metadata.csv \
    --name "Nineteenth-century novels" --n-process 4
```

A table of documents (CSV or TSV: one row per document, a text column, the other columns as metadata) is built with `--table articles.csv [--text-column text] [--id-column id]` instead of `--input`; the encoding, separator and columns are detected as described in the manual (*Creating corpora › From a table*).

**Portable archives.** `python corpus_archive.py export data/corpora/<id> corpus.zip` writes a corpus (index, metadata schema, subcorpora, excluded documents, coding projects; not the inverted index) with a manifest of SHA-256 checksums; `python corpus_archive.py import corpus.zip --output data/corpora/<new-id>/index [--name "…"]` checks every path, size, checksum and the index's consistency before using it, and rebuilds the inverted index (`app/archive.py`).

Hyphenated words (*God-fearing*, *faith-based*) are kept as one token, as in Sketch Engine; dashes between words (*Government—we*) are still split. Add `--split-hyphens` to get spaCy's default behaviour instead. Kept compounds get their own form as lemma (*god-fearing*), not a spaCy guess.

**Inverted index.** `build_corpus.py` also writes, for each attribute, the sorted corpus positions of every value (`<attr>.inv.npy` and `<attr>.invoff.npy` in the index folder): 4 bytes per token and attribute on disk, i.e. about 200 MB for 10 million tokens and the five attributes. The app does not load it into memory (only 8 bytes per lexicon entry); a query reads from disk the positions of the values it needs. The index is optional and never changes results, only speed: without it (`--no-inverted-index`, or a corpus built before this version) the app scans the columns instead. To add it to an existing corpus, on the laptop `python -m app.invindex data/corpora/<id>`, or on the NAS `docker exec corpus python -m app.invindex /data/corpora/<id>`, then restart the container.

For ~8.5 million words expect roughly 10–20 minutes with `en_core_web_sm`. A larger model (`en_core_web_lg`, or `en_core_web_trf` with your GPU) tags more accurately but is slower; pass it with `--model` after installing it the same way. The model must match your spaCy version (3.8.x here).

To test locally before moving anything:

```bash
uv pip install -r requirements.txt
CORPUS_DATA=./data uvicorn app.main:app --port 8765
# open http://localhost:8765
```

### Sketch Engine annotation (English, French)

To query a corpus with Sketch Engine's own tokens, tags and lemmas, compile it in Sketch Engine, download it as a vertical file (*Manage corpus › Download › vertical*) and import it:

```bash
python import_vertical.py --input corpus.vert --data data --name "My corpus (SkE)" [--metadata metadata.csv]
```

Without Sketch Engine, `build_corpus.py --pipeline treetagger --language en|fr --treetagger DIR --unitok DIR` annotates the texts locally with unitok + TreeTagger and Sketch Engine's documented conventions; this approximates Sketch Engine's English annotation but does not reproduce it. See [docs/sketch-engine.md](sketch-engine.md) for what each option copies or derives, the tag-to-UPOS mapping, known differences and references.

## 3. Deploy on the NAS

1. Copy the whole `corpusapp` folder (including `data/index`) to the NAS, e.g. to `/volume1/docker/corpusapp` (the shared folder used by UGOS Docker).
2. In UGOS: **Docker → Project → Create**, set the project path to that folder, and use the content of `docker-compose.yml`. Deploy.
3. First start installs the Python packages (needs internet, about a minute). Then open `http://<NAS-IP>:8765`.

`docker-compose.yml` uses the stock `python:3.12-slim` image, which exists for ARM64, so nothing needs building. If you prefer a self-contained image, use `docker-compose.build.yml` instead.

**Remote access**: don't expose the port to the internet. Reach it through your VPN (Tailscale or WireGuard on the NAS) at `http://<NAS-VPN-IP>:8765`. Optionally set `CORPUS_PASSWORD` in the compose file to add a browser login (any user name, that password).

**Updating a corpus**: rebuild it on the laptop with the same name, copy its `data/corpora/<id>/index` folder over the old one, restart the container. Saved subcorpora are kept: those defined by text types follow the new documents; lists of documents keep their documents (identified by file name) and report those no longer in the corpus.

Memory use on the NAS: about 0.3 GB for a 10-million-token corpus once loaded, about 0.4 GB after heavy analyses (similar words, duplicates), with short peaks of about 0.9 GB while they run. The compose files set `MALLOC_MMAP_THRESHOLD_` so that memory freed after an analysis goes back to the system; without it, the process keeps a few hundred MB more.

## 4. Using it

The interface follows Sketch Engine's layout: a dashboard, a Concordance search form (Basic / Advanced) and a results page with an icon toolbar (New search, Sort, Filter, Sample, Frequency, Collocations, Subcorpus, View, Download). The subcorpus selector in the top bar applies to the Concordance, Frequency and Collocations tools; Keywords has its own focus/reference settings. P / N buttons in result tables open the matching (P) or the remaining (N) concordance lines.

**Query types** (Advanced tab): *simple* (each word matches its form or its lemma, in any case, as in Sketch Engine; `*` and `?` wildcards), *lemma*, *phrase* and *word* (exact forms; tick *match case* to respect capitals), *character* (forms containing a string), *CQL*.

**CQL** (subset of Sketch Engine / CWB CQL), see also the *Corpus & help* tab:

```
[lemma="fear"]                                   attribute = regex (full match)
"fear"%c                                         bare string on the default attribute, case-insensitive
[lemma="fear" & tag="N.*"]                       & | ! and parentheses inside brackets
[lemma!="the"]   [lc=="u.s."]                    negation; literal (no regex)
[lemma="be"] [lc="afraid"] [lc="of"]             sequence
[lemma="fear"] []{0,3} [pos="NOUN"]              gap; also ? * + {n} {n,m}
([lc="fear"] | [lc="terror"]) [lc="of"]          alternative sequences
… within s                                       no crossing of sentence boundaries
… within <doc author="Hugo|Sand" year="18[56]."/> metadata restriction (regex)
1:[tag="N.*"] []{0,3} 2:[tag="V.*"] & 1.lemma=2.lemma   labels + global condition (also ::, as in CQP)
(1:[] 2:[] within s) & 1.tag=2.tag & 1.lc!=2.lc        label vs label: string (in)equality
1:[] 2:[] & 2.lemma="be|have" & !(1.pos="PUNCT")       label vs regex (== literal); & | ! -> ()
1:[] 2:[] & f(1.lemma)>10000 & f(2.lemma)<50           corpus frequency of a label's value
1:[] []* 2:[] & distabs(1,2)<=3                         distance (distance/dist signed: 2 − 1)
a:[pos="ADJ"] [pos=a.pos]{2}    [_.pos="NOUN"]          label references inside a token (CQP)
```

Attributes: `word`, `lc` (lowercased), `lemma`, `tag` (Penn Treebank), `pos` (Universal POS). Matches never cross documents; the longest match per start position is kept; `*` and `+` stop after 25 tokens. Global conditions are applied before the longest match is chosen; `&` binds tighter than `|`; `match` and `matchend` can be used as labels. A label on a repeated token holds its last position; a comparison involving an undefined label (on an optional token) is false, where CQP raises an error: test it with `1 -> 1.lemma=…`. Also `!within` (`<doc …/>`, `s`), `<s/>`/`<doc …/>` `containing`/`!containing` (the match is the structure), `within (<s/> containing …)`, and CWB's MU queries `(meet A B m n)`, `(meet A B s|doc)`, `(union A B)` (window bounds and offset 0 included, as in CWB 3.5; the window stops at document edges). Not supported: other structures than `s` and `doc`, `containing` after a non-structure query, negated `meet`. Evaluation: the matcher only tries the start positions compatible with a token pattern that every match must contain at a bounded distance from its start (the most selective one, e.g. `"terrorism"` in `[]{3,10} "terrorism"`, which can only start 3 to 10 tokens before it); queries whose every token is optional or very frequent try every position. This changes speed, not results.

**Relative frequencies** (top bar, *per … …*): the base and what the frequencies are counted on. They are saved in the browser (the desktop app's window) and apply to every corpus.

- *Base*: per million (default), per 100,000 or per 10,000. A relative frequency is f / N × base. The base only rescales the figures shown, the column labels (*pm*, *per 100k*, *per 10k*) and the CSV exports; the server always computes and returns frequencies per million, and the displayed value is that value divided by 10⁶ / base (1, 10 or 100). Changing the base multiplies by base / 10⁶ every relative frequency and every quantity in the same unit: pooled frequencies, per-document means, medians, SDs, quartiles and Δ mean, bootstrap confidence intervals, the LOWESS trend and the Theil-Sen slope and its interval (all are equivariant under y → c·y, c > 0: LOWESS because each local weighted least-squares fit is linear in y and the robustness weights depend only on residuals divided by their median absolute value, Cleveland 1979). Nothing else changes: statistics computed from counts (G², χ², BIC, logDice, MI, T-score, DP, ARF), from ratios of relative frequencies (Log Ratio, %DIFF) or from ranks and standardised differences (Mann-Whitney U and r, Kruskal-Wallis H and ε², Spearman ρ, Kendall τ, Welch's t, Cohen's d, bootstrap and permutation p-values, peaks and troughs) are the same whatever the base. The exception is simple maths (Kilgarriff 2009), (f₁ + N) / (f₂ + N), which is not scale-invariant when N > 0: it is always computed on frequencies per million, so that N keeps the meaning it has in Kilgarriff (2009) and Sketch Engine.
- *Counted on*: *tokens* (every token, punctuation included), *words* (no punctuation or symbols), or *letters only* — tokens made only of letters, exactly spaCy's `token.is_alpha` (excludes `'s`, `n't`, `Mr.`, `U.S.` and digits; keeps number words such as *one*). Each letters-only part of a hyphenated word counts (*God-fearing* = 2), so the total equals an `is_alpha` count made with spaCy's default tokenisation. It sets the size N used for relative frequencies, goodness-of-fit expectations, dispersion and the collocation N. Keywords has its own *Count* setting with the same choices plus *words, no numbers*.

**Concordance**: KWIC or sentence view; sort by node or by left/right context (1–3 positions), shuffle; show tags or lemmas under each word; hover a word for lemma and tag, click the node or the document label for the wider context. *Filter…* keeps or removes lines that have a given item within a window (Sketch Engine's positive/negative filter). *Export CSV* exports all hits (up to 200,000) with metadata.

**Frequency**: distribution over any metadata attribute (per million, documents with hits, expected counts, Pearson residuals (o − e)/√e, χ² and G goodness-of-fit with Cohen's *w*), over individual documents, or over the form of the match (`node lc`, `node lemma`, …). Range and DP/DPnorm are computed over documents. Click a row to see its concordance. The dispersion plot shows the hits as a barcode per group of documents, or the progression of up to eight queries through the selection: cumulative frequency, or a Gaussian kernel estimate of the local relative frequency (reflected at both ends of the text, Schuster 1985; bandwidth by Silverman's rule of thumb, 1986, eq. 3.31, or set by hand).

**Collocations**: window left/right, within sentence or not, on any attribute; logDice, MI, MI3, T-score and log-likelihood with Sketch Engine's definitions (f_A = hits, f_B = frequency of the collocate in the subcorpus, f_AB = co-occurrences in the window, N = subcorpus size). *Counting* chooses the contingency table. *Sketch Engine* (default): the expected co-occurrence frequency is f_A f_B / N, with no factor for the window span, and f_AB counts window positions; around a very frequent or very broad node (*of*, `[pos="NOUN"]`) f_AB can exceed f_A or f_B, the 2×2 table then has a negative cell and the log-likelihood is undefined (shown as –). *Span-based (Evert 2008)*: the sample is every counted token except the node's own tokens (N); R1 = sample tokens inside the union of the node's spans (overlapping spans counted once, spans cut at sentence or document ends); C1 = sample tokens of the collocate; O11 = collocate tokens inside the spans, each counted once. The span is the same as the Sketch Engine window: k token positions on each side, punctuation positions included in the k when *exclude punctuation* is on (they are then left out of the sample, not skipped over), whereas Evert's example measures spans in words, punctuation not counted. E11 = R1·C1/N (Evert 2008: §5.1), and MI, MI3, T-score and log-likelihood are computed on [[O11, R1 − O11], [C1 − O11, N − R1 − C1 + O11]], which is always a valid table. With a ±5 window, MI is then about 3 lower than with Sketch Engine's definition (≈ log₂ of the window size: median difference 3.0–3.2 on the sample corpus for *fear*, *of* and `[pos="NOUN"]`). logDice is not an expected-frequency measure and keeps Rychlý's definition (with O11). The same choice is offered in *Collocate fluctuation*, and in *By group* it also defines the window slots of the *key for* test (R1). Click a collocate to filter the concordance.

**Keywords**: focus = whole corpus or a subcorpus; reference = rest of the corpus, another subcorpus, or an imported list. Statistics: signed log-likelihood with *p* (df = 1, optional Bonferroni correction over all items tested), Log Ratio, %DIFF, simple maths (adjustable N) and BIC. Totals are the token counts after the punctuation/number exclusions you choose, so frequencies and sizes are always comparable. Click an item to see its concordance in the focus subcorpus.

**Compare groups**: is a search more frequent in one group of documents than another (authors, genres, year ranges, any subcorpora)? For every pair of groups, with Bonferroni correction over the pairs:
- *token level* (all hits pooled, tokens treated as independent): signed log-likelihood, Log Ratio with a 95% confidence interval (Poisson approximation, zero counts → 0.5);
- *text level* (one observation per unit = its frequency per million; the unit is the document, or the outermost level of the declared hierarchy nested in the groups, e.g. the work when documents are chapters and groups are authors: see [docs/metadata.md](metadata.md)): Mann-Whitney U with rank-biserial r, Welch's t with Cohen's d, and a bootstrap test that resamples units (Lijffijt et al. 2016: two-tailed mid-P p-value with the +1 correction, so p ≥ 1/(N + 1) for N replicates) with a 95% percentile CI of the log2 ratio (a bound is ±∞ when more than 2.5% of the replicates have a zero frequency in one group), and a permutation test on the same pooled frequencies (units relabelled between the two groups; statistic: difference of pooled frequencies divided by its linearisation standard error, Janssen 1997, Chung & Romano 2013; every relabelling when there are at most as many as bootstrap replicates, which makes p exact, otherwise that many random ones with p = (1 + b)/(1 + B), Phipson & Smyth 2010). With three groups or more, a Kruskal-Wallis test (with ε²) comes first.
A box plot shows the frequencies per unit. With fewer than 20 units in a group the page warns that the bootstrap test is liberal and points to the permutation test, whose level is exact when the units of the two groups are exchangeable under H0 (simulation in docs/metadata.md). When a difference is significant at token level only, or when Mann-Whitney points the other way, the page says so: the pooled difference then rests on a few documents. *Min. document size* leaves very short documents out of the text-level tests.

**Over time**: the frequency of a search by period of a date or numeric attribute: years (or quarters or months when every document has a month), or bins of 2 to 100 years starting at multiples of the bin size (1850–1859), with coloured bands for a category such as `author`. Documents without a valid value are left out and counted. Without any date or numeric attribute the page says so.
- Each period: pooled frequency per million and a 95% confidence interval: the percentile bootstrap interval (units resampled within the period), each bound widened where needed to the exact Poisson interval of the period's hit count (Garwood 1936), since the bootstrap collapses to [0, 0] when no unit has a hit.
- Trend: Kendall's τ_b over the periods (Mann-Kendall test: Mann 1945; Kendall 1938) and the Theil-Sen slope (Theil 1950; Sen 1968) with its 95% CI; at text level, Spearman's ρ between each unit's time and its frequency.
- A LOWESS curve (Cleveland 1979) shows the trend; a period is a **peak** (▲) or **trough** (▼) when its 95% CI lies entirely above or below the curve (periods with fewer than 5 units are not classified). This differs from the peaks-and-troughs technique (Gabrielatos et al. 2012; Brezina 2018, ch. 7), which fits a generalised additive model and flags the periods whose observed value falls outside the model's confidence band: here the uncertainty is that of each period's frequency (documents resampled), and the curve is a robust LOWESS (local linear fit, tricube weights, two bisquare robustness iterations; values checked against statsmodels).
- **Collocate fluctuation**, in the spirit of Usage Fluctuation Analysis (McEnery, Brezina & Baker 2019): the top collocates of the search in each period, the change between adjacent periods (1 − Dice overlap of the two sets) with a LOWESS curve, and a profile for each collocate (consistent, initiating, terminating, intermittent, transient — defined on the page). The overlap measure and the profile definitions are this app's; they are not a reimplementation of the UFA tool.

**Collocations** has three views (switch above the results):
- *Table*: the collocates of the search, as before.
- *Network*, in the style of GraphColl (Brezina, McEnery & Wattam 2015): the search in the centre, its top collocates around it (left or right of it according to where they mostly occur; shorter link = stronger association on the sorted statistic; darker = more frequent co-occurrence). Double-click a word to add its own collocates (same window, thresholds and subcorpus); a word linked to several nodes is ringed. Click a word for its figures and for the lines where it co-occurs with its parent. Drag words, drag the background, scroll to zoom; *SVG* exports the picture.
- *By group*: the top collocates of the search in each group (values of an attribute such as `author`, or chosen subcorpora), side by side. A collocate is **key for** a group when it co-occurs with the search significantly more often there than in the other groups pooled: log-likelihood on co-occurrences per window position (co-occurrences vs the rest of the window slots), Bonferroni-corrected over all tests, and Log Ratio ≥ 1. *P* opens the lines of that group with the collocate in the window.

**Keywords based on texts** (*Based on: texts*): text dispersion keyness (Egbert & Biber 2019). The same statistics (log-likelihood, Log Ratio, %DIFF…) are computed on the number of documents that contain each item rather than on its number of occurrences, so a word used 200 times in two documents no longer outranks a word used once in most documents. The table shows the documents containing the item in focus and reference (and their share), with the token frequencies for comparison. %DIFF and simple maths are then computed on document proportions scaled to “per million documents”: with N = 1, simple maths is practically the ratio of the two proportions. The reference must be made of documents (rest of the corpus, a subcorpus, or another corpus).

**Random sample of the concordance** (*Sample* in the concordance toolbar): a reproducible random sample of the lines: number of lines, seed (the same seed gives the same lines; *New seed* draws another) and an optional maximum per document (1 = at most one line per document). It applies to the lines shown and to the download, and is dropped when you run a new search. The order is the one coding projects use, so the same seed and maximum give the same lines in a coding project (New project picks up the current sample's settings). Frequencies per million still refer to all hits.

*Cochran* (in the same menu) sets the number of lines from the precision wanted for a proportion among the hits (e.g. the share of a sense): confidence level 1 − α, margin of error ±d (in percentage points) and expected proportion P (0.5, the most conservative, when unknown). The size is n₀ = z²P(1 − P)/d² with z = Φ⁻¹(1 − α/2), then n = n₀ / (1 + (n₀ − 1)/N) for the N hits (finite population correction), rounded up (Cochran 1977, ch. 4); e.g. 95%, ±5 points, P = 0.5: n₀ = 384.1, so 290 lines for 1,164 hits and at most 385 for any N. The menu shows n, n₀ and the margin actually reached; the download's first line and coding projects record every parameter. Points to keep in mind:
- The precision holds for one proportion at a time, under the normal approximation. Exact hypergeometric coverage, P(|p̂ − P| ≤ d), was checked on a grid (N = 50–100,000; 90, 95, 99%; d = 2–10 points): with P = 0.5 planned, it is at most 1.9 points below the nominal level whatever the true P (N ≥ 200); it falls further below when n·P is small (−3.5 points for n = 13, P = 0.05) and, through the discreteness of p̂, when nearly every hit is sampled (−13.5 points for 47 of 50 hits at 90%, ±3 points). It is not simultaneous for all categories of a scheme (Thompson 1987 gives sizes for that).
- *This corpus only* (default): the estimate is about the hits of this corpus. Drawing hits at random is then a valid design even though hits cluster in documents, and no design effect is needed. Uncheck it to generalise beyond the corpus (texts taken as a sample of a larger population of texts): the correction is dropped, and a *design effect* deff = 1 + (m − 1)ρ (Kish 1965), with m the mean number of sampled lines per text and ρ the intra-text correlation of the category (both to be guessed beforehand), multiplies n₀. If the query has fewer hits than needed, every hit is taken and the menu says that the margin is not reached.
- With a *maximum per document*, the lines are no longer a simple random sample of the hits: the precision is not guaranteed and the sample proportion is biased for the share among hits whenever that share differs between documents. Inclusion probabilities are unequal in both directions: a hit of a document with many hits is less likely to be drawn than a hit of a document with few, but a document with many hits is more likely to contribute a line (the cap keeps the first lines of each document in the seeded order, and the first n lines of that order are taken). The sample is therefore not an equal-probability sample of documents either.
- "Representative" here means only this: the estimate of a proportion is within ±d of its value among the hits with probability 1 − α. It says nothing about whether the corpus represents a language or genre.

**Lexicons**: word lists and emotion lexicons, stored in `data/lexicons/` and shared by all corpora.
- Upload a file (one word per line; or word<TAB>category; or the NRC word-level format word<TAB>emotion<TAB>0/1), or type a list with *New list*. A final `*` matches any ending (`terror*`). Multi-word entries are left out.
- The NRC Word-Emotion Association Lexicon (Mohammad & Turney 2013) is free for research use but is not distributed with the app: download it from its author's site and upload the word-level file (`NRC-Emotion-Lexicon-Wordlevel-v0.92.txt`); its ten categories are read automatically.
- For a category: hits, per million, documents, by group (pooled and per-document densities), and the words that make up the hits (with their share). Lexicons built out of context contain words that do not express the category in your texts (in political speech: *government*, *change*…) and often the query word itself: tick them and exclude them (the exclusions are saved with the lexicon and can be undone). A warning shows when the five most frequent words make more than half of the hits.
- *Concordance*, *Compare groups* (per-document densities with the text-level tests) and *Over time* open the other pages with the category as the query.

**Similar words** (distributional thesaurus): the words whose collocates are most like those of a lemma. Each word (lemma + part of speech, content words only) is represented by the content words around it (window ± 4 by default, within the sentence), weighted by positive PMI with context-distribution smoothing (α = 0.75; Levy, Goldberg & Dagan 2015), and compared by cosine (Turney & Pantel 2010). With *Compare by* (e.g. `author`), a model is built for each group and the lists are shown side by side; words found in only one group's list are in bold. Hover a word for the collocates it shares with the lemma; click it to recentre. Building the models takes a few seconds the first time (about 4 s for 10 million tokens), then they are cached. Similarity is distributional, not synonymy (antonyms and co-hyponyms score high), and lists from small groups are noisy.

**Patterns** has two tabs.
- *What follows a word*: every use of a lemma, split by its part of speech, labelled by what comes next in pattern-grammar notation (Hunston & Francis 2000): N that, N of n, N about n, V that, V to-inf, V -ing, V wh, V n, ADJ of n, ADJ that, ADJ to-inf, + verb, (end)… Up to two adverbs in between are skipped. With *Compare by* (e.g. `author`), each pattern's share of the lemma's uses in each group, a χ² test (with a Monte Carlo p) and adjusted residuals. Each row has P (concordance; the count of the concordance equals the count in the table) and Code (starts a coding project on those lines).
- *Shell nouns*: for each noun lemma, the four patterns of Schmid (2000): N-cl (split into *that*, *to* and *wh* clauses), N-be-cl, th-N and th-be-N, with frequency, share of the noun's uses, per million, documents, and per group. These are CQL approximations of the patterns (open them with P): N-cl (that) includes relative clauses, th-N can include non-anaphoric uses, th-be-N with *it* includes clefts. Code a sample before reporting figures.
- Both use spaCy's tags, not a parse: they are surface patterns.

**Duplicates** (Corpus → Duplicates): finds documents that are copies or near-copies.
- Each document becomes the set of its word sequences of *k* words (default 5; lowercased, punctuation ignored). Sequences found in more than 20 documents (formulas, boilerplate) are ignored. For each pair: *Jaccard* = shared / union of the two sets (≈ 1: the same text; Jaccard 1912) and *containment* = shared / the smaller set (≈ 1: one text is inside the other; Broder 1997). Exact copies (identical word sequences) are detected separately. Pairs above the threshold are grouped (a document present three times = one group).
- In each group the longest document is kept (on a tie, the shortest file name: `x.txt` rather than `x-1.txt`); the others are ticked when they are exact or near-identical copies (Jaccard ≥ 0.9). Overlaps (an excerpt, or repeated stump-speech material) are listed but not ticked: decide case by case.
- *Exclude checked documents* leaves them out of every search, count and statistic, the whole corpus included; the top bar shows how many documents are excluded. The list is stored in `data/corpora/<id>/excluded.json`, and any document can be restored. Nothing is deleted from your files or the index.
- About 2.5 s on 10 million tokens.

**Coding** (concordance line annotation): run a search, then *Coding → New project*.
- *Sample*: the app draws a reproducible random sample of the hits (seed recorded; the same seed gives the same lines). Its size can come from a Cochran sample in the concordance (see *Random sample of the concordance*); the parameters are then recorded in the project and its CSV. *Max. lines per document* caps the weight of documents that repeat the word. The sample can be enlarged later: the lines already drawn stay and new ones come from the same seeded order.
- *Scheme*: several dimensions (e.g. Sense, Experiencer, Stimulus, Shell use), each with its own categories; each line gets one category per dimension, plus an optional note. The scheme can be edited at any time: renaming keeps the codes, removing a category removes its codes.
- *Coding*: click a category, or use the keyboard (↑↓ line, ←→/Tab dimension, 1–9 category, 0 clear, N note, Enter wider context). Every change is saved at once in `data/corpora/<id>/coding/<project>.json`. Filters show uncoded lines, one category, lines with notes, or disagreements with another coder.
- *Coders*: add a second coder to the same project, or send them the project file (*Project* button); importing their file merges their codes into your project.
- *Analyses*: overview (proportions with Wilson 95% CIs, and the estimated number among all hits when the sample is a simple random sample); category × document attribute and category × category (χ², Monte Carlo p from 10,000 permutations, Cramér's V, adjusted residuals, Fisher's exact test for 2 × 2 tables); over time (stacked proportions by period, χ², Cochran-Armitage trend test per category with Bonferroni correction); agreement between two coders (percentage, Cohen's κ, Krippendorff's α for nominal data, with 95% bootstrap intervals, confusion matrix, and a link to review the disagreements).
- The tests treat each line as an independent observation. Lines from the same document are not, which makes p-values too small when a few documents supply many lines: the tables show how many documents the lines of each group come from, and *Max. lines per document* limits the problem.
- *CSV* exports every line with its metadata, context and the codes of every coder.
- Projects store token positions: if you rebuild the index with different settings (e.g. hyphen handling), the app reports the lines that no longer match.

**Lexical diversity** (not tied to a search; uses the subcorpus chosen in the top bar): for each document and each group (an attribute such as `author` or `year`, or chosen subcorpora), tokens, types, TTR, Dugast's Über index and MATTR.
- Types are lowercased word forms, case-sensitive forms or lemmas; tokens are words (no punctuation), words without numbers, letter-only words or all tokens. Hyphenated compounds count as one token here.
- Über: U = (log₁₀ N)² / (log₁₀ N − log₁₀ V), with base-10 logarithms as in quanteda's default. Tools that use natural logarithms (e.g. the Python package lexicalrichness) give values 2.303 times larger.
- MATTR (Covington & McFall 2010): the mean TTR over every window of *w* tokens (default 500); windows never cross documents, and documents shorter than the window get no MATTR. Values checked against a brute-force computation and against lexicalrichness.
- Pooled values treat a group as one text; the box plot and the tests use one value per unit (document, or level of the hierarchy: then the unit's MATTR pools the windows of its documents and its Über index is the mean of its documents'): Kruskal-Wallis (with ε²), then Mann-Whitney U with rank-biserial r and Bonferroni correction (up to 8 groups). Grouping by a date or numeric attribute (e.g. `year`) also gives Spearman's ρ between that attribute and each unit's MATTR.

**ARF** (average reduced frequency; Savický & Hlaváčová 2002) appears in Frequency (summary card, and per form in "word forms"/"lemmas" lists) and in Keywords (ARF in the focus corpus). The searched documents are treated as one continuous text of N tokens (in the chosen per-million unit); with f occurrences, v = N/f and ARF = (1/v) Σ min(dᵢ, v), where dᵢ is the distance to the previous occurrence (the first one wraps round from the end). ARF = f when the occurrences are evenly spread and approaches 1 when they all occur together; it is the frequency measure Sketch Engine shows as ARF. Since the documents are concatenated, the order of the documents matters (here: index order, i.e. folder and file name order).

**Reference lists** (`data/reference/`, or *Upload…* in the Keywords tab): a CSV or TSV with the item in the first column and its frequency in a later column; header lines and lines without a number are ignored. Add a line `#total,<size>` to set the reference corpus size; otherwise the sum of the frequencies is used. Items are lowercased when matched against `lc` items, and matched as written otherwise.

## Note on comparability with Sketch Engine

Counts depend on tokenisation and tagging. spaCy splits `don't` into `do` + `n't` and lemmatises differently from the TreeTagger pipeline used for most English corpora in Sketch Engine, so frequencies of some items (especially lemmas and contracted forms) will not be identical to figures obtained there.
