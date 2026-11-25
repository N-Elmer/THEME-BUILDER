"""The app's own Python environment for drawing (icon sets, wallpaper renderers).

The drawing libraries (numpy, scipy, skia, moderngl) are not all packaged by Ubuntu, so the app keeps
them in a virtual environment inside its data folder.  It also sees the system packages, which is
where GTK's Python bindings and Pillow come from.
"""

from __future__ import annotations

import os
import subprocess
import sys

from src import paths

REQUIREMENTS = os.path.join(paths.APP_DIR, "requirements.txt")
PROBE = "import numpy, scipy, skia, PIL, gi"


STAMP = os.path.join(paths.VENV, ".ready")       # written once the libraries import; makes ready() free


class RenderEnvironment:
    def ready(self) -> bool:
        return os.path.exists(STAMP) and os.path.exists(paths.VENV_PY)

    def probe(self) -> bool:
        """really import the libraries (about half a second)"""
        try:
            return subprocess.run([paths.VENV_PY, "-c", PROBE], capture_output=True, timeout=60).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def setup(self) -> int:
        """Create the environment and install the libraries (needs the internet, about 150 MB)."""
        os.makedirs(paths.DATA_DIR, exist_ok=True)
        if not os.path.exists(paths.VENV_PY):
            print(f"creating {paths.VENV}", flush=True)
            r = subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", paths.VENV])
            if r.returncode != 0:
                print("could not create the environment (is python3-venv installed?)")
                return 1
        if not self.probe():
            print("installing the drawing libraries", flush=True)
            subprocess.run([paths.VENV_PY, "-m", "pip", "install", "--disable-pip-version-check", "-r", REQUIREMENTS])
        if not self.probe():
            print("the drawing libraries could not be installed")
            return 1
        open(STAMP, "w").close()
        print("drawing environment ready")
        return 0

    def command(self, *args: str) -> list[str]:
        """argv that runs one of the app's commands inside the drawing environment"""
        return [paths.VENV_PY, paths.APP_ENTRY, *args]


ENVIRONMENT = RenderEnvironment()
