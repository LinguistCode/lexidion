# SPDX-License-Identifier: GPL-3.0-or-later
"""Reading the small JSON files that the app rewrites as a whole (subcorpora, exclusions, metadata
schema, settings). A damaged file must not be taken for an empty one: the next change would replace
it and what it held would be lost."""
from __future__ import annotations

import json
import shutil
from pathlib import Path


def read_json(path, kind=dict):
    """(content, problem). A missing file: (None, None). A file that is not valid JSON, or whose
    content is not a `kind`: (None, a message), after a copy was kept next to it as <name>.damaged.
    A file that the drive cannot read raises OSError."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, None
    try:
        data = json.loads(raw.decode("utf-8-sig"))
        if isinstance(data, kind):
            return data, None
        why = "unexpected content"
    except ValueError as ex:         # JSONDecodeError and UnicodeDecodeError
        why = str(ex)
    copy = path.with_name(path.name + ".damaged")
    n = 1
    while copy.exists() and copy.read_bytes() != raw:
        n += 1
        copy = path.with_name(f"{path.name}.damaged{n}")
    if not copy.exists():
        shutil.copyfile(path, copy)
        print(f"WARNING: {path} is damaged ({why}); kept as {copy.name}", flush=True)
    msg = f"{path.name} is damaged ({why}) and was ignored; it is kept as {copy.name} in {path.parent}"
    return None, msg
