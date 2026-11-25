"""The animated wallpaper: which themes have one, which is showing, and switching between them."""

from __future__ import annotations

import os

from src.model.desktop import DESKTOP
from src.model.player import PLAYER
from src.model.settings import SETTINGS
from src.model.theme import LIBRARY


class Wallpaper:
    def scenes(self) -> dict[str, str]:
        """{theme id: video file} for every installed theme whose video is in place"""
        return {t.id: t.video for t in LIBRARY.themes().values() if t.video and os.path.exists(t.video)}

    def current(self) -> str | None:
        """id of the theme whose video the player shows"""
        video = PLAYER.current()
        return next((tid for tid, v in self.scenes().items() if v == video), None)

    def next_id(self) -> str | None:
        ids = list(self.scenes())
        if not ids:
            return None
        cur = self.current()
        return ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ids[0]

    def switch(self, theme_id: str, apply_theme: bool | None = None, refresh: bool = False) -> int:
        """Show this theme's wallpaper and, when linked (the default), apply its desktop theme.
        apply_theme: True/False overrides the "link desktop theme to wallpaper" setting."""
        scenes = self.scenes()
        if theme_id not in scenes:
            print("no such wallpaper; choose one of: " + (", ".join(scenes) or "(none installed)"))
            return 1
        theme = LIBRARY.get(theme_id)
        if theme.installing:
            print(f"'{theme.name}' is being installed right now: apply it when the install has finished")
            return 1
        PLAYER.set_video(scenes[theme_id])
        print(f"wallpaper: {theme_id}", flush=True)
        if apply_theme is None:
            apply_theme = bool(SETTINGS.get("link_theme"))
        return DESKTOP.apply(theme, refresh=refresh) if apply_theme else 0


WALLPAPER = Wallpaper()
