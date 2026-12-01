"""decoder: how the player decodes the video.

    animated-wallpaper decoder gpu       on the graphics card that uses the least power (default):
                                         VA-API on Intel or AMD, NVDEC on NVIDIA when there is no other
    animated-wallpaper decoder vaapi     VA-API on an Intel or AMD card
    animated-wallpaper decoder nvidia    NVDEC on an NVIDIA card (wakes it: uses more power on a laptop)
    animated-wallpaper decoder cpu       software decoding
    animated-wallpaper decoder status    what the running player actually uses
    animated-wallpaper decoder restart   restart the player with the current setting

A choice this computer cannot do falls back to the next best (gpu, then cpu).
"""

from __future__ import annotations

import time

from src.model.player import PLAYER

CHOICES = {"gpu": "auto", "auto": "auto", "vaapi": "vaapi", "intel": "vaapi", "amd": "vaapi",
           "nvidia": "nvidia", "cpu": "cpu"}


def main(args: list[str]) -> int:
    cmd = args[0] if args else "status"
    if cmd in CHOICES:
        PLAYER.set_decoder(CHOICES[cmd])
    elif cmd == "restart":
        PLAYER.restart()
    elif cmd != "status":
        print(__doc__)
        return 0 if cmd == "help" else 1
    if cmd != "status":
        time.sleep(4)                    # let the player come up before looking at it
    print(PLAYER.decoder_report())
    return 0
