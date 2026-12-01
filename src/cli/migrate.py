"""migrate: bring over themes and settings from a pre-1.0 install (~/.local/share/animated-wallpaper).

    animated-wallpaper migrate                copy data, reinstall the themes, switch the desktop over
    animated-wallpaper migrate --delete-old   afterwards: delete the old folder

The old folder is only read.  What is brought over: the record of your original desktop settings
(so "Restore Ubuntu defaults" still restores them), your settings, your builds, and every installed
theme pack (installed again from its pack).  The old built-in themes (Globe and Stencil) and their
files are not brought over: this app ships no themes.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time

from src.files import read_bytes, read_json
from src import paths
from src.model import appcolors
from src.model.environment import ENVIRONMENT
from src.model.pack import Pack
from src.model.player import PLAYER
from src.model.session import LOGIN
from src.model.settings import SETTINGS
from src.model.theme import LIBRARY, desktop_name
from src.model.wallpaper import WALLPAPER

OLD = paths.LEGACY_DIR
MIGRATED = os.path.join(paths.STATE, "migrated")
OLD_BUILTINS = ("StencilConcrete", "TrafficCommand")     # the old built-in themes' shell and icon sets
OLD_LOGIN_ENTRIES = ("animated-wallpaper-watcher.desktop", "animated-wallpaper-live.desktop")
OLD_CONFIG = os.path.join(paths.HOME, ".config/animated-wallpaper")


def say(*words) -> None:
    print(*words, flush=True)


def _copy(src: str, dst: str) -> bool:
    if not os.path.exists(src) or os.path.exists(dst):
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copytree(src, dst) if os.path.isdir(src) else shutil.copy2(src, dst)
    return True


def _old_processes() -> list[int]:
    """the old install's watcher and live-data updater (recognised by the script they run)"""
    out = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            argv = [a.decode(errors="ignore") for a in read_bytes(f"/proc/{pid}/cmdline").split(b"\0") if a]
        except OSError:
            continue
        if any(a.startswith(OLD) and a.endswith("wallpaper-watcher.py") for a in argv) or \
                (any(os.path.basename(a) == "live.py" for a in argv) and "--loop" in argv):
            out.append(int(pid))
    return out


def _active_theme() -> str:
    """the theme the desktop shows now, as an id that exists after the move"""
    shell = subprocess.run(["gsettings", "get", "org.gnome.shell.extensions.user-theme", "name"],
                           capture_output=True, text=True).stdout.strip().strip("'")
    return shell[len(desktop_name("")):] if shell.startswith(desktop_name("")) else ""


def migrate() -> int:
    if not os.path.isdir(OLD):
        say(f"nothing to bring over: {OLD} does not exist")
        return 0
    paths.ensure_data_dirs()
    active = _active_theme()
    live_was_on = appcolors.shell_passes_it() or os.path.exists(appcolors.ENV_FILE)

    say("1/6 drawing libraries")
    if ENVIRONMENT.setup() != 0:
        return 1

    say("\n2/6 settings and builds")
    for src, dst in ((f"{OLD}/themes/original-settings.json", paths.ORIGINAL_SETTINGS),
                     (f"{OLD}/themes/terminal-original.json", paths.ORIGINAL_TERMINAL),
                     (f"{OLD_CONFIG}/transparent-apps", paths.TRANSPARENT_APPS),
                     (f"{OLD_CONFIG}/opaque-apps", paths.OPAQUE_APPS)):
        if _copy(src, dst):
            say("  copied", os.path.basename(dst))
    try:
        old_settings = read_json(f"{OLD}/settings.json")
        SETTINGS.save(link_theme=bool(old_settings.get("link_theme", True)))
    except (OSError, ValueError):
        pass
    if os.path.isdir(f"{OLD}/builds"):
        for name in sorted(os.listdir(f"{OLD}/builds")):
            if _copy(f"{OLD}/builds/{name}", os.path.join(paths.BUILDS, name)):
                say("  copied build", name)

    say("\n3/6 themes")
    failed = 0
    if os.path.isdir(f"{OLD}/packs"):
        for name in sorted(os.listdir(f"{OLD}/packs")):
            pack = f"{OLD}/packs/{name}"
            if name.startswith(".") or name in LIBRARY.themes() or not os.path.exists(f"{pack}/theme.json"):
                continue
            say(f"\ninstalling '{name}' from its pack")
            if Pack(pack).install() != 0:
                say(f"  '{name}' could not be installed; its pack stays in {pack}")
                failed = 1
    if not LIBRARY.themes():
        say("no theme was brought over: you can build new ones in the Theme Builder")

    say("\n4/6 stopping the old wallpaper player and watcher")
    for pid in _old_processes():
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    PLAYER.stop()                              # the old player answers the same name
    time.sleep(1.5)
    for name in OLD_LOGIN_ENTRIES:
        entry = os.path.join(paths.AUTOSTART, name)
        if os.path.exists(entry):
            os.remove(entry)
            say("  removed the old login entry", name)

    say("\n5/6 switching the desktop over")
    target = active if active in WALLPAPER.scenes() else next(iter(WALLPAPER.scenes()), "")
    if target and WALLPAPER.switch(target, apply_theme=active == target) != 0:
        failed = 1
    LOGIN.set(True)
    subprocess.run(paths.command("watcher", "restart"), capture_output=True)
    if live_was_on:
        appcolors.sync_overlays()
        appcolors.activate_session()
        say("  live window colours: set up again for the new folder. Press Alt+F2, type r, press Enter once, "
            "then reopen apps that were open.")

    say("\n6/6 removing what the old install left outside its folder")
    for folder in [os.path.join(paths.SHELL_THEMES, n) for n in OLD_BUILTINS] + \
                  [os.path.join(paths.ICONS, n) for n in OLD_BUILTINS]:
        if os.path.isdir(folder):
            shutil.rmtree(folder, ignore_errors=True)
            say("  removed", folder)
    for leftover in (os.path.join(paths.HOME, ".local/share/fonts/AWT-CapsCondensed.ttf"),
                     f"{OLD_CONFIG}/transparent-apps", f"{OLD_CONFIG}/opaque-apps",
                     os.path.join(paths.HOME, ".cache/animated-wallpaper")):
        if os.path.isdir(leftover):
            shutil.rmtree(leftover, ignore_errors=True)
        elif os.path.exists(leftover):
            os.remove(leftover)
    system_launcher = "/usr/share/applications/io.github.animatedwallpaper.ControlPanel.desktop"
    old_launcher = os.path.join(paths.APPLICATIONS, "io.github.animatedwallpaper.ControlPanel.desktop")
    if os.path.exists(system_launcher) and os.path.exists(old_launcher):
        os.remove(old_launcher)                # the installed package brings its own
        say("  removed the old launcher")

    open(MIGRATED, "w").close()
    say(f"\ndone. Everything now lives in {paths.DATA_DIR}")
    say(f"The old folder {OLD} was only read. Delete it with:  animated-wallpaper migrate --delete-old")
    return failed


def delete_old() -> int:
    if not os.path.exists(MIGRATED):
        say("run  animated-wallpaper migrate  first: nothing has been brought over yet")
        return 1
    if not os.path.isdir(OLD):
        say("already gone")
        return 0
    shutil.rmtree(OLD)
    say(f"deleted {OLD}")
    return 0


def main(args: list[str]) -> int:
    if args[:1] == ["help"]:
        print(__doc__)
        return 0
    return delete_old() if "--delete-old" in args else migrate()
