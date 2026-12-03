"""Theme packs: validate one, install it, scaffold a new one, remove an installed theme.

Installing builds everything in staging folders and swaps it into place at the end, so the desktop
(and an Apply pressed too early) only ever sees the previous complete version or the new complete one.
Progress is printed line by line; the Settings app shows the same text.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess

from src.files import read_json, read_text, write_json
from src import paths
from src.model import appcolors as A
from src.model.build import Build
from src.model.desktop import DESKTOP
from src.model.environment import ENVIRONMENT
from src.model.theme import ACCENTS, ID_RE, LIBRARY, Theme, icon_inherits, installing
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


SHELL_RESOURCE = "/usr/share/gnome-shell/gnome-shell-theme.gresource"


def shell_base(rec, folder: str) -> str | None:
    """The stylesheet a pack's shell CSS builds on (a user theme replaces GNOME's own, so it must import
    a complete one): Ubuntu's Yaru shell theme for the accent where it exists; elsewhere GNOME's own
    default theme, copied out of its resource file into `folder` (its pictures stay resource:// URLs,
    which the shell resolves).  Returns the path to import, or None."""
    for name in (rec.gtk_theme, "Yaru-dark" if rec.scheme == "dark" else "Yaru"):
        path = f"/usr/share/gnome-shell/theme/{name}/gnome-shell.css"
        if os.path.exists(path):
            return path
    variants = ["gnome-shell-dark.css", "gnome-shell.css"] if rec.scheme == "dark" else \
        ["gnome-shell-light.css", "gnome-shell.css"]
    for variant in variants:
        r = subprocess.run(["gresource", "extract", SHELL_RESOURCE, f"/org/gnome/shell/theme/{variant}"],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            path = os.path.join(folder, "gnome-shell-base.css")
            with open(path, "w") as fh:
                fh.write(r.stdout)
            return path
    return None


def _build_shell(rec, pack, m, out):
    """write the GNOME Shell theme folder for this pack into `out` (a staging folder)"""
    d = os.path.join(out, "gnome-shell")
    os.makedirs(d)
    css_path = os.path.join(pack, m["shell"]["css"])
    base = shell_base(rec, d)
    # the base is imported from its final place (the staging folder is renamed into place)
    if base and base.startswith(d):
        base = os.path.join(paths.SHELL_THEMES, rec.shell, "gnome-shell", os.path.basename(base))
    with open(os.path.join(d, "gnome-shell.css"), "w") as fh:
        fh.write((f'@import url("file://{base}");\n\n' if base else "") + read_text(css_path))
    for f in os.listdir(os.path.dirname(css_path)):
        if f.lower().endswith((".png", ".svg", ".jpg")):
            shutil.copyfile(os.path.join(os.path.dirname(css_path), f), os.path.join(d, f))


class Pack:
    """A theme pack folder (in a build, or anywhere else)."""

    def __init__(self, folder: str) -> None:
        self.dir = os.path.abspath(folder)

    def validate(self, deep: bool = True) -> tuple[Report, dict | None]:
        build = Build.for_pack(self.dir)
        if build:
            build.apply_name()             # a build renamed in the Settings app: its pack follows
        return validate(self.dir, deep=deep)

    def render(self, size: tuple[int, int] | None = None, prefer: str = "auto", fps: int = 20) -> int:
        """Render the pack's wallpaper again with its own renderer (wallpaper.render), at this computer's
        largest monitor or the given size, on the graphics card gpu.render_device(prefer) picks.  The
        new video replaces the pack's only once it is complete; install the pack again to use it."""
        from src.model import gpu, screens
        try:
            m = read_json(os.path.join(self.dir, "theme.json"))
        except (OSError, ValueError) as e:
            print(f"cannot read theme.json: {e}")
            return 1
        renderer = (m.get("wallpaper") or {}).get("render")
        video = (m.get("wallpaper") or {}).get("video") or "wallpaper.mp4"
        if not renderer or not os.path.isfile(os.path.join(self.dir, renderer)):
            print("this pack has no renderer (wallpaper.render), so its wallpaper cannot be made again")
            return 1
        if not ENVIRONMENT.ready():
            print("the drawing libraries are not installed yet: run  animated-wallpaper setup")
            return 1
        w, h = size or screens.largest_screen()
        index, card = gpu.render_device(prefer)
        script = os.path.join(self.dir, renderer)
        out = os.path.join(self.dir, f".{os.path.basename(video)}.rendering.mp4")
        env = dict(os.environ, GL_DEVICE=str(index), W=str(w), H=str(h), WIDTH=str(w), HEIGHT=str(h), FPS=str(fps))
        print(f"rendering {w}x{h} at {fps} fps on {gpu.describe(card) if card else 'the default device'} "
              f"(EGL device {index}); this takes a few minutes", flush=True)
        try:
            r = subprocess.run(["nice", "-n", "10", paths.VENV_PY, script, "video", out], cwd=os.path.dirname(script),
                               env=env)
            if r.returncode != 0 or not os.path.isfile(out):
                print("the renderer failed; the pack's video was not changed")
                return 1
            os.replace(out, os.path.join(self.dir, video))
        finally:
            if os.path.exists(out):
                os.remove(out)
        print(f"rendered {video}. Check it with  animated-wallpaper pack validate {self.dir}  and install it with  "
              f"animated-wallpaper pack install {self.dir}")
        return 0

    def icons_preview(self, out: str) -> int:
        """contact sheet of the pack's icon set"""
        return subprocess.run(ENVIRONMENT.command("pack-icons", "preview", self.dir, os.path.abspath(out))).returncode

    @staticmethod
    def update_icons() -> int:
        """Draw the icons of apps installed since each theme's icon set was built (the pause watcher runs
        this when the list of apps changes).  Only missing pictures are drawn; the set on screen is
        reloaded when it got new ones.  Returns the number of new icons.  An environment left stale by
        an OS upgrade is built again first, so the watcher's run after login heals it."""
        if ENVIRONMENT.stale():
            ENVIRONMENT.setup()
        if not ENVIRONMENT.ready():
            print("the drawing libraries are not installed yet: run  animated-wallpaper setup")
            return 0
        themes = [t for t in LIBRARY.themes().values()
                  if not t.installing and os.path.exists(os.path.join(paths.ICONS, t.icons, "index.theme"))]
        if not themes:
            return 0
        pairs = [x for t in themes for x in (t.pack_dir, t.icons)]
        r = subprocess.run(["nice", "-n", "10"] + ENVIRONMENT.command("pack-icons", "update", *pairs),
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout + r.stderr)
        new = {name: int(n) for name, n in re.findall(r"(?m)^(\S+): new app icons: (\d+)$", r.stdout)}
        for t in themes:
            if new.get(t.icons):
                print(f"{t.name}: {new[t.icons]} new app icon(s)")
        in_use = DESKTOP.icons_in_use()
        rec = LIBRARY.get(in_use) if in_use else None
        if rec and new.get(rec.icons):
            DESKTOP.set_icons(in_use, refresh=True)       # show them; also points new snaps at their icons
        n = sum(new.values())
        print(f"Icons: {n} new app icon{'s' if n != 1 else ''} drawn" if n else "Icons: every app already has its icon")
        return n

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
        staged = [stage]               # folders to remove at the end, whatever happens
        leftovers: list[str] = []      # files likewise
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
            inherits = ",".join(icon_inherits(rec.accent, rec.scheme))
            r = subprocess.run(["nice", "-n", "10"] + ENVIRONMENT.command("pack-icons", "build", stage, rec.icons,
                                                                           inherits, icon_stage_name))
            if r.returncode != 0 or not os.path.exists(os.path.join(icons_dir, icon_stage_name, "index.theme")):
                print("icon build failed; nothing was changed")
                return 1

            print("putting the new version in place", flush=True)
            tmp = rec.video + ".installing"
            leftovers.append(tmp)                 # renamed into place below; left over only on a failure
            shutil.copyfile(os.path.join(stage, m["wallpaper"]["video"]), tmp)
            _swap_dir(os.path.join(icons_dir, icon_stage_name), os.path.join(icons_dir, rec.icons))
            _swap_dir(shell_stage, os.path.join(themes_dir, rec.shell))
            os.replace(tmp, rec.video)
            _swap_dir(stage, dst)                 # last: only now does the theme appear in the lists
        finally:
            for d in staged:
                shutil.rmtree(d, ignore_errors=True)
            for f in leftovers + [lock]:
                try:
                    os.remove(f)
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
        elif DESKTOP.icons_in_use() == tid:
            # only its icon set is on screen (Icon set only): show the new pictures
            DESKTOP.set_icons(tid, refresh=True)
            print(f"\ninstalled '{rec.name}'; its new icon set is in use.")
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
        manifest = read_json(os.path.join(dst, "theme.json"))
        manifest.update(id=tid, name=name, accent=accent)
        write_json(os.path.join(dst, "theme.json"), manifest, indent=2)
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
        if DESKTOP.icons_in_use() == tid:
            print(f"'{tid}' provides the icons on screen: choose other icons first (Icon set only)")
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
