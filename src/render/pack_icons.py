"""Build (or preview) a theme pack's icon set from its icons/style.py.

    pack-icons build   <pack dir> <IconThemeName> <inherits> [<folder>]   write ~/.local/share/icons/<folder or name>
    pack-icons preview <pack dir> <out.png>                    contact sheet (large + 32 px) for review
    pack-icons smoke   <pack dir>                              render a few icons and sanity-check them

Runs in the app's drawing environment (numpy, scipy, skia, Pillow).  The style module API is described
in assets/builder/THEME_SPEC.default.md and src/render/awt_icons.py.
"""
import importlib.util
import json
import os
import subprocess
import sys

import numpy as np

from src import paths
from src.render import icons as bt

if paths.RENDER_LIB not in sys.path:           # so that a style module can "import awt_icons as ai"
    sys.path.insert(0, paths.RENDER_LIB)
N = bt.N
SAMPLE = ["org.gnome.Nautilus", "firefox", "org.gnome.Settings", "org.gnome.Terminal", "thunderbird",
          "org.gnome.Calculator", "org.gnome.TextEditor", "code", "org.gnome.Software", "org.gnome.Calendar",
          paths.APP_ID, "org.gnome.clocks", "libreoffice-writer", "rhythmbox",
          "org.gnome.SystemMonitor", "org.gnome.Evince"]

SHOW_APPS = bt.SHOW_APPS


def load_style(pack):
    m = json.load(open(os.path.join(pack, "theme.json")))
    path = os.path.join(pack, (m.get("icons") or {}).get("style", "icons/style.py"))
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location("awt_pack_style", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for fn in ("app_icon", "folder_icon", "place_icon"):
        if not callable(getattr(mod, fn, None)):
            raise SystemExit(f"icons/style.py must define {fn}(...)")
    return mod


def check(img, what):
    a = np.asarray(img)
    if a.shape != (N, N, 4):
        raise SystemExit(f"{what}: expected an array of shape ({N}, {N}, 4), got {a.shape}")
    if not np.isfinite(a).all():
        raise SystemExit(f"{what}: contains NaN/inf")
    if a[..., 3].max() < 0.5:
        raise SystemExit(f"{what}: is (almost) fully transparent")
    return np.clip(a, 0, 1).astype(np.float32)


def render_app(style, name, spec):
    custom = getattr(style, "CUSTOM", {}) or {}
    if name in custom:
        mask = np.asarray(custom[name](N), np.float32)
        fn = getattr(style, "glyph_icon", None) or style.place_icon
        return check(fn(mask, name), f"CUSTOM[{name}]")
    src = bt.load_icon(spec)
    if src is None or src[..., 3].max() < 0.2:
        return None
    return check(style.app_icon(bt.place(src, 0.56), name), f"app_icon({name})")


def render_places(style):
    for name, sym in bt.PLACES.items():
        e = bt.symbolic(sym, 0.30) if sym else None
        yield name, check(style.folder_icon(e, name), f"folder_icon({name})")
    for name, sym in bt.TILE_PLACES.items():
        e = bt.symbolic(sym, 0.46)
        if e is not None:
            yield name, check(style.place_icon(e, name), f"place_icon({name})")


def render_show_apps(style):
    """the dock's Show Apps button as a tile like the rest of the set: the style's own CUSTOM drawing
    if it has one, else the app's own 3 x 3 grid symbol"""
    custom = getattr(style, "CUSTOM", {}) or {}
    mask = np.asarray(custom[SHOW_APPS](N), np.float32) if SHOW_APPS in custom else bt.app_grid_mask(N)
    fn = getattr(style, "glyph_icon", None) or style.place_icon
    return check(fn(mask, SHOW_APPS), "show-apps icon")


def build(pack, theme, inherits, folder=None):
    """folder: write into ~/.local/share/icons/<folder> instead of <theme> (the installer builds in a
    staging folder and swaps it into place, so a half-written set is never visible)"""
    style = load_style(pack)
    apps, snaps = bt.app_icons()
    # launchers whose .desktop file names a picture by path (snaps): model/desktop.py points them at
    # the themed icon built here
    os.makedirs(paths.STATE, exist_ok=True)
    with open(paths.SNAP_ICONS, "w") as fh:
        json.dump(snaps, fh, indent=1)
    folder = folder or theme
    root = os.path.join(paths.ICONS, folder)
    made = 0
    for name, spec in sorted(apps.items()):
        img = render_app(style, name, spec)
        if img is None:
            continue
        bt.save_sizes(img, folder, "apps", name)
        made += 1
    for name, img in render_places(style):
        bt.save_sizes(img, folder, "places", name)
    ctxs = [("apps", "Applications"), ("places", "Places")]
    img = render_show_apps(style)
    if img is not None:
        bt.save_sizes(img, folder, "actions", SHOW_APPS)
        ctxs.append(("actions", "Actions"))
    dirs = [f"{s}x{s}/{c}" for s in bt.SIZES for c, _ in ctxs]
    with open(os.path.join(root, "index.theme"), "w") as fh:
        fh.write(f"[Icon Theme]\nName={theme}\nComment=animated-wallpaper theme pack\n"
                 f"Inherits={inherits}\nDirectories={','.join(dirs)}\n\n")
        for s in bt.SIZES:
            for c, ctx in ctxs:
                fh.write(f"[{s}x{s}/{c}]\nSize={s}\nContext={ctx}\nType=Fixed\n\n")
    subprocess.run(["gtk-update-icon-cache", "-f", "-q", "-t", root], capture_output=True)
    print(f"icons: {made} app icons + places built")


def preview(pack, out):
    from PIL import Image
    style = load_style(pack)
    apps, _ = bt.app_icons()
    names = [n for n in SAMPLE if n in apps] + [n for n in sorted(apps) if n not in SAMPLE]
    custom = [n for n in (getattr(style, "CUSTOM", {}) or {}) if n in apps]
    names = (custom + [n for n in names if n not in custom])[:18]
    imgs = [(n, render_app(style, n, apps[n])) for n in names]
    imgs = [(n, i) for n, i in imgs if i is not None] + list(render_places(style))[:5]
    imgs.append((SHOW_APPS, render_show_apps(style)))
    imgs = [(n, i) for n, i in imgs if i is not None]
    big, small, cols = 128, 32, 8
    rows = (len(imgs) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * (big + 16) + 16, rows * (big + small + 40) + 16), (24, 26, 30, 255))
    for k, (n, im) in enumerate(imgs):
        pil = Image.fromarray((im * 255).astype(np.uint8), "RGBA")
        x, y = 16 + (k % cols) * (big + 16), 16 + (k // cols) * (big + small + 40)
        sheet.alpha_composite(pil.resize((big, big), Image.LANCZOS), (x, y))
        sheet.alpha_composite(pil.resize((small, small), Image.LANCZOS), (x + (big - small) // 2, y + big + 6))
    sheet.save(out)
    print(f"contact sheet: {len(imgs)} icons at {big}px and {small}px -> {out}")


def smoke(pack):
    style = load_style(pack)
    apps, _ = bt.app_icons()
    n = 0
    for name in [x for x in SAMPLE if x in apps][:3] or sorted(apps)[:3]:
        if render_app(style, name, apps[name]) is not None:
            n += 1
    places = list(render_places(style))
    render_show_apps(style)
    print(f"icons style OK: {n} sample app icons, {len(places)} places rendered")


def main(a):
    if len(a) in (4, 5) and a[0] == "build":
        build(*a[1:])
    elif len(a) == 3 and a[0] == "preview":
        preview(a[1], a[2])
    elif len(a) == 2 and a[0] == "smoke":
        smoke(a[1])
    else:
        print(__doc__)
        return 1
    return 0
