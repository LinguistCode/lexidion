# Troubleshooting

## Installing and starting

**Windows says "Windows protected your PC".** The installer is not code-signed. Click **More info**,
then **Run anyway** (see [Installing](installation.md#installing)).

**The app opens in my browser instead of its own window.** The Microsoft Edge WebView2 Runtime is
missing or broken. The app works the same in the browser. Closing the tab does not stop it: use
**Quit the app** on the **Settings** page. Installing the WebView2 Runtime from
Microsoft restores the window.

**The app does not start, or closes at once.** Look at the log file
`%LOCALAPPDATA%\Lexidion\logs\app.log` (it records the error), and send it with a description
of the problem if you report it.

**A corpus is missing, and the Corpora page says that its folder cannot be read.** The drive refused
to give access to the folder, or did not answer within a few seconds; the other corpora still work, and
nothing in the folder was changed. This happens mostly when the data folder is on a cloud or
network drive (Google Drive, OneDrive, a file server). Check that the drive is running and connected,
open the folder in Windows Explorer, then click **Try again**. If it happens often, keep the data
folder on a local disk (see [Where your data is kept](installation.md#where-your-data-is-kept)) and use
the cloud drive for [corpus archives](exporting.md) instead.

**The app says that the data folder cannot be opened.** Its drive is missing. The app starts with
its default data folder for this time only; connect the drive and restart the app to find your
corpora again.

**The update does not download or does not install.** **Could not reach GitHub** means that
this computer cannot reach `api.github.com` (no connection, or a proxy or firewall that blocks
it): download the installer from the
[Releases page](https://github.com/LinguistCode/corpus-workbench/releases) and run it instead.
If the application does not reopen after **Install and restart**, open it from the Start menu;
the installer's log is `%LOCALAPPDATA%\Lexidion\logs\update-install.log`.

**I changed the data folder and my corpora are gone.** The application lists a corpus only when it
is in `<data folder>\corpora\<name>\index`. Corpora found elsewhere in the data folder (for example
because the whole old `data` folder was moved into the new one), or still in the previous data
folder, are listed on the Corpora page under **Corpora in the wrong place**: click **Move** (or
**Move them all into place**). Nothing is overwritten: a corpus whose folder name is already used in
the new data folder stays where it is. **Settings** shows the data folder in use at the
bottom of the **Annotation tools and data folder** box.

## Searching

**My query finds nothing, but the word is in the corpus.**

- In CQL, an attribute compared with `=` is case-sensitive: `[word="Freedom"]` does not find
  *freedom*. Add `%c` (`[word="freedom"%c]`), or use `lc` (`[lc="freedom"]`).
- In CQL, a bare string (`"freedom"`) searches the attribute *word*, case-sensitively.
- Values are regular expressions that must match the whole value: `[lemma="free"]` does not find
  *freedom*; write `[lemma="free.*"]`.
- The tags depend on the annotation: spaCy corpora use Penn Treebank tags (`NN`, `VBD`) and
  Universal POS (`NOUN`, `VERB`); corpora from Sketch Engine use its TreeTagger tags (`NN`, `VVD`).
  See [Token attributes](queries.md#token-attributes).
- A subcorpus or a concordance filter may be active (top bar).
- Excluded documents are not searched ([Duplicates](duplicates.md#exclusions)).

**"Syntax error" or another message under the query.** See [Errors](cql.md#errors) for the messages
and their causes.

**A query with a gap (`[]{3,10}`) is slow.** Add the inverted index to the corpus (**Corpora › Fast
search › Add**; see [Fast search](corpora.md#fast-search)), and anchor the query on a specific token.

**The number of hits differs from another tool.** Check the tokenisation (spaCy splits *don't* into
*do* + *n't*, keeps or splits hyphenated words depending on the build option), what is counted
(*tokens* or *words*, see [Counted on](settings.md#counted-on)), and whether overlapping matches
are counted ([How matching works](cql.md#how-matching-works)).

## Corpora

**Corpus info shows a "damaged file" card.** A file of the corpus folder that holds your own work
(`subcorpora.json`, `excluded.json` or `schema.json`) cannot be read as such, for example after a
crash or a synchronisation conflict. The app goes on without its content and keeps it as
`<name>.damaged` in the same folder, so that nothing is lost: repair it, or restore an earlier
version from your backup or synchronised drive, then restart the app.

**A corpus build failed.** Open **Details** in the task list: the last lines of the output give the
error. Common causes: the folder contains no `.txt` files; a metadata CSV has no `file` column, or
its file names do not match; the spaCy model for the language is missing (French needs the French
model); TreeTagger or unitok is not set up ([TreeTagger and unitok](corpora.md#treetagger-and-unitok)).

**Some texts look garbled.** The files are in an old encoding other than Windows-1252. **Corpus info** lists
the files that were not in UTF-8 and how they were read ([Encodings](corpora.md#encodings)). Convert them (most
editors offer *Save as › UTF-8*) and rebuild.

**Metadata attributes have the wrong type** (a year treated as a category, a date not recognised).
Correct the type in **Corpus info › Metadata** ([The metadata settings](metadata.md#the-metadata-settings)).

**Over time says there is no time axis.** Declare a document attribute as *date* or *number* in the
metadata settings.

**A coding project warns that lines no longer match.** The corpus was rebuilt differently (other
files, other tokenisation), so the stored positions no longer hold the same words. Rebuild the
corpus as it was, or start a new project.

## Analyses

**"The focus is the whole corpus, so there is no 'rest'" (Keywords).** Choose a subcorpus as the
focus, or another reference.

**"Pattern analyses are defined for English only".** The corpus is annotated as another language;
Patterns relies on English tags.

**"… is not frequent enough here" (Similar words).** The lemma occurs fewer times than the minimum
frequency in the selection: lower the minimum, or use a larger selection.

**Documents have no MATTR.** They are shorter than the MATTR window: lower the window, or exclude
short documents with **Min. document size**.

**"Too many groups".** Compare groups accepts at most 12 groups, Collocations by group 8: create
subcorpora that merge values (for instance decades instead of years).

**The analysis takes long the first time.** Similar words builds a model of the whole selection
(a few seconds per million words) and Duplicates compares every document; both are cached, so the
next run is immediate.

## Resetting

Your corpora, subcorpora, lexicons, coding projects and reference lists are in the data folder
(**Corpora › Open data folder**). Uninstalling the app does not delete it. To start afresh, quit the
app and move that folder elsewhere; the next start creates an empty one. The demo corpus is copied
only once: to get it back, copy its folder (`corpora\us-presidents-demo`) from the old data folder.
