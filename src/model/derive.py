"""Looks for other desktops, derived from a theme pack's own colours.

A pack is made for GNOME (the reference: THEME_SPEC.default.md).  KDE Plasma and XFCE need the same
look in their own formats; everything here is computed from the pack's gtk4_colors, terminal and dock
blocks, so every pack works on every desktop without anything extra in it.

    kde_colors(theme)        a KDE colour scheme (~/.local/share/color-schemes/<name>.colors)
    konsole_scheme(theme)    a Konsole colour scheme
    xfce_terminal(theme)     xfce4-terminal colour settings
    gtk3_widgets(theme)      CSS that gives GTK3 apps (all of XFCE, its panel) the theme's colours
    xfwm4_theme(theme, dir)  an xfwm4 window-frame theme

Pure functions on colours (standard library; Pillow for the xfwm4 pictures).
"""

from __future__ import annotations

import os
import re

from src.files import read_text, write_text

RGBA = re.compile(r"^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)$")


# ---------------------------------------------------------------- colour helpers
def parse(c: str, under: tuple[int, int, int] = (0, 0, 0)) -> tuple[int, int, int]:
    """(r, g, b) 0..255 from '#rrggbb' or 'rgba(r, g, b, a)' (laid over `under`)"""
    c = (c or "").strip()
    if re.match(r"^#[0-9a-fA-F]{6}$", c):
        return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
    m = RGBA.match(c)
    if m:
        a = float(m.group(4)) if m.group(4) else 1.0
        return tuple(round(int(m.group(i)) * a + under[i - 1] * (1 - a)) for i in (1, 2, 3))
    return under


def hexc(rgb: tuple[int, int, int]) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in rgb)


def mix(a, b, t: float) -> tuple[int, int, int]:
    """a moved towards b by t (0..1)"""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def kde(rgb) -> str:
    return ",".join(str(v) for v in rgb)


def luminance(rgb) -> float:
    f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (v / 255 for v in rgb)
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


class Palette:
    """the roles every derived look uses, read from a theme"""

    def __init__(self, theme) -> None:
        c, t, d = theme.gtk4_colors, theme.terminal, theme.dock
        self.bg = parse(c.get("window_bg_color"), (16, 16, 16))
        self.fg = parse(c.get("window_fg_color"), (230, 230, 230))
        self.view = parse(c.get("view_bg_color"), self.bg)
        self.view_fg = parse(c.get("view_fg_color"), self.fg)
        self.header = parse(c.get("headerbar_bg_color"), self.bg)
        self.header_fg = parse(c.get("headerbar_fg_color"), self.fg)
        self.backdrop = parse(c.get("headerbar_backdrop_color"), self.header)
        self.sidebar = parse(c.get("sidebar_bg_color"), self.bg)
        self.sidebar_fg = parse(c.get("sidebar_fg_color"), self.fg)
        self.popover = parse(c.get("popover_bg_color"), self.header)
        self.popover_fg = parse(c.get("popover_fg_color"), self.fg)
        self.card = parse(c.get("card_bg_color"), self.bg)
        self.accent = parse(c.get("accent_color"), (98, 160, 234))            # bright: borders, links
        self.accent_bg = parse(c.get("accent_bg_color"), self.accent)         # selection, checked
        self.accent_fg = parse(c.get("accent_fg_color"), (255, 255, 255))
        self.line = parse(c.get("line"), self.accent)
        pal = [parse(x) for x in t.get("palette", [])] if len(t.get("palette", [])) == 16 else []
        self.palette = pal or [self.bg, (229, 72, 77), (63, 185, 80), (242, 196, 109), (111, 159, 216),
                               (180, 155, 224), (143, 194, 230), self.fg] * 2
        self.term_bg = parse(t.get("background"), self.bg)
        self.term_fg = parse(t.get("foreground"), self.fg)
        self.cursor = parse(t.get("cursor_background"), self.accent)
        self.cursor_fg = parse(t.get("cursor_foreground"), self.bg)
        self.select = parse(t.get("highlight_background"), self.accent_bg)
        self.select_fg = parse(t.get("highlight_foreground"), self.accent_fg)
        self.dock = parse(d.get("background"), self.bg)
        self.dock_opacity = float(d.get("opacity", 0.7) or 0.7)
        self.dark = theme.scheme != "light"
        self.dim = mix(self.fg, self.bg, 0.45)
        self.button = mix(self.bg, self.accent_bg, 0.14)
        self.red = self.palette[9]
        self.yellow = self.palette[11]
        self.green = (75, 190, 105) if self.dark else (38, 140, 70)


# ---------------------------------------------------------------- KDE Plasma
def kde_colors(theme) -> str:
    """a KDE colour scheme: apps, Plasma panels (Breeze follows it), window title bars ([WM])"""
    p = Palette(theme)
    name = "AWT-" + theme.id

    def group(title, bg, fg, alt=None, hover=None):
        return (f"[Colors:{title}]\n"
                f"BackgroundAlternate={kde(alt or mix(bg, fg, 0.05))}\nBackgroundNormal={kde(bg)}\n"
                f"DecorationFocus={kde(p.accent_bg)}\nDecorationHover={kde(hover or p.accent)}\n"
                f"ForegroundActive={kde(p.accent)}\nForegroundInactive={kde(mix(fg, bg, 0.4))}\n"
                f"ForegroundLink={kde(p.accent)}\nForegroundNegative={kde(p.red)}\n"
                f"ForegroundNeutral={kde(p.yellow)}\nForegroundNormal={kde(fg)}\n"
                f"ForegroundPositive={kde(p.green)}\nForegroundVisited={kde(mix(p.accent, p.fg, 0.35))}\n\n")
    return ("[ColorEffects:Disabled]\nColor=56,56,56\nColorAmount=0\nColorEffect=0\nContrastAmount=0.65\n"
            "ContrastEffect=1\nIntensityAmount=0.1\nIntensityEffect=2\n\n"
            "[ColorEffects:Inactive]\nChangeSelectionColor=true\nColor=112,111,110\nColorAmount=0.025\n"
            "ColorEffect=2\nContrastAmount=0.1\nContrastEffect=2\nEnable=false\nIntensityAmount=0\nIntensityEffect=0\n\n"
            + group("Button", p.button, p.fg)
            + group("Complementary", p.dock, p.fg)
            + group("Header", p.header, p.header_fg)
            + group("Header][Inactive", p.backdrop, mix(p.header_fg, p.backdrop, 0.3))
            + group("Selection", p.accent_bg, p.accent_fg, alt=mix(p.accent_bg, p.bg, 0.2))
            + group("Tooltip", p.popover, p.popover_fg)
            + group("View", p.view, p.view_fg)
            + group("Window", p.bg, p.fg)
            + f"[General]\nColorScheme={name}\nName={theme.name} (Animated Wallpaper)\nshadeSortColumn=true\n\n"
            "[KDE]\ncontrast=4\n\n"
            f"[WM]\nactiveBackground={kde(p.header)}\nactiveBlend={kde(p.line)}\nactiveForeground={kde(p.header_fg)}\n"
            f"inactiveBackground={kde(p.backdrop)}\ninactiveBlend={kde(p.backdrop)}\n"
            f"inactiveForeground={kde(mix(p.header_fg, p.backdrop, 0.35))}\n")


def konsole_scheme(theme, opacity: float = 1.0) -> str:
    """a Konsole colour scheme; opacity is kept from the user's own scheme (their transparency)"""
    p = Palette(theme)
    out = []

    def entry(title, rgb):
        out.append(f"[{title}]\nColor={kde(rgb)}\n")
        out.append(f"[{title}Faint]\nColor={kde(mix(rgb, p.term_bg, 0.35))}\n")
        out.append(f"[{title}Intense]\nColor={kde(mix(rgb, (255, 255, 255), 0.15))}\n")
    entry("Background", p.term_bg)
    for i in range(8):
        out.append(f"[Color{i}]\nColor={kde(p.palette[i])}\n")
        out.append(f"[Color{i}Faint]\nColor={kde(mix(p.palette[i], p.term_bg, 0.35))}\n")
        out.append(f"[Color{i}Intense]\nColor={kde(p.palette[i + 8])}\n")
    entry("Foreground", p.term_fg)
    out.append(f"[General]\nAnchor=0.5,0.5\nBlur=false\nColorRandomization=false\n"
               f"Description={theme.name} (Animated Wallpaper)\nFillStyle=Tile\nOpacity={opacity}\nWallpaper=\n"
               f"WallpaperFlipType=NoFlip\nWallpaperOpacity=1\n")
    return "\n".join(out)


# ---------------------------------------------------------------- XFCE
def xfce_terminal(theme) -> dict[str, str]:
    """xfce4-terminal colour settings (its xfconf properties, without the leading slash)"""
    p = Palette(theme)
    return {"color-foreground": hexc(p.term_fg), "color-background": hexc(p.term_bg),
            "color-cursor": hexc(p.cursor), "color-cursor-foreground": hexc(p.cursor_fg),
            "color-selection": hexc(p.select_fg), "color-selection-background": hexc(p.select),
            "color-bold": hexc(p.term_fg),
            "color-palette": ";".join(hexc(c) for c in p.palette)}


def gtk3_widgets(theme) -> str:
    """GTK3 apps in the theme's colours on top of Adwaita: windows, lists, menus, buttons, entries,
    selections, switches, the XFCE panel.  Loaded live by the GTK3 module together with the pack's own
    title-bar CSS (gtk/gtk3.css)."""
    p = Palette(theme)
    h = hexc
    hover = h(mix(p.button, p.accent_bg, 0.25))
    border = f"alpha({h(p.accent)}, 0.28)"
    panel = f"rgba({p.dock[0]}, {p.dock[1]}, {p.dock[2]}, {p.dock_opacity:.2f})"
    return f"""/* colours for every GTK3 widget, derived from the theme (src/model/derive.py) */
@define-color theme_bg_color {h(p.bg)};
@define-color theme_fg_color {h(p.fg)};
@define-color theme_base_color {h(p.view)};
@define-color theme_text_color {h(p.view_fg)};
@define-color theme_selected_bg_color {h(p.accent_bg)};
@define-color theme_selected_fg_color {h(p.accent_fg)};
@define-color insensitive_fg_color {h(p.dim)};
@define-color borders {h(mix(p.bg, p.accent, 0.25))};
window, .background, dialog, messagedialog .dialog-action-box {{ background-color: {h(p.bg)}; color: {h(p.fg)}; }}
.view, iconview, textview text, treeview.view, list, row, scrolledwindow viewport, .content-view {{
  background-color: {h(p.view)}; color: {h(p.view_fg)}; }}
treeview.view header button {{ background-image: none; background-color: {h(p.bg)}; color: {h(p.dim)};
  border-color: {border}; }}
.sidebar, placessidebar, placessidebar list, stacksidebar, .navigation-sidebar, paned > separator {{
  background-color: {h(p.sidebar)}; color: {h(p.sidebar_fg)}; }}
menubar {{ background-color: {h(p.header)}; color: {h(p.header_fg)}; box-shadow: none; }}
menu, .menu, .context-menu, popover, popover.background, popover > contents, .csd menu {{
  background-color: {h(p.popover)}; color: {h(p.popover_fg)}; border-color: {border}; }}
menuitem:hover, menu menuitem:hover, modelbutton:hover {{ background-color: {h(p.accent_bg)}; color: {h(p.accent_fg)}; }}
tooltip, tooltip.background {{ background-color: {h(p.popover)}; color: {h(p.popover_fg)}; }}
*:selected, selection, .view:selected, row:selected, treeview.view:selected, iconview:selected,
textview text selection, entry selection, label selection {{ background-color: {h(p.accent_bg)}; color: {h(p.accent_fg)}; }}
button {{ background-image: none; background-color: {h(p.button)}; color: {h(p.fg)}; border-color: {border};
  box-shadow: none; text-shadow: none; }}
button:hover {{ background-color: {hover}; }}
button:active, button:checked {{ background-color: {h(p.accent_bg)}; color: {h(p.accent_fg)}; }}
button.flat, button.flat:hover {{ background-color: transparent; }}
button.flat:hover {{ background-color: alpha({h(p.accent)}, 0.14); }}
entry, spinbutton, combobox entry {{ background-image: none; background-color: {h(p.view)}; color: {h(p.view_fg)};
  border-color: {border}; box-shadow: none; }}
entry:focus {{ border-color: {h(p.accent)}; box-shadow: inset 0 0 0 1px {h(p.accent)}; }}
switch {{ background-color: {h(p.button)}; border-color: {border}; }}
switch:checked {{ background-color: {h(p.accent_bg)}; }}
switch slider {{ background-image: none; background-color: {h(p.fg)}; border-color: {border}; }}
check:checked, radio:checked {{ background-image: none; background-color: {h(p.accent_bg)}; color: {h(p.accent_fg)};
  border-color: {h(p.accent_bg)}; }}
scale highlight, progressbar progress, levelbar block.filled {{ background-image: none; background-color: {h(p.accent_bg)};
  border-color: {h(p.accent_bg)}; }}
scale trough, progressbar trough, levelbar trough {{ background-color: {h(mix(p.bg, p.fg, 0.15))}; }}
notebook > header {{ background-color: {h(p.bg)}; border-color: {border}; }}
notebook > header tab:checked {{ color: {h(p.fg)}; box-shadow: inset 0 -3px {h(p.accent)}; }}
notebook > stack:not(:only-child) {{ background-color: {h(p.view)}; }}
link, *:link {{ color: {h(p.accent)}; }}
infobar {{ background-color: {h(p.card)}; }}
/* XFCE panel (a GTK3 app): the dock's colours */
.xfce4-panel.background, .xfce4-panel {{ background-color: {panel}; color: {h(p.fg)}; border-color: {border}; }}
.xfce4-panel button {{ background-color: transparent; color: {h(p.fg)}; }}
.xfce4-panel button:hover {{ background-color: alpha({h(p.accent)}, 0.18); }}
.xfce4-panel button:checked, .xfce4-panel button:active {{ background-color: alpha({h(p.accent_bg)}, 0.55); }}
/* desktop icon labels stay readable over the wallpaper */
XfdesktopIconView.view, .xfdesktop-icon-view.view {{ background-color: transparent; }}
"""


def xfwm4_theme(theme, folder: str) -> str:
    """write an xfwm4 window-frame theme into folder (…/themes/AWT-<id>/xfwm4); returns the folder.
    Flat title bar in the header colours, a 1 px border, accent close button."""
    from PIL import Image, ImageDraw
    p = Palette(theme)
    os.makedirs(folder, exist_ok=True)
    TITLE, EDGE, BUTTON = 30, 4, 30

    def png(name, w, h, fill, draw=None):
        im = Image.new("RGBA", (w, h), fill + (255,))
        if draw:
            draw(ImageDraw.Draw(im), w, h)
        im.save(os.path.join(folder, name + ".png"))

    for state, bg, fg in (("active", p.header, p.header_fg), ("inactive", p.backdrop, mix(p.header_fg, p.backdrop, 0.4))):
        line = p.line if state == "active" else mix(p.line, p.backdrop, 0.6)
        for i in range(1, 6):
            png(f"title-{i}-{state}", 8, TITLE, bg, lambda d, w, h: d.line([(0, h - 1), (w, h - 1)], fill=line + (255,)))
        for corner in ("top-left", "top-right"):
            png(f"{corner}-{state}", EDGE, TITLE, bg, lambda d, w, h: d.line([(0, h - 1), (w, h - 1)], fill=line + (255,)))
        for side in ("left", "right"):
            png(f"{side}-{state}", EDGE, 8, mix(bg, line, 0.35))
        for side in ("bottom", "bottom-left", "bottom-right"):
            png(f"{side}-{state}", EDGE if side != "bottom" else 8, EDGE, mix(bg, line, 0.35))
        glyphs = {
            "close": lambda d, w, h, c: (d.line([(10, 10), (w - 11, h - 11)], fill=c, width=2),
                                         d.line([(10, h - 11), (w - 11, 10)], fill=c, width=2)),
            "maximize": lambda d, w, h, c: d.rectangle([(9, 9), (w - 10, h - 10)], outline=c, width=2),
            "maximize-toggled": lambda d, w, h, c: (d.rectangle([(12, 9), (w - 9, h - 13)], outline=c, width=2),
                                                    d.rectangle([(9, 13), (w - 13, h - 9)], outline=c, width=2)),
            "hide": lambda d, w, h, c: d.line([(10, h - 11), (w - 11, h - 11)], fill=c, width=2),
            "menu": lambda d, w, h, c: [d.line([(10, y), (w - 11, y)], fill=c, width=2) for y in (11, 15, 19)],
            "shade": lambda d, w, h, c: d.line([(10, 11), (w - 11, 11)], fill=c, width=2),
            "shade-toggled": lambda d, w, h, c: d.line([(10, h - 11), (w - 11, h - 11)], fill=c, width=2),
            "stick": lambda d, w, h, c: d.ellipse([(12, 12), (w - 13, h - 13)], outline=c, width=2),
            "stick-toggled": lambda d, w, h, c: d.ellipse([(12, 12), (w - 13, h - 13)], fill=c),
        }
        for name, glyph in glyphs.items():
            for look in ("", "-prelight", "-pressed"):
                if look and state == "inactive":
                    continue
                hot = look != "" or name == "close" and state == "active"
                back = (p.accent_bg if name == "close" else mix(bg, p.accent, 0.3)) if look else bg
                colour = (p.accent_fg if look and name == "close" else p.accent if hot else fg) + (255,)
                png(f"{name}-{state}{look}" if "toggled" not in name else
                    f"{name.replace('-toggled', '')}-toggled-{state}{look}", BUTTON, TITLE, back,
                    lambda d, w, h, g=glyph, c=colour: g(d, w, h - 1, c))
    write_text(os.path.join(folder, "themerc"),
               f"# {theme.name}: made by Animated Wallpaper from the theme's colours\n"
               f"active_text_color={hexc(p.header_fg)}\ninactive_text_color={hexc(mix(p.header_fg, p.backdrop, 0.4))}\n"
               "title_alignment=center\nfull_width_title=true\nbutton_offset=4\nbutton_spacing=2\n"
               "title_shadow_active=false\ntitle_shadow_inactive=false\ntitle_vertical_offset_active=0\n"
               "title_vertical_offset_inactive=0\nshadow_delta_height=0\nshadow_delta_width=0\n"
               "shadow_delta_x=0\nshadow_delta_y=-3\nshadow_opacity=40\nshow_app_icon=false\n")
    return folder


def same_text(path: str, text: str) -> bool:
    try:
        return read_text(path) == text
    except OSError:
        return False
