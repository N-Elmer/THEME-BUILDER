"""The app's settings: one small JSON file in the data folder."""

from __future__ import annotations

import json
import os

from src.files import read_json
from src import paths

DEFAULTS = {"link_theme": True,       # switching the wallpaper also applies its desktop theme
            "auto_icons": True,       # apps installed later get icons from every theme (service/watcher.py)
            "keep_extensions": True}  # GNOME: extensions switched back on at log-in (model/appcolors.py)


class Settings:
    def load(self) -> dict:
        try:
            stored = read_json(paths.SETTINGS)
        except (OSError, ValueError):
            stored = {}
        return {**DEFAULTS, **(stored if isinstance(stored, dict) else {})}

    def get(self, key: str):
        return self.load().get(key)

    def save(self, **changes) -> dict:
        values = {**self.load(), **changes}
        os.makedirs(paths.DATA_DIR, exist_ok=True)
        tmp = paths.SETTINGS + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(values, fh, indent=1)
        os.replace(tmp, paths.SETTINGS)
        return values


SETTINGS = Settings()
