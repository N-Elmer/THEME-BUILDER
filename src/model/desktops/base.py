"""What every desktop backend does, and the parts they share.

A backend applies a theme pack to one desktop environment (GNOME, KDE Plasma, XFCE), checks it on
screen and restores the user's own settings.  The pack format is the same everywhere: GNOME is the
reference, and the other desktops derive their looks from the same colours (model/derive.py).

Shared here, because they are freedesktop standards every desktop follows:
    - the icon set (~/.local/share/icons, index.theme) and launcher copies that point hard-coded icon
      paths (snaps) at the themed icons
    - the live GTK3 colour file read by the small GTK3 module (assets/gtk3-module), for GTK3 apps
    - the record of the user's original settings, written once before the first theme

Progress and results are printed: the command line shows them as they are, the Settings app reads
the marked lines (ok / WARN / ERROR / LIVE / REOPEN).
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess

from src import paths
from src.files import read_json, read_text, write_json, write_text
from src.model.theme import LIBRARY

GTK3_LIVE = paths.GTK3_LIVE
GTK3_MODULE = paths.GTK3_MODULE
MARK = "/* animated-wallpaper theme:"
MANAGED = "X-AWT-Managed=true"


def run(*argv: str, timeout: float = 10) -> str:
    """a command's output ("" when it is missing or fails)"""
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def have(program: str) -> bool:
    return shutil.which(program) is not None


# ---------------------------------------------------------------- the user's originals
class Originals:
    """The settings a desktop had before the first theme, recorded once per key and put back by
    restore.  One file per desktop (state/original-<desktop>.json); written whole every time."""

    def __init__(self, path: str) -> None:
        self.path = path

    def load(self) -> dict:
        try:
            data = read_json(self.path)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def record(self, keys: dict) -> dict:
        """keys: {key: function returning the current value}; only keys not recorded yet are read"""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        st = self.load()
        new = {k: read() for k, read in keys.items() if k not in st}
        if new or not os.path.exists(self.path):
            st.update(new)
            write_json(self.path, st)
        return st

    def exists(self) -> bool:
        return os.path.exists(self.path)


# ---------------------------------------------------------------- GTK3 apps, live
def write_gtk3_live(text: str) -> None:
    """Every open GTK3 app reloads this file when it changes, so it is only written when its text
    changes: a reload with nothing new still restyles every widget, and one such reload during a quick
    double apply crashed an open image viewer inside GTK."""
    try:
        if read_text(GTK3_LIVE) == text:
            return
    except OSError:
        pass
    os.makedirs(os.path.dirname(GTK3_LIVE), exist_ok=True)
    write_text(GTK3_LIVE, text)


def gtk3_live_text() -> str:
    try:
        return read_text(GTK3_LIVE)
    except OSError:
        return ""


# ---------------------------------------------------------------- launchers with hard-coded icon paths
def system_desktop_file(did):
    dirs = [d for d in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if d]
    dirs += ["/var/lib/snapd/desktop", "/var/lib/flatpak/exports/share", "/usr/share"]
    for d in dirs:
        p = os.path.join(d, "applications", did)
        if os.path.exists(p):
            return p
    return None


def install_overrides():
    if not os.path.exists(paths.SNAP_ICONS):
        return 0
    n = 0
    appdir = paths.APPLICATIONS
    os.makedirs(appdir, exist_ok=True)
    for did, name in read_json(paths.SNAP_ICONS).items():
        src = system_desktop_file(did)
        dst = os.path.join(appdir, did)
        if not src or (os.path.exists(dst) and MANAGED not in read_text(dst, errors="ignore")):
            continue                                   # missing app, or your own override: leave it alone
        text = read_text(src, errors="ignore")
        text = re.sub(r"(?m)^Icon=/.*$", f"Icon={name}", text)
        text = text.replace("[Desktop Entry]", f"[Desktop Entry]\n{MANAGED}", 1)
        if not os.path.exists(dst) or read_text(dst, errors="ignore") != text:
            write_text(dst, text)               # unchanged files are left alone: the pause watcher
        n += 1                                  # watches this folder for newly installed apps
    return n


def remove_overrides():
    for p in glob.glob(os.path.join(paths.APPLICATIONS, "*.desktop")):
        try:
            if MANAGED in read_text(p, errors="ignore"):
                os.remove(p)
        except OSError:
            pass


def icon_in_theme(theme, name):
    base = os.path.join(paths.ICONS, theme)
    return any(glob.glob(f"{base}/*/*/{name}.{ext}") for ext in ("png", "svg"))


def launcher_icon(did):
    for p in (os.path.join(paths.APPLICATIONS, did), system_desktop_file(did)):
        if p and os.path.exists(p):
            m = re.search(r"(?m)^Icon=(.+)$", read_text(p, errors="ignore"))
            return m.group(1).strip() if m else None
    return None


def check_icons(rec, icon_rec, favourites: list[str], ok, bad) -> None:
    """the icon part of every desktop's check: the set on screen exists, and the given launchers (the
    dock's or panel's favourites) have an icon in it"""
    icons = icon_rec.icons
    whose = "this theme" if icon_rec is rec else f"'{icon_rec.name}'"
    if icon_rec is not rec:
        ok(f"icons: the icon set of '{icon_rec.name}' was chosen separately (Icon set only)")
    if not os.path.exists(os.path.join(paths.ICONS, icons, "index.theme")):
        bad("ERROR" if icon_rec is rec else "WARN", f"icons: the icon set {icons} is missing or incomplete (no index.theme)")
        return
    stock, known = [], 0
    for did in favourites:
        icon = launcher_icon(did)
        if icon is None:
            continue                                   # launcher of an app that is not installed
        known += 1
        if icon.startswith("/") or not icon_in_theme(icons, icon):
            stock.append(f"{did.removesuffix('.desktop')} ({icon})")
    if stock:
        bad("ERROR" if icon_rec is rec else "WARN",
            f"icons: {len(stock)} app(s) have no icon in {whose} and show their stock icon: " + ", ".join(stock))
    else:
        ok(f"icons: all {known} pinned apps have an icon in {icons}" if known else f"icons: icon set {icons} in place")


class Report:
    """the lines of a desktop check, counted by kind"""

    def __init__(self) -> None:
        self.n = {"ERROR": 0, "WARN": 0, "LIVE": 0, "REOPEN": 0}

    def ok(self, msg: str) -> None:
        print(f"  ok      {msg}")

    def bad(self, kind: str, msg: str) -> None:
        self.n[kind] += 1
        print(f"  {kind:7s} {msg}")

    def finish(self) -> int:
        n = self.n
        print(f"\n{n['ERROR']} problem(s) in the theme, {n['WARN']} with the desktop settings"
              + (", live window colours are not on" if n["LIVE"] else "")
              + (", some open apps need reopening" if n["REOPEN"] else "") + ".")
        return 1 if n["ERROR"] else 0


# ---------------------------------------------------------------- the interface
class Desktop:
    """One desktop environment.  The methods print progress for the command line and the Settings app."""

    name = ""                          # gnome | kde | xfce
    label = ""
    # what the Settings app may offer here: "live-colours" (a switch to turn them on), "dock-magnify"
    features: frozenset[str] = frozenset()

    def apply(self, rec, refresh: bool = False) -> int:
        """apply a whole theme; refresh: its files were just replaced on disk under the same names"""
        raise NotImplementedError

    def restore(self) -> None:
        """put back the settings the user had before the first theme"""
        raise NotImplementedError

    def set_icons(self, which: str, refresh: bool = False) -> int:
        """only the icon set: a theme's, or "default" for the user's own"""
        raise NotImplementedError

    def icon_theme(self) -> str:
        """the name of the icon theme on screen"""
        raise NotImplementedError

    def current(self) -> str | None:
        """id of the active theme (applying a whole theme sets it; Icon set only does not)"""
        raise NotImplementedError

    def icons_in_use(self) -> str | None:
        """id of the theme whose icon set is on screen (it can differ from current())"""
        icon = self.icon_theme()
        return next((t.id for t in LIBRARY.themes().values() if t.icons == icon), None)

    def status(self) -> None:
        print(f"profile: {self.current() or 'default/custom'} | desktop: {self.label} | icons: {self.icon_theme()}")

    def check(self) -> int:
        """compare the screen with the active theme (see Desktop docs in model/desktops/gnome.py)"""
        raise NotImplementedError

    def sync_css(self) -> None:
        """make the app colour files right for this session (run at login)"""

    def live_colours(self, what: str) -> int:
        """whether open app windows change colours with the theme ("on" sets it up where needed).
        The first line is LIVE on / LIVE restart / LIVE off."""
        print("LIVE on")
        print("Open app windows change colours with the theme.")
        return 0

    def set_still(self, image: str) -> None:
        """make a still picture the desktop's normal background (shown before the player starts and
        where the player does not draw)"""

    def player_hosted(self) -> bool:
        """True when the desktop itself plays the video (a desktop plug-in) instead of the player window"""
        return False

    def doctor(self, ok, warn) -> None:
        """extra checks for animated-wallpaper doctor"""
