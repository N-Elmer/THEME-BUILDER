"""gpu: the graphics cards, and which one a wallpaper renderer should use.

    animated-wallpaper gpu                       the cards of this computer
    animated-wallpaper gpu render-device [auto|fast|battery]
                                                 the EGL device index for moderngl (GL_DEVICE):
                                                 auto = the separate card on mains power, the
                                                 integrated one on battery
    animated-wallpaper gpu render-env [auto|fast|battery]
                                                 GL_DEVICE, W, H (and WIDTH, HEIGHT) as shell lines for
                                                 a render at this screen's size:  eval "$(...)"
"""

from __future__ import annotations

from src.model import gpu
from src.model.screens import largest_screen


def main(args: list[str]) -> int:
    cmd = args[0] if args else "list"
    prefer = args[1] if len(args) > 1 else "auto"
    if cmd == "list":
        cards = gpu.gpus()
        if not cards:
            print("no graphics card found")
        index: dict[str, int] = {}
        for i, p in enumerate(gpu.egl_devices()):
            if p:
                index.setdefault(p, i)             # a card's first entry (a later one may be another driver's)
        for g in cards:
            egl = index.get(g["node"], index.get(g["card"]))
            print(f"{g['node']:20s} {gpu.describe(g):22s}" + (f" EGL device {egl}" if egl is not None else "")
                  + ("  (drives the screen at boot)" if g["boot"] else ""))
        print("on battery" if gpu.on_battery() else "on mains power")
    elif cmd in ("render-device", "render-env") and prefer in ("auto", "fast", "battery"):
        index, card = gpu.render_device(prefer)
        if cmd == "render-device":
            print(index)
        else:
            w, h = largest_screen()
            print(f"export GL_DEVICE={index} W={w} H={h} WIDTH={w} HEIGHT={h}"
                  + (f"   # {gpu.describe(card)}" if card else ""))
    else:
        print(__doc__)
        return 0 if cmd == "help" else 1
    return 0
