"""Unit tests of the core library.  Run:  python3 -m unittest discover -v tests

Every test works in a throwaway data folder (set before the app's modules are imported), so the
tests never touch installed themes, settings or the desktop.
"""

import os
import tempfile

from src.files import read_json, write_json

DATA = tempfile.mkdtemp(prefix="animated-wallpaper-tests-")
os.environ["ANIMATED_WALLPAPER_DATA"] = DATA
os.environ["ANIMATED_WALLPAPER_INSTANCE"] = "tests"
os.environ["AWT_CLAUDE_BIN"] = "/bin/true"          # an "installed" AI engine that does nothing


def sample_pack():
    """the one sample pack every test module shares (made once)"""
    folder = os.path.join(DATA, "sample-pack")
    return folder if os.path.exists(os.path.join(folder, "wallpaper.mp4")) else make_pack(folder)


def make_pack(folder, tid="sample", name="Sample", accent="blue"):
    """a complete, valid pack made from the template, with a short generated wallpaper video"""
    import shutil
    import subprocess
    from src.model.pack import TEMPLATE
    shutil.copytree(TEMPLATE, folder, ignore=shutil.ignore_patterns("__pycache__"))
    manifest = read_json(os.path.join(folder, "theme.json"))
    manifest.update(id=tid, name=name, accent=accent)
    del manifest["wallpaper"]["render"]
    write_json(os.path.join(folder, "theme.json"), manifest)
    # x264 where ffmpeg has it; Fedora's ffmpeg-free has only OpenH264 (Cisco's library)
    for encoder in ("libx264", "libopenh264"):
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            "color=c=0x061513:s=320x200:d=8:r=20", "-c:v", encoder, "-pix_fmt", "yuv420p",
                            os.path.join(folder, "wallpaper.mp4")])
        if r.returncode == 0:
            return folder
    import unittest
    raise unittest.SkipTest("ffmpeg here cannot encode H.264 (neither libx264 nor libopenh264): the tests that "
                            "need a sample theme pack are skipped")
