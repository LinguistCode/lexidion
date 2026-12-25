# SPDX-License-Identifier: GPL-3.0-or-later
"""Corpora that sit in the wrong place in the data folder, and moving them into place.

The app lists a corpus only when its index is at `<data folder>/corpora/<id>/index/meta.json`.
After the data folder is changed (desktop app, Corpora page), users move their files by hand, and
the most natural move puts the old data folder *inside* the new one (`<new>/data/corpora/<id>`);
others move only the corpus folders (`<new>/<id>`), or forget to move them at all. Each of these
showed "no corpus yet" with no explanation. `find_misplaced` finds such folders so the Corpora
page can say where they are and offer to move them; `move_item` moves one of them.

Only folders found by `find_misplaced` can be moved (the endpoint takes an index into its list,
never a free path), and nothing is ever overwritten: a corpus whose folder name is already taken,
or a lexicon or reference file that already exists, stays where it is and is reported.
"""
from __future__ import annotations

import errno
import json
import os
import shutil
import time
from pathlib import Path

MAX_DEPTH = 4            # <data>/<a>/<b>/<c>/<corpus>: deep enough for <new>/data/corpora/<id>
MAX_DIRS = 5000          # stop scanning a huge folder (a data folder set to a whole drive)
SKIP = {"index", "index.partial", "lexicons", "reference", "logs", "tools", "coding", "node_modules"}
SIDE_FOLDERS = ("lexicons", "reference")   # data-folder level folders that travel with the corpora
MOVING = ".moving"       # copies in progress across drives, in the data folder (hidden: never listed)


def _is_corpus(d: Path) -> bool:
    return (d / "index" / "meta.json").is_file()


def _same(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False


def _files(d: Path) -> list[Path]:
    try:
        return sorted(p for p in d.iterdir() if p.is_file())
    except OSError:
        return []


def _scan(start: Path, max_depth: int, skip: frozenset[Path] = frozenset()) -> list[Path]:
    """Corpus folders under `start` (not `start` itself), breadth first, without descending into a
    corpus, a hidden folder, an index or a folder of `skip`."""
    found, queue, seen = [], [(start, 0)], 0
    while queue:
        d, depth = queue.pop(0)
        try:
            children = sorted((c for c in d.iterdir() if c.is_dir()), key=lambda p: p.name.casefold())
        except OSError:
            continue
        for c in children:
            seen += 1
            if seen > MAX_DIRS:
                return found
            if c.name.startswith(".") or c.name in SKIP or c.name.startswith("index.old-") or c in skip:
                continue
            if _is_corpus(c):
                found.append(c)
            elif depth + 1 < max_depth and not c.is_symlink():
                queue.append((c, depth + 1))
    return found


def _corpus_name(d: Path) -> str:
    try:
        return json.loads((d / "index" / "meta.json").read_text(encoding="utf-8")).get("name") or d.name
    except (OSError, ValueError):
        return d.name


def find_misplaced(data_dir: Path, old_data_dir: Path | None = None, skip=()) -> list[dict]:
    """Corpus folders (and lexicon / reference-list folders next to them) that the app cannot see.

    - inside the data folder but not at corpora/<id> (a data folder moved into the new one, corpus
      folders put at its top level, a corpora folder inside corpora...);
    - in `old_data_dir` (the desktop app's default data folder) when another data folder is in use:
      corpora that were not moved at all.
    `skip`: folders known to be unreadable, not looked into (each could block for minutes).

    Each item: kind ("corpus", "lexicons" or "reference"), path, name, target, and `blocked` (why it
    cannot be moved, or None)."""
    data_dir = Path(data_dir)
    corpora = data_dir / "corpora"
    items: list[dict] = []
    roots: list[Path] = []          # folders that look like data folders, whose side folders travel too
    seen: set[Path] = set()

    def add_corpus(d: Path, where: str):
        key = d.resolve()
        if key in seen:                 # the old folder can be inside the new one
            return
        seen.add(key)
        target = corpora / d.name
        blocked = None
        if target.exists():
            blocked = f"a corpus folder named “{d.name}” is already in {corpora}"
        items.append({"kind": "corpus", "path": str(d), "name": _corpus_name(d), "target": str(target),
                      "where": where, "blocked": blocked})
        root = d.parent.parent if d.parent.name.casefold() == "corpora" else None
        if root is not None and not _same(root, data_dir) and root not in roots:
            roots.append(root)

    if data_dir.is_dir():
        for d in _scan(data_dir, MAX_DEPTH, frozenset(skip)):
            if _same(d.parent, corpora) or _same(d, data_dir):
                continue                # in place (listed), or the legacy <data>/index
            add_corpus(d, "data")
    if old_data_dir is not None and not _same(old_data_dir, data_dir) and (old_data_dir / "corpora").is_dir():
        if not any(_same(old_data_dir, r) for r in roots):
            roots.append(old_data_dir)
        for d in sorted((c for c in (old_data_dir / "corpora").iterdir() if c.is_dir() and _is_corpus(c)),
                        key=lambda p: p.name.casefold()):
            add_corpus(d, "old")
    if not items:
        return []                       # side folders alone are not worth a message
    for root in roots:
        for side in SIDE_FOLDERS:
            files = _files(root / side)
            if files:
                taken = [f.name for f in files if (data_dir / side / f.name).exists()]
                items.append({"kind": side, "path": str(root / side), "name": f"{len(files)} file(s)",
                              "target": str(data_dir / side),
                              "where": "old" if old_data_dir is not None and _same(root, old_data_dir) else "data",
                              "blocked": f"{len(taken)} file(s) with the same name already there: they stay"
                              if taken else None})
    return items


def _retry(fn, tries: int = 20, wait: float = 0.25):
    for k in range(tries):
        try:
            return fn()
        except PermissionError:
            if k == tries - 1:
                raise
            time.sleep(wait)


def _move_dir(src: Path, dst: Path, tmp_root: Path):
    """Move a folder without ever showing a half-copied corpus at `dst`: a rename on the same drive;
    across drives, a copy into `tmp_root` (a hidden folder of the data folder, which the app never
    lists), renamed into place when complete, then the source removed."""
    if dst.is_dir() and any(dst.iterdir()):
        raise ValueError(f"There is already a folder {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        _retry(lambda: os.replace(src, dst))
        return
    except OSError as ex:
        if not _cross_device(ex):
            raise
    tmp = tmp_root / dst.name
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(src, tmp)
    _retry(lambda: os.replace(tmp, dst))
    shutil.rmtree(src, ignore_errors=True)


def _move_file(src: Path, dst: Path, tmp_root: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        _retry(lambda: os.replace(src, dst))
        return
    except OSError as ex:
        if not _cross_device(ex):
            raise
    tmp_root.mkdir(parents=True, exist_ok=True)
    tmp = tmp_root / dst.name
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)
    src.unlink()


def _cross_device(ex: OSError) -> bool:
    return ex.errno == errno.EXDEV or getattr(ex, "winerror", None) == 17   # ERROR_NOT_SAME_DEVICE


def _prune(d: Path, stop: Path):
    """Remove `d` and its parents while they are empty, up to (not including) `stop`."""
    d = Path(d)
    while not _same(d, stop) and stop in d.parents:
        try:
            d.rmdir()
        except OSError:
            return
        d = d.parent


def move_item(item: dict, data_dir: Path) -> dict:
    """Move one item of find_misplaced into place. Returns {"moved": [...], "kept": [...]}."""
    src, data_dir = Path(item["path"]), Path(data_dir)
    if item.get("blocked") and item["kind"] == "corpus":
        raise ValueError(f"“{item['name']}” cannot be moved: {item['blocked']}")
    moved, kept = [], []
    tmp_root = data_dir / MOVING
    if item["kind"] == "corpus":
        _move_dir(src, Path(item["target"]), tmp_root)
        moved.append(item["name"])
    else:
        for f in _files(src):
            dst = data_dir / item["kind"] / f.name
            if dst.exists():
                kept.append(str(f))
            else:
                _move_file(f, dst, tmp_root)
                moved.append(f.name)
    shutil.rmtree(tmp_root, ignore_errors=True)
    if item.get("where") == "data":
        _prune(src if item["kind"] != "corpus" else src.parent, data_dir)
    return {"moved": moved, "kept": kept}
