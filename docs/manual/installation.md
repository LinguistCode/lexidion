# Installation

Lexidion Lab runs on Windows 10 (version 1809 or later) and Windows 11, 64-bit. Installing
it, creating corpora and analysing them need no administrator rights, no Python installation and
no internet connection, except to download the installer and, if you want it, TreeTagger.
On Linux and macOS, the application runs in your web browser: see
[Linux and macOS](linux-macos.md).

## Installing

1. Download `Lexidion-Setup-<version>.exe` from the
   [Releases page](https://github.com/LinguistCode/corpus-workbench/releases) of the project.
2. Run it. The installer is not code-signed, so Windows SmartScreen may show **Windows protected
   your PC**. Click **More info**, then **Run anyway**. Your browser may also ask you to confirm
   that you want to keep the file.
3. Follow the installer. It installs the application for your Windows account only, in
   `%LOCALAPPDATA%\Programs\Lexidion Lab` (about 370 MB; the installer itself is about 90 MB),
   with an entry in the Start menu and, if you tick the box, a desktop shortcut.

> [!NOTE]
> SmartScreen warns about any program that is not signed with a paid certificate and that few
> people have downloaded yet. The warning does not mean that a virus was found.

## Starting and closing

Open **Lexidion Lab** from the Start menu. The application opens in its own window. The first
time, it copies the **demo corpus** into your data folder (see [the tour](tour.md)).

Closing the window stops the application. If a corpus is still being built, the application asks
before closing.

If the window cannot be shown, because the Microsoft Edge WebView2 Runtime is missing or broken
(it is part of Windows 11 and of most Windows 10 installations), the application opens in your
default web browser instead. Closing the browser tab does not stop it then: use **Quit the app**
in **Settings**. Starting the application again while it runs reopens it in the browser.

## Where your data is kept

Corpora, subcorpora, word lists, coding projects and reference lists are kept in
`%LOCALAPPDATA%\Lexidion\data`. **Settings › Open data folder** opens it. This
folder is deliberately outside OneDrive: an index takes about 25 bytes per token (45 with the fast
search index), that is about 0.45 GB for 10 million tokens, which is not worth synchronising.

To keep your data elsewhere (another disk, a shared folder), set **Data folder** in
**Settings**, click **Save settings**, quit the application, and move what is *inside* the
old data folder (the folders `corpora`, `lexicons` and `reference`) into the new folder, so that each
corpus ends up in `<new folder>\corpora\<name>\index`. Then start the application again. If the
whole `data` folder was moved instead (`<new folder>\data\corpora\…`), or a corpus folder was put
directly in the new folder, the Corpora page lists it under **Corpora in the wrong place** and
**Move** puts it where the application looks for it. The settings and the log file
(`%LOCALAPPDATA%\Lexidion\logs\app.log`) stay in `%LOCALAPPDATA%\Lexidion`.

A corpus folder (`data\corpora\<name>`) can be copied as it is to another computer running the
application, or to a server ([appendix](advanced.md)).

## Updating and uninstalling

The **Updates** box of the **Settings** page compares your version with the
latest release published on the project's
[Releases page](https://github.com/LinguistCode/corpus-workbench/releases). When the application
starts, it checks by itself; untick **Check for updates when the app starts** to stop this, and use
**Check for updates** whenever you want. When a newer version exists, a yellow button,
**Update:** followed by the new version number, appears in the top bar, and the box shows what is
new.

1. **Download the update** downloads the installer of the new version (about 100 MB). Its size
   and its SHA-256 checksum are compared with the ones GitHub publishes for it; a file that does
   not match is deleted and never run.
2. **Install and restart** closes the application, installs the new version (only the installer's
   progress window appears, for about a minute) and opens the application again.

The update replaces the program files only: corpora, subcorpora, lexicons, coding projects,
reference lists and settings are kept, as are the installation folder and the desktop shortcut you
chose. **Install and restart** waits until no corpus is being built. Releases marked as
pre-releases on GitHub are never offered. The installer of a new version is attached to its
release by an automatic build that ends some time after the release is published (usually within
an hour); until then the box says that it is still being prepared.

Versions 1.1.0 and earlier cannot update themselves: install a later version once, as described in
[Installing](#installing), over the installed version. Running the installer of a newer version
by hand still works too: it replaces the program and keeps your data.

Versions up to 1.3.1 were called *Corpus Workbench*. Updating one of them to 1.3.2 or later
renames it: the Start-menu entry and the entry in **Installed apps** become **Lexidion Lab**, and
the first start moves the folder of settings and data, `%LOCALAPPDATA%\CorpusWorkbench`, to
`%LOCALAPPDATA%\Lexidion` (a data folder chosen elsewhere in **Settings** stays where it is). The
program itself stays in `%LOCALAPPDATA%\Programs\Corpus Workbench`. If the folder cannot be moved
(a file in it is open in another program), the application keeps using the old one and tries
again at the next start.

Versions 1.2.0 to 1.3.1 can no longer update themselves: since version 1.5.2 the installer is
published only under its new name, `Lexidion-Setup-<version>.exe`, which they do not look for, so
their update card keeps saying that the installer "is still being prepared". Run the current
installer by hand over the installed version, as described in [Installing](#installing).

To uninstall, open Windows **Settings › Apps › Installed apps**, find **Lexidion Lab** and
choose **Uninstall**. Your data folder is not deleted; delete it yourself if you no longer need
it.

## Privacy and security

The application is a small web server that only your own computer can reach: it listens on
`127.0.0.1` (port 38765, or another free port if that one is taken). It refuses requests that name
another host and changes that do not come from its own window, so a web page open in your browser
cannot use it. Your texts and corpora are never sent anywhere. The application connects to the
internet only to check for updates (a request to `api.github.com`, which gives GitHub your IP
address and the name of the application, nothing else; see [Updating](#updating-and-uninstalling)), to download an update you
asked for, and to fetch the web pages you ask it to import ([From web pages](corpora.md#from-web-pages)).

## What is inside

| Component | Version | Licence |
|---|---|---|
| CPython (Python Software Foundation) | 3.14.11 | PSF License |
| FastAPI, Starlette, Uvicorn, Pydantic | see `packaging/windows/requirements.txt` | MIT / BSD-3-Clause |
| NumPy, SciPy | 2.5.5, 1.18.1 | BSD-3-Clause |
| spaCy, Thinc ([Honnibal et al. 2020](references.md#honnibal2020)) | 3.8.21, 10.0.0 | MIT |
| `en_core_web_sm` (English model) | 3.8.0 | MIT |
| `fr_core_news_sm` (French model) | 3.8.0 | LGPL-LR |
| pywebview, pythonnet | 6.2.1, 3.2.1 | BSD-3-Clause, MIT |
| pypdf (text of PDF documents) | 7.4.0 | BSD-3-Clause |
| PyMUSAS (semantic tagger; [Moore et al. 2026](references.md#moore2026)) | 0.4.2 | Apache-2.0 |
| `en_dual_none_contextual`, `fr_single_upos2usas_contextual` (PyMUSAS models, UCREL) | 0.3.3 | CC BY-NC-SA 4.0 |
| Gentium Book Plus, Manrope, Fira Code (fonts) | 2026-12 | SIL Open Font License 1.1 |

Each package's licence file is in its `*.dist-info` folder under `python\Lib\site-packages` in the
installation folder; Python's is `python\LICENSE.txt`; the PyMUSAS models' is
`models\usas\<model>\NOTICE.txt`; the fonts' are in `app\static\fonts`.
TreeTagger and unitok are not included: their licences do not allow it (see
[Corpora](corpora.md#treetagger-and-unitok)).
