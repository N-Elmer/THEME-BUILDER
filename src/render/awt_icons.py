"""Helpers for a theme pack's icons/style.py  (import awt_icons as ai).

Everything works on float32 arrays over an N x N master canvas (N = 512):
  image  (N, N, 4) straight-alpha RGBA, values 0..1
  mask   (N, N)    alpha/coverage, values 0..1
U, V are coordinate grids in -1..1 (x right, y down), handy for analytic shapes.

    ai.hexf("#2f9a8b")            -> RGB triple
    ai.layer(rgb, mask)           -> image of one flat colour with that alpha
    ai.over(dst, src)             -> src composited over dst
    ai.blur(array, sigma_px)      -> gaussian blur of a mask or an image
    ai.squircle(half)             -> (field, mask) of a rounded-square tile; field is 1.0 at the edge
    ai.ring(field, at, width_px, half) -> mask of a line along field == at (rims, neon tubes)
    ai.lum(image), ai.norm_lum(image)  -> luminance; contrast-stretched luminance of the opaque part
    ai.seed_of(name)              -> stable per-icon integer, for texture offsets
    ai.FOLDER_BACK, ai.FOLDER_FRONT -> masks of a folder's back panel (with tab) and front flap
    ai.threshold_glyph(src)       -> crisp 2-tone (mask, tone) from any app icon (the stencil method)
    ai.tinted_glyph(src, rgb)     -> the app icon recoloured to one hue, keeping its shading (image)

The template's icons/style.py (assets/builder/template) is a complete, plain style to start from.
"""
import numpy as np

from src.render import icons as _bt
from src.render.icons import (N, SIZES, U, V, XX, YY, hexf, blur, over, layer, squircle, ring, lum, norm_lum,
                              seed_of, place)

FOLDER_BACK, FOLDER_FRONT = _bt.BACK, _bt.FRONT

__all__ = ["FOLDER_BACK", "FOLDER_FRONT", "N", "SIZES", "U", "V", "XX", "YY", "hexf", "blur", "over", "layer", "squircle", "ring", "lum",
           "norm_lum", "seed_of", "place", "threshold_glyph", "tinted_glyph", "empty"]


def empty():
    return np.zeros((N, N, 4), np.float32)


def threshold_glyph(src):
    """(mask, tone): the icon's shape as a crisp stencil cut with an adaptive threshold, so light,
    dark and multi-colour icons all stay legible at 16-48 px.  tone (0..1) keeps a little shading."""
    return _bt.threshold_glyph(src)


def tinted_glyph(src, rgb):
    """the source icon in a single hue: its luminance drives brightness, its alpha is kept"""
    L = norm_lum(src)
    col = np.asarray(rgb, np.float32)[None, None, :] * (0.45 + 0.55 * L[..., None])
    return np.concatenate([np.clip(col, 0, 1), src[..., 3:4]], -1).astype(np.float32)
