"""Remote control for the wallpaper player (service/player.py): what the Settings app, the command
line and the pause watcher use to start it, switch the video and pause it."""

from __future__ import annotations

import os
import subprocess
import time

from src import paths
from src.files import read_json, read_text, write_json
from src.model import gpu

ACTIVATE = ["gdbus", "call", "--session", "--dest", paths.PLAYER_ID,
            "--object-path", "/" + paths.PLAYER_ID.replace(".", "/"), "--method", "org.gtk.Actions.Activate"]
# auto    the graphics card that uses the least power and can decode (VA-API on Intel or AMD, else NVDEC)
# vaapi   VA-API on an Intel or AMD card          nvidia  NVDEC on an NVIDIA card       cpu  software
DECODERS = ("auto", "vaapi", "nvidia", "cpu")
OLD_NAMES = {"intel": "vaapi", "gpu": "auto"}       # names used before 1.0.6, still accepted


def decoder_name(name: str | None) -> str:
    """a decoder setting in today's terms ("auto" for anything unknown)"""
    name = OLD_NAMES.get(name or "", name or "")
    return name if name in DECODERS else "auto"


def _run(*argv: str, timeout: float = 8) -> str:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _hosted():
    """the desktop, when it plays the video itself (KDE Plasma's wallpaper plug-in); else None"""
    from src.model.desktop import DESKTOP              # the desktops import this module
    return DESKTOP if DESKTOP.player_hosted() else None


class PlayerControl:
    # ---------------------------------------------------------------- what it remembers
    def state(self) -> dict:
        """the file played last, the decoder and your own pause"""
        try:
            d = read_json(paths.PLAYER_STATE)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def remember(self, **changes) -> None:
        d = {**self.state(), **changes}
        os.makedirs(paths.STATE, exist_ok=True)
        write_json(paths.PLAYER_STATE, d)

    # ---------------------------------------------------------------- what it is doing
    def status(self) -> tuple[str, str, int, str] | None:
        """(state, video, pid, decoder), or None when the player is not running.
        state: playing (on at least one monitor) | paused (by the watcher, on every monitor) |
        user-paused | error.  decoder: what it actually decodes with (vaapi, nvidia or cpu)"""
        d = self.details()
        return (d["state"], d["video"], d["pid"], d["decoder"]) if d else None

    def details(self) -> dict | None:
        """everything the running player publishes, or None when it is not running:
        {"state", "video", "pid", "decoder", "covered": set of monitor numbers the watcher paused,
         "monitors": [(x, y, width, height) in device pixels, one per monitor, by number]}"""
        hosted = _hosted()
        if hosted:
            return hosted.hosted_details()
        try:
            lines = read_text(paths.PLAYER_STATUS).split("\n")
            pid = int(lines[2])
            os.kill(pid, 0)
        except (OSError, ValueError, IndexError):
            return None
        out = {"state": lines[0], "video": lines[1], "pid": pid,
               "decoder": decoder_name(lines[3]) if len(lines) > 3 else "vaapi", "covered": set(), "monitors": []}
        for line in lines[4:]:
            words = line.split()
            if words[:1] == ["covered"]:
                out["covered"] = {int(w) for w in words[1:] if w.isdigit()}
            elif words[:1] == ["monitor"] and len(words) == 6 and all(w.lstrip("-").isdigit() for w in words[1:]):
                out["monitors"].append(tuple(int(w) for w in words[2:]))
        return out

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
        hosted = _hosted()
        if hosted:
            hosted.play(video)
            self.remember(video=video)
            return
        self.set_still(video)
        self._spawn("play", video)               # becomes the player, or hands the file to the running one
        self.remember(video=video)               # remembered even if the player could not start

    def start(self) -> None:
        hosted = _hosted()
        if hosted:
            video = self.current()
            if video and os.path.isfile(video) and not self.running():
                hosted.play(video)
            return
        if not self.running():
            self._spawn("start")

    def stop(self) -> None:
        if _hosted():
            return                                   # Plasma's wallpaper stays; pause it instead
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
        """the watcher's pause on every monitor (screen locked, battery idle)"""
        hosted = _hosted()
        if hosted:
            hosted.pause("watch", on)
            return
        _run(*ACTIVATE, "pause" if on else "resume", "[]", "{}")

    def watch_cover(self, covered: set[int]) -> None:
        """the watcher's pause on these monitors only (an opaque window covers them); the rest play"""
        if _hosted():
            return                                   # the plug-in pauses for windows by itself
        _run(*ACTIVATE, "cover", "[<'" + ",".join(str(i) for i in sorted(covered)) + "'>]", "{}")

    def user_pause(self, on: bool) -> None:
        """your own pause: the watcher never undoes it"""
        hosted = _hosted()
        if hosted:
            hosted.pause("user", on)
            return
        _run(*ACTIVATE, "user-pause" if on else "user-resume", "[]", "{}")

    def set_decoder(self, decoder: str) -> None:
        decoder = OLD_NAMES.get(decoder, decoder)
        if decoder not in DECODERS:
            raise ValueError(decoder)
        self.remember(decoder=decoder)
        self.restart()

    def still(self, video: str) -> str | None:
        """a still frame of the video (made once per video version), or None"""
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
            return out
        except (OSError, subprocess.SubprocessError):
            return None

    def set_still(self, video: str) -> None:
        """A still frame of the video becomes the desktop's normal background: it is what GNOME's
        overview shows behind the workspaces and what is on screen before the player has started."""
        image = self.still(video)
        if image:
            from src.model.desktop import DESKTOP          # the desktop imports this module
            DESKTOP.set_still(image)

    def decoder_report(self) -> str:
        """one line: what the running player decodes on, its CPU use, and whether a separate graphics card
        is in use (read from the player process itself: no driver tool is started)"""
        st = self.status()
        if not st:
            return "no player running"
        pid = st[2]
        try:
            fds = {os.readlink(f"/proc/{pid}/fd/{f}") for f in os.listdir(f"/proc/{pid}/fd")}
        except OSError:
            fds = set()
        try:
            maps = read_text(f"/proc/{pid}/maps")
        except OSError:
            maps = ""
        cards = gpu.gpus()
        open_cards = [g for g in cards if g["node"] in fds or g["card"] in fds]
        nvidia_handles = sum(1 for f in fds if f.startswith("/dev/nvidia"))
        if "libnvcuvid" in maps:
            on = "GPU (NVIDIA, NVDEC)"
        elif any(d in maps for d in ("_drv_video.so", "iHD_drv", "i965_drv")) and open_cards:
            va = next((g for g in open_cards if g["vendor"] != "nvidia"), open_cards[0])
            on = f"GPU ({gpu.NAMES.get(va['vendor'], va['vendor'])}, VA-API)"
        else:
            on = "CPU (software)"

        def ticks() -> int:
            f = read_text(f"/proc/{pid}/stat").rsplit(")", 1)[1].split()
            return int(f[11]) + int(f[12])
        try:
            t1 = ticks()
            time.sleep(3)
            cpu = (ticks() - t1) * 100 // (3 * os.sysconf("SC_CLK_TCK"))
        except (OSError, IndexError, ValueError):
            cpu = 0
        separate = [g for g in cards if not g["integrated"]]
        line = f"decoding on: {on} | player CPU: {cpu}% of one core"
        if separate:
            name = gpu.NAMES.get(separate[0]["vendor"], separate[0]["vendor"])
            used = nvidia_handles if separate[0]["vendor"] == "nvidia" else \
                sum(1 for g in separate if g["node"] in fds or g["card"] in fds)
            line += f" | {name} card: " + ("not used" if not used else f"IN USE ({used} handles)")
        return line


PLAYER = PlayerControl()
