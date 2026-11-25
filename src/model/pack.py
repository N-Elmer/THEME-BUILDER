"""Theme packs: validate one, install it, scaffold a new one, remove an installed theme.

Installing builds everything in staging folders and swaps it into place at the end, so the desktop
(and an Apply pressed too early) only ever sees the previous complete version or the new complete one.
Progress is printed line by line; the Settings app shows the same text.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess

from src import paths
from src.model import appcolors as A
from src.model.build import Build
from src.model.desktop import DESKTOP
from src.model.environment import ENVIRONMENT
from src.model.theme import ACCENTS, ID_RE, LIBRARY, Theme, installing
from src.model.validation import Report, validate
from src.model.wallpaper import WALLPAPER

TEMPLATE = os.path.join(paths.BUILDER_ASSETS, "template")


def _swap_dir(new, dst):
    """put the finished folder `new` in place of `dst`; nobody ever sees a half-written one"""
    old = None
    if os.path.lexists(dst):
        old = f"{dst}.old-{os.getpid()}"
        os.rename(dst, old)
    os.rename(new, dst)
    if old:
        shutil.rmtree(old, ignore_errors=True)


def _build_shell(rec, pack, m, out):
    """write the GNOME Shell theme folder for this pack into `out` (a staging folder)"""
    d = os.path.join(out, "gnome-shell")
    os.makedirs(d)
    css_path = os.path.join(pack, m["shell"]["css"])
    yaru = rec.gtk_theme
    base = f"/usr/share/gnome-shell/theme/{yaru}/gnome-shell.css"
    if not os.path.exists(base):
        base = "/usr/share/gnome-shell/theme/Yaru-dark/gnome-shell.css"
    with open(os.path.join(d, "gnome-shell.css"), "w") as fh:
        fh.write(f'@import url("file://{base}");\n\n' + open(css_path).read())
    for f in os.listdir(os.path.dirname(css_path)):
        if f.lower().endswith((".png", ".svg", ".jpg")):
            shutil.copyfile(os.path.join(os.path.dirname(css_path), f), os.path.join(d, f))


def same_file(a, b):
    try:
        return open(a, "rb").read() == open(b, "rb").read()
    except OSError:
        return False


class Pack:
    """A theme pack folder (in a build, or anywhere else)."""

    def __init__(self, folder: str) -> None:
        self.dir = os.path.abspath(folder)

    def validate(self, deep: bool = True) -> tuple[Report, dict | None]:
        build = Build.for_pack(self.dir)
        if build:
            build.apply_name()             # a build renamed in the Settings app: its pack follows
        return validate(self.dir, deep=deep)

    def icons_preview(self, out: str) -> int:
        """contact sheet of the pack's icon set"""
        return subprocess.run(ENVIRONMENT.command("pack-icons", "preview", self.dir, os.path.abspath(out))).returncode

    def install(self) -> int:
        pack = self.dir
        print(f"validating {pack}", flush=True)
        rep, m = self.validate()
        rep.show()
        if rep.errors:
            return 1
        if not ENVIRONMENT.ready():
            print("the drawing libraries are not installed yet: run  animated-wallpaper setup")
            return 1
        tid = m["id"]
        if installing(tid):
            print(f"'{tid}' is already being installed: wait for that to finish")
            return 1
        tag = f".new-{os.getpid()}"
        dst = os.path.join(paths.PACKS, tid)
        stage = os.path.join(paths.PACKS, f".{tid}{tag}")
        lock = paths.install_lock(tid)
        staged = [stage]
        paths.ensure_data_dirs()
        with open(lock, "w") as fh:
            fh.write(str(os.getpid()))
        try:
            shutil.copytree(pack, stage, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"))
            rec = Theme.load(stage)
            themes_dir, icons_dir = paths.SHELL_THEMES, paths.ICONS
            os.makedirs(themes_dir, exist_ok=True)
            os.makedirs(icons_dir, exist_ok=True)

            print("building the shell theme", flush=True)
            shell_stage = os.path.join(themes_dir, f".{rec.shell}{tag}")
            staged.append(shell_stage)
            _build_shell(rec, stage, m, shell_stage)

            print("building the icon set (about half a minute)", flush=True)
            icon_stage_name = f".{rec.icons}{tag}"
            staged.append(os.path.join(icons_dir, icon_stage_name))
            yaru = rec.gtk_theme
            inherits = ",".join(dict.fromkeys([yaru, "Yaru-dark" if rec.scheme == "dark" else "Yaru", "Yaru", "hicolor"]))
            r = subprocess.run(["nice", "-n", "10"] + ENVIRONMENT.command("pack-icons", "build", stage, rec.icons,
                                                                           inherits, icon_stage_name))
            if r.returncode != 0 or not os.path.exists(os.path.join(icons_dir, icon_stage_name, "index.theme")):
                print("icon build failed; nothing was changed")
                return 1

            print("putting the new version in place", flush=True)
            tmp = rec.video + ".installing"
            shutil.copyfile(os.path.join(stage, m["wallpaper"]["video"]), tmp)
            _swap_dir(os.path.join(icons_dir, icon_stage_name), os.path.join(icons_dir, rec.icons))
            _swap_dir(shell_stage, os.path.join(themes_dir, rec.shell))
            os.replace(tmp, rec.video)
            _swap_dir(stage, dst)                 # last: only now does the theme appear in the lists
        finally:
            for d in staged:
                shutil.rmtree(d, ignore_errors=True)
            try:
                os.remove(lock)
            except OSError:
                pass
        rec = Theme.load(dst)
        live = A.sync_overlays()
        print(f"app colours: {len(live)} accent file(s) written")
        if DESKTOP.current() == tid:
            # the theme on screen was replaced: apply the new version (new video, shell css, icons)
            print("this theme is active: applying the new version", flush=True)
            WALLPAPER.switch(tid, refresh=True)
            print(f"\ninstalled and applied '{rec.name}'.")
        else:
            print(f"\ninstalled '{rec.name}'. Switch to it with:  animated-wallpaper wallpaper {tid}")
        return 0

    @staticmethod
    def new(folder: str, tid: str, name: str, accent: str | None = None) -> int:
        """scaffold a pack from the template (assets/builder/template): a working plain theme to redesign"""
        dst = os.path.abspath(folder)
        free = sorted(set(ACCENTS) - set(LIBRARY.accent_owners(exclude=tid)))
        accent = accent or (free[0] if free else "blue")
        if not tid or not name or not ID_RE.match(tid) or tid in LIBRARY.taken_ids() - set(LIBRARY.themes()):
            print("need an id (a-z, 0-9, '-'; 2-24 chars; not a reserved word) and a name")
            return 1
        if accent not in ACCENTS:
            print("unknown accent; choose one of: " + ", ".join(sorted(ACCENTS)))
            return 1
        if os.path.exists(dst) and os.listdir(dst):
            print(f"{dst} already exists and is not empty")
            return 1
        shutil.copytree(TEMPLATE, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        manifest = json.load(open(os.path.join(dst, "theme.json")))
        manifest.update(id=tid, name=name, accent=accent)
        with open(os.path.join(dst, "theme.json"), "w") as fh:
            json.dump(manifest, fh, indent=2)
        print(f"scaffolded {dst}  (id {tid}, accent {accent})\n"
              "Every colour in it is the template's plain teal glass: replace them all, add wallpaper.mp4 and\n"
              f"render/render.py, then  animated-wallpaper pack validate {folder}")
        return 0

    @staticmethod
    def remove(tid: str) -> int:
        """uninstall a theme (never the active one)"""
        rec = LIBRARY.get(tid)
        if not rec:
            print("usage: animated-wallpaper pack remove <id of an installed theme>")
            return 1
        if DESKTOP.current() == tid:
            print(f"'{tid}' is the active theme: switch to another one first")
            return 1
        if rec.installing:
            print(f"'{tid}' is being installed right now: wait for that to finish")
            return 1
        shutil.rmtree(os.path.join(paths.PACKS, tid), ignore_errors=True)
        shutil.rmtree(os.path.join(paths.SHELL_THEMES, rec.shell), ignore_errors=True)
        shutil.rmtree(os.path.join(paths.ICONS, rec.icons), ignore_errors=True)
        if rec.video and os.path.exists(rec.video):
            os.remove(rec.video)
        if os.path.isdir(paths.STILLS):                # the wallpaper's still frame (model/player.py)
            for still in os.listdir(paths.STILLS):
                if still.rsplit("-", 1)[0] == tid:
                    os.remove(os.path.join(paths.STILLS, still))
        A.sync_overlays()
        print(f"removed '{tid}'")
        return 0
