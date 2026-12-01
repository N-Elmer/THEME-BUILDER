"""ls colours that stay readable on every theme's terminal palette.

ls draws three kinds of entry as light text on a coloured background: other-writable folders
(OTHER_WRITABLE 34;42, blue on green), sticky folders (STICKY 37;44) and setuid files (SETUID 37;41).
A dark theme needs its ANSI colours bright to be readable on its background, so blue text on a green
background (or white on blue, white on red) has almost no contrast with any theme's palette.  ls's
other highlights already use dark text on the colour (30;42, 30;43, 30;41), which every theme passes
(pack validate checks palette[0] on each colour), so these three get dark text too.

While a theme is applied, ~/.dircolors holds ls's own database with only those three entries changed.
Debian's and Ubuntu's ~/.bashrc and Fedora's colorls.sh read it in every new shell.  The file is written
only when the user has no ~/.dircolors or ~/.dir_colors of their own, and removed again with the rest of
the theme (Desktop.restore).
"""

from __future__ import annotations

import os
import subprocess

from src import paths

MARK = "# Written by Animated Wallpaper: ls colours that stay readable on the theme's terminal colours."
READABLE = {"OTHER_WRITABLE": "30;42", "STICKY": "30;44", "SETUID": "30;41"}


def ours() -> bool:
    try:
        with open(paths.DIRCOLORS, encoding="utf-8") as f:
            return f.readline().rstrip("\n") == MARK
    except OSError:
        return False


def database() -> str | None:
    """ls's default colour database with the three light-on-colour entries made readable"""
    try:
        r = subprocess.run(["dircolors", "-p"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0 or not r.stdout:
        return None
    out = []
    for line in r.stdout.splitlines():
        parts = line.split(None, 2)
        if parts and parts[0] in READABLE and len(parts) >= 2:
            line = " ".join([parts[0], READABLE[parts[0]]] + parts[2:])
        out.append(line)
    return "\n".join(out) + "\n"


def apply() -> bool:
    """write ~/.dircolors unless the user has their own; True when ours is in place"""
    if (os.path.exists(paths.DIRCOLORS) and not ours()) or os.path.exists(paths.DIR_COLORS):
        return False                                   # the user's own colours: leave them alone
    db = database()
    if db is None:
        return False
    text = (MARK + "\n# New terminals use it; it is removed when you go back to your own desktop look.\n" + db)
    try:
        with open(paths.DIRCOLORS, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        return False
    return True


def restore() -> None:
    if ours():
        os.remove(paths.DIRCOLORS)
