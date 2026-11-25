"""The desktop: apply a theme to GNOME, check it, and put the original settings back.

Touches only your own settings and files: the GNOME Shell theme (User Themes extension), the icon
theme, the Yaru accent, app window colours (GTK3 through a small GTK module, GTK4 through per-accent
colour files), Ubuntu Dock colours, GNOME Terminal colours, and per-user launcher copies that point
hard-coded snap icon paths at the themed icons.  The settings you had before the first theme are
recorded once and restored by Desktop.restore().

Progress and results are printed: the command line shows them as they are, the Settings app reads
the marked lines (ok / WARN / ERROR / LIVE / REOPEN).
"""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import time

from src import paths
from src.model import appcolors as A
from src.model.theme import LIBRARY

UT = "user-theme@gnome-shell-extensions.gcampax.github.com"
IFACE = "org.gnome.desktop.interface"
DOCK = "org.gnome.shell.extensions.dash-to-dock"
USERTHEME = "org.gnome.shell.extensions.user-theme"
TILING = "org.gnome.shell.extensions.tiling-assistant"
XSET = "org.gnome.settings-daemon.plugins.xsettings"
GTK3_MODULE = paths.GTK3_MODULE
GTK3_LIVE = paths.GTK3_LIVE
GTK3_ENV = os.path.join(paths.ENVIRONMENT_D, "90-animated-wallpaper-gtk3.conf")
MARK = "/* animated-wallpaper theme:"
MANAGED = "X-AWT-Managed=true"


def dock(bg, opacity, dots, border):
    return {"custom-background-color": "true", "background-color": f"'{bg}'", "transparency-mode": "'FIXED'",
            "background-opacity": str(opacity), "running-indicator-style": "'SEGMENTED'",
            "custom-theme-customize-running-dots": "true", "custom-theme-running-dots-color": f"'{dots}'",
            "custom-theme-running-dots-border-color": f"'{border}'", "custom-theme-running-dots-border-width": "0",
            "extend-height": "false"}            # a floating bar hugging its icons (macOS-style), not full height


def profile(rec):
    d = rec.dock
    return dict(shell=rec.shell, gtk=rec.gtk_theme, icons=rec.icons,
                scheme=rec.scheme,
                dock=dock(d.get("background", "#101418"), d.get("opacity", 0.7), d.get("indicator", "#ffffff"),
                          d.get("indicator_border", "#888888")))


# GNOME Terminal: background tint, text colour, ANSI palette, cursor and selection follow the theme.
# Your transparency setting is left alone.
TERM_KEYS = ["background-color", "foreground-color", "palette", "cursor-colors-set", "cursor-background-color", "cursor-foreground-color",
             "highlight-colors-set", "highlight-background-color", "highlight-foreground-color", "bold-color-same-as-fg"]


def term_values(t):
    if not t or len(t.get("palette", [])) != 16:
        return None
    q = lambda c: f"'{c}'"
    return {"background-color": q(t["background"]), "foreground-color": q(t["foreground"]),
            "palette": "[" + ", ".join(q(c) for c in t["palette"]) + "]",
            "cursor-colors-set": "true", "cursor-background-color": q(t["cursor_background"]),
            "cursor-foreground-color": q(t["cursor_foreground"]), "highlight-colors-set": "true",
            "highlight-background-color": q(t["highlight_background"]),
            "highlight-foreground-color": q(t["highlight_foreground"]), "bold-color-same-as-fg": "true"}


SNAPSHOT_KEYS = [(IFACE, "gtk-theme"), (IFACE, "icon-theme"), (IFACE, "color-scheme"), (USERTHEME, "name")] + \
                [(DOCK, k) for k in dock("", 0, "", "")]
SNAPSHOT_KEYS.append((XSET, "enabled-gtk-modules"))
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
        st = json.load(open(paths.ORIGINAL_SETTINGS))
        changed = False
        if "hint" not in st:                      # added later: record the originals once
            st["hint"] = {k: gget(TILING, k) for k in HINT_KEYS}
            changed = True
        for sc, k in SNAPSHOT_KEYS:
            if f"{sc}|{k}" not in st:
                st[f"{sc}|{k}"] = gget(sc, k)
                changed = True
        if changed:
            json.dump(st, open(paths.ORIGINAL_SETTINGS, "w"), indent=1)
        return
    st = {f"{s}|{k}": gget(s, k) for s, k in SNAPSHOT_KEYS}
    st["user-theme-enabled"] = ut_enabled()
    st["hint"] = {k: gget(TILING, k) for k in HINT_KEYS}
    with open(paths.ORIGINAL_SETTINGS, "w") as fh:
        json.dump(st, fh, indent=1)


# ---------------------------------------------------------------- GNOME Terminal colours
def term_profiles():
    ids = subprocess.run(["gsettings", "get", "org.gnome.Terminal.ProfilesList", "list"],
                         capture_output=True, text=True).stdout
    return [f"/org/gnome/terminal/legacy/profiles:/:{i}/" for i in re.findall(r"[0-9a-f-]{36}", ids)]


def term_snapshot():
    os.makedirs(paths.STATE, exist_ok=True)
    path = paths.ORIGINAL_TERMINAL
    if os.path.exists(path):
        st = json.load(open(path))
        added = False
        for p in term_profiles():                 # keys themed later: record their originals once
            for k in TERM_KEYS:
                if k not in st.setdefault(p, {}):
                    st[p][k] = subprocess.run(["dconf", "read", p + k], capture_output=True, text=True).stdout.strip()
                    added = True
        if added:
            json.dump(st, open(path, "w"), indent=1)
        return st
    st = {p: {k: subprocess.run(["dconf", "read", p + k], capture_output=True, text=True).stdout.strip()
              for k in TERM_KEYS} for p in term_profiles()}
    json.dump(st, open(path, "w"), indent=1)
    return st


def term_apply(rec):
    """rec: a theme record, or None to put your original colours back"""
    st = term_snapshot()
    colours = term_values(rec.terminal) if rec else None
    if rec and not colours:
        return                                        # theme defines no terminal colours: leave as is
    for p in term_profiles():
        for k in TERM_KEYS:
            v = colours[k] if colours else st.get(p, {}).get(k, "")
            if v:
                subprocess.run(["dconf", "write", p + k, v], capture_output=True)
            else:
                subprocess.run(["dconf", "reset", p + k], capture_output=True)


# ---------------------------------------------------------------- GTK colour overrides
SHADOW_MARK = ".animated-wallpaper"


def remove_gtk_themes():
    """an earlier approach shadowed Yaru themes in ~/.local/share/themes: clean any that are left"""
    for d in glob.glob(os.path.join(paths.SHELL_THEMES, "Yaru*")):
        if os.path.exists(os.path.join(d, SHADOW_MARK)):
            shutil.rmtree(d)


def write_gtk3_live(text):
    """Every open GTK3 app reloads this file when it changes, so it is only written when its text
    changes: a reload with nothing new still restyles every widget, and one such reload during a quick
    double apply crashed an open image viewer inside GTK."""
    try:
        if open(GTK3_LIVE).read() == text:
            return
    except OSError:
        pass
    os.makedirs(os.path.dirname(GTK3_LIVE), exist_ok=True)
    tmp = GTK3_LIVE + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(text)
    os.replace(tmp, GTK3_LIVE)


def enable_gtk3_module():
    """GTK3 apps (GNOME Terminal pins its theme, others cache it) get their colours through a tiny GTK
    module that mirrors gtk3-live.css and reloads it on change - see assets/gtk3-module/awt-live-css.c."""
    if not os.path.exists(GTK3_MODULE):
        return
    # belt and braces: also via the session environment, read by every GTK3 app when it starts
    os.makedirs(os.path.dirname(GTK3_ENV), exist_ok=True)
    with open(GTK3_ENV, "w") as fh:
        fh.write("# animated-wallpaper: live theme colours for GTK3 apps (removed by: animated-wallpaper theme default)\n"
                 f"GTK3_MODULES=${{GTK3_MODULES:+$GTK3_MODULES:}}{GTK3_MODULE}\n")
    # one copy only: an earlier install (another folder) left its own path, and an app that loads two
    # copies reloads the colours twice on every change
    cur = re.findall(r"'([^']*)'", gget(XSET, "enabled-gtk-modules"))
    want = [m for m in cur if os.path.basename(m) != os.path.basename(GTK3_MODULE)] + [GTK3_MODULE]
    if want != cur:
        gset(XSET, "enabled-gtk-modules", "[" + ", ".join(f"'{m}'" for m in want) + "]")


def install_css(rec):
    remove_gtk_themes()
    try:
        write_gtk3_live(open(rec.gtk3_css).read())
    except OSError:
        write_gtk3_live("")
    enable_gtk3_module()
    old3 = os.path.join(paths.GTK_CONFIG, "gtk-3.0/gtk.css")
    if os.path.exists(old3) and open(old3).read().startswith(MARK):
        os.remove(old3)
    # GTK4/libadwaita: exact per-theme colours through per-accent files (model/appcolors.py)
    A.sync_overlays()        # (turning live colours on for the session is a separate, explicit step:
                             #  animated-wallpaper theme live-colours on)
    dst = A.USER_CSS
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst) and not open(dst).read().startswith(MARK):
        backup = dst + ".before-animated-wallpaper"
        if not os.path.exists(backup):
            shutil.copy2(dst, backup)
    tmp = dst + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(A.user_css(rec))
    os.replace(tmp, dst)


def remove_css():
    for ver in ("3", "4"):
        dst = os.path.join(paths.GTK_CONFIG, f"gtk-{ver}.0/gtk.css")
        if os.path.exists(dst) and open(dst).read().startswith(MARK):
            os.remove(dst)
            backup = dst + ".before-animated-wallpaper"
            if os.path.exists(backup):
                shutil.move(backup, dst)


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
    for did, name in json.load(open(paths.SNAP_ICONS)).items():
        src = system_desktop_file(did)
        dst = os.path.join(appdir, did)
        if not src or (os.path.exists(dst) and MANAGED not in open(dst, errors="ignore").read()):
            continue                                   # missing app, or your own override: leave it alone
        text = open(src, errors="ignore").read()
        text = re.sub(r"(?m)^Icon=/.*$", f"Icon={name}", text)
        text = text.replace("[Desktop Entry]", f"[Desktop Entry]\n{MANAGED}", 1)
        with open(dst, "w") as fh:
            fh.write(text)
        n += 1
    return n


def remove_overrides():
    for p in glob.glob(os.path.join(paths.APPLICATIONS, "*.desktop")):
        try:
            if MANAGED in open(p, errors="ignore").read():
                os.remove(p)
        except OSError:
            pass


def reload_gtk(theme):
    """Set the GTK theme so running GTK3/GTK4 apps re-read ~/.config/gtk-*/gtk.css. If the theme name
    is unchanged, flip through another theme briefly, since GTK only reloads on a change."""
    if gget(IFACE, "gtk-theme").strip("'") == theme:
        gset(IFACE, "gtk-theme", "'Yaru-dark'" if theme != "Yaru-dark" else "'Adwaita-dark'")
        time.sleep(0.5)
    gset(IFACE, "gtk-theme", f"'{theme}'")


def icon_in_theme(theme, name):
    base = os.path.join(paths.ICONS, theme)
    return any(glob.glob(f"{base}/*/*/{name}.{ext}") for ext in ("png", "svg"))


def launcher_icon(did):
    for p in (os.path.join(paths.APPLICATIONS, did), system_desktop_file(did)):
        if p and os.path.exists(p):
            m = re.search(r"(?m)^Icon=(.+)$", open(p, errors="ignore").read())
            return m.group(1).strip() if m else None
    return None


class Desktop:
    """The GNOME desktop of the user running the app."""

    def apply(self, rec, refresh=False):
        """refresh: the theme's files were just replaced on disk under the same names"""
        if rec.installing:
            print(f"'{rec.name}' is being installed right now: apply it when the install has finished")
            return 1
        p = profile(rec)
        snapshot()
        if not ut_enabled():
            subprocess.run(["gnome-extensions", "enable", UT], capture_output=True)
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
        for k, v in p["dock"].items():
            gset(DOCK, k, v)
        gset(TILING, "active-window-hint", "0")      # no border/flash around the focused window
        term_apply(rec)
        n = install_overrides()
        print(f"desktop theme: {rec.id} (shell {p['shell']}, icons {p['icons']}, {n} launcher icons redirected)")
        return 0

    def restore(self):
        if not os.path.exists(paths.ORIGINAL_SETTINGS):
            print("nothing to restore (no theme was applied yet)")
            return
        st = json.load(open(paths.ORIGINAL_SETTINGS))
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
        print("desktop theme: restored your original settings")

    def set_icons(self, which):
        rec = LIBRARY.get(which)
        if rec:
            snapshot()
            gset(IFACE, "icon-theme", f"'{rec.icons}'")
            n = install_overrides()
            print(f"icons: {rec.icons} ({n} launcher icons redirected)")
        elif which == "default":
            st = json.load(open(paths.ORIGINAL_SETTINGS)) if os.path.exists(paths.ORIGINAL_SETTINGS) else {}
            gset(IFACE, "icon-theme", st.get(f"{IFACE}|icon-theme") or "'Yaru'")
            remove_overrides()
            print(f"icons: {gget(IFACE, 'icon-theme')}")
        else:
            print("usage: animated-wallpaper theme icons <theme id>|default     (ids: " + ", ".join(LIBRARY.themes()) + ")")
            return 1
        return 0

    def current(self):
        shell = gget(USERTHEME, "name").strip("'")
        icon = gget(IFACE, "icon-theme").strip("'")
        return next((t.id for t in LIBRARY.themes().values() if t.shell == shell and t.icons == icon), None)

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
            print("  WARN    no installed theme is active (the top bar theme and icon set do not belong to one theme)")
            print("\n0 problem(s) in the theme, 1 with the desktop settings.")
            return 0
        p = profile(rec)
        n = {"ERROR": 0, "WARN": 0, "LIVE": 0, "REOPEN": 0}

        def ok(msg):
            print(f"  ok      {msg}")

        def bad(kind, msg):
            n[kind] += 1
            print(f"  {kind:7s} {msg}")

        print(f"checking the desktop against '{rec.name}' ({rec.id})")
        # top bar, menus
        shell_css = os.path.join(paths.SHELL_THEMES, p["shell"], "gnome-shell/gnome-shell.css")
        if not os.path.exists(shell_css):
            bad("ERROR", f"top bar and menus: {shell_css} is missing")
        else:
            ok(f"top bar and menus: shell theme {p['shell']}")
        # icons
        if not os.path.exists(os.path.join(paths.ICONS, p["icons"], "index.theme")):
            bad("ERROR", f"icons: the icon set {p['icons']} is missing or incomplete (no index.theme)")
        else:
            favs = re.findall(r"'([^']+)'", gget("org.gnome.shell", "favorite-apps"))
            stock, known = [], 0
            for did in favs:
                icon = launcher_icon(did)
                if icon is None:
                    continue                                   # launcher of an app that is not installed
                known += 1
                if icon.startswith("/") or not icon_in_theme(p["icons"], icon):
                    stock.append(f"{did.removesuffix('.desktop')} ({icon})")
            if stock:
                bad("ERROR", f"icons: {len(stock)} dock app(s) have no icon in this theme and show their stock icon: "
                    + ", ".join(stock))
            else:
                ok(f"icons: all {known} dock apps have an icon in {p['icons']}")
        # app windows (GTK4)
        if gget(IFACE, "gtk-theme").strip("'") != p["gtk"]:
            bad("WARN", f"app windows: the accent is {gget(IFACE, 'gtk-theme')}, the theme uses '{p['gtk']}'")
        try:
            css = open(A.USER_CSS).read()
        except OSError:
            css = ""
        ov = os.path.join(paths.OVERLAY_DIR, f"defaults-{rec.scheme}-yaru-{rec.accent}.css")
        try:
            ov_ok = f"theme: {rec.id} */" in open(ov).read()
        except OSError:
            ov_ok = False
        if css and not css.startswith(A.MARK):
            bad("WARN", "app windows: ~/.config/gtk-4.0/gtk.css is your own file, so theme colours are not applied")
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
        # title bars (GTK3)
        try:
            if open(GTK3_LIVE).read() == open(rec.gtk3_css).read():
                ok("title bars of older apps (e.g. Terminal): theme colours in place")
            else:
                bad("WARN", "title bars of older apps: the colours in use are not this theme's")
        except OSError:
            bad("ERROR", f"title bars of older apps: {rec.gtk3_css} is missing")
        # dock
        want = p["dock"]["background-color"].strip("'").lower()
        have = gget(DOCK, "background-color").strip("'").lower()
        if have != want:
            bad("WARN", f"dock: its colour is {have}, the theme uses {want}")
        else:
            ok("dock: colours set")
        # terminal
        tv, profs = term_values(rec.terminal), term_profiles()
        if tv and profs:
            have = subprocess.run(["dconf", "read", profs[0] + "background-color"], capture_output=True,
                                  text=True).stdout.strip()
            if have.lower() != tv["background-color"].lower():
                bad("WARN", f"terminal: its background is {have}, the theme uses {tv['background-color']}")
            else:
                ok("terminal: colours set")
        # wallpaper
        if rec.video and not os.path.exists(rec.video):
            bad("ERROR", f"wallpaper: {rec.video} is missing")
        elif rec.video:
            ok("wallpaper: video in place")
        print(f"\n{n['ERROR']} problem(s) in the theme, {n['WARN']} with the desktop settings"
              + (", live window colours are not on" if n["LIVE"] else "")
              + (", some open apps need reopening" if n["REOPEN"] else "") + ".")
        return 1 if n["ERROR"] else 0

    def sync_css(self):
        """Make ~/.config/gtk-4.0/gtk.css the right one for this session: once apps get the per-accent
        colour files it must hold the rules only, or the older formula colours would sit on top of a
        theme's own.  Run at login, and whenever live colours turn on."""
        rec = LIBRARY.get(self.current() or "")
        if not rec:
            return
        A.sync_overlays()
        want = A.user_css(rec)
        try:
            have = open(A.USER_CSS).read()
        except OSError:
            have = ""
        if have != want and (not have or have.startswith(MARK)):
            with open(A.USER_CSS + ".tmp", "w") as fh:
                fh.write(want)
            os.replace(A.USER_CSS + ".tmp", A.USER_CSS)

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
