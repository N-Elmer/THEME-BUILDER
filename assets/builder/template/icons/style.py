"""Icon style for this theme pack: how every app, folder and place icon is drawn.

TEMPLATE - a clean tinted-glass tile.  It runs as-is, but it is only a starting point: redesign the
tile so it belongs to THIS theme's wallpaper (material, texture, rim, glow), keep one consistent
tile for the whole set, and check the result with:
    animated-wallpaper pack icons-preview ./pack sheet.png

API (called by the installer for every installed app and place; see APP/src/render/awt_icons.py):
    app_icon(src, name)      src = the app's own icon, float RGBA (N, N, 4), scaled to ~56% and centred
    folder_icon(emblem, name) emblem = (N, N) mask of the folder's symbol, or None
    place_icon(emblem, name)  trash, computer, network...
    glyph_icon(mask, name)    optional: draws a hand-made mask from CUSTOM on the normal tile
    CUSTOM = {icon_name: fn(N) -> (N, N) mask}   optional hand-drawn glyphs where conversion fails
                             keep the two listed at the end of this file (the spec requires them)
All return float RGBA (N, N, 4), straight alpha, 0..1.
"""
import math

import numpy as np
import skia

import awt_icons as ai

# ---- theme colours (replace with this theme's palette) ----
TILE_TOP = ai.hexf("#12343a")
TILE_BOTTOM = ai.hexf("#061417")
RIM = ai.hexf("#5ee6d2")
GLYPH = ai.hexf("#e2fff9")
GLOW = ai.hexf("#2f9a8b")

HALF = 0.84                                    # tile half-size in -1..1 units (leaves room for the glow)


def tile():
    """the shared background tile: vertical gradient body, soft sheen, bright rim, outer glow"""
    f, m = ai.squircle(HALF)
    t = (ai.V + 1) / 2
    body = TILE_TOP[None, None, :] * (1 - t[..., None]) + TILE_BOTTOM[None, None, :] * t[..., None]
    img = ai.layer(body, m)
    sheen = np.clip(1 - (ai.V + HALF) / 0.7, 0, 1) ** 2 * m
    img = ai.over(img, ai.layer(np.ones(3), sheen * 0.10))
    rim = ai.ring(f, 0.985, 4.0, HALF)
    glow = ai.blur(rim, 9) * (1 - m)
    img = ai.over(ai.layer(GLOW, np.clip(glow * 0.8, 0, 1)), img)
    return ai.over(img, ai.layer(RIM, rim))


def glyph_icon(mask, name):
    """a one-colour glyph (alpha mask) on the tile, with a soft halo so it reads at small sizes"""
    img = tile()
    img = ai.over(img, ai.layer(RIM, np.clip(ai.blur(mask, 9) * 0.6, 0, 1)))
    return ai.over(img, ai.layer(GLYPH, mask))


def app_icon(src, name):
    # crisp two-tone cut of the app's artwork: stays legible from 16 px up, whatever the source colours
    mask, _tone = ai.threshold_glyph(src)
    return glyph_icon(mask, name)


def folder_icon(emblem, name):
    img = ai.empty()
    f, m = ai.squircle(HALF)
    back = ai.FOLDER_BACK
    front = ai.FOLDER_FRONT
    img = ai.over(img, ai.layer(TILE_BOTTOM * 1.6, back))
    img = ai.over(img, ai.layer(RIM, np.clip(ai.blur(back, 2) - back, 0, 1) * 2.0))
    t = (ai.V + 1) / 2
    body = TILE_TOP[None, None, :] * 1.5 * (1 - t[..., None]) + TILE_TOP[None, None, :] * t[..., None]
    img = ai.over(img, ai.layer(np.clip(body, 0, 1), front))
    img = ai.over(img, ai.layer(RIM, np.clip((ai.blur(front, 1.5) - front) * 3.0, 0, 1) * front + 0 * m))
    if emblem is not None:
        e = np.roll(emblem, int(ai.N * 0.08), axis=0)          # sit on the front flap
        img = ai.over(img, ai.layer(GLYPH, e * 0.9))
    return img


def place_icon(emblem, name):
    return glyph_icon(emblem, name)


# ---------------------------------------------------------------- hand-drawn glyphs
# Where the automatic conversion of an app's icon reads badly, draw its glyph by hand (thick strokes,
# simple shapes, clear gaps) and list it in CUSTOM.  The app's own icon is always drawn this way.
def _mask(draw, n):
    s = skia.Surface(n, n)
    cv = s.getCanvas()
    cv.clear(skia.Color4f(0, 0, 0, 0))
    draw(cv, n)
    return s.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[..., 3].astype(np.float32) / 255


def control_panel(n):
    """Animated Wallpaper's own icon: a globe with an orbit, two pins and two sliders, as line art."""
    def draw(cv, n):
        k = n / 512.0

        def P(stroke=None):
            p = skia.Paint(AntiAlias=True, Color4f=skia.Color4f(1, 1, 1, 1))
            if stroke:
                p.setStyle(skia.Paint.kStroke_Style)
                p.setStrokeWidth(stroke * k)
                p.setStrokeCap(skia.Paint.kRound_Cap)
            return p
        cx, cy, R = n / 2, n * 0.45, 96 * k
        cv.drawCircle(cx, cy, R, P(13))
        for j in (-1, 0, 1):
            y = cy + j * R * 0.5
            hw = math.sqrt(max(R * R - (y - cy) ** 2, 0))
            cv.drawLine(cx - hw + 6 * k, y, cx + hw - 6 * k, y, P(8))
        cv.drawOval(skia.Rect.MakeLTRB(cx - R * 0.45, cy - R, cx + R * 0.45, cy + R), P(8))
        cv.save()
        cv.translate(cx, cy)
        cv.rotate(-18)
        cv.drawOval(skia.Rect.MakeLTRB(-R * 1.6, -R * 0.42, R * 1.6, R * 0.42), P(10))
        cv.drawCircle(R * 1.47, -R * 0.18, 15 * k, P())
        cv.restore()
        for (u, v) in ((-0.35, -0.42), (0.3, -0.12)):
            px, py = cx + u * R, cy + v * R
            tx, ty = px + u * 70 * k, py - 50 * k
            cv.drawLine(px, py, tx, ty, P(9))
            cv.drawCircle(tx, ty, 15 * k, P())
        for y, f in ((n * 0.74, 0.32), (n * 0.83, 0.68)):
            x0, x1 = n * 0.27, n * 0.73
            cv.drawLine(x0, y, x1, y, P(9))
            cv.drawCircle(x0 + (x1 - x0) * f, y, 19 * k, P())
    return _mask(draw, n)


def cross_on_hill(n):
    """The Life (Bible app, org.biblemulti.thelife): a bold cross standing on a hill, with the path
    leading up to it.  Its own icon is a thin neon outline that every automatic conversion turns into
    a blob, so it is always drawn by hand.  Restyle the tile around it, keep the shape.  The hill is
    the user's choice for this app only: other crosses get no hill (spec section 10.4)."""
    def draw(cv, n):
        w = skia.Paint(AntiAlias=True, Color4f=skia.Color4f(1, 1, 1, 1))
        u = n / 512.0
        cx = n / 2
        # hill: a wide dome low in the tile
        hill = skia.Path()
        hill.moveTo(cx - 150 * u, 372 * u)
        hill.quadTo(cx, 250 * u, cx + 150 * u, 372 * u)
        hill.close()
        cv.drawPath(hill, w)
        # the path up the hill, cut out of the dome
        cut = skia.Paint(AntiAlias=True, BlendMode=skia.BlendMode.kClear)
        road = skia.Path()
        road.moveTo(cx - 34 * u, 376 * u)
        road.lineTo(cx - 5 * u, 300 * u)
        road.lineTo(cx + 5 * u, 300 * u)
        road.lineTo(cx + 34 * u, 376 * u)
        road.close()
        cv.drawPath(road, cut)
        # a gap between hill and cross, then the cross itself: thick, rounded, clearly a cross at 32 px
        cv.drawRect(skia.Rect.MakeLTRB(cx - 60 * u, 286 * u, cx + 60 * u, 300 * u), cut)
        cv.drawRoundRect(skia.Rect.MakeLTRB(cx - 19 * u, 122 * u, cx + 19 * u, 290 * u), 7 * u, 7 * u, w)   # upright
        cv.drawRoundRect(skia.Rect.MakeLTRB(cx - 64 * u, 170 * u, cx + 64 * u, 206 * u), 7 * u, 7 * u, w)   # beam
    return _mask(draw, n)


CUSTOM = {"io.github.animatedwallpaper.ControlPanel": control_panel,
          "org.biblemulti.thelife": cross_on_hill}
