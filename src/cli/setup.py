"""setup: install the drawing libraries.  paths: show where things are."""

from __future__ import annotations

from src import paths
from src.model.environment import ENVIRONMENT


def main(args: list[str]) -> int:
    if args and args[0] == "status":
        print("ready" if ENVIRONMENT.ready() else "missing")
        return 0
    return ENVIRONMENT.setup()


def show_paths(args: list[str]) -> int:
    for label, value in (("program", paths.APP_DIR), ("data", paths.DATA_DIR), ("themes", paths.PACKS),
                         ("videos", paths.VIDEOS), ("builds", paths.BUILDS), ("logs", paths.LOGS),
                         ("icon sets (GNOME)", paths.ICONS), ("shell themes (GNOME)", paths.SHELL_THEMES)):
        print(f"{label:22s} {value}")
    return 0
