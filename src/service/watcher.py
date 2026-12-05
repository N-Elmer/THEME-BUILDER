"""The pause watcher: pauses the wallpaper only where an *opaque* window covers it, and starts the
player at login.

It looks at the X11 window stack and pauses a monitor's wallpaper only when a maximized / fullscreen
window that is NOT see-through fills that monitor; the other monitors keep playing.  Transparent
maximized windows (your terminal, VS Code with GlassIt, ...) keep the animation running.

A window counts as transparent when:
  * it has _NET_WM_WINDOW_OPACITY below 100%   (GlassIt, picom-style opacity), or
  * it is a terminal (GNOME Terminal, Ptyxis, Console, Konsole, xfce4-terminal) or VS Code (always
    exempt: they never pause the wallpaper), or
  * its WM_CLASS is listed in the data folder's "transparent-apps" file
    (one class per line, either part of WM_CLASS, case-insensitive).
Classes listed in the data folder's "opaque-apps" file are always opaque.

Also pauses every monitor while the screen is locked/blanked, and - on battery only - after IDLE_PAUSE
seconds without keyboard/mouse input.  The player's real state is compared with the decision on every pass
and corrected when they differ.  A pause you make yourself is respected.

It is cheap: window properties are read straight from the X server (libX11) and the lock and idle
state from GNOME over D-Bus, all inside this process, so a pass starts no other programs.

    watcher-service          run (one per user; a newer one retires an older one)
    watcher-service --once   print the decision for the current windows and exit
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import select
import signal
import subprocess
import sys
import time

from src import paths
from src.files import read_bytes, read_text, write_text
from src.model.player import PLAYER
from src.model.settings import SETTINGS

POLL = 2.0            # seconds; catches maximize/unmaximize that don't touch root props
DEBOUNCE = 0.15
STICKY = 0xFFFFFFFF
IDLE_PAUSE = 180      # seconds of no input before pausing, on battery only
ALL = "all"           # every monitor (screen locked, idle on battery)
COVERED = 0.5         # a window covers a monitor when it fills at least this share of it
PID_FILE = os.path.join(paths.RUNTIME, "watcher")


def read_list(path):
    try:
        with open(path) as f:
            return {l.strip().lower() for l in f if l.strip() and not l.startswith("#")}
    except OSError:
        return set()


# ---------------------------------------------------------------- X11, read in-process (libX11)
class X11:
    """The few window properties the watcher needs, read straight from the X server.  One connection
    for the life of the process.  Every read returns an empty answer when the window is gone or the
    property is missing: windows close between listing them and looking at them."""

    ATOMS = ("_NET_CLIENT_LIST_STACKING", "_NET_CURRENT_DESKTOP", "WM_CLASS", "_NET_WM_STATE",
             "_NET_WM_DESKTOP", "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_OPACITY", "_NET_WM_STATE_HIDDEN",
             "_NET_WM_STATE_FULLSCREEN", "_NET_WM_STATE_MAXIMIZED_VERT", "_NET_WM_STATE_MAXIMIZED_HORZ",
             "_NET_WM_WINDOW_TYPE_NORMAL")

    def __init__(self) -> None:
        lib = ctypes.util.find_library("X11") or "libX11.so.6"
        x = self.x = ctypes.CDLL(lib)
        x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = ctypes.c_void_p, [ctypes.c_char_p]
        x.XDefaultRootWindow.restype, x.XDefaultRootWindow.argtypes = ctypes.c_ulong, [ctypes.c_void_p]
        x.XInternAtom.restype = ctypes.c_ulong
        x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x.XGetWindowProperty.restype = ctypes.c_int
        x.XGetWindowProperty.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long, ctypes.c_int,
            ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_void_p)]
        x.XFree.argtypes = [ctypes.c_void_p]
        u, i = ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_int)
        x.XGetGeometry.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), i, i, u, u, u, u]
        x.XTranslateCoordinates.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int,
                                            ctypes.c_int, i, i, ctypes.POINTER(ctypes.c_ulong)]
        # the default error handler ends the process; a window that vanished is not an error here
        self._on_error = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda _d, _e: 0)
        x.XSetErrorHandler(self._on_error)
        self.display = x.XOpenDisplay(None)
        if not self.display:
            raise OSError("cannot open the X display")
        self.root = x.XDefaultRootWindow(self.display)
        self.atom = {n: x.XInternAtom(self.display, n.encode(), 0) for n in self.ATOMS}

    def _get(self, window: int, name: str):
        """(format, raw bytes, item count) of a property, or None"""
        kind, fmt = ctypes.c_ulong(), ctypes.c_int()
        count, after, data = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        status = self.x.XGetWindowProperty(self.display, window, self.atom[name], 0, 4096, 0, 0,
                                           ctypes.byref(kind), ctypes.byref(fmt), ctypes.byref(count),
                                           ctypes.byref(after), ctypes.byref(data))
        if status != 0 or not data.value:
            return None
        try:
            if fmt.value == 8:
                return 8, ctypes.string_at(data.value, count.value), count.value
            if fmt.value == 32:            # 32-bit items arrive as C longs
                return 32, list((ctypes.c_ulong * count.value).from_address(data.value)), count.value
            return None
        finally:
            self.x.XFree(data)

    def geometry(self, window: int) -> tuple[int, int, int, int] | None:
        """(x, y, width, height) of a window on the screen, or None when it is gone"""
        root, child = ctypes.c_ulong(), ctypes.c_ulong()
        x, y, ax, ay = ctypes.c_int(), ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
        w, h, border, depth = ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint()
        if not self.x.XGetGeometry(self.display, window, ctypes.byref(root), ctypes.byref(x), ctypes.byref(y),
                                   ctypes.byref(w), ctypes.byref(h), ctypes.byref(border), ctypes.byref(depth)):
            return None
        if not self.x.XTranslateCoordinates(self.display, window, self.root, 0, 0, ctypes.byref(ax),
                                            ctypes.byref(ay), ctypes.byref(child)):
            return None
        return ax.value, ay.value, w.value, h.value

    def numbers(self, window: int, name: str) -> list[int]:
        got = self._get(window, name)
        # each item is a 32-bit value (window id, atom, number) that the C long may carry sign-extended
        return [v & 0xFFFFFFFF for v in got[1]] if got and got[0] == 32 else []

    def strings(self, window: int, name: str) -> list[str]:
        got = self._get(window, name)
        if not got or got[0] != 8:
            return []
        return [p.decode(errors="ignore") for p in got[1].split(b"\0") if p]


_x11: X11 | None = None
_x11_failed = False


def x11() -> X11 | None:
    global _x11, _x11_failed
    if _x11 is None and not _x11_failed:
        try:
            _x11 = X11()
        except OSError:
            _x11_failed = True             # no X session: nothing ever covers the desktop
    return _x11


def root_props():
    """(window ids bottom to top, current workspace)"""
    x = x11()
    if not x:
        return [], 0
    desk = x.numbers(x.root, "_NET_CURRENT_DESKTOP")
    return x.numbers(x.root, "_NET_CLIENT_LIST_STACKING"), desk[0] if desk else 0


def window_info(wid):
    x = x11()
    a = x.atom
    state = set(x.numbers(wid, "_NET_WM_STATE"))
    desk = x.numbers(wid, "_NET_WM_DESKTOP")
    wtype = x.numbers(wid, "_NET_WM_WINDOW_TYPE")
    op = x.numbers(wid, "_NET_WM_WINDOW_OPACITY")
    return dict(
        cls=[c.lower() for c in x.strings(wid, "WM_CLASS")],
        hidden=a["_NET_WM_STATE_HIDDEN"] in state,
        covers=a["_NET_WM_STATE_FULLSCREEN"] in state or (
            a["_NET_WM_STATE_MAXIMIZED_VERT"] in state and a["_NET_WM_STATE_MAXIMIZED_HORZ"] in state),
        desktop=desk[0] if desk else STICKY,
        normal=(not wtype) or a["_NET_WM_WINDOW_TYPE_NORMAL"] in wtype,
        opacity=op[0] if op else STICKY,
    )


# Apps that never pause the wallpaper, even when maximized and even if their transparency cannot be
# detected: the terminal and VS Code (all common builds).  The opaque-apps list in the data folder
# still wins, if you ever want one of them to pause again.
ALWAYS_PLAY = {"gnome-terminal-server", "gnome-terminal", "org.gnome.ptyxis", "ptyxis", "org.gnome.console", "kgx",
               "konsole", "xfce4-terminal", "code", "code-insiders", "code - insiders",
               "code-oss", "vscodium", "codium", "code-url-handler"}


def is_transparent(w, transparent, opaque):
    if any(c in opaque for c in w["cls"]):
        return False
    if any(c in ALWAYS_PLAY for c in w["cls"]):
        return True
    if w["opacity"] < STICKY:
        return True
    if any(c in transparent for c in w["cls"]):
        return True
    return False


WAYLAND_WINDOWS = os.path.join(paths.RUNTIME, "windows")      # written by the awt-session extension


def wayland() -> bool:
    return os.environ.get("XDG_SESSION_TYPE", "") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))


def wayland_windows() -> list[tuple[tuple[int, int, int, int], str]]:
    """the maximized and fullscreen windows of the current workspace, as GNOME Shell reports them
    in a Wayland session: [((x, y, width, height), app id)]"""
    out = []
    try:
        lines = read_text(WAYLAND_WINDOWS).splitlines()
    except OSError:
        return out
    for line in lines:
        words = line.split()
        if len(words) >= 5 and all(w.lstrip("-").isdigit() for w in words[:4]):
            out.append((tuple(int(w) for w in words[:4]), words[4].lower()))
    return out


def overlap(a, b) -> int:
    """the area two (x, y, width, height) rectangles share"""
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(w, 0) * max(h, 0)


def covered_monitors(window, monitors) -> set[int]:
    """the monitors a maximized or fullscreen window fills (at least COVERED of their area)"""
    return {i for i, m in enumerate(monitors) if m[2] * m[3] and overlap(window, m) >= COVERED * m[2] * m[3]}


def evaluate(monitors=None, verbose=False):
    """Return (covered monitors, reason): the monitors that an opaque maximized or fullscreen window
    hides.  monitors: [(x, y, width, height)] by number (the player's); none known = the whole screen."""
    x = x11()
    if not monitors:
        whole = x.geometry(x.root) if x else None
        monitors = [whole] if whole else []
    if wayland():
        return evaluate_wayland(monitors, verbose)
    stack, cur = root_props()
    transparent, opaque = read_list(paths.TRANSPARENT_APPS), read_list(paths.OPAQUE_APPS)
    covered, why = set(), []
    for wid in reversed(stack):                    # top of the stack first
        w = window_info(wid)
        if not w["normal"] or w["hidden"] or w["desktop"] not in (cur, STICKY):
            continue
        if not w["covers"]:
            continue
        name = w["cls"][-1] if w["cls"] else hex(wid)
        if is_transparent(w, transparent, opaque):
            if verbose:
                print(f"  {name}: maximized but transparent -> look further down")
            continue
        geometry = x.geometry(wid)
        hidden = covered_monitors(geometry, monitors) if geometry else set()
        if hidden - covered:
            why.append(f"{name} (opaque) covers monitor " + ", ".join(str(i) for i in sorted(hidden - covered)))
            covered |= hidden
    if not covered:
        return covered, "desktop visible"
    if len(covered) == len(monitors):
        return covered, "; ".join(why) if len(why) > 1 else why[0].rsplit(" covers", 1)[0] + " covers the desktop"
    return covered, "; ".join(why)


# ---------------------------------------------------------------- session state
def on_ac():
    for name in ("AC", "ACAD", "ADP1"):
        p = f"/sys/class/power_supply/{name}/online"
        if os.path.exists(p):
            return read_text(p).strip() == "1"
    return True


_bus = None


def dbus_call(dest, path, method):
    """call a method without arguments on the session bus, in-process; its answer, or None"""
    global _bus
    try:
        from gi.repository import Gio, GLib
    except ImportError:
        return None
    try:
        if _bus is None:
            _bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        iface, name = method.rsplit(".", 1)
        reply = _bus.call_sync(dest, path, iface, name, None, None, Gio.DBusCallFlags.NO_AUTO_START, 3000, None)
        return reply.unpack()
    except GLib.Error:
        return None


# where each desktop answers "is the screen locked?": GNOME, then the freedesktop interface (KDE and
# others), then XFCE's screensaver
LOCK_SERVICES = [("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver.GetActive"),
                 ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver.GetActive"),
                 ("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver.GetActive"),
                 ("org.xfce.ScreenSaver", "/org/xfce/ScreenSaver", "org.xfce.ScreenSaver.GetActive")]
_lock_service = None


def screen_locked():
    """True while the screen is locked or blanked (the first service that answers is kept)"""
    global _lock_service
    for service in ([_lock_service] if _lock_service else LOCK_SERVICES):
        reply = dbus_call(*service)
        if reply is not None:
            _lock_service = service
            return bool(reply[0])
    return False


class _XssInfo(ctypes.Structure):
    _fields_ = [("window", ctypes.c_ulong), ("state", ctypes.c_int), ("kind", ctypes.c_int),
                ("til_or_since", ctypes.c_ulong), ("idle", ctypes.c_ulong), ("event_mask", ctypes.c_ulong)]


def x_idle_seconds():
    """seconds without input, from the X server (the XScreenSaver extension), or None"""
    x = x11()
    try:
        xss = ctypes.CDLL(ctypes.util.find_library("Xss") or "libXss.so.1")
    except OSError:
        return None
    if not x:
        return None
    xss.XScreenSaverAllocInfo.restype = ctypes.POINTER(_XssInfo)
    xss.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(_XssInfo)]
    info = xss.XScreenSaverAllocInfo()
    try:
        if not xss.XScreenSaverQueryInfo(x.display, x.root, info):
            return None
        return info.contents.idle / 1000.0
    finally:
        x.x.XFree(info)


def idle_seconds():
    reply = dbus_call("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core",
                      "org.gnome.Mutter.IdleMonitor.GetIdletime")
    if reply is not None:
        return reply[0] / 1000.0
    return x_idle_seconds() or 0.0


def evaluate_wayland(monitors, verbose=False):
    """evaluate() for a Wayland session, from the windows GNOME Shell reports (X11 sees only Xwayland's)"""
    transparent, opaque = read_list(paths.TRANSPARENT_APPS), read_list(paths.OPAQUE_APPS)
    covered, why = set(), []
    for geometry, app in wayland_windows():
        w = {"cls": [app, app.rsplit(".", 1)[-1]], "opacity": STICKY}
        if is_transparent(w, transparent, opaque):
            if verbose:
                print(f"  {app}: maximized but transparent -> look further down")
            continue
        hidden = covered_monitors(geometry, monitors)
        if hidden - covered:
            why.append(f"{app} (opaque) covers monitor " + ", ".join(str(i) for i in sorted(hidden - covered)))
            covered |= hidden
    if not covered:
        return covered, "desktop visible"
    if len(covered) == len(monitors):
        return covered, "; ".join(why) if len(why) > 1 else why[0].rsplit(" covers", 1)[0] + " covers the desktop"
    return covered, "; ".join(why)


def decide(monitors=None, verbose=False, windows=True):
    """Return (covered, reason): ALL (every monitor pauses) or the set of covered monitors.
    Order: lock > battery idle > window stack.  windows=False: the desktop plays the video itself and
    pauses it for windows on its own (KDE Plasma), so only the lock and idle count."""
    if screen_locked():
        return ALL, "screen locked"
    if not on_ac():
        idle = idle_seconds()
        if idle >= IDLE_PAUSE:
            return ALL, f"idle {int(idle // 60)} min on battery"
    if not windows:
        return set(), "desktop visible (the desktop pauses the video for windows itself)"
    return evaluate(monitors, verbose)


# ---------------------------------------------------------------- the service
def running_pid() -> int | None:
    """PID of the watcher that is running, if any"""
    try:
        pid = int(read_text(PID_FILE).strip())
        argv = read_bytes(f"/proc/{pid}/cmdline").split(b"\0")
        return pid if b"watcher-service" in argv else None
    except (OSError, ValueError):
        return None


APPS_CHECK = 20.0      # seconds between looks at the application folders


def app_folders() -> list[str]:
    """where launchers (.desktop files) are installed: the user's, the system's, snaps and flatpaks"""
    data = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
    data += [os.path.expanduser("~/.local/share"), "/var/lib/snapd/desktop", "/var/lib/flatpak/exports/share",
             os.path.expanduser("~/.local/share/flatpak/exports/share")]
    return sorted({os.path.join(d, "applications") for d in data if d})


def apps_signature() -> tuple:
    """changes when an app is installed or removed (a folder's time changes when a file in it is added,
    removed or replaced): one stat per folder, no reading"""
    sig = []
    for d in app_folders():
        try:
            sig.append((d, os.stat(d).st_mtime_ns))
        except OSError:
            pass
    return tuple(sig)


class Watcher:
    def __init__(self) -> None:
        self.last = None              # (play, reason) sent last
        self.owner = None             # identifies the running player; changes when it restarts or switches
        self.apps_seen = None         # apps_signature() at the last look
        self.apps_done = None         # ... when icons were last brought up to date
        self.icons_job = None         # the running "pack update-icons", if any

    def log(self, *words) -> None:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), *words, flush=True)

    def write_state(self, play: bool) -> None:
        """what the watcher last told the player: 1 when the wallpaper plays on at least one monitor"""
        try:
            os.makedirs(paths.STATE, exist_ok=True)
            write_text(paths.WATCHER_STATE, "1" if play else "0")
        except OSError:
            pass

    def retire_other(self) -> None:
        """One watcher per user: an older one belongs to a session that has ended (a computer with
        lingering keeps background processes alive across a log-out) or is a duplicate."""
        old = running_pid()
        if old and old != os.getpid():
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.kill(old, sig)
                except OSError:
                    break
                time.sleep(1.0)
            self.log("retired an older watcher")
        os.makedirs(paths.RUNTIME, mode=0o700, exist_ok=True)
        with open(PID_FILE, "w") as fh:
            fh.write(str(os.getpid()))

    def bye(self, *_signal) -> None:
        if PLAYER.running():
            PLAYER.watch_pause(False)
        try:
            if running_pid() == os.getpid():
                os.remove(PID_FILE)
        except OSError:
            pass
        sys.exit(0)

    def sync_css(self) -> None:
        """the app colour file must match this session (see model/desktops/gnome.py, GnomeDesktop.sync_css)"""
        try:
            subprocess.Popen(paths.command("theme", "sync-css"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    def check_apps(self) -> None:
        """New apps get icons from the theme sets: once the application folders have stayed the same for
        one look (an install touches them many times), draw what is missing, at low priority.  Also runs
        once after login, for apps installed while logged out."""
        if self.icons_job and self.icons_job.poll() is None:
            return
        sig = apps_signature()
        if sig == self.apps_seen and sig != self.apps_done and SETTINGS.get("auto_icons"):
            self.apps_done = sig
            self.log("the installed apps changed: drawing their theme icons" if self.icons_job
                     else "checking the theme icons of the installed apps")
            try:
                self.icons_job = subprocess.Popen(paths.command("pack", "update-icons"),
                                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass
        self.apps_seen = sig

    def run(self) -> int:
        from src.model.desktop import DESKTOP
        hosted = DESKTOP.player_hosted()
        self.retire_other()
        if DESKTOP.name == "gnome":
            from src.model import appcolors
            healed = appcolors.heal_extensions()     # before anything that needs an extension
            if healed:
                self.log(healed)
        if wayland() and DESKTOP.name == "gnome":
            from src.model import appcolors
            appcolors.install_extension()             # it reports the windows X11 cannot see
        if DESKTOP.name == "gnome":
            from src.model.session import DOCK
            DOCK.sync()                               # a new GNOME after an OS upgrade: keep it on
        self.sync_css()                                # first thing after login
        if not PLAYER.running():                       # the player has no login entry of its own
            PLAYER.start()
        signal.signal(signal.SIGTERM, self.bye)
        signal.signal(signal.SIGINT, self.bye)
        spy = subprocess.Popen(["xprop", "-root", "-spy", "_NET_ACTIVE_WINDOW",
                                "_NET_CLIENT_LIST_STACKING", "_NET_CURRENT_DESKTOP"],
                               stdout=subprocess.PIPE, text=True, bufsize=1)
        owner_check = mark_check = 0.0
        apps_check = time.time()                       # first look one interval after login
        shell_mark = None
        while True:
            ready, _, _ = select.select([spy.stdout], [], [], POLL)
            if ready:
                if not spy.stdout.readline():          # X server gone: the session is over
                    self.bye()
                time.sleep(DEBOUNCE)
                while select.select([spy.stdout], [], [], 0)[0]:
                    if not spy.stdout.readline():      # end of file must end the loop, or it spins forever
                        self.bye()
            now = time.time()
            if now - mark_check > 30:                  # GNOME Shell (re)started with live window colours on:
                mark_check = now                       # the app colour file must follow
                try:
                    mark = os.path.getmtime(paths.SHELL_MARK)
                except OSError:
                    mark = 0
                if mark != shell_mark:
                    shell_mark = mark
                    self.sync_css()
                if wayland() and DESKTOP.name == "gnome":
                    from src.model import appcolors
                    appcolors.sync_window_opacity()   # glassit.alpha edited in VS Code: applied at once
            if now - apps_check > APPS_CHECK:
                apps_check = now
                self.check_apps()
            if now - owner_check > POLL - 0.1 or self.owner is None:
                owner_check = now
                st = PLAYER.status()
                owner = f"{st[2]}|{st[1]}" if st else ""
                if owner != self.owner:                # the player (re)started, stopped or switched video
                    self.owner, self.last = owner, None
            if not self.owner:
                continue
            player = PLAYER.details()
            monitors = player["monitors"] if player else []
            covered, why = decide(monitors, windows=not hosted)
            everything = set(range(len(monitors) or 1))
            want = everything if covered == ALL else covered
            mine = bool(player) and player["state"] == "user-paused"
            if mine:
                want, why = everything, "paused by you"   # never override a pause you made yourself
            # send the command on every change of decision, and whenever the player's own state
            # disagrees with it (it was restarted, or something else paused or resumed it)
            differs = bool(player) and player["state"] in ("playing", "paused") and player["covered"] != want
            decision = (frozenset(want), why)
            if decision != self.last or differs:
                if not mine:
                    if covered == ALL:
                        PLAYER.watch_pause(True)
                    elif covered:
                        PLAYER.watch_cover(covered)
                    else:
                        PLAYER.watch_pause(False)
                self.write_state(want != everything)
            if decision != self.last:
                self.log("PLAY " if not want else "PAUSE" if want == everything else "PART ", why)
                self.last = decision


def main(args: list[str]) -> int:
    if "--once" in args:
        player = PLAYER.details()
        monitors = player["monitors"] if player else []
        covered, why = decide(monitors, verbose=True)
        n = len(monitors) or 1
        state = "PAUSE" if covered == ALL or len(covered) == n else "PART" if covered else "PLAY"
        print(f"{state}: {why}")
        return 0
    return Watcher().run()
