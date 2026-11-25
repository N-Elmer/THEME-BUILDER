"""decoder: how the player decodes the video.

    animated-wallpaper decoder gpu       VA-API hardware decoding on the Intel GPU (default, lowest power)
    animated-wallpaper decoder cpu       software decoding
    animated-wallpaper decoder status    what the running player actually uses
    animated-wallpaper decoder restart   restart the player with the current setting
"""

from __future__ import annotations

import time

from src.model.player import PLAYER


def main(args: list[str]) -> int:
    cmd = args[0] if args else "status"
    if cmd in ("gpu", "cpu"):
        PLAYER.set_decoder("intel" if cmd == "gpu" else "cpu")
    elif cmd == "restart":
        PLAYER.restart()
    elif cmd != "status":
        print(__doc__)
        return 0 if cmd == "help" else 1
    if cmd != "status":
        time.sleep(4)                    # let the player come up before looking at it
    print(PLAYER.decoder_report())
    return 0
