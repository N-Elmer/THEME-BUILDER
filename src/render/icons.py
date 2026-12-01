"""Icon drawing library: raster helpers, the source icons of this computer, and the icon names to draw.

Everything works on float32 arrays over an N x N master canvas (N = 512):
    image  (N, N, 4) straight-alpha RGBA, values 0..1
    mask   (N, N)    coverage, values 0..1

A theme pack's icons/style.py reaches these helpers through awt_icons.py; pack_icons.py drives the
build.  Needs the drawing libraries (numpy, scipy, skia, Pillow): run it with the app's own Python
environment (see model/environment.py).
"""

import os
import re
import zlib

import numpy as np
import skia
from PIL import Image
from scipy import ndimage as ndi

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, Gtk     # noqa: E402

from src.files import read_text
from src import paths                              # noqa: E402
from src.model.theme import source_icon_theme    # noqa: E402

SIZES = [16, 22, 24, 32, 48, 64, 96, 128, 256, 512]
N = 512                                         # master render size
BASE_ICON_THEME = source_icon_theme()           # where source artwork is read from (Yaru-blue on Ubuntu)
SRC_THEME = Gtk.IconTheme.new()
SRC_THEME.set_custom_theme(BASE_ICON_THEME)
# the dock's "Show Apps" button asks for this name (Ubuntu Dock: view-app-grid-<session mode>-symbolic).
# A PNG under that name is not treated as a symbolic icon, so the shell shows it in full colour.  The
# set draws its own app-grid symbol there (app_grid_mask), never the distribution's logo.
SHOW_APPS = "view-app-grid-ubuntu-symbolic"


def app_grid_mask(n=None):
    """the Show Apps symbol: a 3 x 3 grid of rounded squares, drawn here (no artwork is borrowed)"""
    n = n or N
    k = n / 512.0
    cell, gap = 62 * k, 26 * k
    start = (n - (3 * cell + 2 * gap)) / 2
    surf = skia.Surface(n, n)
    cv = surf.getCanvas()
    cv.clear(skia.ColorTRANSPARENT)
    paint = skia.Paint(AntiAlias=True, Color=skia.ColorWHITE)
    for row in range(3):
        for col in range(3):
            x, y = start + col * (cell + gap), start + row * (cell + gap)
            cv.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x, y, cell, cell), 16 * k, 16 * k), paint)
    return surf.makeImageSnapshot().toarray()[..., 3].astype(np.float32) / 255


def hexf(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


# ---------------------------------------------------------------- raster helpers
YY, XX = np.mgrid[0:N, 0:N].astype(np.float32)
U, V = (XX + 0.5) / N * 2 - 1, (YY + 0.5) / N * 2 - 1        # -1..1


def blur(a, s):
    if a.ndim == 3:
        return np.stack([ndi.gaussian_filter(a[..., c], s) for c in range(a.shape[2])], -1)
    return ndi.gaussian_filter(a, s)


def over(dst, src):
    """premultiplied-free 'over' for straight-alpha RGBA float arrays"""
    sa, da = src[..., 3:4], dst[..., 3:4]
    oa = sa + da * (1 - sa)
    rgb = (src[..., :3] * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(oa, 1e-6)
    return np.concatenate([rgb, oa], -1)


def layer(rgb, alpha):
    rgb = np.broadcast_to(np.asarray(rgb, np.float32), alpha.shape + (3,))
    return np.concatenate([rgb, alpha[..., None]], -1).astype(np.float32)


def squircle(half, n=5.0, cx=0.0, cy=0.0):
    """field f (1 at the edge) and anti-aliased mask for a superellipse of half-size `half` (in -1..1 units)"""
    f = (np.abs((U - cx) / half) ** n + np.abs((V - cy) / half) ** n) ** (1 / n)
    px = half * N / 2
    return f, np.clip((1 - f) * px + 0.5, 0, 1)


def ring(f, at, width_px, half):
    d = np.abs(f - at) * half * N / 2
    return np.clip(1 - d / width_px, 0, 1)


def load_icon(spec, size=N):
    try:
        if spec.startswith("/"):
            path = spec
        else:
            info = SRC_THEME.lookup_icon(spec, size, Gtk.IconLookupFlags.FORCE_SIZE)
            if info is None:
                return None
            path = info.get_filename()
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, True)
    except Exception:
        return None
    w, h = pb.get_width(), pb.get_height()
    nc = pb.get_n_channels()
    arr = np.frombuffer(pb.get_pixels(), np.uint8)
    rs = pb.get_rowstride()
    img = np.stack([arr[y * rs:y * rs + w * nc].reshape(w, nc) for y in range(h)]).astype(np.float32) / 255
    if nc == 3:
        img = np.concatenate([img, np.ones((h, w, 1), np.float32)], -1)
    out = np.zeros((size, size, 4), np.float32)
    oy, ox = (size - h) // 2, (size - w) // 2
    out[oy:oy + h, ox:ox + w] = img
    return out


def place(img, scale):
    """resample a source icon (N x N) to `scale` of the canvas, centred"""
    s = max(8, int(N * scale))
    pil = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), "RGBA").resize((s, s), Image.LANCZOS)
    out = np.zeros((N, N, 4), np.float32)
    o = (N - s) // 2
    out[o:o + s, o:o + s] = np.asarray(pil, np.float32) / 255
    return out


def lum(img):
    return img[..., 0] * 0.299 + img[..., 1] * 0.587 + img[..., 2] * 0.114


def norm_lum(img):
    a, L = img[..., 3], lum(img)
    sel = a > 0.5
    if sel.sum() < 20:
        return L
    lo, hi = np.percentile(L[sel], 3), np.percentile(L[sel], 97)
    return np.clip((L - lo) / max(hi - lo, 0.08), 0, 1)


def symbolic(name, scale):
    img = load_icon(name)
    if img is None:
        return None
    a = place(img, scale)[..., 3]
    return a


def save_sizes(img, theme, ctx, name):
    pil = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), "RGBA")
    for s in SIZES:
        d = os.path.join(paths.ICONS, theme, f"{s}x{s}", ctx)
        os.makedirs(d, exist_ok=True)
        (pil if s == N else pil.resize((s, s), Image.LANCZOS)).save(os.path.join(d, name + ".png"), optimize=True)


def threshold_glyph(src):
    """real stencil logic: paint where the artwork is light, cut out (bare concrete) where it is dark"""
    a = src[..., 3]
    Ln = norm_lum(src)
    sel = a > 0.5
    thr = min(float(np.quantile(Ln[sel], 0.40)), 0.55) if sel.sum() > 50 else 0.42   # paint the lightest ~60%
    t = np.clip((Ln - (thr - 0.10)) / 0.20, 0, 1)
    paint = a * t * t * (3 - 2 * t)
    if paint.sum() < 0.22 * max(a.sum(), 1e-6):          # mostly dark artwork: paint its silhouette instead
        paint = a * (0.45 + 0.55 * Ln)
    return paint.astype(np.float32), np.ones_like(paint)


# ---------------------------------------------------------------- folders
def folder_masks():
    def mask(build):
        surf = skia.Surface(N, N)
        cv = surf.getCanvas()
        cv.clear(skia.ColorTRANSPARENT)
        p = skia.Path()
        build(p)
        cv.drawPath(p, skia.Paint(AntiAlias=True, Color=skia.ColorWHITE))
        return surf.makeImageSnapshot().toarray()[..., 3].astype(np.float32) / 255
    back = mask(lambda p: (p.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(40, 92, 472, 430), 26, 26)),
                           p.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(40, 62, 222, 130), 22, 22))))
    front = mask(lambda p: p.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(36, 150, 476, 450), 26, 26)))
    return back, front


BACK, FRONT = folder_masks()


PLACES = {
    "folder": None, "folder-open": None, "inode-directory": None,
    "folder-documents": "folder-documents-symbolic", "folder-download": "folder-download-symbolic",
    "folder-music": "folder-music-symbolic", "folder-pictures": "folder-pictures-symbolic",
    "folder-videos": "folder-videos-symbolic", "folder-templates": "folder-templates-symbolic",
    "folder-publicshare": "folder-publicshare-symbolic", "folder-remote": "folder-remote-symbolic",
    "user-home": "user-home-symbolic", "user-desktop": "user-desktop-symbolic",
    "network-workgroup": "network-workgroup-symbolic", "folder-saved-search": "folder-saved-search-symbolic",
}
TILE_PLACES = {"user-trash": "user-trash-symbolic", "user-trash-full": "user-trash-full-symbolic",
               "computer": "computer-symbolic", "network-server": "network-server-symbolic"}


# ---------------------------------------------------------------- apps
def app_icons():
    out, snaps = {}, {}
    try:                                    # a launcher pinned to the dock is drawn even when it is hidden
        source = Gio.SettingsSchemaSource.get_default()     # (opening a schema that is missing aborts)
        pinned = set(Gio.Settings.new("org.gnome.shell").get_strv("favorite-apps")) \
            if source and source.lookup("org.gnome.shell", True) else set()               # from the app grid
    except Exception:
        pinned = set()
    for app in Gio.AppInfo.get_all():
        did = app.get_id() or ""
        if not app.should_show() and did not in pinned:
            continue
        icon = app.get_icon()
        fn = app.get_filename() or ""
        if fn and "X-AWT-Managed=true" in read_text(fn, errors="ignore"):
            sysfile = next((os.path.join(d, "applications", did) for d in
                            ["/var/lib/snapd/desktop", "/usr/local/share", "/usr/share", "/var/lib/flatpak/exports/share"]
                            if os.path.exists(os.path.join(d, "applications", did))), None)
            m = re.search(r"(?m)^Icon=(.+)$", read_text(sysfile, errors="ignore")) if sysfile else None
            if m:                                   # our own override: theme the original icon it points away from
                icon = Gio.FileIcon.new(Gio.File.new_for_path(m.group(1).strip())) if m.group(1).startswith("/") \
                    else Gio.ThemedIcon.new(m.group(1).strip())
        if isinstance(icon, Gio.ThemedIcon):
            names = icon.get_names()
            if names:
                out[names[0]] = names[0]
        elif isinstance(icon, Gio.FileIcon):
            path = icon.get_file().get_path()
            if path and did:
                name = "awt-" + re.sub(r"[^a-z0-9]+", "-", did[:-8].lower()).strip("-")
                out[name] = path
                snaps[did] = name
    return out, snaps


def seed_of(name):
    return zlib.crc32(name.encode()) % 100000
