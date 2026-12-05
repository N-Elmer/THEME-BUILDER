"""GNOME (the reference desktop): apply a theme, check it, and put the original settings back.

Touches only your own settings and files: the GNOME Shell theme (User Themes extension), the icon
theme, the Yaru accent, app window colours (GTK3 through a small GTK module, GTK4 through per-accent
colour files), Ubuntu Dock colours, GNOME Terminal colours, and per-user launcher copies that point
hard-coded snap icon paths at the themed icons.  The settings you had before the first theme are
recorded once and restored by Desktop.restore().

Progress and results are printed: the command line shows them as they are, the Settings app reads
the marked lines (ok / WARN / ERROR / LIVE / REOPEN).
"""

from __future__ import annotations

import functools
import glob
import os
import re
import shutil
import subprocess
import time

from src import paths
from src.model import dircolors
from src.files import read_json, read_text, write_json, write_text
from src.model import appcolors as A
from src.model.desktops.base import (GTK3_LIVE, GTK3_MODULE, MARK, Desktop, Report, check_icons,
                                     install_overrides, remove_overrides, run, write_gtk3_live)
from src.model.theme import LIBRARY

UT = "user-theme@gnome-shell-extensions.gcampax.github.com"
IFACE = "org.gnome.desktop.interface"
DOCK = "org.gnome.shell.extensions.dash-to-dock"
USERTHEME = "org.gnome.shell.extensions.user-theme"
TILING = "org.gnome.shell.extensions.tiling-assistant"
XSET = "org.gnome.settings-daemon.plugins.xsettings"
GTK3_ENV = os.path.join(paths.ENVIRONMENT_D, "90-animated-wallpaper-gtk3.conf")
BACKGROUND = "org.gnome.desktop.background"


def dock(bg, opacity, dots, border):
    return {"custom-background-color": "true", "background-color": f"'{bg}'", "transparency-mode": "'FIXED'",
            "background-opacity": str(opacity), "running-indicator-style": "'SEGMENTED'",
            "custom-theme-customize-running-dots": "true", "custom-theme-running-dots-color": f"'{dots}'",
            "custom-theme-running-dots-border-color": f"'{border}'", "custom-theme-running-dots-border-width": "0",
            "extend-height": "false"}            # a floating bar hugging its icons (macOS-style), not full height


# GNOME's own accent colours (GNOME 47 and later, org.gnome.desktop.interface accent-color)
GNOME_ACCENTS = {"blue": "#3584e4", "teal": "#2190a4", "green": "#3a944a", "yellow": "#c88800",
                 "orange": "#ed5b00", "red": "#e62d42", "pink": "#d56199", "purple": "#9141ac", "slate": "#6f8396"}


# Ubuntu's libadwaita (25.04 and later, GNOME 47+) takes the Yaru accent from the system accent colour,
# not from the GTK theme name: system accent -> Yaru accent, as in its style-manager patch
YARU_SYSTEM = {"default": "orange", "blue": "blue", "prussiangreen": "teal", "olive": "green", "yellow": "yellow",
               "red": "red", "magenta": "pink", "purple": "purple", "sage": "slate", "wartybrown": "brown"}


def system_accent(rec):
    """the accent-color value that makes libadwaita load this theme's colour file (None: leave it)"""
    if "accent-color" not in run("gsettings", "list-keys", IFACE).split():
        return None                                     # GNOME 46: the GTK theme name alone decides
    if yaru():
        return YARU_SYSTEM.get(rec.accent)
    return nearest_accent(rec.gtk4_colors.get("accent_bg_color", ""))


def yaru() -> bool:
    """True on Ubuntu: Yaru's GTK themes select the accent (and with it the app colour files)"""
    return os.path.isdir("/usr/share/themes/Yaru")


def gtk_theme_for(rec) -> str:
    """the GTK theme a theme sets: its Yaru accent on Ubuntu, plain Adwaita elsewhere"""
    if yaru():
        return rec.gtk_theme
    return "Adwaita-dark" if rec.scheme == "dark" else "Adwaita"


def nearest_accent(colour: str) -> str:
    """GNOME's accent closest in hue to the theme's"""
    import colorsys
    def hue(c):
        r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
        h, _l, s = colorsys.rgb_to_hls(r, g, b)
        return h, s
    want, sat = hue(colour if len(colour) == 7 else "#3584e4")
    if sat < 0.2:
        return "slate"                                  # a grey theme

    def distance(accent):                                # hue first; saturation only settles near ties
        h, s = hue(GNOME_ACCENTS[accent])
        return min(abs(h - want), 1 - abs(h - want)) + 0.02 * abs(s - sat)
    return min(GNOME_ACCENTS, key=distance)


def profile(rec):
    d = rec.dock
    return dict(shell=rec.shell, gtk=gtk_theme_for(rec), icons=rec.icons,
                scheme=rec.scheme,
                dock=dock(d.get("background", "#101418"), d.get("opacity", 0.7), d.get("indicator", "#ffffff"),
                          d.get("indicator_border", "#888888")))


# Ptyxis (Ubuntu's terminal from 25.10): each theme gets a palette file in its user palette folder, which
# Ptyxis watches, and every profile points at the active theme's one.  Its window is see-through dark.
PTYXIS = "org.gnome.Ptyxis"
PTYXIS_PALETTES = os.path.join(paths.HOME, ".local/share/org.gnome.Ptyxis/palettes")
PTYXIS_KEYS = ["palette", "opacity"]
PTYXIS_OPACITY = 0.8                    # when GNOME Terminal has no see-through setting of yours to copy


def ptyxis_id(tid):
    return f"animated-wallpaper-{tid}"


def ptyxis_palette(rec):
    """the theme's terminal colours as a Ptyxis .palette file (same in its light and dark face)"""
    t = rec.terminal
    face = [f"Background={t['background']}", f"Foreground={t['foreground']}",
            f"Cursor={t['cursor_background']}"] + [f"Color{i}={c}" for i, c in enumerate(t["palette"])]
    body = "\n".join(face)
    return f"[Palette]\nName={rec.name} (Animated Wallpaper)\n\n[Light]\n{body}\n\n[Dark]\n{body}\n"


def ptyxis_sync():
    """one palette file per installed theme with terminal colours; drop ones no theme owns"""
    os.makedirs(PTYXIS_PALETTES, exist_ok=True)
    wanted = {ptyxis_id(r.id) + ".palette": ptyxis_palette(r) for r in LIBRARY.themes().values()
              if term_values(r.terminal)}
    for name, text in wanted.items():
        path = os.path.join(PTYXIS_PALETTES, name)
        if not os.path.exists(path) or read_text(path) != text:
            write_text(path, text)
    for path in glob.glob(os.path.join(PTYXIS_PALETTES, ptyxis_id("*") + ".palette")):
        if os.path.basename(path) not in wanted:
            os.remove(path)


def ptyxis_opacity():
    """the see-through level of your GNOME Terminal profile, so both terminals look alike"""
    for p in [p for p in term_profiles() if not p.startswith("/org/gnome/Ptyxis/")][:1]:
        read = lambda k: subprocess.run(["dconf", "read", p + k], capture_output=True, text=True).stdout.strip()
        if read("use-transparent-background") == "true":
            try:
                return round(1 - int(read("background-transparency-percent") or 0) / 100, 2)
            except ValueError:
                pass
    return PTYXIS_OPACITY


def ptyxis_values(rec):
    return {"palette": f"'{ptyxis_id(rec.id)}'", "opacity": str(ptyxis_opacity())}


# GNOME Terminal: background tint, text colour, ANSI palette, cursor and selection follow the theme.
# Your transparency setting is left alone.  use-theme-colors is true on a fresh install (the profile
# then takes the GTK theme's colours and ignores every colour below), so a theme turns it off.
TERM_KEYS = ["use-theme-colors", "background-color", "foreground-color", "palette", "cursor-colors-set",
             "cursor-background-color", "cursor-foreground-color", "highlight-colors-set",
             "highlight-background-color", "highlight-foreground-color", "bold-color-same-as-fg"]


def term_values(t):
    if not t or len(t.get("palette", [])) != 16:
        return None
    q = lambda c: f"'{c}'"
    return {"use-theme-colors": "false",
            "background-color": q(t["background"]), "foreground-color": q(t["foreground"]),
            "palette": "[" + ", ".join(q(c) for c in t["palette"]) + "]",
            "cursor-colors-set": "true", "cursor-background-color": q(t["cursor_background"]),
            "cursor-foreground-color": q(t["cursor_foreground"]), "highlight-colors-set": "true",
            "highlight-background-color": q(t["highlight_background"]),
            "highlight-foreground-color": q(t["highlight_foreground"]), "bold-color-same-as-fg": "true"}


SNAPSHOT_KEYS = [(IFACE, "gtk-theme"), (IFACE, "icon-theme"), (IFACE, "color-scheme"), (USERTHEME, "name")] + \
                [(DOCK, k) for k in dock("", 0, "", "")]
SNAPSHOT_KEYS.append((XSET, "enabled-gtk-modules"))
SNAPSHOT_KEYS.append((IFACE, "accent-color"))            # GNOME 47+ (empty, and left alone, on 46)
HINT_KEYS = ["active-window-hint", "active-window-hint-color", "active-window-hint-border-size",
             "active-window-hint-inner-border-size"]


def gget(schema, key):
    return subprocess.run(["gsettings", "get", schema, key], capture_output=True, text=True).stdout.strip()


def gset(schema, key, value):
    subprocess.run(["gsettings", "set", schema, key, value], capture_output=True)


def ut_enabled():
    return UT in gget("org.gnome.shell", "enabled-extensions")


def snapshot():
    os.makedirs(paths.STATE, exist_ok=True)
    if os.path.exists(paths.ORIGINAL_SETTINGS):
        st = read_json(paths.ORIGINAL_SETTINGS)
        changed = False
        if "hint" not in st:                      # added later: record the originals once
            st["hint"] = {k: gget(TILING, k) for k in HINT_KEYS}
            changed = True
        for sc, k in SNAPSHOT_KEYS:
            if f"{sc}|{k}" not in st:
                st[f"{sc}|{k}"] = gget(sc, k)
                changed = True
        if changed:
            write_json(paths.ORIGINAL_SETTINGS, st)
        return
    st = {f"{s}|{k}": gget(s, k) for s, k in SNAPSHOT_KEYS}
    st["user-theme-enabled"] = ut_enabled()
    st["hint"] = {k: gget(TILING, k) for k in HINT_KEYS}
    write_json(paths.ORIGINAL_SETTINGS, st)


# ---------------------------------------------------------------- GNOME Terminal colours
def term_profiles():
    """dconf folders of every GNOME Terminal and Ptyxis profile"""
    ids = subprocess.run(["gsettings", "get", "org.gnome.Terminal.ProfilesList", "list"],
                         capture_output=True, text=True).stdout
    ptyxis = subprocess.run(["gsettings", "get", PTYXIS, "profile-uuids"], capture_output=True, text=True).stdout
    return ([f"/org/gnome/terminal/legacy/profiles:/:{i}/" for i in re.findall(r"[0-9a-f-]{36}", ids)]
            + [f"/org/gnome/Ptyxis/Profiles/{i}/" for i in re.findall(r"[0-9a-f]{32}", ptyxis)])


def term_keys(p):
    return PTYXIS_KEYS if p.startswith("/org/gnome/Ptyxis/") else TERM_KEYS


def term_snapshot():
    os.makedirs(paths.STATE, exist_ok=True)
    path = paths.ORIGINAL_TERMINAL
    if os.path.exists(path):
        st = read_json(path)
        added = False
        for p in term_profiles():                 # keys themed later: record their originals once
            for k in term_keys(p):
                if k not in st.setdefault(p, {}):
                    st[p][k] = subprocess.run(["dconf", "read", p + k], capture_output=True, text=True).stdout.strip()
                    added = True
        if added:
            write_json(path, st)
        return st
    st = {p: {k: subprocess.run(["dconf", "read", p + k], capture_output=True, text=True).stdout.strip()
              for k in term_keys(p)} for p in term_profiles()}
    write_json(path, st)
    return st


def term_apply(rec):
    """rec: a theme record, or None to put your original colours back"""
    st = term_snapshot()
    colours = term_values(rec.terminal) if rec else None
    if rec and not colours:
        return                                        # theme defines no terminal colours: leave as is
    if rec:
        ptyxis_sync()                                 # palette files before the profiles point at them
        pty = ptyxis_values(rec)
    for p in term_profiles():
        want = (pty if p.startswith("/org/gnome/Ptyxis/") else colours) if rec else None
        for k in term_keys(p):
            v = want[k] if want else st.get(p, {}).get(k, "")
            if v:
                subprocess.run(["dconf", "write", p + k, v], capture_output=True)
            else:
                subprocess.run(["dconf", "reset", p + k], capture_output=True)
    if not rec:
        for path in glob.glob(os.path.join(PTYXIS_PALETTES, ptyxis_id("*") + ".palette")):
            os.remove(path)


# ---------------------------------------------------------------- GTK colour overrides
SHADOW_MARK = ".animated-wallpaper"


def remove_gtk_themes():
    """an earlier approach shadowed Yaru themes in ~/.local/share/themes: clean any that are left"""
    for d in glob.glob(os.path.join(paths.SHELL_THEMES, "Yaru*")):
        if os.path.exists(os.path.join(d, SHADOW_MARK)):
            shutil.rmtree(d)


def enable_gtk3_module():
    """GTK3 apps (GNOME Terminal pins its theme, others cache it) get their colours through a tiny GTK
    module that mirrors gtk3-live.css and reloads it on change - see assets/gtk3-module/awt-live-css.c."""
    if not os.path.exists(GTK3_MODULE):
        return
    # belt and braces: also via the session environment, read by every GTK3 app when it starts
    os.makedirs(os.path.dirname(GTK3_ENV), exist_ok=True)
    write_text(GTK3_ENV, "# animated-wallpaper: live theme colours for GTK3 apps (removed by: animated-wallpaper "
               f"theme default)\nGTK3_MODULES=${{GTK3_MODULES:+$GTK3_MODULES:}}{GTK3_MODULE}\n")
    # one copy only: an earlier install (another folder) left its own path, and an app that loads two
    # copies reloads the colours twice on every change
    cur = re.findall(r"'([^']*)'", gget(XSET, "enabled-gtk-modules"))
    want = [m for m in cur if os.path.basename(m) != os.path.basename(GTK3_MODULE)] + [GTK3_MODULE]
    if want != cur:
        gset(XSET, "enabled-gtk-modules", "[" + ", ".join(f"'{m}'" for m in want) + "]")


def install_css(rec):
    remove_gtk_themes()
    try:
        write_gtk3_live(read_text(rec.gtk3_css))
    except OSError:
        write_gtk3_live("")
    enable_gtk3_module()
    old3 = os.path.join(paths.GTK_CONFIG, "gtk-3.0/gtk.css")
    if os.path.exists(old3) and read_text(old3).startswith(MARK):
        os.remove(old3)
    # GTK4/libadwaita: exact per-theme colours through per-accent files (model/appcolors.py)
    A.sync_overlays()        # (turning live colours on for the session is a separate, explicit step:
                             #  animated-wallpaper theme live-colours on)
    dst = A.USER_CSS
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst) and not read_text(dst).startswith(MARK):
        backup = dst + ".before-animated-wallpaper"
        if not os.path.exists(backup):
            shutil.copy2(dst, backup)
    write_text(dst, A.user_css(rec))


def remove_css():
    for ver in ("3", "4"):
        dst = os.path.join(paths.GTK_CONFIG, f"gtk-{ver}.0/gtk.css")
        if os.path.exists(dst) and read_text(dst).startswith(MARK):
            os.remove(dst)
            backup = dst + ".before-animated-wallpaper"
            if os.path.exists(backup):
                shutil.move(backup, dst)


def reload_gtk(theme):
    """Set the GTK theme so running GTK3/GTK4 apps re-read ~/.config/gtk-*/gtk.css. If the theme name
    is unchanged, flip through another theme briefly, since GTK only reloads on a change."""
    if gget(IFACE, "gtk-theme").strip("'") == theme:
        gset(IFACE, "gtk-theme", "'Yaru-dark'" if theme != "Yaru-dark" else "'Adwaita-dark'")
        time.sleep(0.5)
    gset(IFACE, "gtk-theme", f"'{theme}'")


@functools.lru_cache(maxsize=None)
def schema_exists(schema: str) -> bool:
    return schema in run("gsettings", "list-schemas").split()


class GnomeDesktop(Desktop):
    """The GNOME desktop of the user running the app."""

    name, label = "gnome", "GNOME"
    features = frozenset({"live-colours", "dock-magnify", "extensions"})

    def apply(self, rec, refresh=False):
        """refresh: the theme's files were just replaced on disk under the same names"""
        if rec.installing:
            print(f"'{rec.name}' is being installed right now: apply it when the install has finished")
            return 1
        p = profile(rec)
        snapshot()
        if not ut_enabled():
            subprocess.run(["gnome-extensions", "enable", UT], capture_output=True)
        if not schema_exists(USERTHEME):
            print("WARN    the User Themes extension is not installed, so the top bar and menus keep GNOME's look "
                  "(Fedora: gnome-shell-extension-user-theme, Arch and Debian: gnome-shell-extensions)")
        if gget(USERTHEME, "name").strip("'") == p["shell"]:
            gset(USERTHEME, "name", "''")             # same name: force GNOME Shell to reload the CSS
            time.sleep(0.4)
        gset(USERTHEME, "name", f"'{p['shell']}'")
        install_css(rec)                              # colour files first: apps reload them on the accent change below
        gset(IFACE, "color-scheme", "'prefer-dark'" if p["scheme"] == "dark" else "'prefer-light'")
        reload_gtk(p["gtk"])                          # the theme's Yaru accent
        if refresh and gget(IFACE, "icon-theme").strip("'") == p["icons"]:
            # the icon set was just replaced on disk under the same name: GNOME Shell and apps keep the
            # pictures they already loaded until the name changes, so flip through Yaru once
            gset(IFACE, "icon-theme", "'Yaru'")
            time.sleep(0.5)
        gset(IFACE, "icon-theme", f"'{p['icons']}'")
        if schema_exists(DOCK):                       # Ubuntu Dock, or Dash to Dock where it is installed
            for k, v in p["dock"].items():
                gset(DOCK, k, v)
        if schema_exists(TILING):
            gset(TILING, "active-window-hint", "0")  # no border/flash around the focused window
        self.heal(rec)
        n = install_overrides()
        dircolors.apply()                              # ls colours readable on the palette
        print(f"desktop theme: {rec.id} (shell {p['shell']}, icons {p['icons']}, {n} launcher icons redirected)")
        return 0

    def heal(self, rec):
        """The settings an OS upgrade can reset or newly ignore: the system accent (GNOME 47+: on Ubuntu
        it picks the Yaru colour file; elsewhere it tints stock controls) and the terminal colours (a new
        default terminal, such as Ptyxis on Ubuntu 25.10).  Run on apply and at every log-in."""
        acc = system_accent(rec)
        if acc and gget(IFACE, "accent-color").strip("'") != acc:
            gset(IFACE, "accent-color", f"'{acc}'")
        term_apply(rec)

    def restore(self):
        if not os.path.exists(paths.ORIGINAL_SETTINGS):
            print("nothing to restore (no theme was applied yet)")
            return
        st = read_json(paths.ORIGINAL_SETTINGS)
        for s, k in SNAPSHOT_KEYS:
            v = st.get(f"{s}|{k}")
            if v:
                gset(s, k, v)
        for k, v in st.get("hint", {}).items():
            if v:
                gset(TILING, k, v)
        if not st.get("user-theme-enabled", False):
            subprocess.run(["gnome-extensions", "disable", UT], capture_output=True)
        remove_css()
        remove_gtk_themes()
        A.clear_overlays()
        write_gtk3_live("")
        if os.path.exists(GTK3_ENV):
            os.remove(GTK3_ENV)
        g = gget(IFACE, "gtk-theme").strip("'")
        reload_gtk(g)                                 # let running apps drop our colours
        term_apply(None)
        remove_overrides()
        dircolors.restore()
        print("desktop theme: restored your original settings")

    def set_icons(self, which, refresh=False):
        """refresh: the icon set was just replaced on disk under the same name"""
        rec = LIBRARY.get(which)
        if rec:
            snapshot()
            if refresh and gget(IFACE, "icon-theme").strip("'") == rec.icons:
                gset(IFACE, "icon-theme", "'Yaru'")       # same name: GNOME keeps the old pictures otherwise
                time.sleep(0.5)
            gset(IFACE, "icon-theme", f"'{rec.icons}'")
            n = install_overrides()
            print(f"icons: {rec.icons} ({n} launcher icons redirected)")
        elif which == "default":
            st = read_json(paths.ORIGINAL_SETTINGS) if os.path.exists(paths.ORIGINAL_SETTINGS) else {}
            gset(IFACE, "icon-theme", st.get(f"{IFACE}|icon-theme") or "'Yaru'")
            remove_overrides()
            print(f"icons: {gget(IFACE, 'icon-theme')}")
        else:
            print("usage: animated-wallpaper theme icons <theme id>|default     (ids: " + ", ".join(LIBRARY.themes()) + ")")
            return 1
        return 0

    def current(self):
        """id of the active theme: the one whose top bar (shell theme) is on screen.  Only applying a
        whole theme sets the shell theme; "Icon set only" changes the icons and leaves this alone."""
        shell = gget(USERTHEME, "name").strip("'")
        return next((t.id for t in LIBRARY.themes().values() if t.shell == shell), None)

    def icon_theme(self):
        return gget(IFACE, "icon-theme").strip("'")

    def set_still(self, image):
        for key in ("picture-uri", "picture-uri-dark"):
            gset(BACKGROUND, key, "'file://" + image + "'")
        gset(BACKGROUND, "picture-options", "'zoom'")

    def doctor(self, ok, warn):
        if self.current() and paths.GTK3_MODULE not in gget(XSET, "enabled-gtk-modules") \
                and not os.path.exists(GTK3_ENV):
            warn("title-bar colours of older apps are not set up: apply the theme again")

    def status(self):
        shell = gget(USERTHEME, "name").strip("'")
        icon = gget(IFACE, "icon-theme").strip("'")
        print(f"profile: {self.current() or 'default/custom'} | shell theme: {shell or '(default)'} | icons: {icon} "
              f"| gtk: {gget(IFACE, 'gtk-theme')}")

    def check(self):
        """Compare what is on screen with what the active theme asks for.  One line per item:
             ok       as it should be
             ERROR    the theme itself is wrong or incomplete (reinstalling or an AI fix can repair it)
             WARN     a desktop setting differs from the theme (applying the theme again repairs it)
             LIVE     live window colours are not on in this session (see: animated-wallpaper theme live-colours)
             REOPEN   an open app started before live colours were available: reopen it
        Exit code 1 when there are ERROR lines."""
        rec = LIBRARY.get(self.current() or "")
        if not rec:
            print("  WARN    no installed theme is active (the top bar theme does not belong to an installed theme)")
            print("\n0 problem(s) in the theme, 1 with the desktop settings.")
            return 0
        p = profile(rec)
        report = Report()
        ok, bad = report.ok, report.bad

        print(f"checking the desktop against '{rec.name}' ({rec.id})")
        # top bar, menus
        shell_css = os.path.join(paths.SHELL_THEMES, p["shell"], "gnome-shell/gnome-shell.css")
        if not os.path.exists(shell_css):
            bad("ERROR", f"top bar and menus: {shell_css} is missing")
        else:
            ok(f"top bar and menus: shell theme {p['shell']}")
        # icons: the set on screen.  "Icon set only" may have put another theme's set there on purpose:
        # that set is checked instead, and its problems belong to that theme
        icon_id = self.icons_in_use()
        icon_rec = LIBRARY.get(icon_id) if icon_id and icon_id != rec.id else rec
        check_icons(rec, icon_rec, re.findall(r"'([^']+)'", gget("org.gnome.shell", "favorite-apps")), ok, bad)
        # app windows (GTK4)
        if gget(IFACE, "gtk-theme").strip("'") != p["gtk"]:
            bad("WARN", f"app windows: the accent is {gget(IFACE, 'gtk-theme')}, the theme uses '{p['gtk']}'")
        acc = system_accent(rec)
        if acc and gget(IFACE, "accent-color").strip("'") != acc:
            bad("WARN", f"app windows: the system accent colour is {gget(IFACE, 'accent-color')}, the theme uses '{acc}'")
        try:
            css = read_text(A.USER_CSS)
        except OSError:
            css = ""
        name = A.colour_file(rec.scheme, rec.accent)[0] if yaru() else None
        ov = os.path.join(paths.OVERLAY_DIR, name or f"default-{rec.scheme}-yaru-{rec.accent}.css")
        try:
            ov_ok = f"theme: {rec.id} */" in read_text(ov)
        except OSError:
            ov_ok = False
        if css and not css.startswith(A.MARK):
            bad("WARN", "app windows: ~/.config/gtk-4.0/gtk.css is your own file, so theme colours are not applied")
        elif yaru() and not name:
            bad("WARN", f"app windows: this libadwaita has no '{rec.accent}' accent, so the theme's exact colours "
                "cannot load live")
        elif not ov_ok:
            bad("WARN", f"app windows: the colour file {os.path.basename(ov)} is missing or belongs to another theme")
        elif A.shell_passes_it():
            ok("app windows: live colours on (apps opened from the desktop load this theme's colour file)")
            stale = A.apps_without_colours()
            if stale:
                bad("REOPEN", "app windows: opened before live colours were on, so their colours can be wrong until "
                    "you close and reopen them: " + ", ".join(stale))
        else:
            setup = A.extension_state() != "missing" or A.manager_has_it()
            bad("LIVE", "app windows: live colours are not on in this session, so an app that was open before a "
                "theme switch can show wrong colours (dark red or brown with a new theme) until it is reopened. "
                + ("They are set up and start working when GNOME Shell restarts: press Alt+F2, type r, press Enter "
                   "(your apps stay open)" if setup else
                   "Turn them on in the Animated Wallpaper app (Settings, Live window colours), "
                   "or run: animated-wallpaper theme live-colours on"))
        for uuid in (A.EXT_UUID, "dock-magnify@animated-wallpaper"):
            state = A.extension_problem(uuid) if os.path.isdir(os.path.join(paths.EXTENSIONS, uuid)) else None
            if state:
                bad("WARN", f"shell extension {uuid}: {state} (log out and back in after an app update; "
                    "if it stays, see: journalctl --user -b | grep " + uuid.split("@")[0] + ")")
        # title bars (GTK3)
        try:
            if read_text(GTK3_LIVE) == read_text(rec.gtk3_css):
                ok("title bars of older apps (e.g. Terminal): theme colours in place")
            else:
                bad("WARN", "title bars of older apps: the colours in use are not this theme's")
        except OSError:
            bad("ERROR", f"title bars of older apps: {rec.gtk3_css} is missing")
        # dock (Ubuntu Dock or Dash to Dock, when installed)
        if schema_exists(DOCK):
            want = p["dock"]["background-color"].strip("'").lower()
            have = gget(DOCK, "background-color").strip("'").lower()
            if have != want:
                bad("WARN", f"dock: its colour is {have}, the theme uses {want}")
            else:
                ok("dock: colours set")
        # terminal
        tv, profs = term_values(rec.terminal), term_profiles()
        pty = [q for q in profs if q.startswith("/org/gnome/Ptyxis/")]
        profs = [q for q in profs if q not in pty]
        read = lambda prof, k: subprocess.run(["dconf", "read", prof + k], capture_output=True,
                                              text=True).stdout.strip()
        if tv and pty:
            palette = os.path.join(PTYXIS_PALETTES, ptyxis_id(rec.id) + ".palette")
            have = read(pty[0], "palette").strip("'") or "(default)"
            if have != ptyxis_id(rec.id) or not os.path.exists(palette):
                bad("WARN", f"terminal (Ptyxis): its palette is {have}, not this theme's")
            else:
                ok("terminal (Ptyxis): colours set")
        if tv and profs:
            read = functools.partial(read, profs[0])
            have = read("background-color")
            if read("use-theme-colors") != "false":
                bad("WARN", "terminal: it uses the system theme's colours, not the theme's (use-theme-colors is on)")
            elif have.lower() != tv["background-color"].lower():
                bad("WARN", f"terminal: its background is {have}, the theme uses {tv['background-color']}")
            else:
                ok("terminal: colours set")
        # wallpaper
        if rec.video and not os.path.exists(rec.video):
            bad("ERROR", f"wallpaper: {rec.video} is missing")
        elif rec.video:
            ok("wallpaper: video in place")
        return report.finish()

    def sync_css(self):
        """Make ~/.config/gtk-4.0/gtk.css the right one for this session: once apps get the per-accent
        colour files it must hold the rules only, or the older formula colours would sit on top of a
        theme's own.  Run at login, and whenever live colours turn on."""
        rec = LIBRARY.get(self.current() or "")
        if not rec:
            return
        A.sync_overlays()
        if not paths.INSTANCE:                        # a development copy never touches the session's settings
            self.heal(rec)
        want = A.user_css(rec)
        try:
            have = read_text(A.USER_CSS)
        except OSError:
            have = ""
        if have != want and (not have or have.startswith(MARK)):
            write_text(A.USER_CSS, want)

    def live_colours(self, what):
        """Status line first (LIVE on / LIVE restart / LIVE off), then what to do."""
        if what == "on":
            A.sync_overlays()
            A.activate_session()
        if A.shell_passes_it():
            self.sync_css()
            print("LIVE on")
            print("Apps opened from the desktop load each theme's window colours and switch live.")
            stale = A.apps_without_colours()
            if stale:
                print("Opened before it was on (reopen them once): " + ", ".join(stale))
            return 0
        ext = A.extension_state()
        if ext == "missing" and not A.manager_has_it():
            print("LIVE off")
            print("App windows that are open during a theme switch can show wrong colours.")
            print("Turn it on with:  animated-wallpaper theme live-colours on   (or the button in the Animated Wallpaper app)")
            return 0
        print("LIVE restart")
        print("Set up. It starts working when GNOME Shell has restarted once: press Alt+F2, type r, press Enter "
              "(your apps stay open). Logging out and back in works too. Then reopen apps that were already open.")
        return 0


DESKTOP = Desktop()
