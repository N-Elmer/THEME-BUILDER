"""Reading and writing the app's small text and JSON files.

Every write goes to a temporary file next to the target and is renamed over it, so a reader (or a
crash halfway through) never sees a half-written file.  Every read closes its file.
Standard library only.
"""

from __future__ import annotations

import json
import os


def read_text(path: str, errors: str = "strict", encoding: str | None = None) -> str:
    """the whole file as text; raises OSError like open() does"""
    with open(path, errors=errors, encoding=encoding) as fh:
        return fh.read()


def read_bytes(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def read_json(path: str):
    """the parsed file; raises OSError or ValueError"""
    with open(path) as fh:
        return json.load(fh)


def write_text(path: str, text: str) -> None:
    tmp = f"{path}.tmp-{os.getpid()}"
    try:
        with open(tmp, "w") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def write_json(path: str, data, indent: int = 1) -> None:
    write_text(path, json.dumps(data, indent=indent) + "\n")


def same_file(a: str, b: str) -> bool:
    """True when both files exist and hold the same bytes"""
    try:
        return read_bytes(a) == read_bytes(b)
    except OSError:
        return False
