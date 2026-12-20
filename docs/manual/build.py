# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the user manual: docs/manual/*.md -> app/static/manual/index.html (one offline page).

    python docs/manual/build.py           # write the page
    python docs/manual/build.py --check   # exit 1 if the page is not up to date with the sources

The sources are plain Markdown that GitHub renders too. Conventions:
- One file per chapter, in the order of CHAPTERS. A chapter starts with one `# Title`.
- Links between chapters: `[text](collocations.md#options)`, with GitHub's heading slug. In the
  page, every heading id is prefixed with its chapter's id (`collocations-options`), so the same
  heading text can occur in several chapters.
- Citations link to the bibliography: `[Dunning (1993)](references.md#dunning1993)`. Each entry of
  references.md starts with `<a id="key"></a>`.
- Formulas: `$...$` (inline) and `$$...$$` (alone on their lines) in LaTeX, converted to MathML
  here, so the page needs neither JavaScript nor a network connection to show them. `\\$` is a
  literal dollar sign. Formulas inside code spans and code blocks are left alone.
- Call-outs: a blockquote starting with `[!NOTE]`, `[!TIP]` or `[!WARNING]` (GitHub's syntax).
- Screenshots live in app/static/manual/img/ and are referenced as
  `../../app/static/manual/img/<name>`, which works on GitHub and is rewritten to `img/<name>`.

Needs `markdown` and `latex2mathml` (requirements-dev.txt); the app itself only serves the page.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

import markdown
from latex2mathml.converter import convert as latex_to_mathml
from markdown.extensions import Extension
from markdown.inlinepatterns import InlineProcessor
from markdown.preprocessors import Preprocessor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = ROOT / "app" / "static" / "manual" / "index.html"
IMG_PREFIX = "../../app/static/manual/img/"

# (file, id, part). The id is the anchor of the chapter in the page and the prefix of its headings.
CHAPTERS = [
    ("introduction.md", "introduction", "Getting started"),
    ("installation.md", "installation", "Getting started"),
    ("linux-macos.md", "linux-macos", "Getting started"),
    ("tour.md", "tour", "Getting started"),
    ("corpora.md", "corpora", "Getting started"),
    ("metadata.md", "metadata", "Getting started"),
    ("subcorpora.md", "subcorpora", "Getting started"),
    ("settings.md", "settings", "Getting started"),
    ("queries.md", "queries", "Searching"),
    ("cql.md", "cql", "Searching"),
    ("concordance.md", "concordance", "Searching"),
    ("frequency.md", "frequency", "Analysis tools"),
    ("word-list.md", "word-list", "Analysis tools"),
    ("collocations.md", "collocations", "Analysis tools"),
    ("patterns.md", "patterns", "Analysis tools"),
    ("keywords.md", "keywords", "Analysis tools"),
    ("compare-groups.md", "compare-groups", "Analysis tools"),
    ("correspondence-analysis.md", "correspondence-analysis", "Analysis tools"),
    ("over-time.md", "over-time", "Analysis tools"),
    ("lexical-diversity.md", "lexical-diversity", "Analysis tools"),
    ("lexicons.md", "lexicons", "Analysis tools"),
    ("similar-words.md", "similar-words", "Analysis tools"),
    ("coding.md", "coding", "Analysis tools"),
    ("duplicates.md", "duplicates", "Analysis tools"),
    ("statistics.md", "statistics", "Reference"),
    ("exporting.md", "exporting", "Reference"),
    ("troubleshooting.md", "troubleshooting", "Reference"),
    ("glossary.md", "glossary", "Reference"),
    ("references.md", "references", "Reference"),
    ("advanced.md", "advanced", "Reference"),
]
CHAPTER_IDS = {f: cid for f, cid, _ in CHAPTERS}


def reference_keys() -> set[str]:
    """The ids of the bibliography entries (`<a id="key"></a>` in references.md)."""
    p = HERE / "references.md"
    return set(re.findall(r'<a id="([^"]+)"></a>', p.read_text(encoding="utf-8"))) if p.exists() else set()


REF_KEYS = reference_keys()


class ManualError(Exception):
    pass


# ------------------------------------------------------------------ slugs (as GitHub makes them)
def github_slug(text: str) -> str:
    """GitHub's heading anchor: lower case, punctuation removed (letters, digits, '-', '_' and
    spaces kept), each space -> '-'."""
    text = unicodedata.normalize("NFC", text).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def heading_text(raw: str) -> str:
    """The visible text of a Markdown heading (links, emphasis, code and formulas reduced to text)."""
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", raw)
    t = re.sub(r"[*_`]", "", t)
    t = re.sub(r"\$([^$]*)\$", r"\1", t)
    return t.strip()


def chapter_slugs(md_text: str) -> list[tuple[int, str, str]]:
    """(level, text, GitHub slug) of every heading, with GitHub's -1, -2 suffixes for repeats."""
    seen: dict[str, int] = {}
    out = []
    in_code = False
    for line in md_text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        m = None if in_code else re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if m:
            text = heading_text(m.group(2))
            s = github_slug(text)
            n = seen.get(s, 0)
            seen[s] = n + 1
            out.append((len(m.group(1)), text, s if n == 0 else f"{s}-{n}"))
    return out


# ------------------------------------------------------------------ formulas
class MathInline(InlineProcessor):
    def handleMatch(self, m, data):
        tex = m.group(1)
        try:
            ml = latex_to_mathml(tex)
        except Exception as e:  # latex2mathml raises several exception types
            raise ManualError(f"formula ${tex}$: {e}") from e
        return self.md.htmlStash.store(ml), m.start(0), m.end(0)


class MathBlock(Preprocessor):
    """$$ ... $$ on lines of their own (not inside fenced code)."""

    def run(self, lines):
        out, buf, in_math, in_code = [], [], False, False
        for line in lines:
            s = line.strip()
            if not in_math and s.startswith("```"):
                in_code = not in_code
            if in_code:
                out.append(line)
                continue
            if not in_math and s.startswith("$$") and s.endswith("$$") and len(s) > 4:
                out.extend(["", self.store(s[2:-2]), ""])
            elif not in_math and s == "$$":
                in_math, buf = True, []
            elif in_math and s == "$$":
                in_math = False
                out.extend(["", self.store(" ".join(buf)), ""])
            elif in_math:
                buf.append(s)
            else:
                out.append(line)
        if in_math:
            raise ManualError("unclosed $$ block")
        return out

    def store(self, tex):
        try:
            ml = latex_to_mathml(tex.strip(), display="block")
        except Exception as e:
            raise ManualError(f"formula $${tex}$$: {e}") from e
        return self.md.htmlStash.store(f'<div class="math">{ml}</div>')


class MathExtension(Extension):
    def extendMarkdown(self, md):
        md.ESCAPED_CHARS.append("$")
        # before fenced code (25), which is why MathBlock skips ``` blocks itself
        md.preprocessors.register(MathBlock(md), "math_block", 27)
        # after backticks (190) and escapes (180), so code spans and \$ are protected
        md.inlinePatterns.register(MathInline(r"(?<![\\$])\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d)", md), "math", 185)   # before backslash escapes (180), after code spans (190)


# ------------------------------------------------------------------ one chapter
def rewrite_links(md_text: str, chapter_id: str, slug_maps: dict[str, dict[str, str]]) -> str:
    """Markdown link targets -> anchors in the single page."""

    def target(t: str) -> str:
        if re.match(r"^[a-z]+:", t) or t.startswith("mailto:"):
            return t
        if t.startswith(IMG_PREFIX):
            return "img/" + t[len(IMG_PREFIX):]
        path, _, frag = t.partition("#")
        if path == "":
            cid = chapter_id
        elif path in CHAPTER_IDS:
            cid = CHAPTER_IDS[path]
        else:
            return t                      # e.g. ../windows-app.md: checked by the tests
        if path == "references.md" and frag:
            if frag not in REF_KEYS:
                raise ManualError(f"references.md: no entry with id {frag!r} (link in chapter {chapter_id})")
            return "#" + frag             # bibliography entries keep their own ids
        if not frag:
            return "#" + cid
        file = path or next(f for f, c, _ in CHAPTERS if c == cid)
        if frag not in slug_maps[file]:
            raise ManualError(f"{file}: no heading with slug #{frag} (link in chapter {chapter_id})")
        return "#" + slug_maps[file][frag]

    out, in_code = [], False
    for line in md_text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if not in_code:
            line = re.sub(r"(\]\()([^)\s]+)(\))", lambda m: m.group(1) + target(m.group(2)) + m.group(3), line)
        out.append(line)
    return "\n".join(out)


CALLOUTS = {"NOTE": "Note", "TIP": "Tip", "WARNING": "Warning", "IMPORTANT": "Important"}


def render_chapter(file: str, cid: str, slug_maps) -> tuple[str, list[tuple[int, str, str]]]:
    text = (HERE / file).read_text(encoding="utf-8")
    slugs = chapter_slugs(text)
    if not slugs or slugs[0][0] != 1 or sum(1 for lv, _, _ in slugs if lv == 1) != 1:
        raise ManualError(f"{file}: must start with exactly one level-1 heading")
    ids = [cid if lv == 1 else f"{cid}-{s}" for lv, _, s in slugs]
    text = rewrite_links(text, cid, slug_maps)
    md = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists", MathExtension()],
                           output_format="html")
    body = md.convert(text)
    # heading ids, in document order
    it = iter(ids)

    def add_id(m):
        try:
            i = next(it)
        except StopIteration:
            raise ManualError(f"{file}: heading count mismatch") from None
        return f'<h{m.group(1)} id="{i}">'
    body = re.sub(r"<h([1-6])>", add_id, body)
    if next(it, None) is not None:
        raise ManualError(f"{file}: heading count mismatch")
    # call-outs
    def callout(m):
        kind = m.group(1)
        return f'<blockquote class="callout {kind.lower()}">\n<p><b class="callout-title">{CALLOUTS[kind]}</b> '
    # Markdown merges two blockquotes separated only by a blank line: split them again
    body = re.sub(r"</p>\s*<p>(?=\[!(?:NOTE|TIP|WARNING|IMPORTANT)\])", "</p>\n</blockquote>\n<blockquote>\n<p>", body)
    body = re.sub(r"<blockquote>\s*<p>\[!(NOTE|TIP|WARNING|IMPORTANT)\]\s*", callout, body)
    if left := re.search(r"\[!(?:NOTE|TIP|WARNING|IMPORTANT)\]", body):
        raise ManualError(f"{file}: call-out marker not at the start of a blockquote: {left.group(0)}")
    # GitHub-style "\|" (a pipe inside a table cell) is shown as "|", also inside code
    body = re.sub(r"<td>.*?</td>", lambda m: m.group(0).replace("\\|", "|"), body, flags=re.S)
    # web links open outside the manual: in the desktop app, in the system browser
    body = re.sub(r'<a href="(https?://[^"]+)"', r'<a href="\1" target="_blank" rel="noopener"', body)
    # tables scroll horizontally on narrow windows; images are lazy and keep their size ratio
    body = body.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    body = re.sub(r'<img alt="([^"]*)" src="([^"]+)"', r'<img loading="lazy" alt="\1" src="\2"', body)
    headings = [(lv, t, i) for (lv, t, _), i in zip(slugs, ids)]
    return f'<section class="chapter" id="sec-{cid}">\n{body}\n</section>', headings


# ------------------------------------------------------------------ search index
TAG = re.compile(r"<[^>]+>")


def plain(s: str) -> str:
    s = re.sub(r"<math\b.*?</math>", " [formula] ", s, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", s))).strip()


def search_entries(section_html: str, cid: str, chapter_title: str) -> list[dict]:
    """One entry per heading (level 1-3) with the text up to the next such heading."""
    parts = re.split(r'(<h[1-3] id="[^"]+">.*?</h[1-3]>)', section_html, flags=re.S)
    out, cur = [], None
    for p in parts:
        m = re.match(r'<h([1-3]) id="([^"]+)">(.*?)</h[1-3]>', p, flags=re.S)
        if m:
            cur = {"id": m.group(2), "t": plain(m.group(3)), "c": chapter_title, "x": ""}
            out.append(cur)
        elif cur is not None:
            cur["x"] += " " + plain(p)
    for e in out:
        e["x"] = e["x"].strip()
    return out


# ------------------------------------------------------------------ the page
PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lexidion Lab: user manual</title>
<link rel="stylesheet" href="../fonts/fonts.css">
<link rel="stylesheet" href="manual.css">
<script src="../prefs.js"></script>
</head>
<body>
<!-- Generated by docs/manual/build.py from docs/manual/*.md: edit the sources, not this file. -->
<nav class="toc" id="toc" aria-label="Contents">
<div class="toc-head">
<a class="toc-brand" href="#introduction">{icon}<span><span class="toc-app">Lexidion Lab</span>
<span class="toc-title">User manual</span></span></a>
<label class="toc-search"><svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/></svg>
<input type="search" id="search" placeholder="Search the manual" aria-label="Search the manual" spellcheck="false" autocomplete="off"></label>
</div>
<div id="results" class="results" hidden></div>
<div id="toc-list">
{toc}
</div>
</nav>
<main class="content" id="content">
<section class="cover print-only">
<p class="cover-kicker">Lexidion Lab {version}</p>
<h1 class="cover-title">User manual</h1>
<p class="cover-sub">Corpus queries, frequencies, collocations, keywords and text-level statistics for linguists</p>
<p class="cover-author">Conceived and supervised by Aurélien Amet</p>
</section>
<nav class="print-toc print-only" aria-hidden="true">
<p class="print-toc-title">Contents</p>
{print_toc}
</nav>
{body}
<p class="generated">Built from <code>docs/manual/</code> of Lexidion Lab {version}.</p>
<p class="credit">© Project by LinguistCode.</p>
</main>
<script id="search-index" type="application/json">{index}</script>
<script src="manual.js"></script>
</body>
</html>
"""


def version() -> str:
    m = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "app" / "__init__.py").read_text(encoding="utf-8"))
    return m.group(1) if m else ""


def build() -> str:
    for f, _, _ in CHAPTERS:
        if not (HERE / f).exists():
            raise ManualError(f"missing chapter {f}")
    slug_maps = {}
    for f, cid, _ in CHAPTERS:
        slug_maps[f] = {s: (cid if lv == 1 else f"{cid}-{s}")
                        for lv, _, s in chapter_slugs((HERE / f).read_text(encoding="utf-8"))}
    sections, toc, print_toc, index = [], [], [], []
    part = None
    for n, (f, cid, p) in enumerate(CHAPTERS, 1):
        sec, heads = render_chapter(f, cid, slug_maps)
        # the chapter's number and part above its title (not a heading: not in the search index)
        sec = sec.replace(">\n", f'>\n<p class="chapter-kicker">Chapter {n} · {html.escape(p)}</p>\n', 1)
        sections.append(sec)
        if p != part:
            if part is not None:
                toc.append("</ol>")
                print_toc.append("</ol>")
            toc.append(f'<div class="toc-part">{html.escape(p)}</div>\n<ol>')
            print_toc.append(f'<p class="print-toc-part">{html.escape(p)}</p>\n<ol>')
            part = p
        title = html.escape(heads[0][1])
        subs = "".join(f'<li><a href="#{i}">{html.escape(t)}</a></li>' for lv, t, i in heads if lv == 2)
        toc.append(f'<li><a href="#{cid}"><span class="toc-n">{n}</span><span class="toc-t">{title}</span></a>'
                   + (f'<ol class="toc-sub">{subs}</ol>' if subs else "") + "</li>")
        print_toc.append(f'<li><a href="#{cid}"><span class="toc-n">{n}</span>{title}</a></li>')
        index.extend(search_entries(sec, cid, heads[0][1]))
    toc.append("</ol>")
    print_toc.append("</ol>")
    all_ids = re.findall(r'\sid="([^"]+)"', "\n".join(sections))
    dup = sorted({i for i in all_ids if all_ids.count(i) > 1})
    if dup:
        raise ManualError(f"duplicate ids in the page: {dup}")
    idx = json.dumps(index, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    icon = (ROOT / "packaging" / "windows" / "lexidion.svg").read_text(encoding="utf-8").strip()
    icon = icon.replace("<svg ", '<svg class="toc-icon" aria-hidden="true" ', 1)
    return (PAGE.replace("{icon}", icon).replace("{toc}", "\n".join(toc)).replace("{print_toc}", "\n".join(print_toc)).replace("{body}", "\n".join(sections))
            .replace("{index}", idx).replace("{version}", html.escape(version())))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="fail if the page is out of date")
    a = ap.parse_args(argv)
    try:
        page = build()
    except ManualError as e:
        print(f"manual: {e}", file=sys.stderr)
        return 2
    if a.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != page:
            print(f"{OUT.relative_to(ROOT)} is out of date: run python docs/manual/build.py", file=sys.stderr)
            return 1
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(page) / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
