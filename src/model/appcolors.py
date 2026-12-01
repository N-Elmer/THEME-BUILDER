"""Exact, live window colours for GTK4/libadwaita apps, for any number of themes.

How it works
  Ubuntu's libadwaita keeps one colour file per accent inside the library
  (/org/gnome/Adwaita/styles/defaults-<dark|light>-yaru-<accent>.css) and re-loads the file for the
  current accent every time the accent changes.  GLib lets a session substitute such built-in files
  with files on disk (G_RESOURCE_OVERLAYS).  So each theme owns one accent, and we keep a copy of that
  accent's file with the theme's colours appended.  Switching theme = switching accent = libadwaita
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

import glob
import os
import subprocess

from src.files import read_bytes, read_text
from src import paths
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
"""


def _libadwaita():
    c = sorted(glob.glob("/usr/lib/*/libadwaita-1.so.0*") + glob.glob("/usr/lib64/libadwaita-1.so.0*"))
    return c[0] if c else None


def _stock(scheme, accent):
    lib = _libadwaita()
    if not lib:
        return None
    r = subprocess.run(["gresource", "extract", lib, f"{RES_PREFIX}/defaults-{scheme}-yaru-{accent}.css"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 and "@define-color" in r.stdout else None


def defines(rec: Theme) -> str:
    c = rec.gtk4_colors
    lines = [f"@define-color {n} {c[n]};" for n in GTK4_NAMES if n in c]
    lines.append(f"@define-color awt_line_color alpha({c.get('line', c.get('accent_color', '#888888'))}, 0.7);")
    return "\n".join(lines) + "\n"


def sync_overlays():
    """(re)write one overlay file per installed theme and drop the ones no theme owns.
    Returns the list of accents written."""
    os.makedirs(paths.OVERLAY_DIR, exist_ok=True)
    wanted = {}
    for rec in LIBRARY.themes().values():
        stock = _stock(rec.scheme, rec.accent)
        if stock is None:
            continue
        wanted[f"defaults-{rec.scheme}-yaru-{rec.accent}.css"] = (
            stock + f"\n\n/* animated-wallpaper theme: {rec.id} */\n" + defines(rec))
    for name, text in wanted.items():
        path = os.path.join(paths.OVERLAY_DIR, name)
        tmp = path + ".tmp"
        with open(tmp, "w") as fh:
            fh.write(text)
        os.replace(tmp, path)
    for path in glob.glob(os.path.join(paths.OVERLAY_DIR, "defaults-*.css")):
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
    for path in glob.glob(os.path.join(paths.OVERLAY_DIR, "defaults-*.css")):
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


def install_extension(overlay: bool = False) -> None:
    """Install (kept in step with the app's copy) and enable the awt-session extension.  Its two jobs:
    passing the live-colour setting to apps (overlay=True writes the folder it passes on), and, in a
    Wayland session, telling the pause watcher which windows fill a monitor (X11 cannot see them)."""
    import shutil
    try:
        os.makedirs(EXT_DST, exist_ok=True)
        for f in os.listdir(EXT_SRC):
            src, dst = os.path.join(EXT_SRC, f), os.path.join(EXT_DST, f)
            if not os.path.exists(dst) or read_bytes(src) != read_bytes(dst):
                shutil.copyfile(src, dst)
        if overlay:
            with open(os.path.join(EXT_DST, "overlay-dir"), "w") as fh:      # the extension reads the folder here
                fh.write(paths.OVERLAY_DIR + "\n")
        with open(os.path.join(EXT_DST, "runtime-dir"), "w") as fh:          # where it reports windows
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
    return head + "/* static colours until the shell passes on the live-colour setting */\n" + defines(rec) + RULES
