"""Themes: what one is, and the library of the ones that are installed.

A theme is always a pack folder with a theme.json (see assets/builder/THEME_SPEC.default.md).
The app ships no themes: every theme is one the user built or installed.

Standard library only: this module is imported by every front-end.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from src.files import read_json, read_text
from src import paths

SCHEMA = 1

# The ten accents Ubuntu's libadwaita knows.  A theme owns exactly one: libadwaita reloads its
# per-accent colour file whenever the accent changes, which is how app windows recolour live.
# value: (accent background, accent text colour on dark, link colour on dark) as shipped by Ubuntu
ACCENTS = {
    "bark": ("#787859", "#9a9a77", "#acac8f"), "blue": ("#0073E5", "#369bff", "#5fafff"),
    "default": ("#E95420", "#ed754b", "#f19271"), "magenta": ("#B34CB3", "#c87ec8", "#d396d3"),
    "olive": ("#4B8501", "#60aa01", "#6cbf01"), "prussiangreen": ("#308280", "#3ea7a4", "#47bbb8"),
    "purple": ("#7764D8", "#9b8de2", "#ada2e8"), "red": ("#DA3450", "#e67588", "#eb91a0"),
    "sage": ("#657B69", "#889d8c", "#9eafa1"), "viridian": ("#03875B", "#04ad75", "#04c283"),
}

GTK4_NAMES = [
    "accent_color", "accent_bg_color", "accent_fg_color", "window_bg_color", "window_fg_color",
    "view_bg_color", "view_fg_color", "headerbar_bg_color", "headerbar_fg_color", "headerbar_border_color",
    "headerbar_backdrop_color", "headerbar_shade_color", "sidebar_bg_color", "sidebar_fg_color",
    "sidebar_backdrop_color", "sidebar_shade_color", "secondary_sidebar_bg_color", "secondary_sidebar_fg_color",
    "card_bg_color", "card_fg_color", "card_shade_color", "dialog_bg_color", "dialog_fg_color",
    "popover_bg_color", "popover_fg_color", "popover_shade_color", "thumbnail_bg_color", "thumbnail_fg_color",
    "shade_color",
]
TERMINAL_KEYS = ["background", "foreground", "palette", "cursor_background", "cursor_foreground",
                 "highlight_background", "highlight_foreground"]
DOCK_KEYS = ["background", "opacity", "indicator", "indicator_border"]
RESERVED_IDS = {"default", "status", "icons", "list", "next", "current", "check"}    # command words
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,22}[a-z0-9]$")


def gtk_theme(accent: str, scheme: str = "dark") -> str:
    """the Yaru GTK theme name that selects this accent, e.g. Yaru-purple-dark (orange is plain Yaru)"""
    return "Yaru" + ("" if accent == "default" else "-" + accent) + ("-dark" if scheme == "dark" else "")


# icon themes the app's icon sets build on, best first: Ubuntu's Yaru, then the theme each desktop ships
# (GNOME: Adwaita, KDE: Breeze, XFCE on Debian: Adwaita, elementary: elementary), then hicolor
BASE_ICONS = ["Yaru", "Adwaita", "breeze", "breeze-dark", "elementary-xfce", "Papirus", "hicolor"]
ICON_DIRS = [os.path.expanduser("~/.local/share/icons"), os.path.expanduser("~/.icons"), "/usr/local/share/icons",
             "/usr/share/icons"]


def icon_theme_exists(name: str) -> bool:
    return any(os.path.isfile(os.path.join(d, name, "index.theme")) for d in ICON_DIRS)


def icon_inherits(accent: str, scheme: str = "dark") -> list[str]:
    """the icon themes a theme's icon set falls back on, for icons it does not draw (toolbar and
    symbolic icons): the Yaru variant of its accent where Yaru exists, else the desktop's own theme"""
    yaru = gtk_theme(accent, scheme)
    wanted = [yaru, "Yaru-dark" if scheme == "dark" else "Yaru"] + BASE_ICONS
    found = [n for n in dict.fromkeys(wanted) if n == "hicolor" or icon_theme_exists(n)]
    return found or ["hicolor"]


def source_icon_theme() -> str:
    """the icon theme the app's icons are drawn from (its artwork is recoloured into each theme)"""
    return next((n for n in ["Yaru-blue"] + BASE_ICONS if icon_theme_exists(n)), "hicolor")


def desktop_name(theme_id: str) -> str:
    """the name of a theme's GNOME Shell theme and icon set"""
    return "AWT-" + theme_id


@dataclass
class Theme:
    """One theme pack, read from its folder."""

    id: str
    name: str
    description: str
    scheme: str
    accent: str
    pack_dir: str
    gtk3_css: str
    video: str | None
    gtk4_colors: dict = field(default_factory=dict)
    dock: dict = field(default_factory=dict)
    terminal: dict = field(default_factory=dict)
    manifest: dict = field(default_factory=dict)

    @classmethod
    def load(cls, pack_dir: str) -> "Theme":
        """Read a pack folder.  Raises ValueError on a manifest that cannot be read; the full
        checks live in model/validation.py."""
        path = os.path.join(pack_dir, "theme.json")
        try:
            m = read_json(path)
        except (OSError, ValueError) as e:
            raise ValueError(f"cannot read {path}: {e}")
        if not isinstance(m, dict):
            raise ValueError(f"{path} is not a JSON object")
        tid = str(m.get("id", ""))
        has_video = bool((m.get("wallpaper") or {}).get("video"))
        return cls(
            id=tid, name=str(m.get("name", tid)), description=str(m.get("description", "")),
            scheme=m.get("scheme", "dark"), accent=m.get("accent", ""), pack_dir=os.path.abspath(pack_dir),
            gtk3_css=os.path.join(pack_dir, m.get("gtk3_css", "gtk/gtk3.css")),
            video=os.path.join(paths.VIDEOS, tid + ".mp4") if has_video else None,
            gtk4_colors=dict(m.get("gtk4_colors") or {}), dock=dict(m.get("dock") or {}),
            terminal=dict(m.get("terminal") or {}), manifest=m)

    @property
    def shell(self) -> str:
        return desktop_name(self.id)

    @property
    def icons(self) -> str:
        return desktop_name(self.id)

    @property
    def gtk_theme(self) -> str:
        return gtk_theme(self.accent, self.scheme)

    @property
    def installing(self) -> bool:
        """True while an install is replacing this theme's files (the lock names a live process)"""
        return installing(self.id)

    def public(self) -> dict:
        """the JSON shape the Settings app consumes"""
        c = self.gtk4_colors
        return {"id": self.id, "name": self.name, "description": self.description,
                "video": self.video, "accent": self.accent, "shell": self.shell, "icons": self.icons,
                "colors": {"accent": c.get("accent_color", ""), "bg": c.get("window_bg_color", ""),
                           "fg": c.get("window_fg_color", "")},
                # every window colour, for an app that wants to paint itself in the theme directly
                "gtk4": dict({n: c[n] for n in GTK4_NAMES if n in c}, line=c.get("line", c.get("accent_color", ""))),
                "gtk_theme": self.gtk_theme}


def installing(theme_id: str) -> bool:
    try:
        pid = int(read_text(paths.install_lock(theme_id)).strip())
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


class ThemeLibrary:
    """The installed themes."""

    def themes(self) -> dict[str, Theme]:
        """every usable theme as {id: Theme}"""
        found: dict[str, Theme] = {}
        if os.path.isdir(paths.PACKS):
            for d in sorted(os.listdir(paths.PACKS)):
                p = os.path.join(paths.PACKS, d)
                if d.startswith(".") or not os.path.exists(os.path.join(p, "theme.json")):
                    continue
                try:
                    t = Theme.load(p)
                except ValueError:
                    continue
                if t.id == d and t.accent in ACCENTS:
                    found[t.id] = t
        return found

    def get(self, theme_id: str) -> Theme | None:
        return self.themes().get(theme_id)

    def accent_owners(self, exclude: str | None = None) -> dict[str, str]:
        """{accent: theme id} for every installed theme"""
        return {t.accent: t.id for t in self.themes().values() if t.id != exclude}

    def taken_ids(self) -> set[str]:
        """ids a new theme may not use"""
        return set(self.themes()) | RESERVED_IDS



LIBRARY = ThemeLibrary()
