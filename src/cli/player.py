"""player: the wallpaper player.

    animated-wallpaper player status          running|stopped and playing|paused|paused-by-you
    animated-wallpaper player current         the video file being shown
    animated-wallpaper player set <video>     show this video
    animated-wallpaper player start | stop | restart
    animated-wallpaper player pause | resume  your own pause (the watcher never undoes it)
"""

from __future__ import annotations

import os

from src.model.player import PLAYER


def main(args: list[str]) -> int:
    cmd = args[0] if args else "status"
    if cmd == "status":
        st = PLAYER.status()
        print("stopped -" if not st else "running " + {"user-paused": "paused-by-you"}.get(st[0], st[0]))
    elif cmd == "current":
        print(PLAYER.current())
    elif cmd == "set" and len(args) == 2:
        if not os.path.isfile(args[1]):
            print(f"no such file: {args[1]}")
            return 1
        PLAYER.set_video(os.path.abspath(args[1]))
    elif cmd in ("start", "stop", "restart"):
        getattr(PLAYER, cmd)()
    elif cmd in ("pause", "resume"):
        PLAYER.user_pause(cmd == "pause")
    else:
        print(__doc__)
        return 0 if cmd == "help" else 1
    return 0
