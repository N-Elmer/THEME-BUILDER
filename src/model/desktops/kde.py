"""KDE Plasma: apply a theme, check it, and put the original settings back.

    - colours of apps, Plasma panels and window title bars: a KDE colour scheme made from the theme
      (model/derive.py kde_colors), applied live with plasma-apply-colorscheme (GTK apps follow through
      Plasma's own GTK settings)
    - icons: the theme's icon set (Plasma's icon changer, live)
    - Konsole: a colour scheme made from the theme's terminal colours, set on your default profile
    - the wallpaper: Plasma plays the video itself, through the Animated Wallpaper wallpaper plug-in
      (assets/plasma-wallpaper), which also pauses while a window fills the screen.  The app's player
      window is not used here, so it works the same on X11 and Wayland.
What you had is recorded once and restored (the wallpaper plug-in stays, as the animated wallpaper
keeps playing on every desktop when the look is restored).
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess

from src import paths
from src.model import dircolors
from src.files import read_bytes, read_text, write_text
from src.model import derive
from src.model.desktops.base import (Desktop, Originals, Report, check_icons, have, install_overrides,
                                     remove_overrides, run)
from src.model.theme import LIBRARY

ORIGINALS = os.path.join(paths.STATE, "original-kde.json")
UNSET = "\0unset"
PLUGIN = "io.github.animatedwallpaper"
PLUGIN_SRC = os.path.join(paths.ASSETS, "plasma-wallpaper", PLUGIN)
PLUGIN_DST = os.path.expanduser(f"~/.local/share/plasma/wallpapers/{PLUGIN}")
SCHEMES = os.path.expanduser("~/.local/share/color-schemes")
KONSOLE = os.path.expanduser("~/.local/share/konsole")
OUR_PROFILE = "Animated Wallpaper.profile"


# ---------------------------------------------------------------- KDE's tools
def kread(file: str, group: str, key: str) -> str | None:
    tool = shutil.which("kreadconfig6") or shutil.which("kreadconfig5")
    if not tool:
        return None
    out = run(tool, "--file", file, "--group", group, "--key", key).rstrip("\n")
    return out or None


def kwrite(file: str, group: str, key: str, value: str | None) -> None:
    tool = shutil.which("kwriteconfig6") or shutil.which("kwriteconfig5")
    if not tool:
        return
    if value is None or value == UNSET:
        subprocess.run([tool, "--file", file, "--group", group, "--key", key, "--delete"], capture_output=True)
    else:
        subprocess.run([tool, "--file", file, "--group", group, "--key", key, value], capture_output=True)


def plasma_script(script: str) -> str | None:
    """run a Plasma desktop script (what it print()s), or None when Plasma does not answer"""
    try:
        r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.kde.plasmashell", "--object-path",
                            "/PlasmaShell", "--method", "org.kde.PlasmaShell.evaluateScript", script],
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    out = r.stdout.strip()
    # gdbus prints a tuple: ('text',)
    if out.startswith("('") and out.endswith("',)"):
        out = out[2:-3].encode().decode("unicode_escape")
    return out


def change_icons(name: str) -> None:
    tool = next(iter(glob.glob("/usr/lib/*/libexec/plasma-changeicons") + glob.glob("/usr/libexec/plasma-changeicons")
                     + glob.glob("/usr/lib/plasma-changeicons")), None)
    if tool:
        subprocess.run([tool, name], capture_output=True)
    else:
        kwrite("kdeglobals", "Icons", "Theme", name)
        for group in range(6):
            subprocess.run(["dbus-send", "--session", "--type=signal", "/KIconLoader",
                            "org.kde.KIconLoader.iconChanged", f"int32:{group}"], capture_output=True)


def konsole_profile() -> str:
    """the default Konsole profile file name ('' = Konsole's built-in one)"""
    return kread("konsolerc", "Desktop Entry", "DefaultProfile") or ""


def ini_value(text: str, group: str, key: str) -> str | None:
    inside = False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            inside = line == f"[{group}]"
        elif inside and line.startswith(key + "="):
            return line.split("=", 1)[1]
    return None


class KdeDesktop(Desktop):
    name, label = "kde", "KDE Plasma"
    features: frozenset[str] = frozenset()

    def __init__(self) -> None:
        self.originals = Originals(ORIGINALS)

    # ---------------------------------------------------------------- reading
    def icon_theme(self) -> str:
        return kread("kdeglobals", "Icons", "Theme") or "breeze"

    def color_scheme(self) -> str:
        return kread("kdeglobals", "General", "ColorScheme") or ""

    def current(self):
        scheme = self.color_scheme()
        return next((t.id for t in LIBRARY.themes().values() if t.shell == scheme), None)

    def status(self):
        print(f"profile: {self.current() or 'default/custom'} | desktop: KDE Plasma | colours: "
              f"{self.color_scheme() or '(default)'} | icons: {self.icon_theme()}")

    # ---------------------------------------------------------------- the wallpaper plug-in
    def player_hosted(self) -> bool:
        return True

    def install_plugin(self) -> None:
        """copy the wallpaper plug-in into Plasma's folder (kept in step with the app's copy)"""
        for folder, _dirs, files in os.walk(PLUGIN_SRC):
            for f in files:
                src = os.path.join(folder, f)
                dst = os.path.join(PLUGIN_DST, os.path.relpath(src, PLUGIN_SRC))
                if not os.path.exists(dst) or read_bytes(src) != read_bytes(dst):
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copyfile(src, dst)

    def configure(self, values: dict) -> bool:
        """set the plug-in on every desktop of every screen and write these settings to it"""
        self.install_plugin()
        writes = "".join(f"d.writeConfig({json.dumps(k)}, {json.dumps(v)});" for k, v in values.items())
        script = ("var ds = desktops(); for (var i = 0; i < ds.length; i++) { var d = ds[i];"
                  f" d.wallpaperPlugin = {json.dumps(PLUGIN)};"
                  f" d.currentConfigGroup = ['Wallpaper', {json.dumps(PLUGIN)}, 'General']; {writes} }}"
                  " print('ok');")
        return plasma_script(script) == "ok"

    def plugin_state(self) -> dict | None:
        """{"plugin", "video", "paused", "watch_paused"} of the first desktop, or None"""
        script = ("var d = desktops()[0]; d.currentConfigGroup = ['Wallpaper', %s, 'General'];"
                  " print(JSON.stringify({plugin: d.wallpaperPlugin, video: d.readConfig('Video'),"
                  " paused: d.readConfig('Paused'), watch: d.readConfig('WatchPaused')}));") % json.dumps(PLUGIN)
        out = plasma_script(script)
        try:
            d = json.loads(out or "")
        except ValueError:
            return None
        truth = lambda v: v is True or str(v).lower() == "true"
        return {"plugin": d.get("plugin"), "video": d.get("video") or "", "paused": truth(d.get("paused")),
                "watch_paused": truth(d.get("watch"))}

    def play(self, video: str) -> bool:
        return self.configure({"Video": "file://" + video})

    def pause(self, who: str, on: bool) -> bool:
        return self.configure({"Paused" if who == "user" else "WatchPaused": on})

    def hosted_details(self) -> dict | None:
        st = self.plugin_state()
        if not st or st["plugin"] != PLUGIN or not st["video"]:
            return None
        video = st["video"].removeprefix("file://")
        state = "user-paused" if st["paused"] else "paused" if st["watch_paused"] else "playing"
        return {"state": state, "video": video, "pid": os.getpid(), "decoder": "plasma",
                "covered": {0} if st["watch_paused"] else set(), "monitors": []}

    # ---------------------------------------------------------------- changing
    def record(self) -> dict:
        profile = konsole_profile()
        keys = {"kdeglobals|General|ColorScheme": lambda: self.color_scheme() or UNSET,
                "kdeglobals|Icons|Theme": lambda: kread("kdeglobals", "Icons", "Theme") or UNSET,
                "konsolerc|Desktop Entry|DefaultProfile": lambda: profile or UNSET}
        if profile and profile != OUR_PROFILE:
            path = os.path.join(KONSOLE, profile)
            keys[f"profile|{profile}|ColorScheme"] = lambda: (ini_value(read_text(path), "Appearance", "ColorScheme")
                                                             if os.path.exists(path) else None) or UNSET
        return self.originals.record(keys)

    def apply(self, rec, refresh=False):
        if rec.installing:
            print(f"'{rec.name}' is being installed right now: apply it when the install has finished")
            return 1
        if not have("plasma-apply-colorscheme"):
            print("plasma-apply-colorscheme is missing: this does not look like a KDE Plasma session")
            return 1
        self.record()
        os.makedirs(SCHEMES, exist_ok=True)
        write_text(os.path.join(SCHEMES, rec.shell + ".colors"), derive.kde_colors(rec))
        if refresh and self.color_scheme() == rec.shell:
            subprocess.run(["plasma-apply-colorscheme", "BreezeDark"], capture_output=True)
        subprocess.run(["plasma-apply-colorscheme", rec.shell], capture_output=True)
        if refresh and self.icon_theme() == rec.icons:
            change_icons("breeze-dark")
        change_icons(rec.icons)
        n = install_overrides()
        dircolors.apply()                              # ls colours readable on the palette
        self.konsole(rec)
        print(f"desktop theme: {rec.id} (KDE: colours {rec.shell}, icons {rec.icons}, Konsole, "
              f"{n} launcher icons redirected)")
        return 0

    def konsole(self, rec) -> None:
        """the theme's colour scheme on your default Konsole profile (your transparency is kept)"""
        os.makedirs(KONSOLE, exist_ok=True)
        profile = konsole_profile()
        path = os.path.join(KONSOLE, profile) if profile else ""
        if not profile or not os.path.exists(path):
            profile, path = OUR_PROFILE, os.path.join(KONSOLE, OUR_PROFILE)
            if not os.path.exists(path):
                write_text(path, "[General]\nName=Animated Wallpaper\nParent=FALLBACK/\n\n[Appearance]\n")
            kwrite("konsolerc", "Desktop Entry", "DefaultProfile", profile)
        opacity = 1.0
        mine = ini_value(read_text(path), "Appearance", "ColorScheme") or ""
        if mine and not mine.startswith("AWT-"):
            try:
                opacity = float(ini_value(read_text(os.path.join(KONSOLE, mine + ".colorscheme")), "General",
                                          "Opacity") or 1)
            except (OSError, ValueError):
                pass
        write_text(os.path.join(KONSOLE, rec.shell + ".colorscheme"), derive.konsole_scheme(rec, opacity))
        kwrite(path, "Appearance", "ColorScheme", rec.shell)

    def restore(self):
        if not self.originals.exists():
            print("nothing to restore (no theme was applied yet)")
            return
        st = self.originals.load()
        scheme = st.get("kdeglobals|General|ColorScheme")
        subprocess.run(["plasma-apply-colorscheme", scheme if scheme and scheme != UNSET else "BreezeLight"],
                       capture_output=True)
        icons = st.get("kdeglobals|Icons|Theme")
        change_icons(icons if icons and icons != UNSET else "breeze")
        kwrite("konsolerc", "Desktop Entry", "DefaultProfile", st.get("konsolerc|Desktop Entry|DefaultProfile"))
        for key, value in st.items():
            if key.startswith("profile|"):
                _, profile, setting = key.split("|", 2)
                kwrite(os.path.join(KONSOLE, profile), "Appearance", setting, value)
        remove_overrides()
        dircolors.restore()
        print("desktop theme: restored your original settings")

    def set_icons(self, which, refresh=False):
        rec = LIBRARY.get(which)
        if rec:
            self.record()
            change_icons(rec.icons)
            n = install_overrides()
            print(f"icons: {rec.icons} ({n} launcher icons redirected)")
        elif which == "default":
            icons = self.originals.load().get("kdeglobals|Icons|Theme")
            change_icons(icons if icons and icons != UNSET else "breeze")
            remove_overrides()
            print(f"icons: {self.icon_theme()}")
        else:
            print("usage: animated-wallpaper theme icons <theme id>|default     (ids: " + ", ".join(LIBRARY.themes()) + ")")
            return 1
        return 0

    # ---------------------------------------------------------------- checking
    def check(self):
        rec = LIBRARY.get(self.current() or "")
        if not rec:
            print("  WARN    no installed theme is active (the colour scheme does not belong to an installed theme)")
            print("\n0 problem(s) in the theme, 1 with the desktop settings.")
            return 0
        report = Report()
        ok, bad = report.ok, report.bad
        print(f"checking the desktop against '{rec.name}' ({rec.id})")
        ok(f"colours: {rec.shell} (apps, panels, title bars)")
        icon_id = self.icons_in_use()
        icon_rec = LIBRARY.get(icon_id) if icon_id and icon_id != rec.id else rec
        check_icons(rec, icon_rec, panel_launchers(), ok, bad)
        profile = konsole_profile()
        path = os.path.join(KONSOLE, profile) if profile else ""
        scheme = ini_value(read_text(path), "Appearance", "ColorScheme") if path and os.path.exists(path) else None
        if scheme == rec.shell:
            ok("Konsole: colours set")
        else:
            bad("WARN", f"Konsole: the default profile uses {scheme or 'its own colours'}, the theme uses {rec.shell}")
        st = self.plugin_state()
        if st is None:
            bad("WARN", "wallpaper: Plasma did not answer (is plasmashell running?)")
        elif st["plugin"] != PLUGIN:
            bad("WARN", f"wallpaper: Plasma shows {st['plugin']}, not the animated wallpaper "
                        f"(animated-wallpaper wallpaper {rec.id})")
        elif rec.video and not os.path.exists(rec.video):
            bad("ERROR", f"wallpaper: {rec.video} is missing")
        else:
            ok("wallpaper: Plasma plays the animated wallpaper")
        return report.finish()

    def doctor(self, ok, warn):
        if not have("plasma-apply-colorscheme"):
            warn("plasma-apply-colorscheme is missing (package plasma-workspace): themes cannot be applied")
        qml = glob.glob("/usr/lib/*/qt6/qml/QtMultimedia") + glob.glob("/usr/lib/qt6/qml/QtMultimedia") \
            + glob.glob("/usr/lib64/qt6/qml/QtMultimedia")
        if not qml:
            warn("Qt Multimedia for QML is missing, so Plasma cannot play the video "
                 "(Debian/Ubuntu: qml6-module-qtmultimedia, Fedora: qt6-qtmultimedia, Arch: qt6-multimedia)")


def panel_launchers() -> list[str]:
    """the launchers pinned to Plasma's task manager"""
    try:
        text = read_text(os.path.expanduser("~/.config/plasma-org.kde.plasma.desktop-appletsrc"))
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        if line.startswith("launchers="):
            out += [u.removeprefix("applications:") for u in line.split("=", 1)[1].split(",")
                    if u.startswith("applications:")]
    return out
