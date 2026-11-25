"""Remote control for the wallpaper player (service/player.py): what the Settings app, the command
line and the pause watcher use to start it, switch the video and pause it."""

from __future__ import annotations

import json
import os
import subprocess
import time

from src import paths

ACTIVATE = ["gdbus", "call", "--session", "--dest", paths.PLAYER_ID,
            "--object-path", "/" + paths.PLAYER_ID.replace(".", "/"), "--method", "org.gtk.Actions.Activate"]
DECODERS = ("intel", "nvidia", "cpu")


def _run(*argv: str, timeout: float = 8) -> str:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


class PlayerControl:
    # ---------------------------------------------------------------- what it remembers
    def state(self) -> dict:
        """the file played last, the decoder and your own pause"""
        try:
            d = json.load(open(paths.PLAYER_STATE))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def remember(self, **changes) -> None:
        d = {**self.state(), **changes}
        os.makedirs(paths.STATE, exist_ok=True)
        tmp = paths.PLAYER_STATE + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(d, fh, indent=1)
        os.replace(tmp, paths.PLAYER_STATE)

    # ---------------------------------------------------------------- what it is doing
    def status(self) -> tuple[str, str, int, str] | None:
        """(state, video, pid, decoder), or None when the player is not running.
        state: playing | paused (by the watcher) | user-paused | error"""
        try:
            lines = open(paths.PLAYER_STATUS).read().split("\n")
            pid = int(lines[2])
            os.kill(pid, 0)
            return lines[0], lines[1], pid, lines[3] if len(lines) > 3 else "intel"
        except (OSError, ValueError, IndexError):
            return None

    def running(self) -> bool:
        return self.status() is not None

    def current(self) -> str:
        """the video the player shows, or will show when it starts"""
        return str(self.state().get("video") or "")

    def user_paused(self) -> bool:
        st = self.status()
        return bool(st) and st[0] == "user-paused"

    # ---------------------------------------------------------------- commands
    def _spawn(self, *args: str) -> None:
        os.makedirs(paths.LOGS, exist_ok=True)
        with open(os.path.join(paths.LOGS, "player.log"), "a") as log:
            subprocess.Popen(paths.command("player-service", *args), stdin=subprocess.DEVNULL, stdout=log,
                             stderr=log, start_new_session=True)

    def set_video(self, video: str) -> None:
        self.set_still(video)
        self._spawn("play", video)               # becomes the player, or hands the file to the running one
        self.remember(video=video)               # remembered even if the player could not start

    def start(self) -> None:
        if not self.running():
            self._spawn("start")

    def stop(self) -> None:
        if self.running():
            _run(*paths.command("player-service", "quit"))

    def restart(self) -> None:
        self.stop()
        for _ in range(20):
            if not self.running():
                break
            time.sleep(0.25)
        self.start()

    def watch_pause(self, on: bool) -> None:
        """the watcher's pause (covered desktop, lock, battery idle)"""
        _run(*ACTIVATE, "pause" if on else "resume", "[]", "{}")

    def user_pause(self, on: bool) -> None:
        """your own pause: the watcher never undoes it"""
        _run(*ACTIVATE, "user-pause" if on else "user-resume", "[]", "{}")

    def set_decoder(self, decoder: str) -> None:
        if decoder not in DECODERS:
            raise ValueError(decoder)
        self.remember(decoder=decoder)
        self.restart()

    def set_still(self, video: str) -> None:
        """A still frame of the video becomes the normal GNOME background: it is what the overview
        shows behind the workspaces and what is on screen before the player has started."""
        try:
            os.makedirs(paths.STILLS, exist_ok=True)
            name = os.path.splitext(os.path.basename(video))[0]
            out = os.path.join(paths.STILLS, f"{name}-{int(os.path.getmtime(video))}.jpg")
            if not os.path.exists(out):
                for old in os.listdir(paths.STILLS):
                    if old.startswith(name + "-"):
                        os.remove(os.path.join(paths.STILLS, old))
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", video, "-frames:v", "1", "-q:v", "2",
                                out + ".tmp.jpg"], capture_output=True, timeout=30)
                os.replace(out + ".tmp.jpg", out)
            for key in ("picture-uri", "picture-uri-dark"):
                _run("gsettings", "set", "org.gnome.desktop.background", key, "file://" + out)
            _run("gsettings", "set", "org.gnome.desktop.background", "picture-options", "zoom")
        except (OSError, subprocess.SubprocessError):
            pass

    def decoder_report(self) -> str:
        """one line: what the running player decodes on, its CPU use, and whether the NVIDIA card is used"""
        st = self.status()
        if not st:
            return "no player running"
        pid = st[2]
        intel = ""
        for d in sorted(os.listdir("/sys/class/drm")) if os.path.isdir("/sys/class/drm") else []:
            try:                                 # the Intel render node's number changes between boots
                if d.startswith("renderD") and open(f"/sys/class/drm/{d}/device/vendor").read().strip() == "0x8086":
                    intel = d
            except OSError:
                pass
        try:
            fds = [os.readlink(f"/proc/{pid}/fd/{f}") for f in os.listdir(f"/proc/{pid}/fd")]
        except OSError:
            fds = []
        try:
            maps = open(f"/proc/{pid}/maps").read()
        except OSError:
            maps = ""
        on_gpu = bool(intel) and f"/dev/dri/{intel}" in fds and ("iHD_drv" in maps or "i965_drv" in maps)
        nvidia = sum(1 for f in fds if f.startswith("/dev/nvidia"))

        def ticks() -> int:
            f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
            return int(f[11]) + int(f[12])
        try:
            t1 = ticks()
            time.sleep(3)
            cpu = (ticks() - t1) * 100 // (3 * os.sysconf("SC_CLK_TCK"))
        except (OSError, IndexError, ValueError):
            cpu = 0
        return (f"decoding on: {'GPU (Intel, VA-API)' if on_gpu else 'CPU (software)'} | player CPU: {cpu}% of one core"
                f" | NVIDIA card: {'not used' if not nvidia else f'IN USE ({nvidia} handles)'}")


PLAYER = PlayerControl()
