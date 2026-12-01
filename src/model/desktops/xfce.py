"""XFCE: apply a theme, check it, and put the original settings back.

XFCE is built on GTK3, so most of the look comes from the same places as on GNOME, live:
    - every GTK3 app (panel, file manager, settings, terminal) takes the theme's colours from the live
      colour file the GTK3 module reloads (pack's title-bar CSS + model/derive.py gtk3_widgets), on top of
      Adwaita; the module is loaded through XSETTINGS (Gtk/Modules), which XFCE serves
    - window frames: an xfwm4 theme made from the theme's colours (model/derive.py xfwm4_theme)
    - icons: the theme's icon set (XSETTINGS Net/IconThemeName)
    - xfce4-terminal colours (its xfconf channel)
    - GTK4/libadwaita apps: ~/.config/gtk-4.0/gtk.css with the theme's colours (read when they start)
Settings are changed with xfconf-query; what the user had is recorded once and restored.
"""

from __future__ import annotations

import os
import shutil
import subprocess

from src import paths
from src.model import dircolors
from src.files import read_text, write_text
from src.model import appcolors as A
from src.model import derive
from src.model.desktops.base import (MARK, Desktop, Originals, Report, check_icons, gtk3_live_text, have,
                                     install_overrides, remove_overrides, run, write_gtk3_live)
from src.model.theme import LIBRARY

ORIGINALS = os.path.join(paths.STATE, "original-xfce.json")
UNSET = "\0unset"                       # a property that did not exist before the first theme
# (channel, property, type) the theme sets
SETTINGS = [("xsettings", "/Net/ThemeName", "string"), ("xsettings", "/Net/IconThemeName", "string"),
            ("xsettings", "/Gtk/Modules", "string"), ("xfwm4", "/general/theme", "string")]
TERMINAL = "xfce4-terminal"
TERMINAL_COLOURS = ["color-foreground", "color-background", "color-cursor", "color-cursor-foreground",
                    "color-selection", "color-selection-background", "color-bold", "color-palette"]
TERMINAL_FLAGS = ["color-use-theme", "color-cursor-use-default", "color-selection-use-default",
                  "color-bold-use-default"]


def xget(channel: str, prop: str) -> str | None:
    """an xfconf property's value, or None when it does not exist"""
    try:
        r = subprocess.run(["xfconf-query", "-c", channel, "-p", prop], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.rstrip("\n") if r.returncode == 0 else None


def xset(channel: str, prop: str, value: str, kind: str = "string") -> None:
    """set (creating it when needed) an xfconf property"""
    subprocess.run(["xfconf-query", "-c", channel, "-p", prop, "-n", "-t", kind, "-s", value],
                   capture_output=True, timeout=5)


def xreset(channel: str, prop: str) -> None:
    subprocess.run(["xfconf-query", "-c", channel, "-p", prop, "-r"], capture_output=True, timeout=5)


def backdrop_images() -> list[str]:
    """every xfdesktop property that names a background picture (one per monitor and workspace)"""
    out = run("xfconf-query", "-c", "xfce4-desktop", "-l")
    return [p for p in out.split() if p.endswith("/last-image") or p.endswith("/image-path")]


class XfceDesktop(Desktop):
    name, label = "xfce", "XFCE"
    features: frozenset[str] = frozenset()

    def __init__(self) -> None:
        self.originals = Originals(ORIGINALS)

    # ---------------------------------------------------------------- reading
    def icon_theme(self) -> str:
        return xget("xsettings", "/Net/IconThemeName") or ""

    def current(self):
        frame = xget("xfwm4", "/general/theme") or ""
        return next((t.id for t in LIBRARY.themes().values() if t.shell == frame), None)

    def status(self):
        print(f"profile: {self.current() or 'default/custom'} | desktop: XFCE | window frames: "
              f"{xget('xfwm4', '/general/theme') or '(default)'} | icons: {self.icon_theme()} | gtk: "
              f"{xget('xsettings', '/Net/ThemeName') or ''}")

    # ---------------------------------------------------------------- changing
    def record(self) -> dict:
        keys = {f"{c}|{p}": (lambda c=c, p=p: xget(c, p) or UNSET) for c, p, _ in SETTINGS}
        for prop in TERMINAL_COLOURS + TERMINAL_FLAGS:
            keys[f"{TERMINAL}|/{prop}"] = (lambda p=prop: xget(TERMINAL, "/" + p) or UNSET)
        for prop in backdrop_images():
            keys[f"xfce4-desktop|{prop}"] = (lambda p=prop: xget("xfce4-desktop", p) or UNSET)
        return self.originals.record(keys)

    def gtk3_css(self, rec) -> str:
        try:
            title = read_text(rec.gtk3_css)
        except OSError:
            title = ""
        return f"{MARK} {rec.id} */\n" + derive.gtk3_widgets(rec) + "\n" + title

    def apply(self, rec, refresh=False):
        if rec.installing:
            print(f"'{rec.name}' is being installed right now: apply it when the install has finished")
            return 1
        if not have("xfconf-query"):
            print("xfconf-query is missing: this does not look like an XFCE session")
            return 1
        self.record()
        # app colours: live through the GTK3 module (loaded via XSETTINGS) on top of Adwaita
        write_gtk3_live(self.gtk3_css(rec))
        modules = [m for m in (xget("xsettings", "/Gtk/Modules") or "").split(":")
                   if m and os.path.basename(m) != os.path.basename(paths.GTK3_MODULE)]
        if os.path.exists(paths.GTK3_MODULE):
            xset("xsettings", "/Gtk/Modules", ":".join(modules + [paths.GTK3_MODULE]))
        xset("xsettings", "/Net/ThemeName", "Adwaita-dark" if rec.scheme == "dark" else "Adwaita")
        self.write_gtk4(rec)
        # window frames
        frames = os.path.join(paths.SHELL_THEMES, rec.shell, "xfwm4")
        derive.xfwm4_theme(rec, frames)
        if refresh and xget("xfwm4", "/general/theme") == rec.shell:
            xset("xfwm4", "/general/theme", "Default")        # same name: xfwm4 reloads only on a change
        xset("xfwm4", "/general/theme", rec.shell)
        # icons
        if refresh and self.icon_theme() == rec.icons:
            xset("xsettings", "/Net/IconThemeName", "Adwaita")
        xset("xsettings", "/Net/IconThemeName", rec.icons)
        n = install_overrides()
        dircolors.apply()                              # ls colours readable on the palette
        # terminal
        for prop, value in derive.xfce_terminal(rec).items():
            xset(TERMINAL, "/" + prop, value)
        for prop in TERMINAL_FLAGS:
            xset(TERMINAL, "/" + prop, "false", "bool")
        print(f"desktop theme: {rec.id} (XFCE: window frames {rec.shell}, icons {rec.icons}, "
              f"{n} launcher icons redirected)")
        return 0

    def write_gtk4(self, rec) -> None:
        dst = A.USER_CSS
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst) and not read_text(dst).startswith(MARK):
            backup = dst + ".before-animated-wallpaper"
            if not os.path.exists(backup):
                shutil.copy2(dst, backup)
        write_text(dst, f"{MARK} {rec.id} */\n/* static colours: GTK4 apps read them when they start */\n"
                        + A.defines(rec) + A.RULES)

    def restore(self):
        if not self.originals.exists():
            print("nothing to restore (no theme was applied yet)")
            return
        st = self.originals.load()
        for key, value in st.items():
            channel, prop = key.split("|", 1)
            kind = "bool" if prop.lstrip("/") in TERMINAL_FLAGS else "string"
            if value == UNSET:
                xreset(channel, prop)
            else:
                xset(channel, prop, value, kind)
        write_gtk3_live("")
        dst = A.USER_CSS
        if os.path.exists(dst) and read_text(dst).startswith(MARK):
            os.remove(dst)
            if os.path.exists(dst + ".before-animated-wallpaper"):
                shutil.move(dst + ".before-animated-wallpaper", dst)
        remove_overrides()
        dircolors.restore()
        print("desktop theme: restored your original settings")

    def set_icons(self, which, refresh=False):
        rec = LIBRARY.get(which)
        if rec:
            self.record()
            xset("xsettings", "/Net/IconThemeName", rec.icons)
            n = install_overrides()
            print(f"icons: {rec.icons} ({n} launcher icons redirected)")
        elif which == "default":
            original = self.originals.load().get("xsettings|/Net/IconThemeName")
            if original and original != UNSET:
                xset("xsettings", "/Net/IconThemeName", original)
            else:
                xreset("xsettings", "/Net/IconThemeName")
            remove_overrides()
            print(f"icons: {self.icon_theme()}")
        else:
            print("usage: animated-wallpaper theme icons <theme id>|default     (ids: " + ", ".join(LIBRARY.themes()) + ")")
            return 1
        return 0

    def set_still(self, image):
        for prop in backdrop_images():
            if prop.endswith("/last-image"):
                xset("xfce4-desktop", prop, image)

    # ---------------------------------------------------------------- checking
    def check(self):
        rec = LIBRARY.get(self.current() or "")
        if not rec:
            print("  WARN    no installed theme is active (the window frames do not belong to an installed theme)")
            print("\n0 problem(s) in the theme, 1 with the desktop settings.")
            return 0
        report = Report()
        ok, bad = report.ok, report.bad
        print(f"checking the desktop against '{rec.name}' ({rec.id})")
        frames = os.path.join(paths.SHELL_THEMES, rec.shell, "xfwm4", "themerc")
        (ok if os.path.exists(frames) else lambda m: bad("ERROR", m))(
            f"window frames: {rec.shell}" if os.path.exists(frames) else f"window frames: {frames} is missing")
        icon_id = self.icons_in_use()
        icon_rec = LIBRARY.get(icon_id) if icon_id and icon_id != rec.id else rec
        check_icons(rec, icon_rec, panel_launchers(), ok, bad)
        live = gtk3_live_text()
        if live.startswith(f"{MARK} {rec.id} */"):
            ok("app colours: theme colours in place (GTK3 apps and the panel, live)")
        else:
            bad("WARN", "app colours: the colours in use are not this theme's (apply the theme again)")
        if paths.GTK3_MODULE not in (xget("xsettings", "/Gtk/Modules") or ""):
            bad("WARN", "app colours: the GTK3 colour module is not loaded (apply the theme again)")
        want = derive.xfce_terminal(rec)["color-background"]
        have_bg = xget(TERMINAL, "/color-background")
        if have_bg and have_bg.lower() != want:
            bad("WARN", f"terminal: its background is {have_bg}, the theme uses {want}")
        else:
            ok("terminal: colours set")
        if rec.video and not os.path.exists(rec.video):
            bad("ERROR", f"wallpaper: {rec.video} is missing")
        elif rec.video:
            ok("wallpaper: video in place")
        return report.finish()

    def doctor(self, ok, warn):
        if not have("xfconf-query"):
            warn("xfconf-query is missing (package xfconf): themes cannot be applied")


def panel_launchers() -> list[str]:
    """the .desktop names of the launchers on the XFCE panels"""
    out = []
    root = os.path.expanduser("~/.config/xfce4/panel")
    for folder, _dirs, files in os.walk(root):
        for f in files:
            if f.endswith(".desktop"):
                try:
                    text = read_text(os.path.join(folder, f), errors="ignore")
                except OSError:
                    continue
                for line in text.splitlines():
                    if line.startswith("X-XFCE-Source="):
                        out.append(os.path.basename(line.split("=", 1)[1].strip()).replace("%2D", "-"))
    return out

