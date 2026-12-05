"""doctor: check that everything the app sets up is in place in this session.

    animated-wallpaper doctor

Run it after a log-out and log-in, after a reboot, and after locking and unlocking the screen: those
are the moments the app has to come back on its own.  One line per check:
    ok      as it should be
    WARN    something to look at, with what to do about it
    TODO    a check that needs you to do something first (lock the screen, log in again)
Exit code 1 when there is a WARN line.
"""

from __future__ import annotations

import os
import re
import subprocess
import time

from src import __version__, paths
from src.files import read_text
from src.model import appcolors
from src.model.desktop import DESKTOP
from src.model.environment import ENVIRONMENT
from src.model.player import PLAYER
from src.model.session import DOCK, LOGIN, LOGIN_ENTRY
from src.service import watcher as watcher_service

TIME = re.compile(r"^(?:(\d{4}-\d\d-\d\d) )?(\d\d:\d\d:\d\d) (PLAY|PAUSE|PART)\s+(.*)$")


def process_started(pid: int) -> float | None:
    """when a process started, as a Unix time"""
    try:
        ticks = int(read_text(f"/proc/{pid}/stat").rsplit(")", 1)[1].split()[19])
        boot = next(int(line.split()[1]) for line in read_text("/proc/stat").splitlines() if line.startswith("btime"))
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return None


def session_started() -> float | None:
    """when this log-in began: the start of this user's GNOME Shell"""
    pid = appcolors._shell_pid()
    return process_started(pid) if pid else None


def lock_history(log: str, since: float | None) -> tuple[int, int]:
    """(pauses for a locked screen, resumes right after one) in the watcher's log since this log-in"""
    locks = resumed = 0
    waiting = False
    for line in log.splitlines():
        m = TIME.match(line.strip())
        if not m:
            continue
        day, clock, state, why = m.groups()
        if since is not None and day:               # lines without a date (before 1.0.6) cannot be placed
            stamp = time.mktime(time.strptime(f"{day} {clock}", "%Y-%m-%d %H:%M:%S"))
            if stamp < since:
                continue
        elif since is not None and not day:
            continue
        if state == "PAUSE" and why.startswith("screen locked"):
            locks += 1
            waiting = True
        elif waiting and state in ("PLAY", "PART"):
            resumed += 1
            waiting = False
    return locks, resumed


def main(args: list[str]) -> int:
    if args[:1] == ["help"]:
        print(__doc__)
        return 0
    warns = 0

    def ok(text: str) -> None:
        print(f"  ok      {text}")

    def warn(text: str) -> None:
        nonlocal warns
        warns += 1
        print(f"  WARN    {text}")

    def todo(text: str) -> None:
        print(f"  TODO    {text}")

    since = session_started()
    print(f"Animated Wallpaper {__version__}: checking this {DESKTOP.label} session"
          + (f" (logged in {time.strftime('%Y-%m-%d %H:%M', time.localtime(since))})" if since else ""))

    # the session itself
    kind = os.environ.get("XDG_SESSION_TYPE", "")
    if kind in ("x11", "wayland"):
        ok(f"{'X11' if kind == 'x11' else 'Wayland'} session")
    else:
        warn(f"this is a {kind or 'unknown'} session: the app needs an X11 or Wayland desktop session")
    if DESKTOP.name == "gnome" and appcolors.extensions_off():
        warn("GNOME has switched off all extensions (in the Extensions app, or by itself after the shell was "
             "stopped too slowly), so the theme's top bar, dock magnification and the desktop icons above the "
             "wallpaper are off: turn them on in the Extensions app (with Settings, Keep GNOME extensions on, "
             "the app does it at log-in)")
    above = appcolors.icons_above_wallpaper() if DESKTOP.name == "gnome" else None
    if above:
        ok("desktop icons above the wallpaper")
    elif above is False:
        warn("the desktop icons are under the wallpaper; the window stack, bottom first: "
             + "; ".join(read_text(appcolors.DESKTOP_STACK).splitlines()))

    # what starts at login
    if LOGIN.enabled():
        cli = os.path.join(paths.APP_DIR, "bin", "animated-wallpaper")
        if cli in read_text(LOGIN_ENTRY, errors="ignore"):
            ok("login entry starts the wallpaper (" + LOGIN_ENTRY.replace(paths.HOME, "~") + ")")
        else:
            warn("the login entry starts another copy of the app: turn Startup off and on again in Settings")
    else:
        warn("the wallpaper does not start at login: turn it on in Settings, Startup")

    pid = watcher_service.running_pid()
    if not pid:
        warn("the pause watcher is not running: it starts at login (or: animated-wallpaper watcher start)")
    else:
        started = process_started(pid)
        if since and started and started >= since:
            ok("pause watcher running, started at this log-in")
        elif since and started:
            warn("the pause watcher was started before this log-in (an older session left it running); "
                 "it takes over anyway: animated-wallpaper watcher restart")
        else:
            ok("pause watcher running")

    details = PLAYER.details()
    if not details:
        warn("the wallpaper player is not running (animated-wallpaper player start)")
    else:
        video = details["video"]
        state = {"playing": "playing", "paused": "paused (covered or locked)", "user-paused": "paused by you",
                 "error": "stopped by an error (see logs/player.log)"}.get(details["state"], details["state"])
        (warn if details["state"] == "error" or not os.path.isfile(video) else ok)(
            f"wallpaper player {state}, {len(details['monitors']) or 1} monitor(s), decoding: {details['decoder']}"
            + ("" if os.path.isfile(video) else f"; its video {video} is missing"))

    # the look
    current = DESKTOP.current()
    if current:
        r = subprocess.run(paths.command("theme", "check"), capture_output=True, text=True)
        problems = [line.strip() for line in r.stdout.splitlines() if line.strip().startswith(("ERROR", "WARN"))]
        if problems:
            warn(f"desktop theme '{current}': " + "; ".join(problems[:3])
                 + " (animated-wallpaper theme check shows all)")
        else:
            ok(f"desktop theme '{current}' is complete on screen")
    else:
        ok("no theme of this app is active (Ubuntu's own look, or your own)")

    if "live-colours" in DESKTOP.features:
        if appcolors.shell_passes_it():
            ok("live window colours on")
        elif appcolors.extension_state() != "missing":
            warn("live window colours are set up but GNOME Shell has not loaded them in this session")
        else:
            ok("live window colours not turned on (optional)")
    DESKTOP.doctor(ok, warn)
    if "dock-magnify" in DESKTOP.features and DOCK.enabled():
        ok("dock magnification on")

    if ENVIRONMENT.ready():
        ok("drawing libraries ready (theme builds and icon sets)")
    else:
        warn("the drawing libraries are not set up: animated-wallpaper setup")

    # lock and unlock
    try:
        log = read_text(os.path.join(paths.LOGS, "watcher.log"), errors="ignore")
    except OSError:
        log = ""
    locks, resumed = lock_history(log, since)
    if locks and resumed:
        ok(f"screen lock: the wallpaper paused while locked and played again after unlocking ({resumed} time(s) "
           "in this session)")
    elif locks:
        todo("the screen was locked in this session, but no unlock was seen yet: unlock, wait 5 seconds and "
             "run this again")
    else:
        todo("lock the screen (Super+L), wait 10 seconds, unlock, then run  animated-wallpaper doctor  again")

    print(f"\n{warns} thing(s) to look at." if warns else "\nEverything is in place.")
    return 1 if warns else 0
