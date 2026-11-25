"""wallpaper: switch the animated wallpaper.

    animated-wallpaper wallpaper <id>       show this theme's wallpaper (and its desktop theme, when linked)
    animated-wallpaper wallpaper next       the next one
    animated-wallpaper wallpaper list       the wallpapers, the current one marked *
    add --keep-theme to leave the desktop theme alone
"""

from __future__ import annotations

from src.model.wallpaper import WALLPAPER


def main(args: list[str]) -> int:
    keep = "--keep-theme" in args
    args = [a for a in args if a != "--keep-theme"]
    cmd = args[0] if args else "help"
    if cmd == "list":
        current = WALLPAPER.current()
        for tid in WALLPAPER.scenes():
            print(("* " if tid == current else "  ") + tid)
        return 0
    if cmd == "next":
        cmd = WALLPAPER.next_id() or ""
    if cmd in ("help", "") or cmd not in WALLPAPER.scenes():
        print(__doc__ + "\nwallpapers: " + (", ".join(WALLPAPER.scenes()) or "(none installed)"))
        return 0 if cmd == "help" else 1
    return WALLPAPER.switch(cmd, apply_theme=False if keep else None)
