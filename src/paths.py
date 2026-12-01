"""Every folder and file the app uses, decided in one place.

Two folders hold everything that belongs to the app:

    APP_DIR    the program: code and bundled assets (this checkout, or /opt/animated-wallpaper)
    DATA_DIR   what the app makes and keeps: installed themes, videos, builds, settings, logs

DATA_DIR is the folder "data" inside APP_DIR while APP_DIR is writable (a source checkout, or a copy
of the app in your home folder).  A system install is read-only, so there it is ~/AnimatedWallpaper.
Set ANIMATED_WALLPAPER_DATA to use another folder.

GNOME only looks for some things in fixed places (icon sets, shell themes, extensions, login
entries).  Those are listed at the bottom and nothing else is written outside DATA_DIR.
"""

from __future__ import annotations

import os

# ANIMATED_WALLPAPER_INSTANCE=<word> runs a second copy beside the installed one (for development):
# it gets its own D-Bus names and runtime folder, so the two do not talk to each other
INSTANCE = "".join(c for c in os.environ.get("ANIMATED_WALLPAPER_INSTANCE", "") if c.isalnum())
APP_ID = "io.github.animatedwallpaper.ControlPanel" + (f".{INSTANCE}" if INSTANCE else "")
PLAYER_ID = "io.github.animatedwallpaper.Player" + (f".{INSTANCE}" if INSTANCE else "")
HOME = os.path.expanduser("~")

APP_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
APP_ENTRY = os.path.join(APP_DIR, "app.py")
ASSETS = os.path.join(APP_DIR, "assets")
BUILDER_ASSETS = os.path.join(ASSETS, "builder")          # spec sheet, prompts, pack template
SHELL_EXTENSIONS = os.path.join(ASSETS, "shell-extensions")
RENDER_LIB = os.path.join(APP_DIR, "src", "render")       # on sys.path while a pack's icons/style.py runs


def _data_dir() -> str:
    override = os.environ.get("ANIMATED_WALLPAPER_DATA")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if os.access(APP_DIR, os.W_OK):
        return os.path.join(APP_DIR, "data")
    return os.path.join(HOME, "AnimatedWallpaper")


DATA_DIR = _data_dir()
PACKS = os.path.join(DATA_DIR, "themes")                  # installed theme packs, one folder per id
VIDEOS = os.path.join(DATA_DIR, "videos")                 # each installed theme's wallpaper video
BUILDS = os.path.join(DATA_DIR, "builds")                 # AI build workspaces
STATE = os.path.join(DATA_DIR, "state")                   # what the app remembers between runs
CACHE = os.path.join(DATA_DIR, "cache")                   # can be deleted at any time
LOGS = os.path.join(DATA_DIR, "logs")
VENV = os.path.join(DATA_DIR, "venv")                     # drawing libraries (see model/environment.py)
VENV_PY = os.path.join(VENV, "bin", "python")

SETTINGS = os.path.join(DATA_DIR, "settings.json")
USER_SPEC = os.path.join(DATA_DIR, "THEME_SPEC.md")       # your edited spec sheet, when you have one
TRANSPARENT_APPS = os.path.join(DATA_DIR, "transparent-apps")
OPAQUE_APPS = os.path.join(DATA_DIR, "opaque-apps")
PLAYER_STATE = os.path.join(STATE, "player.json")
WATCHER_STATE = os.path.join(STATE, "playing")
ORIGINAL_SETTINGS = os.path.join(STATE, "original-settings.json")
ORIGINAL_TERMINAL = os.path.join(STATE, "terminal-original.json")
SNAP_ICONS = os.path.join(STATE, "snap-icons.json")
STILLS = os.path.join(CACHE, "stills")
OVERLAY_DIR = os.path.join(CACHE, "gtk4-overlay")         # per-accent colour files libadwaita loads
GTK3_MODULE = os.path.join(APP_DIR, "assets", "gtk3-module", "libawt-live-css.so")

def _runtime_base() -> str:
    """the session's runtime folder (XDG_RUNTIME_DIR); a private folder in /tmp when there is none"""
    for d in (os.environ.get("XDG_RUNTIME_DIR"), f"/run/user/{os.getuid()}"):
        if d and os.path.isdir(d) and os.access(d, os.W_OK):
            return d
    return os.path.join("/tmp", f"animated-wallpaper-runtime-{os.getuid()}")


RUNTIME = os.path.join(_runtime_base(), "animated-wallpaper" + (f"-{INSTANCE}" if INSTANCE else ""))
PLAYER_STATUS = os.path.join(RUNTIME, "player")
SHELL_MARK = os.path.join(RUNTIME, "shell-env")

# ---------------------------------------------------------------- places GNOME dictates
ICONS = os.path.join(HOME, ".local/share/icons")
SHELL_THEMES = os.path.join(HOME, ".local/share/themes")
EXTENSIONS = os.path.join(HOME, ".local/share/gnome-shell/extensions")
APPLICATIONS = os.path.join(HOME, ".local/share/applications")
AUTOSTART = os.path.join(HOME, ".config/autostart")
ENVIRONMENT_D = os.path.join(HOME, ".config/environment.d")
GTK_CONFIG = os.path.join(HOME, ".config")                # gtk-3.0/gtk.css and gtk-4.0/gtk.css live here
# the one file of our own outside DATA_DIR: the GTK3 module (assets/gtk3-module) is loaded into other
# apps and can only know a fixed place
GTK3_LIVE = os.path.join(HOME, ".config/animated-wallpaper/gtk3-live.css")
# ls colours (model/dircolors.py): the shell reads them from here, and only when the user has none
DIRCOLORS = os.path.join(HOME, ".dircolors")
DIR_COLORS = os.path.join(HOME, ".dir_colors")            # the other name some distributions read

LEGACY_DIR = os.path.join(HOME, ".local/share/animated-wallpaper")   # where the app lived before 1.0


def install_lock(theme_id: str) -> str:
    return os.path.join(STATE, f"installing-{theme_id}")


def command(*args: str) -> list[str]:
    """argv that runs one of the app's own commands, e.g. command("theme", "check")"""
    return ["/usr/bin/python3", APP_ENTRY, *args]


def ensure_data_dirs() -> None:
    for d in (PACKS, VIDEOS, BUILDS, STATE, CACHE, LOGS):
        os.makedirs(d, exist_ok=True)
