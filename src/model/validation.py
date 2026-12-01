"""Checks a theme pack against the rules of the spec sheet (assets/builder/THEME_SPEC.default.md)."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess

from src import paths
from src.model import screens
from src.model.environment import ENVIRONMENT
from src.model.theme import ACCENTS, GTK4_NAMES, ID_RE, LIBRARY, RESERVED_IDS, SCHEMA, TERMINAL_KEYS

def _read(path):
    with open(path, errors="ignore") as fh:
        return fh.read()


HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
RGBA = re.compile(r"^rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)$")


# ---------------------------------------------------------------- colour helpers
TEMPLATE_STYLE = os.path.join(paths.BUILDER_ASSETS, "template", "icons", "style.py")


def custom_names(tree) -> set[str] | None:
    """the icon names a style's `CUSTOM = {...}` lists (none when it has no CUSTOM), or None when CUSTOM
    is built some other way than a plain dict"""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "CUSTOM" for t in node.targets):
            if not isinstance(node.value, ast.Dict):
                return None
            names = {k.value for k in node.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
    return names


def required_glyphs() -> set[str]:
    """the hand-drawn glyphs the scaffold ships, which every pack keeps (THEME_SPEC section 10.4)"""
    try:
        return custom_names(ast.parse(_read(TEMPLATE_STYLE))) or set()
    except (OSError, SyntaxError):
        return set()


def rgb(c):
    """(r, g, b, a) 0..1 from '#rrggbb' or 'rgba(r, g, b, a)'; None if neither"""
    if not isinstance(c, str):
        return None
    if HEX.match(c):
        return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)) + (1.0,)
    m = RGBA.match(c)
    if m:
        return tuple(int(m.group(i)) / 255 for i in (1, 2, 3)) + (float(m.group(4)),)
    return None


def luminance(c):
    f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


# ---------------------------------------------------------------- validate
class Report:
    def __init__(self):
        self.errors, self.warnings, self.ok = [], [], []

    def err(self, m):
        self.errors.append(m)

    def warn(self, m):
        self.warnings.append(m)

    def good(self, m):
        self.ok.append(m)

    def text(self):
        lines = ["  ok      " + m for m in self.ok] + ["  WARNING " + m for m in self.warnings] + \
                ["  ERROR   " + m for m in self.errors]
        lines.append(f"\n{len(self.errors)} error(s), {len(self.warnings)} warning(s)."
                     + (" The pack is installable." if not self.errors else " Fix the errors and validate again."))
        return "\n".join(lines)

    def show(self):
        print(self.text())


def screen_size():
    """the largest monitor's size, or None when no monitor can be read"""
    found = screens.monitors()
    return screens.largest_screen(found) if found else None


def check_video(path, rep):
    try:
        info = json.loads(subprocess.run(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
            capture_output=True, text=True, timeout=30).stdout)
    except Exception as e:
        rep.err(f"wallpaper: ffprobe cannot read the video ({e})")
        return
    vs = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    if not vs:
        rep.err("wallpaper: no video stream")
        return
    v = vs[0]
    if v.get("codec_name") != "h264":
        rep.err(f"wallpaper: codec is {v.get('codec_name')}; must be h264 (hardware-decoded on this machine)")
    if v.get("pix_fmt") != "yuv420p":
        rep.err(f"wallpaper: pixel format is {v.get('pix_fmt')}; must be yuv420p")
    num, den = (v.get("r_frame_rate", "0/1").split("/") + ["1"])[:2]
    fps = float(num) / max(float(den), 1)
    if fps > 30.5:
        rep.err(f"wallpaper: {fps:.0f} fps; use 20 (max 30)")
    elif abs(fps - 20) > 0.5:
        rep.warn(f"wallpaper: {fps:.1f} fps; 20 fps is the tested setting for battery")
    dur = float(info.get("format", {}).get("duration", 0) or 0)
    if not 8 <= dur <= 120:
        rep.err(f"wallpaper: duration {dur:.1f} s; use a 30 s loop (8 to 120 s allowed)")
    scr = screen_size()
    w, h = int(v.get("width", 0)), int(v.get("height", 0))
    if scr and (w, h) != scr:
        rep.warn(f"wallpaper: {w}x{h} but the largest monitor is {scr[0]}x{scr[1]}; render at that size "
                 "(animated-wallpaper pack render <pack> does it with the pack's own renderer)")
    if any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
        rep.warn("wallpaper: has an audio track; remove it (-an)")
    size = os.path.getsize(path)
    mbps = size * 8 / max(dur, 1) / 1e6
    if mbps > 40:
        rep.warn(f"wallpaper: {mbps:.0f} Mbit/s is heavy; check that large areas are not changing needlessly")
    # seam: the last frame should be as close to the first as two neighbouring frames are
    try:
        def frames(args, n):
            raw = subprocess.run(["ffmpeg", "-v", "error"] + args + ["-vf", "scale=160:100,format=gray",
                                 "-frames:v", str(n), "-f", "rawvideo", "-"], capture_output=True, timeout=60).stdout
            return [raw[i * 16000:(i + 1) * 16000] for i in range(len(raw) // 16000)]
        first = frames(["-i", path], 2)
        last = frames(["-sseof", "-0.2", "-i", path], 8)
        if len(first) == 2 and last:
            mad = lambda a, b: sum(abs(x - y) for x, y in zip(a, b)) / 16000
            step, seam = mad(first[0], first[1]), mad(last[-1], first[0])
            if seam > max(3.0 * step, 1.5):
                rep.err(f"wallpaper: visible jump at the loop point (last-to-first differs {seam:.2f}, "
                        f"neighbouring frames {step:.2f}); every motion must complete whole cycles in the loop")
            else:
                rep.good(f"wallpaper: {w}x{h}, {fps:.0f} fps, {dur:.0f} s, {mbps:.1f} Mbit/s, seamless loop "
                         f"(seam {seam:.2f} vs frame step {step:.2f})")
    except Exception as e:
        rep.warn(f"wallpaper: could not check the loop seam ({e})")


def validate(pack, rep=None, deep=True):
    rep = rep or Report()
    pack = os.path.abspath(pack)
    mpath = os.path.join(pack, "theme.json")
    if not os.path.exists(mpath):
        rep.err("theme.json is missing")
        return rep, None
    try:
        m = json.loads(_read(mpath))
    except ValueError as e:
        rep.err(f"theme.json is not valid JSON: {e}")
        return rep, None
    if m.get("schema") != SCHEMA:
        rep.err(f'"schema" must be {SCHEMA}')
    tid = m.get("id", "")
    if not isinstance(tid, str) or not ID_RE.match(tid) or tid in RESERVED_IDS:
        rep.err(f'"id" {tid!r}: 2-24 chars of a-z, 0-9, "-", not one of {sorted(RESERVED_IDS)}')
    if not m.get("name"):
        rep.err('"name" is missing')
    if m.get("scheme", "dark") not in ("dark", "light"):
        rep.err('"scheme" must be "dark" or "light"')
    acc = m.get("accent")
    if acc not in ACCENTS:
        rep.err(f'"accent" {acc!r} must be one of: {", ".join(sorted(ACCENTS))}')
    else:
        owner = LIBRARY.accent_owners(exclude=tid).get(acc)
        if owner:
            free = sorted(set(ACCENTS) - set(LIBRARY.accent_owners(exclude=tid)))
            rep.err(f'accent "{acc}" is already used by the theme "{owner}"; free accents: {", ".join(free)}')
        else:
            rep.good(f'accent "{acc}" ({ACCENTS[acc][0]}) is free')

    # wallpaper
    video = (m.get("wallpaper") or {}).get("video")
    if not video or not os.path.exists(os.path.join(pack, video)):
        rep.err('wallpaper: "wallpaper.video" is missing or the file does not exist')
    else:
        check_video(os.path.join(pack, video), rep)
    render = (m.get("wallpaper") or {}).get("render")
    if not render:
        rep.warn("wallpaper: no renderer sources in the pack (wallpaper.render); it cannot be re-rendered later")
    elif not os.path.exists(os.path.join(pack, render)):
        rep.err(f"wallpaper: renderer {render} does not exist")

    # shell css
    css_rel = (m.get("shell") or {}).get("css")
    css_path = os.path.join(pack, css_rel) if css_rel else None
    if not css_path or not os.path.exists(css_path):
        rep.err('shell: "shell.css" is missing')
    else:
        css = _read(css_path)
        if "@import" in css:
            rep.err("shell: remove the @import (the installer adds the matching Yaru base)")
        for u in re.findall(r'url\(\s*["\']?([^"\')]+)["\']?\s*\)', css):
            if "/" in u or not os.path.exists(os.path.join(os.path.dirname(css_path), u)):
                rep.err(f'shell: url("{u}") must be a bare file name that exists next to shell.css')
        need = {"#panel": "top bar", ".popup-menu-content": "menus", ".quick-settings": "quick settings",
                ".quick-toggle": "quick toggles", ".icon-button": "quick-settings system buttons",
                "#dashtodockContainer": "dock", ".overview-tile": "dock hover reset",
                ".osd-window": "volume/brightness popup", ".switcher-list": "window switcher",
                ".modal-dialog": "dialogs", ".search-entry": "overview search", ".calendar-today": "calendar"}
        missing = [f"{sel} ({what})" for sel, what in need.items() if sel not in css]
        if missing:
            rep.err("shell: unstyled parts: " + "; ".join(missing))
        else:
            rep.good(f"shell: all {len(need)} required parts are styled")
        for blk in re.findall(r"(\.popup-menu-content[^{]*|\.quick-settings[^{]*)\{([^}]*)\}", css):
            for sh in re.findall(r"box-shadow:\s*([^;]+);", blk[1]):
                if "inset" not in sh and re.search(r"\b(1[2-9]|[2-9]\d)px", sh):
                    rep.err("shell: large box-shadow on menus/quick settings draws as a hard square slab; "
                            "use 'box-shadow: none' there")

    # gtk3
    g3 = m.get("gtk3_css")
    if not g3 or not os.path.exists(os.path.join(pack, g3)):
        rep.err('"gtk3_css" is missing or the file does not exist')
    elif "headerbar" not in _read(os.path.join(pack, g3)):
        rep.err("gtk3 css: must style headerbar (see the template's gtk/gtk3.css)")

    # gtk4 colours
    g4 = m.get("gtk4_colors") or {}
    miss = [n for n in GTK4_NAMES + ["line"] if n not in g4]
    bad = [n for n, v in g4.items() if rgb(v) is None]
    if miss:
        rep.err("gtk4_colors: missing " + ", ".join(miss))
    if bad:
        rep.err("gtk4_colors: not '#rrggbb' or 'rgba(r, g, b, a)': " + ", ".join(bad))
    if not miss and not bad:
        worst = None
        for fg, bg in (("window_fg_color", "window_bg_color"), ("view_fg_color", "view_bg_color"),
                       ("headerbar_fg_color", "headerbar_bg_color"), ("sidebar_fg_color", "sidebar_bg_color"),
                       ("popover_fg_color", "popover_bg_color"), ("dialog_fg_color", "dialog_bg_color")):
            cr = contrast(rgb(g4[fg]), rgb(g4[bg]))
            worst = cr if worst is None else min(worst, cr)
            if cr < 4.5:
                rep.err(f"gtk4_colors: {fg} on {bg} has contrast {cr:.1f}; needs at least 4.5 (aim for 7+)")
            elif cr < 7:
                rep.warn(f"gtk4_colors: {fg} on {bg} has contrast {cr:.1f}; aim for 7+")
        cr = contrast(rgb(g4["accent_fg_color"]), rgb(g4["accent_bg_color"]))
        if cr < 3:
            rep.err(f"gtk4_colors: accent_fg_color on accent_bg_color has contrast {cr:.1f}; needs 3+")
        rep.good(f"gtk4_colors: all {len(GTK4_NAMES) + 1} present; lowest text contrast {worst:.1f}")

    # dock
    d = m.get("dock") or {}
    for k in ("background", "indicator", "indicator_border"):
        if not HEX.match(str(d.get(k, ""))):
            rep.err(f'dock.{k} must be "#rrggbb"')
    if not isinstance(d.get("opacity"), (int, float)) or not 0.2 <= d.get("opacity", 0) <= 1:
        rep.err("dock.opacity must be a number between 0.2 and 1")

    # terminal
    t = m.get("terminal") or {}
    tbad = [k for k in TERMINAL_KEYS if k != "palette" and not HEX.match(str(t.get(k, "")))]
    pal = t.get("palette")
    if tbad:
        rep.err('terminal: must be "#rrggbb": ' + ", ".join(tbad))
    if not isinstance(pal, list) or len(pal) != 16 or not all(HEX.match(str(c)) for c in pal):
        rep.err("terminal.palette must be a list of 16 '#rrggbb' colours (ANSI order)")
    elif not tbad:
        bg = rgb(t["background"])
        cr = contrast(rgb(t["foreground"]), bg)
        if cr < 7:
            rep.err(f"terminal: foreground on background has contrast {cr:.1f}; needs 7+")
        dim = [str(i) for i in list(range(1, 8)) + list(range(9, 16)) if contrast(rgb(pal[i]), bg) < 3]
        if dim:
            rep.warn("terminal: palette entries hard to read on the background (contrast < 3): " + ", ".join(dim))
        # ls highlights some entries with palette[0] as text on a palette colour (30;41, 30;42, 30;43, 30;44)
        on = {i: contrast(rgb(pal[0]), rgb(pal[i])) for i in range(1, 8)}
        unreadable = [f"{i} ({c:.1f})" for i, c in on.items() if c < 3]
        weak = [f"{i} ({c:.1f})" for i, c in on.items() if 3 <= c < 4.5]
        if unreadable:
            rep.err("terminal: palette[0] as text on these palette colours is unreadable (contrast < 3; ls uses it "
                    "for highlighted entries): " + ", ".join(unreadable))
        elif weak:
            rep.warn("terminal: palette[0] as text on these palette colours is weak (aim for 4.5+): " + ", ".join(weak))
        if not (rgb(pal[1])[0] > rgb(pal[1])[1] + 0.15 and rgb(pal[1])[0] > rgb(pal[1])[2] + 0.15):
            rep.warn("terminal: palette[1] should stay clearly red (it marks errors)")
        rep.good(f"terminal: palette complete; text contrast {cr:.1f}")

    # icons
    style = (m.get("icons") or {}).get("style")
    spath = os.path.join(pack, style) if style else None
    if not spath or not os.path.exists(spath):
        rep.err('icons: "icons.style" is missing or the file does not exist')
    else:
        try:
            tree = ast.parse(_read(spath))
            defs = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
            lack = [f for f in ("app_icon", "folder_icon", "place_icon") if f not in defs]
            have = custom_names(tree)
            missing = sorted(required_glyphs() - have) if have is not None else []
            if missing:
                rep.warn("icons: CUSTOM must keep the scaffold's hand-drawn glyphs (spec section 10.4); missing: "
                         + ", ".join(missing))
            if lack:
                rep.err("icons: style.py must define " + ", ".join(lack))
            elif deep and not ENVIRONMENT.ready():
                rep.err("icons: the drawing libraries are not installed yet: run  animated-wallpaper setup")
            elif deep:
                r = subprocess.run(ENVIRONMENT.command("pack-icons", "smoke", pack), capture_output=True, text=True,
                                   timeout=300)
                last = (r.stdout.strip().splitlines() or r.stderr.strip().splitlines() or ["no output"])[-1]
                if r.returncode != 0:
                    err = (r.stderr.strip().splitlines() or [last])[-1]
                    rep.err(f"icons: style.py fails when run: {err}")
                else:
                    rep.good(last)
        except SyntaxError as e:
            rep.err(f"icons: style.py has a syntax error: {e}")
    return rep, m
