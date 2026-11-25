"""theme: the desktop look.

    animated-wallpaper theme <id>               apply an installed theme (see: pack list)
    animated-wallpaper theme default            restore exactly the settings you had before the first switch
    animated-wallpaper theme icons <id>|default switch only the icon set, keep everything else
    animated-wallpaper theme status | current
    animated-wallpaper theme check              compare the desktop with the active theme (ok / WARN / ERROR /
                                                LIVE / REOPEN lines; exit code 1 when the theme has a problem)
    animated-wallpaper theme live-colours [on]  whether app windows switch colours live; "on" sets it up
    animated-wallpaper theme sync-css           make the app colour file match this session (run at login)
"""

from __future__ import annotations

from src.model.desktop import DESKTOP
from src.model.theme import LIBRARY


def main(args: list[str]) -> int:
    cmd = (args[0] if args else "status").lower()
    arg = (args[1] if len(args) > 1 else "").lower()
    theme = LIBRARY.get(cmd)
    if theme:
        return DESKTOP.apply(theme)
    if cmd == "icons":
        return DESKTOP.set_icons(arg)
    if cmd == "default":
        DESKTOP.restore()
    elif cmd == "status":
        DESKTOP.status()
    elif cmd == "check":
        return DESKTOP.check()
    elif cmd == "live-colours":
        return DESKTOP.live_colours(arg or "status")
    elif cmd == "current":
        print(DESKTOP.current() or "default")
    elif cmd == "sync-css":
        DESKTOP.sync_css()
    else:
        print(__doc__ + "\ninstalled themes: " + ", ".join(LIBRARY.themes()))
        return 0 if cmd == "help" else 1
    return 0
