"""The monitors of this session: where they are and how big, in device pixels.

Read from the X server's monitor list (xrandr), which an X11 session and Xwayland both provide.
Standard library only.
"""

from __future__ import annotations

import re
import subprocess

DEFAULT = (2560, 1600)              # the size themes are made for when no monitor can be read
LINE = re.compile(r"^\s*(\d+):\s+\+?(\*?)(\S+)\s+(\d+)/\d+x(\d+)/\d+\+(-?\d+)\+(-?\d+)")


def monitors() -> list[dict]:
    """[{"index", "name", "primary", "x", "y", "width", "height"}], in the X server's order"""
    try:
        out = subprocess.run(["xrandr", "--listmonitors"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return parse(out)


def parse(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        m = LINE.match(line)
        if m:
            out.append({"index": int(m.group(1)), "primary": m.group(2) == "*", "name": m.group(3),
                        "width": int(m.group(4)), "height": int(m.group(5)),
                        "x": int(m.group(6)), "y": int(m.group(7))})
    return out


def largest_screen(found: list[dict] | None = None) -> tuple[int, int]:
    """(width, height) of the biggest monitor: the size to render a wallpaper at, so that no monitor
    shows it enlarged"""
    found = monitors() if found is None else found
    if not found:
        return DEFAULT
    m = max(found, key=lambda m: (m["width"] * m["height"], m["primary"]))
    return m["width"], m["height"]


def sizes(found: list[dict] | None = None) -> list[tuple[int, int]]:
    found = monitors() if found is None else found
    return list(dict.fromkeys((m["width"], m["height"]) for m in found))
