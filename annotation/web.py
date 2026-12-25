# SPDX-License-Identifier: GPL-3.0-or-later
"""Web pages as documents: the text of an HTML page, and the download of a list of pages and,
optionally, of the pages they link to on the same site (depth 1).

Text of a page (html_text)
  - Left out: <script>, <style>, <noscript>, <template>, <svg>, <canvas>, <iframe>, <form>,
    <button>, <select>, <nav>, <header>, <footer>, <aside>, and anything with the hidden attribute
    or aria-hidden="true".
  - When the page has a <main> element, or else <article> elements, only their text is kept (the
    rest is usually menus, banners and sidebars); otherwise the text of <body>.
  - Block elements (p, div, li, h1-h6, td, blockquote, pre ...) and <br> end a paragraph; inside
    <pre>, every line is a paragraph.
  - Metadata: the <title> (or the first <h1>), the language (<html lang>) and a publication date
    when the page gives one (<meta property="article:published_time">, name="date", "dc.date",
    "DC.date.issued", itemprop="datePublished", or <time datetime> inside the kept text).

Download (fetch)
  - Only http(s) pages served as HTML (text/html, application/xhtml+xml) are kept.
  - Depth 1: the links (<a href>, menus included) of the listed pages to other pages of the same host (scheme and
    port included), in the order they appear, without #fragments, up to max_pages pages in all.
  - Links are followed only where the site's robots.txt allows it for this program (user agent
    Lexidion); the listed pages themselves are fetched like a browser would.
  - At least `delay` seconds between two requests to the same host; redirects are followed and a
    page reached twice (same final address, or same text) is kept once.
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path

from .textio import BOMS, decode

BOM_BYTES = tuple(b for b, _ in BOMS)

USER_AGENT = "Lexidion/1.3 (corpus builder; +https://github.com/LinguistCode/corpus-workbench)"
ROBOTS_AGENT = "Lexidion"
HTML_TYPES = ("text/html", "application/xhtml+xml")
MAX_BYTES = 20_000_000

SKIP = {"script", "style", "noscript", "template", "svg", "canvas", "iframe", "form", "button", "select",
        "nav", "header", "footer", "aside", "head", "object", "embed", "audio", "video", "map"}
BLOCK = {"p", "div", "li", "ul", "ol", "dl", "dt", "dd", "h1", "h2", "h3", "h4", "h5", "h6", "table", "tr",
         "td", "th", "caption", "blockquote", "pre", "section", "article", "main", "figure", "figcaption",
         "address", "details", "summary", "hr", "body", "center", "fieldset", "legend"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track",
        "wbr"}
DATE_META = {"article:published_time", "date", "dc.date", "dc.date.issued", "dcterms.date", "dcterms.issued",
             "datepublished", "publication_date", "citation_publication_date", "sailthru.date"}
DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
NOT_PAGES = re.compile(r"\.(pdf|jpe?g|png|gif|svg|webp|zip|gz|tar|docx?|xlsx?|pptx?|mp[34]|avi|mov|wav|ogg|css|js|"
                       r"json|xml|rss|ico|exe|dmg|apk)$", re.I)


class _TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []          # open elements
        self.skip = 0                       # depth inside a skipped element
        self.keep_depth = 0                 # depth inside <main>/<article>
        self.pre = 0
        self.blocks: list[tuple[str, bool, bool]] = []   # (text, inside main, inside article)
        self.cur: list[str] = []
        self.in_main = 0
        self.in_article = 0
        self.title, self.h1, self.lang, self.date = "", "", "", ""
        self._in_title = self._in_h1 = False
        self.links: list[str] = []
        self.base = None
        self.meta_dates: list[str] = []
        self.time_dates: list[str] = []
        self.charset = None

    # -- helpers
    def _flush(self):
        text = "".join(self.cur)
        self.cur = []
        lines = text.split("\n") if self.pre else [text]
        for t in lines:
            if t.strip():
                self.blocks.append((t, self.in_main > 0, self.in_article > 0))

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "html" and a.get("lang"):
            self.lang = a["lang"]
        elif tag == "base" and a.get("href") and self.base is None:
            self.base = a["href"]
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if key in DATE_META and a.get("content"):
                self.meta_dates.append(a["content"])
            if a.get("charset"):
                self.charset = a["charset"]
            elif a.get("http-equiv", "").lower() == "content-type":
                m = re.search(r"charset=([\w-]+)", a.get("content", ""), re.I)
                if m:
                    self.charset = m.group(1)
        elif tag == "a" and a.get("href"):              # every link, menus included
            self.links.append(a["href"])
        elif tag == "title":
            self._in_title = True
        if tag in VOID:
            if tag == "br" and not self.skip:
                self._flush()
            return
        hidden = "hidden" in a or a.get("aria-hidden", "").lower() == "true"
        self.stack.append(tag)
        if self.skip or tag in SKIP or hidden:
            self.skip += 1
            return
        if tag in BLOCK:
            self._flush()
        if tag == "main":
            self.in_main += 1
        elif tag == "article":
            self.in_article += 1
        elif tag == "pre":
            self.pre += 1
        elif tag == "h1" and not self.h1:
            self._in_h1 = True
        elif tag == "time" and a.get("datetime"):
            self.time_dates.append(a["datetime"])

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in VOID or tag not in self.stack:
            return
        # close up to the matching element (HTML lets some end tags be left out)
        while self.stack:
            t = self.stack.pop()
            if self.skip:
                self.skip -= 1
            else:
                if t in BLOCK:
                    self._flush()
                if t == "main":
                    self.in_main -= 1
                elif t == "article":
                    self.in_article -= 1
                elif t == "pre":
                    self._flush()
                    self.pre -= 1
                elif t == "h1":
                    self._in_h1 = False
            if t == tag:
                break

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self.skip:
            return
        if self._in_h1:
            self.h1 += data
        self.cur.append(data if self.pre else re.sub(r"\s+", " ", data))

    def close(self):
        super().close()
        self._flush()


def _decode(raw: bytes, charset: str | None) -> tuple[str, str | None]:
    """(text, encoding when it had to be guessed): the byte-order mark, else the charset of the HTTP
    header, else that of the page's <meta>, else a guess (textio.py)."""
    if not raw.startswith(BOM_BYTES):
        for enc in (charset, _sniff_charset(raw)):
            if enc:
                # WHATWG Encoding Standard: these labels mean Windows-1252; and a <meta> that can be read
                # as ASCII is not in UTF-16
                low = enc.lower()
                enc = "cp1252" if low in ("iso-8859-1", "latin1", "latin-1", "iso8859-1", "us-ascii", "ascii") else enc
                if low.startswith("utf-16") and b"\0" not in raw[:4096]:
                    enc = "utf-8"
                try:
                    # five bytes are undefined in Windows-1252: no reason to give the declaration up
                    return raw.decode(enc, errors="replace" if enc.lower() in ("cp1252", "windows-1252") else "strict"), None
                except (LookupError, UnicodeDecodeError):
                    continue
    text, enc = decode(raw)
    return text, None if enc == "utf-8" or raw.startswith(BOM_BYTES) else enc


def _sniff_charset(raw: bytes) -> str | None:
    m = re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""", raw[:4096], re.I)
    return m.group(1).decode("ascii") if m else None


def _iso_date(values) -> str:
    for v in values:
        m = DATE_RE.search(v or "")
        if m:
            try:
                return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
            except ValueError:
                continue
    return ""


def html_text(raw: bytes, charset: str | None = None) -> dict:
    """title, paragraphs, links (as written in the page), lang, date and base of an HTML page."""
    p = _TextParser()
    text, guessed = _decode(raw, charset)
    p.feed(text)
    p.close()
    if any(m for _, m, _ in p.blocks):
        kept = [t for t, m, _ in p.blocks if m]
    elif any(a for _, _, a in p.blocks):
        kept = [t for t, _, a in p.blocks if a]
    else:
        kept = [t for t, _, _ in p.blocks]
    title = " ".join(p.title.split()) or " ".join(p.h1.split())
    return {"title": title, "paragraphs": [" ".join(t.split()) for t in kept], "links": p.links,
            "lang": p.lang.split("-")[0].lower(), "date": _iso_date(p.meta_dates + p.time_dates), "base": p.base, "guessed": guessed}


# --------------------------------------------------------------------------- download
def normalise_url(url: str) -> str | None:
    """http(s) address without its #fragment; None for anything else."""
    url = url.strip()
    if not url or re.search(r"\s", url):
        return None
    if not re.match(r"[A-Za-z][A-Za-z0-9+.-]*://", url):
        if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:(?!\d)", url):      # mailto:, javascript: ...
            return None
        url = "https://" + url                                     # example.org/page
    try:
        u = urllib.parse.urlsplit(url)
        u.port                                                     # raises on a bad port
    except ValueError:
        return None
    if u.scheme.lower() not in ("http", "https") or not u.hostname:
        return None
    return urllib.parse.urlunsplit((u.scheme.lower(), u.netloc.lower(), u.path or "/", u.query, ""))


def _origin(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    return f"{u.scheme}://{u.netloc}"


class Fetcher:
    def __init__(self, delay: float = 1.0, timeout: float = 30.0, log=print):
        self.delay, self.timeout, self.log = delay, timeout, log
        self.last: dict[str, float] = {}
        self.robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def _wait(self, origin):
        t = self.last.get(origin)
        if t is not None:
            dt = time.monotonic() - t
            if dt < self.delay:
                time.sleep(self.delay - dt)
        self.last[origin] = time.monotonic()

    def get(self, url: str):
        """(final url, content type, charset, body) or raises."""
        self._wait(_origin(url))
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            ctype = (r.headers.get_content_type() or "").lower()
            charset = r.headers.get_content_charset()
            body = r.read(MAX_BYTES + 1) if ctype in HTML_TYPES else b""
            return r.geturl(), ctype, charset, body[:MAX_BYTES]

    def allowed(self, url: str) -> bool:
        origin = _origin(url)
        if origin not in self.robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                self._wait(origin)
                req = urllib.request.Request(origin + "/robots.txt", headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    rp.parse(r.read(1_000_000).decode("utf-8", errors="replace").splitlines())
            except urllib.error.HTTPError as ex:
                if ex.code in (401, 403):
                    rp.disallow_all = True       # as urllib.robotparser does
                else:
                    rp.allow_all = True          # no robots.txt: everything is allowed
            except (urllib.error.URLError, OSError, ValueError):
                rp.allow_all = True
            self.robots[origin] = rp
        return self.robots[origin].can_fetch(ROBOTS_AGENT, url)


def fetch(urls: list[str], depth: int = 0, max_pages: int = 200, delay: float = 1.0, log=print,
          fetcher: Fetcher | None = None) -> list[dict]:
    """The pages, in order: the listed ones, then (depth 1) the pages they link to. Each page:
    url, requested, title, paragraphs, lang, date, depth, fetched (ISO time, UTC)."""
    f = fetcher or Fetcher(delay=delay, log=log)
    queue = [(u, 0) for u in dict.fromkeys(filter(None, map(normalise_url, urls)))]
    seen_urls, seen_text, pages = set(), set(), []
    i = 0
    while i < len(queue) and len(pages) < max_pages:
        url, d = queue[i]
        i += 1
        if url in seen_urls:
            continue
        seen_urls.add(url)
        if d > 0 and not f.allowed(url):
            log(f"  skipped (robots.txt): {url}")
            continue
        try:
            final, ctype, charset, body = f.get(url)
        except (urllib.error.URLError, OSError, ValueError) as ex:
            log(f"  failed: {url} ({getattr(ex, 'reason', None) or ex})")
            continue
        final = normalise_url(final) or url
        if ctype not in HTML_TYPES:
            log(f"  skipped (not a web page: {ctype or 'unknown type'}): {url}")
            continue
        if final != url and final in seen_urls:
            continue
        seen_urls.add(final)
        page = html_text(body, charset)
        text = "\n".join(page["paragraphs"])
        h = hashlib.sha1(text.encode("utf-8")).hexdigest()
        if not text:
            log(f"  no text: {url}")
        elif h in seen_text:
            log(f"  same text as an earlier page: {url}")
            continue
        seen_text.add(h)
        pages.append({"url": final, "requested": url, "title": page["title"], "paragraphs": page["paragraphs"],
                      "lang": page["lang"], "date": page["date"], "depth": d,
                      "fetched": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        log(f"  {len(pages)}: {final} ({sum(len(p) for p in page['paragraphs']):,} characters)")
        if d < depth:
            base = urllib.parse.urljoin(final, page["base"]) if page["base"] else final
            origin = _origin(final)
            for href in page["links"]:
                u = normalise_url(urllib.parse.urljoin(base, href.strip()))
                if u and _origin(u) == origin and u not in seen_urls and not NOT_PAGES.search(urllib.parse.urlsplit(u).path):
                    queue.append((u, d + 1))
    return pages


def write_pages(pages: list[dict], folder: Path) -> Path:
    """One text file per page (page0001.txt ...: no date read from the name), and metadata.csv
    with file, url, site, title, date, lang, depth and fetched. Returns the CSV's path."""
    folder.mkdir(parents=True, exist_ok=True)
    width = max(4, len(str(len(pages))))
    rows = []
    for k, p in enumerate(pages, 1):
        name = f"page{k:0{width}d}.txt"
        (folder / name).write_text("\n".join(p["paragraphs"]) + "\n", encoding="utf-8")
        rows.append({"file": name, "url": p["url"], "site": urllib.parse.urlsplit(p["url"]).netloc,
                     "title": p["title"], "date": p["date"], "lang": p["lang"], "depth": p["depth"],
                     "fetched": p["fetched"]})
    path = folder / "metadata.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "url", "site", "title", "date", "lang", "depth", "fetched"])
        w.writeheader()
        w.writerows(rows)
    return path
