"""The app's own Python environment for drawing (icon sets, wallpaper renderers).

numpy, scipy, Pillow and GTK's bindings come from the distribution (the package depends on them).  The
drawing libraries no distribution packages (skia, moderngl: requirements.txt) go into a virtual
environment in the app's data folder, which also sees the system's packages.

The installer brings those as wheels (APP/wheels, packaging/build_installer.sh) for Python 3.12 to
3.15, so setting up needs no internet; where they do not fit (another Python, a CPU without wheels)
they are downloaded, and built if need be.  numpy and scipy are downloaded too only when the system
has none.

An OS upgrade that brings a new Python (Ubuntu 24.04 to 26.04: 3.12 to 3.14) leaves the environment's
libraries in the old version's folder: it is then stale, not ready, and setup() builds it again.
"""

from __future__ import annotations

import os
import subprocess
import sys

from src import paths

REQUIREMENTS = os.path.join(paths.APP_DIR, "requirements.txt")
SYSTEM_LIBS = "import numpy, scipy"                  # from the distribution; downloaded only when missing
WHEELS = os.path.join(paths.APP_DIR, "wheels")            # bundled by the package
PROBE = "import numpy, scipy, skia, PIL, gi"


STAMP = os.path.join(paths.VENV, ".ready")       # written once the libraries import; makes ready() free


class RenderEnvironment:
    def ready(self) -> bool:
        return os.path.exists(STAMP) and os.path.exists(paths.VENV_PY) and not self.stale()

    def stale(self) -> bool:
        """True when the environment was made for another Python than the system's (an OS upgrade)"""
        try:
            cfg = dict(line.split(" = ", 1) for line in open(os.path.join(paths.VENV, "pyvenv.cfg"))
                       if " = " in line)
        except OSError:
            return False
        made = ".".join(cfg.get("version", cfg.get("version_info", "")).strip().split(".")[:2])
        return bool(made) and made != "%d.%d" % sys.version_info[:2]

    def probe(self) -> bool:
        """really import the libraries (about half a second)"""
        try:
            return subprocess.run([paths.VENV_PY, "-c", PROBE], capture_output=True, timeout=60).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def setup(self) -> int:
        """Create the environment and install the libraries: from the installer's wheels when they fit,
        else from the internet (about 16 MB)."""
        os.makedirs(paths.DATA_DIR, exist_ok=True)
        stale = self.stale()
        if stale or not os.path.exists(paths.VENV_PY):
            print(f"{'making again for this Python' if stale else 'creating'} {paths.VENV}", flush=True)
            r = subprocess.run([sys.executable, "-m", "venv", "--system-site-packages"]
                               + (["--clear"] if stale else []) + [paths.VENV])
            if r.returncode != 0:
                print("could not create the environment (is python3-venv installed?)")
                return 1
        pip = [paths.VENV_PY, "-m", "pip", "install", "--disable-pip-version-check", "-r", REQUIREMENTS]
        if subprocess.run([paths.VENV_PY, "-c", SYSTEM_LIBS], capture_output=True).returncode != 0:
            print("numpy and scipy are not installed on this system: downloading them", flush=True)
            subprocess.run(pip[:-2] + ["numpy", "scipy"])
        if not self.probe() and os.path.isdir(WHEELS):
            print("installing the drawing libraries from the package (no download)", flush=True)
            subprocess.run(pip + ["--no-index", "--find-links", WHEELS])
        if not self.probe():
            print("downloading and installing the drawing libraries (about 16 MB)", flush=True)
            subprocess.run(pip)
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
