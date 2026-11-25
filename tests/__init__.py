"""Unit tests of the core library.  Run:  python3 -m unittest discover -v tests

Every test works in a throwaway data folder (set before the app's modules are imported), so the
tests never touch installed themes, settings or the desktop.
"""

import os
import tempfile

DATA = tempfile.mkdtemp(prefix="animated-wallpaper-tests-")
os.environ["ANIMATED_WALLPAPER_DATA"] = DATA
os.environ["ANIMATED_WALLPAPER_INSTANCE"] = "tests"
os.environ["AWT_CLAUDE_BIN"] = "/bin/true"          # an "installed" AI engine that does nothing


def make_pack(folder, tid="sample", name="Sample", accent="blue"):
    """a complete, valid pack made from the template, with a short generated wallpaper video"""
    import json
    import shutil
    import subprocess
    from src.model.pack import TEMPLATE
    shutil.copytree(TEMPLATE, folder, ignore=shutil.ignore_patterns("__pycache__"))
    manifest = json.load(open(os.path.join(folder, "theme.json")))
    manifest.update(id=tid, name=name, accent=accent)
    del manifest["wallpaper"]["render"]
    json.dump(manifest, open(os.path.join(folder, "theme.json"), "w"))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=0x061513:s=320x200:d=8:r=20",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", os.path.join(folder, "wallpaper.mp4")], check=True)
    return folder
