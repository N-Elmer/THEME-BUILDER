"""The pause watcher: pauses the wallpaper only when an *opaque* window covers it, and starts the
player at login.

It walks the X11 window stack from the top down, and pauses only when a maximized / fullscreen window
that is NOT see-through hides the desktop.  Transparent maximized windows (your terminal, VS Code
with GlassIt, ...) keep the animation running.

A window counts as transparent when:
  * it has _NET_WM_WINDOW_OPACITY below 100%   (GlassIt, picom-style opacity), or
  * it is GNOME Terminal or VS Code (always exempt: they never pause the wallpaper), or
  * its WM_CLASS is listed in the data folder's "transparent-apps" file
    (one class per line, either part of WM_CLASS, case-insensitive).
Classes listed in the data folder's "opaque-apps" file are always opaque.

Also pauses while the screen is locked/blanked, and - on battery only - after IDLE_PAUSE seconds
without keyboard/mouse input.  The player's real state is compared with the decision on every pass
and corrected when they differ.  A pause you make yourself is respected.

    watcher-service          run (one per user; a newer one retires an older one)
    watcher-service --once   print the decision for the current windows and exit
"""

from __future__ import annotations

import os
import re
import select
import signal
import subprocess
import sys
import time

from src import paths
from src.model.player import PLAYER

POLL = 2.0            # seconds; catches maximize/unmaximize that don't touch root props
DEBOUNCE = 0.15
STICKY = 0xFFFFFFFF
IDLE_PAUSE = 180      # seconds of no input before pausing, on battery only
PID_FILE = os.path.join(paths.RUNTIME, "watcher")


def sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return ""


def read_list(path):
    try:
        with open(path) as f:
            return {l.strip().lower() for l in f if l.strip() and not l.startswith("#")}
    except OSError:
        return set()


# ---------------------------------------------------------------- gnome-terminal
_term_cache = (0.0, False)


def gnome_terminal_transparent():
    global _term_cache
    if time.time() - _term_cache[0] < 10:
        return _term_cache[1]
    base = "/org/gnome/terminal/legacy/profiles:/"
    default = sh("dconf", "read", base + "default").strip().strip("'")
    if not default:
        ids = re.findall(r"'([^']+)'", sh("dconf", "read", base + "list"))
        default = ids[0] if ids else ""
    p = f"{base}:{default}/"
    use = sh("dconf", "read", p + "use-transparent-background").strip()
    pct = sh("dconf", "read", p + "background-transparency-percent").strip()
    theme = sh("dconf", "read", p + "use-theme-transparency").strip()
    val = theme == "true" or (use == "true" and pct not in ("", "0"))
    _term_cache = (time.time(), val)
    return val


# ---------------------------------------------------------------- X11 helpers
def root_props():
    out = sh("xprop", "-root", "_NET_CLIENT_LIST_STACKING", "_NET_CURRENT_DESKTOP")
    stack = re.findall(r"0x[0-9a-f]+", out.split("_NET_CURRENT_DESKTOP")[0])
    m = re.search(r"_NET_CURRENT_DESKTOP\(CARDINAL\) = (\d+)", out)
    return stack, int(m.group(1)) if m else 0


def window_info(wid):
    out = sh("xprop", "-id", wid, "WM_CLASS", "_NET_WM_STATE", "_NET_WM_DESKTOP",
             "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_OPACITY")
    cls = re.findall(r'"([^"]*)"', re.search(r"WM_CLASS.*", out).group(0)) if "WM_CLASS(" in out else []
    state = re.search(r"_NET_WM_STATE\(ATOM\) =(.*)", out)
    state = state.group(1) if state else ""
    desk = re.search(r"_NET_WM_DESKTOP\(CARDINAL\) = (\d+)", out)
    wtype = re.search(r"_NET_WM_WINDOW_TYPE\(ATOM\) = (.*)", out)
    op = re.search(r"_NET_WM_WINDOW_OPACITY\(CARDINAL\) = (\d+)", out)
    return dict(
        cls=[c.lower() for c in cls],
        hidden="_NET_WM_STATE_HIDDEN" in state,
        covers="_NET_WM_STATE_FULLSCREEN" in state or (
            "_NET_WM_STATE_MAXIMIZED_VERT" in state and "_NET_WM_STATE_MAXIMIZED_HORZ" in state),
        desktop=int(desk.group(1)) if desk else STICKY,
        normal=(not wtype) or "_NET_WM_WINDOW_TYPE_NORMAL" in wtype.group(1),
        opacity=int(op.group(1)) if op else STICKY,
    )


# Apps that never pause the wallpaper, even when maximized and even if their transparency cannot be
# detected: the terminal and VS Code (all common builds).  The opaque-apps list in the data folder
# still wins, if you ever want one of them to pause again.
ALWAYS_PLAY = {"gnome-terminal-server", "gnome-terminal", "code", "code-insiders", "code - insiders",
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
    if "gnome-terminal-server" in w["cls"] and gnome_terminal_transparent():
        return True
    return False


def evaluate(verbose=False):
    """Return (should_play, reason)."""
    stack, cur = root_props()
    transparent, opaque = read_list(paths.TRANSPARENT_APPS), read_list(paths.OPAQUE_APPS)
    for wid in reversed(stack):                    # top of the stack first
        w = window_info(wid)
        if not w["normal"] or w["hidden"] or w["desktop"] not in (cur, STICKY):
            continue
        if not w["covers"]:
            continue
        name = w["cls"][-1] if w["cls"] else wid
        if is_transparent(w, transparent, opaque):
            if verbose:
                print(f"  {name}: maximized but transparent -> look further down")
            continue
        return False, f"{name} (opaque) covers the desktop"
    return True, "desktop visible"


# ---------------------------------------------------------------- session state
def on_ac():
    for name in ("AC", "ACAD", "ADP1"):
        p = f"/sys/class/power_supply/{name}/online"
        if os.path.exists(p):
            return open(p).read().strip() == "1"
    return True


def screen_locked():
    out = sh("gdbus", "call", "--session", "--dest", "org.gnome.ScreenSaver", "--object-path",
             "/org/gnome/ScreenSaver", "--method", "org.gnome.ScreenSaver.GetActive")
    return "true" in out


def idle_seconds():
    out = sh("gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor", "--object-path",
             "/org/gnome/Mutter/IdleMonitor/Core", "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime")
    m = re.search(r"(\d+)", out)
    return int(m.group(1)) / 1000.0 if m else 0.0


def decide(verbose=False):
    """Return (should_play, reason): lock > battery idle > window stack."""
    if screen_locked():
        return False, "screen locked"
    if not on_ac():
        idle = idle_seconds()
        if idle >= IDLE_PAUSE:
            return False, f"idle {int(idle // 60)} min on battery"
    return evaluate(verbose)


# ---------------------------------------------------------------- the service
def running_pid() -> int | None:
    """PID of the watcher that is running, if any"""
    try:
        pid = int(open(PID_FILE).read().strip())
        argv = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")
        return pid if b"watcher-service" in argv else None
    except (OSError, ValueError):
        return None


class Watcher:
    def __init__(self) -> None:
        self.last = None              # (play, reason) sent last
        self.owner = None             # identifies the running player; changes when it restarts or switches

    def log(self, *words) -> None:
        print(time.strftime("%H:%M:%S"), *words, flush=True)

    def write_state(self, play: bool) -> None:
        """what the watcher last told the player"""
        try:
            os.makedirs(paths.STATE, exist_ok=True)
            with open(paths.WATCHER_STATE, "w") as fh:
                fh.write("1" if play else "0")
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
        os.makedirs(paths.RUNTIME, exist_ok=True)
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
        """the app colour file must match this session (see model/desktop.py, Desktop.sync_css)"""
        try:
            subprocess.Popen(paths.command("theme", "sync-css"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    def run(self) -> int:
        self.retire_other()
        self.sync_css()                                # first thing after login
        if not PLAYER.running():                       # the player has no login entry of its own
            PLAYER.start()
        signal.signal(signal.SIGTERM, self.bye)
        signal.signal(signal.SIGINT, self.bye)
        spy = subprocess.Popen(["xprop", "-root", "-spy", "_NET_ACTIVE_WINDOW",
                                "_NET_CLIENT_LIST_STACKING", "_NET_CURRENT_DESKTOP"],
                               stdout=subprocess.PIPE, text=True, bufsize=1)
        owner_check = mark_check = 0.0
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
            if now - owner_check > POLL - 0.1 or self.owner is None:
                owner_check = now
                st = PLAYER.status()
                owner = f"{st[2]}|{st[1]}" if st else ""
                if owner != self.owner:                # the player (re)started, stopped or switched video
                    self.owner, self.last = owner, None
            if not self.owner:
                continue
            play, why = decide()
            if play and PLAYER.user_paused():
                play, why = False, "paused by you"     # never override a pause you made yourself
            # send the command on every change of decision, and whenever the player's own state
            # disagrees with it (it was restarted, or something else paused or resumed it)
            st = PLAYER.status()
            differs = bool(st) and st[0] in ("playing", "paused") and (st[0] == "playing") != play
            if (play, why) != self.last or differs:
                if why != "paused by you":
                    PLAYER.watch_pause(not play)
                self.write_state(play)
            if (play, why) != self.last:
                self.log("PLAY " if play else "PAUSE", why)
                self.last = (play, why)


def main(args: list[str]) -> int:
    if "--once" in args:
        play, why = decide(verbose=True)
        print(("PLAY" if play else "PAUSE") + ": " + why)
        return 0
    return Watcher().run()
