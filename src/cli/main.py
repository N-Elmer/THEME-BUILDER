"""Command dispatcher: every front-end of the app starts here."""

from __future__ import annotations

import importlib

from src import __version__

USAGE = """Animated Wallpaper {version}

    animated-wallpaper                    open the Settings app
    animated-wallpaper wallpaper ...      switch the animated wallpaper (and its desktop theme)
    animated-wallpaper theme ...          apply, check or restore the desktop theme
    animated-wallpaper pack ...           theme packs: list, new, validate, install, remove
    animated-wallpaper build ...          start or continue an AI theme build
    animated-wallpaper player ...         the wallpaper player: start, stop, pause, status
    animated-wallpaper decoder ...        choose GPU or CPU video decoding
    animated-wallpaper gpu ...            the graphics cards, and which one renders wallpapers
    animated-wallpaper watcher ...        the pause watcher: start, stop, status
    animated-wallpaper setup              install the drawing libraries (once)
    animated-wallpaper migrate            bring over themes and settings from a pre-1.0 install
    animated-wallpaper doctor             check that everything is in place (after a log-in, reboot or lock)
    animated-wallpaper paths              show where the app keeps its things
    animated-wallpaper version            show the app's version (also --version, -V)

Add "help" after a command for its own options.
"""

# command -> (module, function).  Imported only when used: most commands need no GTK.
COMMANDS = {
    "settings": ("src.controller.app", "main"),
    "wallpaper": ("src.cli.wallpaper", "main"),
    "theme": ("src.cli.theme", "main"),
    "pack": ("src.cli.pack", "main"),
    "build": ("src.cli.build", "main"),
    "player": ("src.cli.player", "main"),
    "decoder": ("src.cli.decoder", "main"),
    "gpu": ("src.cli.gpu", "main"),
    "watcher": ("src.cli.watcher", "main"),
    "setup": ("src.cli.setup", "main"),
    "migrate": ("src.cli.migrate", "main"),
    "paths": ("src.cli.setup", "show_paths"),
    "doctor": ("src.cli.doctor", "main"),
    # internal: run by the app itself
    "player-service": ("src.service.player", "main"),
    "watcher-service": ("src.service.watcher", "main"),
    "pack-icons": ("src.render.pack_icons", "main"),
}


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "settings"
    if cmd in ("version", "--version", "-V"):
        print(__version__)
        return 0
    if cmd in ("help", "--help", "-h") or cmd not in COMMANDS:
        print(USAGE.format(version=__version__))
        return 0 if cmd in ("help", "--help", "-h") else 1
    module, func = COMMANDS[cmd]
    return int(getattr(importlib.import_module(module), func)(argv[1:]) or 0)
