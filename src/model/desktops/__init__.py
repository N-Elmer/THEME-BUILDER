"""Desktop backends: one per desktop environment the app can theme.

    gnome   GNOME (the reference: Ubuntu's, and GNOME elsewhere)
    kde     KDE Plasma
    xfce    XFCE

The session's desktop is read from XDG_CURRENT_DESKTOP (set by every display manager); the
environment variable ANIMATED_WALLPAPER_DESKTOP=gnome|kde|xfce overrides it.  Standard library only.
"""

from __future__ import annotations

import importlib
import os

from src.model.desktops.base import Desktop

BACKENDS = {"gnome": ("src.model.desktops.gnome", "GnomeDesktop"),
            "kde": ("src.model.desktops.kde", "KdeDesktop"),
            "xfce": ("src.model.desktops.xfce", "XfceDesktop")}
# what XDG_CURRENT_DESKTOP says (colon-separated, any case) -> backend
NAMES = {"gnome": "gnome", "ubuntu": "gnome", "gnome-classic": "gnome", "pop": "gnome", "zorin": "gnome",
         "kde": "kde", "plasma": "kde", "xfce": "xfce", "x-xfce": "xfce"}


def detect(environ=None) -> str:
    """the backend for this session; GNOME when the desktop is unknown"""
    environ = os.environ if environ is None else environ
    forced = environ.get("ANIMATED_WALLPAPER_DESKTOP", "").lower()
    if forced in BACKENDS:
        return forced
    for part in environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":"):
        if part in NAMES:
            return NAMES[part]
    session = environ.get("DESKTOP_SESSION", "").lower()
    for word, backend in NAMES.items():
        if word in session:
            return backend
    return "gnome"


def backend(name: str | None = None) -> Desktop:
    module, cls = BACKENDS[name or detect()]
    return getattr(importlib.import_module(module), cls)()


DESKTOP = backend()
