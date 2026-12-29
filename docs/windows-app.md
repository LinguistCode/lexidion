# The Windows app

Lexidion Lab as a desktop app for Windows 10 (version 1809 or later) and Windows 11, 64-bit.
Installing it, creating corpora and analysing them need no command line, no Python installation
and no internet connection (except to download the installer and, optionally, TreeTagger).

## 1. Install

1. Download `Lexidion-Setup-<version>.exe`: from the repository's
   [Releases](https://github.com/LinguistCode/corpus-workbench/releases) page, or, for a
   development build, from the *windows* workflow run on the *Actions* tab (artifact
   `Lexidion-Setup`, a zip that contains the installer; GitHub sign-in needed).
2. Run it. The installer is not code-signed, so Windows SmartScreen may show *Windows protected
   your PC*: click **More info**, then **Run anyway**. Your browser may also ask you to confirm
   that you want to keep the download.
3. No administrator rights are needed. The app is installed for the current user in
   `%LOCALAPPDATA%\Programs\Lexidion Lab` (about 370 MB; the installer is about 90 MB), with a Start-menu entry and, if
   you tick it, a desktop shortcut.

To update, run the installer of the new version: it replaces the program files and keeps your
data. To uninstall: *Settings › Apps › Installed apps › Lexidion Lab › Uninstall*. Your data
folder is not deleted (see §3).

## 2. First start

*Lexidion Lab* in the Start menu opens the app in its own window. The first start copies a
**demo corpus** into your data folder: 83 speeches of George W. Bush and Barack Obama, 5 per
president and year (Bush 2001–2008, Obama 2009–2016) plus Obama's 3 speeches of January 2017,
drawn at random with a fixed seed from a corpus of 3,326 speeches. It has 222,252 tokens,
annotated with spaCy `en_core_web_sm`, and the subcorpora *president: Bush* and *president: Obama*.
You can delete it on the **Corpora** page; it does not come back.

Closing the window stops the app. If a corpus is still being built, the app asks first.

If the window cannot be shown (the Microsoft Edge WebView2 Runtime, included in Windows 11 and
installed on most Windows 10 computers, is missing or broken), the app opens in your
default browser instead. Closing the tab does not stop it: use **Quit the app** on the
**Settings** page. Starting the app again while it runs reopens it in the
browser.

## 3. Your data

Corpora, subcorpora, saved lexicons, coding projects and reference lists are kept in
`%LOCALAPPDATA%\Lexidion\data` (**Open data folder** on the Corpora page). This folder is
outside OneDrive on purpose: an index takes 25 bytes per token, 45 with the inverted index
(about 0.45 GB for 10 million tokens), which is not worth syncing. To keep it elsewhere (another disk,
a shared folder), set **Data folder** in Settings and restart the app; move the `corpora` folder
there first if you want to keep your corpora. Settings and the log file
(`%LOCALAPPDATA%\Lexidion\logs\app.log`) stay in `%LOCALAPPDATA%\Lexidion`.

A corpus folder (`data\corpora\<id>`) is the same as on a NAS or a Linux machine: you can copy it
between the Windows app and a server deployment.

## 4. Creating corpora (the Corpora page)

**From files.** One file per document, in a folder and its sub-folders: `.txt` (preferably UTF-8),
`.docx`, `.pptx`, `.xlsx`, `.pdf` (with a text layer) or `.html`. **From web pages**: a list of
addresses, optionally with the pages they link to on the same site (depth 1).
Give the folder (**Browse…** opens the Windows folder dialog; the line below shows how many files
were found), optionally the names of the sub-folder levels (e.g. `author,work` for
`hugo\miserables\ch01.txt`) and a metadata table (CSV with a `file` column), a name, the
language and the annotation:

- **spaCy** (included): `en_core_web_sm` 3.8.0 for English, `fr_core_news_sm` 3.8.0 for French.
  Tokens, lemmas, fine-grained tags, Universal POS and sentences (the models' `senter`
  component). For English `tag` holds Penn Treebank tags; `fr_core_news_sm` has no finer tagset,
  so for French `tag` holds the Universal POS, like `pos` (morphological features are not
  indexed). Hyphenated words stay one token unless you
  untick the box. The build uses several worker processes (Settings: *spaCy worker processes*;
  0 = half the logical processors, 1 to 4; each needs about 0.3–0.5 GB of RAM).
- **unitok + TreeTagger, Sketch Engine conventions**: the local approximation of Sketch Engine's
  annotation described in [sketch-engine.md](sketch-engine.md). Available once both tools are
  set up (§5).

**Add semantic tags** adds USAS semantic tags (the `sem` attribute) with PyMUSAS and its English
and French models, included; the *Semantic tags › Add* button of the corpus list adds them to an
existing corpus. See the manual, *Creating corpora › Semantic tags (USAS)*.

Dates in file names (`1862-04-03_preface.txt`, `Balzac_1835.txt`) become `date` and `year`
unless you untick the box. All of this works exactly as `build_corpus.py` (README §1–2), which the
app runs for you.

**From Sketch Engine.** A vertical file exported from Sketch Engine (*Manage corpus › Download
› vertical*), or a folder of them, as `import_vertical.py`: tokens, tags and lemmas are kept as
in the file. The line under the file shows the columns and the tagset detected.

A build runs as a **task**, listed with its progress (documents annotated, for spaCy), the
current step, the elapsed time and a **Cancel** button; **Details** shows the full output of the
script. If it fails, the error message is shown in red. The new index is written next to the old
one and only replaces it when the task has succeeded: a failed or cancelled rebuild leaves the
corpus as it was; a failed new corpus leaves nothing behind. One task runs at a time; others
wait their turn.

Giving the name of an existing corpus asks before replacing it; its subcorpora and metadata
settings are kept. Each corpus can also be **renamed**, **deleted** (after a confirmation), and
given the **inverted index** (*Fast search › Add*) if it was built without it.

**Re-annotate…** (on each corpus's row) runs `reannotate.py`: the text of each document is
rebuilt from the index (tokens and the spacing recorded after each one), annotated again with
spaCy or unitok + TreeTagger, and written as a new corpus, which gets the source's metadata
settings, subcorpora and excluded documents. The source corpus is not changed. A corpus imported
from a vertical file without `<g/>` has no spacing information: its text is rebuilt with
punctuation rules, and the form says so.

**Compare two annotations** (Corpora page, bottom right) runs `compare_indexes.py`: token, tag,
lemma and sentence-boundary agreement between a corpus and another corpus or a vertical file of
the same texts.

## 5. TreeTagger and unitok

Neither can be included in the app: TreeTagger's licence does not allow redistribution, and
unitok is distributed by its authors only. To use them:

1. Download, without unpacking anything:
   - from the [TreeTagger page](https://www.cis.uni-muenchen.de/~schmid/tools/TreeTagger/): the
     Windows package (`tree-tagger-windows-3.2.3a.zip` at the time of writing) and the parameter
     files `english.par.gz` and/or `french.par.gz`;
   - from [corpus.tools](https://corpus.tools/wiki/Downloads): `unitok-4.0.tar.gz`.
2. On the Corpora page, Settings, click **Add downloaded files…** and select all of them (several
   files at once). The app unpacks TreeTagger into `%LOCALAPPDATA%\Lexidion\tools\TreeTagger`,
   decompresses the parameter files into its `lib` folder, unpacks unitok into `…\tools\unitok`,
   and fills in both folders. The status lines say which languages are ready.

If you already have them unpacked (e.g. `C:\TreeTagger` and `C:\tools\unitok-4.0`), give these
folders instead and click **Save settings**.

## 6. Troubleshooting

- **The app does not open.** Look at `%LOCALAPPDATA%\Lexidion\logs\app.log`. A message box
  points to it when the app stops on an error.
- **An antivirus quarantines a file.** The app is an official Python 3.14 (signed by the Python
  Software Foundation) running `.pyw` scripts; the installer itself is not signed. Restore the
  file and add the install folder to the exceptions, or reinstall.
- **Port.** The app listens on `127.0.0.1:38765` (another free port if this one is taken); nothing
  outside your computer can connect. Requests that name another host, and changes that do not
  come from the app's own page (no `X-Corpus-App` header), are refused, so a web page open in your
  browser cannot use the app.

## 7. What is inside

| Component | Version | Licence |
|---|---|---|
| CPython (NuGet package `python`, Python Software Foundation) | 3.14.11 | PSF License |
| FastAPI, Starlette, Uvicorn, Pydantic | see `packaging/windows/requirements.txt` | MIT / BSD-3-Clause |
| NumPy, SciPy | 2.5.5, 1.18.1 | BSD-3-Clause |
| spaCy, Thinc | 3.8.21, 10.0.0 | MIT |
| `en_core_web_sm` | 3.8.0 | MIT |
| `fr_core_news_sm` | 3.8.0 | LGPL-LR (Lesser General Public License for Linguistic Resources) |
| pywebview, pythonnet | 6.2.1, 3.2.1 | BSD-3-Clause, MIT |
| pypdf | 7.4.0 | BSD-3-Clause |
| PyMUSAS | 0.4.2 | Apache-2.0 |
| PyMUSAS models `en_dual_none_contextual`, `fr_single_upos2usas_contextual` (UCREL) | 0.3.3 | CC BY-NC-SA 4.0 (non-commercial use) |
| Gentium Book Plus, Manrope, Fira Code (fonts) | 6.0.1 (Fontsource); Google Fonts, 2026-12 | SIL Open Font License 1.1 |

Each package's licence file is in its `*.dist-info` folder under
`python\Lib\site-packages`; Python's is `python\LICENSE.txt`; the PyMUSAS models' is
`models\usas\<model>\NOTICE.txt`; the fonts' are in
`app\static\fonts`. How the installer is built: [packaging/README.md](../packaging/README.md).
