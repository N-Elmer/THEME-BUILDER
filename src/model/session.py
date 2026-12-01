"""The parts of your login session the app manages besides the theme itself: its login entry and
the dock magnification extension."""

from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess

from src.files import read_bytes, read_text
from src import paths

LOGIN_ENTRY = os.path.join(paths.AUTOSTART, "animated-wallpaper.desktop")
DOCK_EXTENSION = "dock-magnify@animated-wallpaper"


class LoginEntry:
    """Starts the pause watcher at login; the watcher starts the wallpaper player."""

    def text(self) -> str:
        cli = os.path.join(paths.APP_DIR, "bin", "animated-wallpaper")
        return ("[Desktop Entry]\nType=Application\nName=Animated Wallpaper\n"
                "Comment=Starts the animated wallpaper and pauses it only behind opaque windows\n"
                f"Exec=sh -c \"sleep 8 && exec '{cli}' watcher start\"\n"
                "X-GNOME-Autostart-enabled=true\nNoDisplay=true\n")

    def enabled(self) -> bool:
        try:
            text = read_text(LOGIN_ENTRY, errors="ignore")
        except OSError:
            return False
        return not re.search(r"(?m)^(X-GNOME-Autostart-enabled=false|Hidden=true)", text)

    def set(self, on: bool) -> None:
        if on:                                   # rewritten each time, so it always names this install
            os.makedirs(paths.AUTOSTART, exist_ok=True)
            with open(LOGIN_ENTRY, "w") as fh:
                fh.write(self.text())
        elif os.path.exists(LOGIN_ENTRY):
            os.remove(LOGIN_ENTRY)


class DockMagnify:
    """The dock-magnify GNOME Shell extension (assets/shell-extensions)."""

    def enabled(self) -> bool:
        out = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"],
                             capture_output=True, text=True).stdout
        return DOCK_EXTENSION in out

    SRC = os.path.join(paths.SHELL_EXTENSIONS, DOCK_EXTENSION)
    DST = os.path.join(paths.EXTENSIONS, DOCK_EXTENSION)

    def sync(self) -> bool:
        """Bring an installed copy up to the app's version (after an update of the app).  GNOME Shell
        loads the new code at its next start.  Returns True when something was replaced."""
        if not os.path.isdir(self.DST):
            return False
        changed = False
        for f in os.listdir(self.SRC):
            src, dst = os.path.join(self.SRC, f), os.path.join(self.DST, f)
            if not os.path.exists(dst) or read_bytes(src) != read_bytes(dst):
                shutil.copyfile(src, dst)
                changed = True
        return changed

    def set(self, on: bool) -> str:
        """Returns a note for the user when the shell has to be restarted before it shows."""
        if on:
            os.makedirs(self.DST, exist_ok=True)
            self.sync()
        done = subprocess.run(["gnome-extensions", "enable" if on else "disable", DOCK_EXTENSION],
                              capture_output=True).returncode == 0
        if done:
            return ""
        # the shell does not know the extension yet: set the list, it is picked up at the next shell start
        out = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"],
                             capture_output=True, text=True).stdout.strip()
        try:
            current = list(ast.literal_eval(out.replace("@as ", "")))
        except (ValueError, SyntaxError):
            current = []
        wanted = [x for x in current if x != DOCK_EXTENSION] + ([DOCK_EXTENSION] if on else [])
        subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(wanted)], capture_output=True)
        return "Saved. Restart GNOME Shell (Alt+F2, r) if the dock does not change" if on else ""


LOGIN = LoginEntry()
DOCK = DockMagnify()
