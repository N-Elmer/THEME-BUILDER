"""Exact, live window colours for GTK4/libadwaita apps, for any number of themes.

How it works
  Ubuntu's libadwaita keeps one colour file per accent inside the library
  (/org/gnome/Adwaita/styles/<name>-<dark|light>-yaru-<accent>.css; <name> is "defaults" up to
  libadwaita 1.5 and "default" from 1.6, so colour_file() finds it by looking) and re-loads the file for
  the current accent every time the accent changes.  From 1.6 widgets read CSS variables
  (--window-bg-color), so a theme's colours are written both as variables and as @define-color.
  GLib lets a session substitute such built-in files with files on disk (G_RESOURCE_OVERLAYS).  So each
  theme owns one accent, and we keep a copy of that accent's file with the theme's colours appended.  Switching theme = switching accent = libadwaita
  re-reads our file: every open app recolours, exactly, with no per-app restart.

  The substitution is an environment variable (G_RESOURCE_OVERLAYS) that an app must have when it
  starts.  activate_session() puts it in three places, because apps get their environment from
  different parents:
    - ~/.config/environment.d: read when the user service manager starts, i.e. at boot.  (On a
      computer with lingering enabled the manager survives a log-out, so this alone needs a reboot.)
    - the running user service manager and D-Bus activation environment: reaches apps started through
      D-Bus (Files, Settings ...) at once, and the whole session from the next log-in.
    - the awt-session shell extension, which sets it inside GNOME Shell: reaches apps started from the
      dock, app grid and search as soon as the shell has loaded the extension (Alt+F2, r, Enter).
  Apps that were already open keep the colours they started with until they are reopened.  Until the
  shell passes the variable on, a static colour file for the active theme is used.

Standard library only.
"""

from __future__ import annotations

import functools
import glob
import os
import subprocess

from src.files import read_bytes, read_text
from src import paths
from src.model.settings import SETTINGS
from src.model.theme import GTK4_NAMES, LIBRARY, Theme

MARK = "/* animated-wallpaper theme:"
ENV_FILE = os.path.join(paths.ENVIRONMENT_D, "90-animated-wallpaper-gtk4.conf")
RES_PREFIX = "/org/gnome/Adwaita/styles"
USER_CSS = os.path.join(paths.GTK_CONFIG, "gtk-4.0/gtk.css")
ENTRY = f"{RES_PREFIX}={paths.OVERLAY_DIR}"
EXT_UUID = "awt-session@animated-wallpaper"
EXT_SRC = os.path.join(paths.SHELL_EXTENSIONS, EXT_UUID)
EXT_DST = os.path.join(paths.EXTENSIONS, EXT_UUID)
SHELL_MARK = paths.SHELL_MARK
RULES = """/* one divider under the whole top bar, so sidebar and content panes line up */
headerbar { box-shadow: inset 0 -1px @awt_line_color; }
toolbarview > .top-bar headerbar { box-shadow: none; }
toolbarview > .top-bar { box-shadow: inset 0 -1px @awt_line_color; }
/* Ptyxis: the title alone, as GNOME Terminal showed it (no working-folder line under it; GTK4 CSS has
   no display: none, so the line is folded to nothing) */
window.ptyxis-window headerbar.main-header-bar windowtitle label.subtitle {
  font-size: 0; min-height: 0; margin: 0; padding: 0; opacity: 0; }
"""


def _libadwaita():
    c = sorted(glob.glob("/usr/lib/*/libadwaita-1.so.0*") + glob.glob("/usr/lib64/libadwaita-1.so.0*"))
    return c[0] if c else None


@functools.lru_cache(maxsize=None)
def _resources(lib):
    r = subprocess.run(["gresource", "list", lib], capture_output=True, text=True)
    return tuple(n for n in r.stdout.splitlines() if n.startswith(RES_PREFIX + "/"))


def _extract(lib, name):
    r = subprocess.run(["gresource", "extract", lib, name], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def colour_file(scheme, accent):
    """(file name, stock text) of the library's colour file for this accent, or (None, None).  Found
    by looking, not by name: every resource ending in -<scheme>-yaru-<accent>.css whose text defines
    window_bg_color (main-*.css only @imports it).  So a rename in a later libadwaita keeps working."""
    lib = _libadwaita()
    if not lib:
        return None, None
    for name in sorted(_resources(lib)):
        if name.endswith(f"-{scheme}-yaru-{accent}.css"):
            text = _extract(lib, name)
            if "@define-color window_bg_color" in text:
                return os.path.basename(name), text
    return None, None


def _stock(scheme, accent):
    return colour_file(scheme, accent)[1]


def defines(rec: Theme, variables: bool = False) -> str:
    """the theme's colours as @define-color lines; variables: also as the CSS variables libadwaita 1.6+
    widgets read (window_bg_color -> --window-bg-color), which @define-color alone no longer reaches"""
    c = rec.gtk4_colors
    lines = [f"@define-color {n} {c[n]};" for n in GTK4_NAMES if n in c]
    lines.append(f"@define-color awt_line_color alpha({c.get('line', c.get('accent_color', '#888888'))}, 0.7);")
    if variables:
        lines.append(":root { " + " ".join(f"--{n.replace('_', '-')}: {c[n]};" for n in GTK4_NAMES if n in c) + " }")
    return "\n".join(lines) + "\n"


def uses_variables(text) -> bool:
    return "var(--window-bg-color)" in (text or "")


def sync_overlays():
    """(re)write one overlay file per installed theme and drop the ones no theme owns.
    Returns the list of accents written."""
    os.makedirs(paths.OVERLAY_DIR, exist_ok=True)
    wanted = {}
    for rec in LIBRARY.themes().values():
        name, stock = colour_file(rec.scheme, rec.accent)
        if stock is None:
            continue
        wanted[name] = stock + f"\n\n/* animated-wallpaper theme: {rec.id} */\n" + defines(rec, uses_variables(stock))
    for name, text in wanted.items():
        path = os.path.join(paths.OVERLAY_DIR, name)
        tmp = path + ".tmp"
        with open(tmp, "w") as fh:
            fh.write(text)
        os.replace(tmp, path)
    for path in glob.glob(os.path.join(paths.OVERLAY_DIR, "*-yaru-*.css")):
        if os.path.basename(path) not in wanted:
            os.remove(path)
    if paths.INSTANCE:                 # a development copy never touches the session's own files
        return sorted(wanted)
    try:          # an AI session in a sandbox (Codex) may not write ~/.config: the colour files above are
        os.makedirs(os.path.dirname(ENV_FILE), exist_ok=True)       # what matters, this file is written once
        with open(ENV_FILE, "w") as fh:
            fh.write("# animated-wallpaper: per-theme window colours for GTK4 apps (removed by: animated-wallpaper theme default)\n"
                     f"G_RESOURCE_OVERLAYS=${{G_RESOURCE_OVERLAYS:+$G_RESOURCE_OVERLAYS:}}{RES_PREFIX}={paths.OVERLAY_DIR}\n")
    except OSError:
        pass
    return sorted(wanted)


def clear_overlays():
    for path in glob.glob(os.path.join(paths.OVERLAY_DIR, "*-yaru-*.css")):
        os.remove(path)
    if os.path.exists(ENV_FILE):
        os.remove(ENV_FILE)
    deactivate_session()


def _shell_pid():
    try:
        return int(subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "gnome-shell"],
                                  capture_output=True, text=True).stdout.split()[0])
    except (IndexError, ValueError):
        return None


def _environ(pid):
    try:
        return read_bytes(f"/proc/{pid}/environ").decode(errors="ignore").split("\0")
    except OSError:
        return []


def _has_entry(env):
    return any(e.startswith("G_RESOURCE_OVERLAYS=") and ENTRY in e.split("=", 1)[1].split(":") for e in env)


def shell_passes_it():
    """True when apps started from the dock / app grid get the variable: GNOME Shell either started
    with it, or the awt-session extension set it inside the running shell (it leaves a note saying so)."""
    pid = _shell_pid()
    if pid is None:
        return False
    if _has_entry(_environ(pid)):
        return True
    try:
        mark = read_text(SHELL_MARK).split("\n")
        return int(mark[0]) == pid and ENTRY in mark[1].split(":")
    except (OSError, ValueError, IndexError):
        return False


def manager_has_it():
    """True when the user service manager (and so D-Bus started apps, and the next log-in) has it"""
    r = subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True)
    return _has_entry(r.stdout.splitlines())


def overlay_active():
    """True once apps started from the desktop get the per-accent colour files"""
    return shell_passes_it()


def extension_problem(uuid):
    """'ERROR' or 'OUT OF DATE' when GNOME Shell refused or broke on one of the app's extensions"""
    try:
        out = subprocess.run(["gnome-extensions", "info", uuid], capture_output=True, text=True).stdout
    except OSError:
        return None
    return next((s for s in ("ERROR", "OUT OF DATE") if f"State: {s}" in out), None)


def extensions_off() -> bool:
    """GNOME's switch for every user extension at once (the Extensions app's main switch)"""
    return subprocess.run(["gsettings", "get", "org.gnome.shell", "disable-user-extensions"],
                          capture_output=True, text=True).stdout.strip() == "true"


def keep_extensions_on() -> str | None:
    """The theme's top bar (User Themes), the dock magnifier and the desktop icons above the wallpaper
    are extensions.  GNOME switches them all off by itself when the shell dies in its first minute
    after log-in (its crash guard), and GNOME Shell 50 can take longer to stop at log-out than systemd
    waits, which counts as dying.  With the setting "keep_extensions" on (the default), switch them
    back on.  Returns what was done, for the log."""
    if not SETTINGS.get("keep_extensions") or not extensions_off():
        return None
    subprocess.run(["gsettings", "set", "org.gnome.shell", "disable-user-extensions", "false"], capture_output=True)
    return "GNOME extensions were switched off: switched them back on (Settings: Keep GNOME extensions on)"


DESKTOP_STACK = os.path.join(paths.RUNTIME, "desktop-stack")     # written by the awt-session extension


def icons_above_wallpaper() -> bool | None:
    """From the extension's report: True when the desktop icons' window lies above every wallpaper
    window, False when one lies below a wallpaper window, None when there is no report or no icons"""
    try:
        titles = [line.split(" ", 2)[2] if line.count(" ") >= 2 else "" for line in read_text(DESKTOP_STACK).splitlines()]
    except OSError:
        return None
    icons = [i for i, t in enumerate(titles) if t.startswith("Desktop Icons")]
    player = [i for i, t in enumerate(titles) if t == "Animated wallpaper"]
    if not icons or not player:
        return None
    return min(icons) > max(player)


def extension_state():
    """'loaded' (running in the shell), 'waiting' (installed and enabled, the shell has not loaded it
    yet: needs Alt+F2 r, or a log-in), or 'missing'"""
    if not os.path.exists(os.path.join(EXT_DST, "extension.js")):
        return "missing"
    r = subprocess.run(["gnome-extensions", "info", EXT_UUID], capture_output=True, text=True)
    if r.returncode == 0 and ("ENABLED" in r.stdout or "ACTIVE" in r.stdout):
        return "loaded"
    return "waiting"


def activate_session():
    """Put the variable everywhere a new app can get it from (see the module text).  Safe to repeat."""
    # 1. the running user service manager + D-Bus activation environment
    if not manager_has_it():
        cur = ""
        for line in subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True,
                                   text=True).stdout.splitlines():
            if line.startswith("G_RESOURCE_OVERLAYS="):
                cur = line.split("=", 1)[1]
        val = f"{cur}:{ENTRY}" if cur else ENTRY
        subprocess.run(["dbus-update-activation-environment", "--systemd", f"G_RESOURCE_OVERLAYS={val}"],
                       capture_output=True)
    # 2. the shell extension: installed (kept in step with our copy) and enabled
    install_extension(overlay=True)


def wayland() -> bool:
    return os.environ.get("XDG_SESSION_TYPE", "") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))


def shell_major():
    """the running GNOME Shell's major version ("50"), or None"""
    try:
        out = subprocess.run(["gnome-shell", "--version"], capture_output=True, text=True).stdout.split()
    except OSError:
        return None
    m = out[-1].split(".")[0] if out else ""
    return m if m.isdigit() else None


def stamp_shell_version(meta: bytes, major) -> bytes:
    """GNOME Shell refuses ("OUT OF DATE") an extension whose metadata does not list its version.
    The app's extensions use few shell APIs and guard the ones that changed (GNOME 50 dropped
    Meta.is_wayland_compositor), so the installed copy lists the running version too: an OS upgrade
    to a newer GNOME keeps them on.
    ponytail: trusts future shells keep those APIs; `theme check` reports an extension in ERROR."""
    import json
    if not major:
        return meta
    m = json.loads(meta)
    if major in m.get("shell-version", []):
        return meta
    m["shell-version"] = m.get("shell-version", []) + [major]
    return (json.dumps(m, indent=2) + "\n").encode()


def sync_extension(src_dir, dst_dir) -> bool:
    """Copy one of the app's shell extensions into place, its metadata listing the running shell (see
    stamp_shell_version).  Returns True when a file changed (the shell loads it at its next start)."""
    os.makedirs(dst_dir, exist_ok=True)
    changed = False
    for f in os.listdir(src_dir):
        src, dst = os.path.join(src_dir, f), os.path.join(dst_dir, f)
        want = read_bytes(src)
        if f == "metadata.json":
            want = stamp_shell_version(want, shell_major())
        if not os.path.exists(dst) or want != read_bytes(dst):
            with open(dst, "wb") as fh:
                fh.write(want)
            changed = True
    return changed


# VS Code made see-through by GlassIt: on Wayland the awt-session extension applies the alpha instead
# (ponytail: VS Code's own build only; add Insiders / VSCodium folders and ids when someone uses them)
VSCODE_SETTINGS = os.path.join(paths.HOME, ".config/Code/User/settings.json")
VSCODE_IDS = ["code", "com.microsoft.vscode", "code-url-handler"]
GLASSIT_DEFAULT = 220                       # GlassIt's own default for glassit.alpha


def window_opacity_text() -> str:
    """the extension's window-opacity note: one '<id> <alpha>' line per see-through app"""
    import re
    if not glob.glob(os.path.join(paths.HOME, ".vscode/extensions/*.glassit-*")):
        return ""
    try:
        m = re.search(r'"glassit\.alpha"\s*:\s*(\d+)', read_text(VSCODE_SETTINGS))
    except OSError:
        m = None
    alpha = max(1, min(255, int(m.group(1)))) if m else GLASSIT_DEFAULT
    return "".join(f"{i} {alpha}\n" for i in VSCODE_IDS) if alpha < 255 else ""


def sync_window_opacity() -> None:
    """(re)write the note when it changed; the extension watches it and applies it at once"""
    if not os.path.isdir(EXT_DST):
        return
    note = os.path.join(EXT_DST, "window-opacity")
    want = window_opacity_text()
    try:
        have = read_text(note)
    except OSError:
        have = None
    if want != have:
        with open(note, "w") as fh:
            fh.write(want)


def install_extension(overlay: bool = False) -> None:
    """Install (kept in step with the app's copy) and enable the awt-session extension.  Its two jobs:
    passing the live-colour setting to apps (overlay=True writes the folder it passes on), and, in a
    Wayland session, telling the pause watcher which windows fill a monitor (X11 cannot see them)."""
    try:
        sync_extension(EXT_SRC, EXT_DST)
        sync_window_opacity()
        # The notes point the one extension of the session at the installed copy's folders.  A second
        # instance (the dev checkout, the tests) must not move them: the extension reads them at log-in,
        # and the installed watcher would lose its window reports until the next one.
        if not paths.INSTANCE:
            if overlay:
                with open(os.path.join(EXT_DST, "overlay-dir"), "w") as fh:  # the extension reads the folder here
                    fh.write(paths.OVERLAY_DIR + "\n")
            with open(os.path.join(EXT_DST, "runtime-dir"), "w") as fh:      # where it reports windows
                fh.write(paths.RUNTIME + "\n")
    except OSError:
        return
    enabled = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"],
                             capture_output=True, text=True).stdout.strip()
    if EXT_UUID not in enabled:
        if subprocess.run(["gnome-extensions", "enable", EXT_UUID], capture_output=True).returncode != 0:
            import ast
            try:                                       # the shell does not know the extension yet
                cur = list(ast.literal_eval(enabled.replace("@as ", "")))
            except (ValueError, SyntaxError):
                return
            subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions",
                            str(cur + [EXT_UUID])], capture_output=True)


def deactivate_session():
    import shutil
    if wayland():
        # the extension stays for the wallpaper's sake (window reports); only its colour job ends
        try:
            os.remove(os.path.join(EXT_DST, "overlay-dir"))
        except OSError:
            pass
    else:
        subprocess.run(["gnome-extensions", "disable", EXT_UUID], capture_output=True)
        shutil.rmtree(EXT_DST, ignore_errors=True)
    for line in subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True,
                               text=True).stdout.splitlines():
        if line == f"G_RESOURCE_OVERLAYS={ENTRY}":       # only if it holds nothing but our entry
            subprocess.run(["systemctl", "--user", "unset-environment", "G_RESOURCE_OVERLAYS"], capture_output=True)


def _window_pids():
    """{pid: window class} for the windows on screen (X11)"""
    import re
    out = {}
    r = subprocess.run(["xprop", "-root", "_NET_CLIENT_LIST"], capture_output=True, text=True)
    for wid in re.findall(r"0x[0-9a-f]+", r.stdout):
        p = subprocess.run(["xprop", "-id", wid, "_NET_WM_PID", "WM_CLASS"], capture_output=True, text=True).stdout
        m, c = re.search(r"_NET_WM_PID\(CARDINAL\) = (\d+)", p), re.search(r'WM_CLASS\(STRING\) = "[^"]*", "([^"]*)"', p)
        if m:
            out[int(m.group(1))] = c.group(1) if c else "?"
    return out


def apps_without_colours():
    """window classes of open GTK4/libadwaita app windows that were started before the setting was
    available: they keep formula/stock colours until they are reopened"""
    out = set()
    for pid, cls in _window_pids().items():
        try:
            if "libadwaita-1.so" in read_text(f"/proc/{pid}/maps") and not _has_entry(_environ(pid)):
                out.add(cls)
        except OSError:
            continue
    return sorted(out)


def user_css(rec):
    """what ~/.config/gtk-4.0/gtk.css should contain while this theme is active"""
    head = f"{MARK} {rec.id} */\n"
    if overlay_active():
        return head + "/* colours come from the per-accent files in gtk4-overlay/ (live) */\n" + RULES
    return (head + "/* static colours until the shell passes on the live-colour setting */\n"
            + defines(rec, uses_variables(_stock(rec.scheme, rec.accent))) + RULES)
