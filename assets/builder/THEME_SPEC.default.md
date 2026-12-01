# Animated Wallpaper theme specification

You are building a complete desktop theme for an Ubuntu 24.04 (GNOME 46, X11) laptop from one
reference picture and a short request from the user. A theme here is not a colour scheme. It is an
animated 3D wallpaper made from the picture, plus a desktop that matches it everywhere: top bar,
menus, dock, app windows, terminal, and every app and folder icon.

The app ships no themes: every theme is built from the user's own picture. Two earlier themes,
called **Glass** and **Concrete** below, took many rounds of correction to get right. Their files are
not part of the app; this document records what was learned from them, so that you reach the same
quality in one pass.
Read all of it before you write anything.

## Contents

1. What you are given and what you must deliver
2. The quality bar and two worked examples
3. Workflow
4. Design brief: reading the picture
5. The pack: files and `theme.json`
6. Animated wallpaper
7. GNOME Shell CSS (top bar, menus, dock)
8. App window colours (GTK4 and GTK3)
9. Terminal colours
10. Icons
11. Dock
12. Shared behaviour you must not re-implement or break
13. The every-theme rule
14. Verification checklist
15. What to tell the user at the end
16. Safety and conduct
17. Quick reference: commands and paths

---

## 1. What you are given and what you must deliver

`APP` means the app's program folder and `DATA` its data folder. Their exact paths on this
computer are written in `REQUEST.md`. The command `animated-wallpaper` is on your PATH.

You start in a build workspace, `DATA/builds/<id>-<timestamp>/`, containing:

| File | What it is |
|---|---|
| `reference.<ext>` | The user's picture. The whole theme is derived from it. |
| `REQUEST.md` | The user's prompt, the theme's display name and its id, and the `APP` and `DATA` paths. |
| `THEME_SPEC.md` | This document (the user may have edited it; their edits win). |

You must create `./pack` in that workspace, make `animated-wallpaper pack validate ./pack` pass, review your
own output visually, then install it with `animated-wallpaper pack install ./pack`.

Work only inside the workspace. Everything theme-specific lives in the pack. You do not edit the
app's own files under `APP` (see sections 12 and 13).

The user's taste decides. Where `REQUEST.md` says something specific (a mood, a colour, "less
clutter", "make the sun teal"), it overrides the defaults in this document.

---

## 2. The quality bar and two worked examples

### 2.1 What "done" looks like

- The wallpaper is the picture brought to life: its own shapes move, glow, orbit, light up. It
  looks like a rendered 3D scene with real lighting, depth, bloom and motion blur, not a 2D
  effect laid over a photo and not a slideshow.
- The loop is 30 seconds and you cannot see where it restarts.
- Every surface of the desktop uses the theme's colours. Nothing is left in stock Ubuntu grey,
  orange or blue unless that is the theme's colour.
- Every icon in the dock, app grid and file manager belongs to one family: same tile, same
  treatment, each one recognisable at dock size.
- Text is easy to read everywhere. Small labels are never dim.
- Switching to another theme and back changes everything, with no leftovers from the other theme.
- It is cheap to run: it plays at about 5 to 6 percent of one CPU core with GPU decoding.

### 2.2 Two worked examples

Neither ships with the app. They are described so that their values in the tables below make sense.

**Glass** (teal glass, holographic). A large spinning hologram globe, centred, with pins and labels,
satellites with trails, orbital rings, twinkling stars and a light-teal sun. Desktop: smoked
teal-black glass, mint text, teal borders.

**Concrete** (concrete, paint, orange neon). A photograph of a painted symbol on a concrete wall,
turned into a 3D scene: the painted plates lift off, tilt open, swirl a full turn and slam back
with a dust cloud; a glass neon tube traces the symbol and spills orange light on the wall.
Desktop: a strip of the real concrete as the top bar, navy surfaces, orange borders, white paint
icons.

Use only the user's own picture as material. Never put a company's or a product's logo or
trademark into a theme (including the logo of the operating system), even when the picture shows
one: leave it out of the hero, the icons and the shell pictures, and say so in the report.

The scaffold (`animated-wallpaper pack new`) gives you a plain, working teal-glass pack to redesign:
shell CSS, GTK3 title bar, colours, and an icon style with a hand-drawn glyph.

### 2.3 What made them good (and what was rejected on the way)

These are the corrections the user asked for. Treat each as a rule.

- "Animated" means the picture's own elements move. Cross-fading between images was rejected.
- A flat 2D animation was accepted only as a first experiment. The user then asked for "higher
  graphics, 3D, the highest possible level" while keeping the same choreography.
- Clutter was rejected. A wallpaper full of stat cards and charts was replaced by one prominent
  centred subject with supporting motion around it.
- An element in an off-theme colour was rejected (a warm orange sun in a teal scene). Every
  element takes the theme's palette.
- Bare elements were rejected: if something has markers (pins), every marker gets its label.
- Dim small text was rejected. Chart labels, dates and scales had to be made larger and brighter.
- Text the user did not ask for was rejected. Do not add captions, taglines or credits.
- A grid texture inside the top bar was rejected for the glass theme: "just leave the colour".
- Stock-grey buttons inside a themed menu were rejected (lock, power, settings, battery pill).
- A coloured glow around windows and menus was rejected. Coloured borders are fine.
- Icons that turned into blobs were rejected. Each icon must read as what it is. A Bible app's cross
  turned into a blob more than once: Christian crosses are drawn by hand, bold (section 10.4).
- A change that worked in one theme but not the other was rejected, repeatedly. See section 13.
- Quality must not be traded away for battery. Efficiency changes are welcome only when the look
  stays the same.

---

## 3. Workflow

Follow these steps in order. Do not skip the reviews.

1. **Read** `REQUEST.md`, then look at `reference.<ext>` (open the image, do not guess from the
   file name).
2. **Write a design brief** to `./BRIEF.md` (section 4). Keep it to one page.
3. **Pick the accent**: run `animated-wallpaper pack accents`, choose a free one (section 5.3).
4. **Scaffold**: `animated-wallpaper pack new ./pack --id <id> --name "<Name>" --accent <accent>`.
5. **Build the wallpaper** (section 6). Render single preview frames first, look at them, fix,
   and only then render the full video.
6. **Write the shell CSS** (section 7).
7. **Fill in the app window colours and GTK3 CSS** (section 8).
8. **Fill in the terminal colours** (section 9).
9. **Write the icon style** (section 10), render the contact sheet, look at it, fix blobs.
10. **Fill in the dock colours** (section 11).
11. **Validate**: `animated-wallpaper pack validate ./pack`. Fix everything it reports.
12. **Review visually** (section 14). You must open and look at your own stills and contact sheet.
13. **Install**: `animated-wallpaper pack install ./pack`.
14. **Report** to the user (section 15).

Ask the user a question only when you are genuinely blocked: the picture cannot be opened, the
request contradicts itself, or no free accent is anywhere near the theme's colour. Otherwise make
the sensible choice, say what you chose in the final report, and keep going.

Budget your time. The wallpaper is most of the work and most of the result. Do not spend it on
exotic extras while the basics (loop seam, legibility, icon family) are unchecked.

---

## 4. Design brief: reading the picture

Write `./BRIEF.md` with these parts.

**Subject.** What is the picture of, and which single element is the hero? In Glass it is the
globe; in Concrete it is the painted symbol on the wall. One hero, centred or clearly placed, large.

**Palette.** Extract it from the pixels, do not eyeball it:

```python
from PIL import Image
im = Image.open("reference.jpg").convert("RGB").resize((256, 160))
q = im.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
pal = q.getpalette()[:24]
counts = sorted(q.getcolors(), reverse=True)
for n, idx in counts:
    r, g, b = pal[idx*3:idx*3+3]
    print(f"{n:6d}  #{r:02x}{g:02x}{b:02x}")
```

From it, name these roles and give each a hex value:

| Role | Use | Glass | Concrete |
|---|---|---|---|
| Deep background | window and menu surfaces | `#061513` | `#0b1320` |
| Raised surface | title bars, popovers | `#0a201c` | `#121c2c` |
| Primary accent | checked controls, selection | `#2f9a8b` | `#e95420` |
| Bright accent | borders, lines, glows, cursor | `#5ee6d2` | `#ff7a2e` |
| Text | body text | `#d6f5ef` | `#e8edf3` |
| Highlight text | titles, numbers | `#e2fff9` | `#ffffff` |

Surfaces are very dark tints of the picture's dominant hue (lightness roughly 5 to 12 percent).
The bright accent is the most saturated, lightest colour that still belongs to the picture.
Text is near-white with a slight tint of the theme hue.

**Material.** What are things made of? Glass: glass and light. Concrete: concrete, chipped paint,
neon. The material decides the icon tile, the menu background and the wallpaper's shading.

**Motion plan.** List what moves, each with its period, so the loop closes (section 6.5). For
example: "hero rotates once per 30 s; three satellites complete 2, 3 and 5 orbits; stars twinkle
with whole-number cycle counts; a light sweeps twice."

**What the user asked for.** Quote the request and say how each part is met.

---

## 5. The pack: files and `theme.json`

### 5.1 Layout

```
pack/
  theme.json
  wallpaper.mp4            seamless loop (section 6)
  preview.png              optional 1280x800 still of the wallpaper
  shell/shell.css          GNOME Shell CSS, WITHOUT an @import line
  shell/*.png              optional textures used by shell.css
  gtk/gtk3.css             title-bar colours for GTK3 apps
  icons/style.py           icon tile renderer (section 10)
  render/                  the wallpaper renderer sources (strongly preferred)
```

`shell.css` must not contain `@import`. The installer prepends the import of the matching Yaru
base theme. Reference images in `shell/` by bare file name, for example `url("panel.png")`.

Keep the renderer in `render/`, runnable as `python render.py video OUT.mp4`, so the wallpaper
can be re-rendered later (for a different frame rate, a different screen, or after a fix). It must
read its size, frame rate and GPU from the environment (section 6.2), because
`animated-wallpaper pack render` re-renders it that way for another screen.

### 5.2 `theme.json` (schema 1)

```json
{
  "schema": 1,
  "id": "aurora",
  "name": "Aurora",
  "description": "one line",
  "scheme": "dark",
  "accent": "purple",
  "wallpaper": {"video": "wallpaper.mp4", "render": "render/render.py"},
  "shell": {"css": "shell/shell.css"},
  "gtk3_css": "gtk/gtk3.css",
  "gtk4_colors": {
    "accent_color": "#..", "accent_bg_color": "#..", "accent_fg_color": "#..",
    "window_bg_color": "#..", "window_fg_color": "#..",
    "view_bg_color": "#..", "view_fg_color": "#..",
    "headerbar_bg_color": "#..", "headerbar_fg_color": "#..",
    "headerbar_border_color": "#..", "headerbar_backdrop_color": "#..",
    "headerbar_shade_color": "rgba(0, 0, 0, 0.45)",
    "sidebar_bg_color": "#..", "sidebar_fg_color": "#..",
    "sidebar_backdrop_color": "#..", "sidebar_shade_color": "rgba(0, 0, 0, 0.35)",
    "secondary_sidebar_bg_color": "#..", "secondary_sidebar_fg_color": "#..",
    "card_bg_color": "rgba(r, g, b, a)", "card_fg_color": "#..",
    "card_shade_color": "rgba(0, 0, 0, 0.40)",
    "dialog_bg_color": "#..", "dialog_fg_color": "#..",
    "popover_bg_color": "#..", "popover_fg_color": "#..",
    "popover_shade_color": "rgba(0, 0, 0, 0.40)",
    "thumbnail_bg_color": "#..", "thumbnail_fg_color": "#..",
    "shade_color": "rgba(0, 0, 0, 0.42)",
    "line": "#.."
  },
  "dock": {"background": "#rrggbb", "opacity": 0.7,
           "indicator": "#rrggbb", "indicator_border": "#rrggbb"},
  "terminal": {
    "background": "#..", "foreground": "#..",
    "palette": ["16 hex colours, ANSI order"],
    "cursor_background": "#..", "cursor_foreground": "#..",
    "highlight_background": "#..", "highlight_foreground": "#.."
  },
  "icons": {"style": "icons/style.py"}
}
```

Rules:

- `id`: lowercase letters, digits and hyphens, 2 to 24 characters. Not a command word (`default`,
  `list`, `next`, `status`...). Use the id given in `REQUEST.md`.
- `scheme`: `"dark"` is the tested path. Use `"light"` only if the user asks for a light theme,
  and say in your report that the light path is less tested.
- `line` is the 1 px divider drawn under window title bars. Use the bright accent.
- Colours are `#rrggbb` unless the template shows `rgba(...)`.

### 5.3 The accent

The system has ten accent colours. A theme owns exactly one, and it must not be in use by another
installed theme. Run `animated-wallpaper pack accents` to see which are free.

| Accent | Colour | Owner |
|---|---|---|
| `bark` | olive-grey | free unless listed as taken |
| `blue` | blue | free unless taken |
| `default` | orange | |
| `magenta` | magenta | free unless taken |
| `olive` | green | free unless taken |
| `prussiangreen` | teal | |
| `purple` | violet | free unless taken |
| `red` | red | free unless taken |
| `sage` | grey-green | free unless taken |
| `viridian` | emerald | free unless taken |

The accent is the switch that makes open app windows change to your theme's colours live, so it
is required and must be unique. It also colours a few stock controls. Pick the free accent
closest in hue to your primary accent colour. If none is close, pick the least wrong one and say
so in the report; your `gtk4_colors` still set the exact colours.

---

## 6. Animated wallpaper

### 6.1 What to make

Animate the picture's own elements. Rebuild the picture as a 3D scene: geometry for its shapes,
materials for its surfaces, lights where the picture has light. Then add motion that suits it.

- One hero, large, centred or clearly placed. Supporting motion around it.
- Real depth: perspective, parallax, shadows or ambient occlusion, light that falls on things.
- Light that glows: emissive parts bloom. Moving things have motion blur.
- Something is always moving somewhere, but slowly. This is a wallpaper, not a trailer.
- Low clutter. No panels, cards or charts unless the user asks for data on screen.
- No text baked into the video unless the picture itself contains it or the user asks. Never
  bake in anything that needs to stay current (clock, date, live numbers).
- Keep the left edge calm. The dock floats on the left; desktop icons sit at the bottom right.
  Do not put the hero or fine detail under them.
- Every element uses the theme palette. Check each new element against the palette before you
  keep it.

### 6.2 The rendering stack that works

Use the app's drawing environment, `DATA/venv` (`DATA/venv/bin/python`). It has `moderngl`, `numpy`,
`scipy`, `skia-python` and `Pillow`. `ffmpeg` is on the PATH.

| Part | Tool | Notes |
|---|---|---|
| 3D scene | `moderngl`, headless over EGL | `moderngl.create_context(standalone=True, backend="egl", device_index=dev, require=430)` |
| Shading | GLSL fragment shader on a full-screen triangle | ray marching / signed-distance fields, analytic lights |
| Glow | bloom pyramid | downsample chain with a brightness threshold, then additive upsample |
| Motion blur and anti-aliasing | temporal supersampling | render several sub-frames per frame with sub-pixel jitter and time offsets, average them |
| 2D overlays (labels, lines, small shapes) | `skia-python` | draw to RGBA layers, upload as textures, composite in the shader |
| Encoding | `ffmpeg` fed raw RGB over a pipe | see 6.6 |

Device index: never hard-code one. EGL numbers its devices differently on every computer, and
even between boots (on the reference laptop `1` is a broken second entry for the NVIDIA card and
the Intel graphics is `2`). Ask the app instead:

```
eval "$(animated-wallpaper gpu render-env)"      # sets GL_DEVICE, W, H (and WIDTH, HEIGHT)
animated-wallpaper gpu                           # the cards of this computer, for the report
```

`render-env` picks the separate graphics card on mains power (fast: a full render takes about 2 to
5 minutes on the reference NVIDIA card) and the integrated one on battery (about 6 minutes or
more), and gives the size of the largest monitor. Your renderer reads them, with these exact names
and defaults:

```python
W, H = int(os.environ.get("W", "2560")), int(os.environ.get("H", "1600"))
FPS = int(os.environ.get("FPS", "20"))
dev = int(os.environ.get("GL_DEVICE", "0"))
```

Author the scene for any size: place things in fractions of `W` and `H` (or scale from one
reference height), never in fixed pixels, so a re-render at another size looks the same.

Check which GPU you got: print `ctx.info["GL_RENDERER"]` once. If it says `llvmpipe`, you are in a
sandbox that hides the graphics card (Codex runs commands in one). Software rendering takes hours, so
do not render the video that way: ask the user to approve running the render command outside the
sandbox. Stills for checking can be rendered either way.

Structure the renderer like this:

```
scene_setup()            build data once (shared with overlay workers)
overlay(t) -> layers     skia: content layer + emissive glow layer, for time t
class Renderer           GL context, programs, framebuffers
  frame(t, layers)       sub-frame loop -> resolve -> composite overlays -> bloom -> tone map -> RGB bytes
main(argv)
  preview OUTDIR f1 f2   render chosen frames to PNG (use this constantly)
  video OUT.mp4          render every frame and pipe to ffmpeg
```

### 6.3 Per-frame pipeline

1. Accumulate `NSUB` sub-frames into a float framebuffer with additive blending. Each sub-frame
   uses a jittered pixel offset and a time `t + (k/NSUB - 0.5) * SHUTTER / FPS`. Glass uses
   `NSUB = 4`; Concrete uses 16 with `SHUTTER = 0.5` because it has fast motion.
2. Resolve (divide by `NSUB`).
3. Composite the skia overlay layers. Keep a separate "glow" layer for emissive overlay parts and
   add it into the HDR buffer so overlays bloom like the 3D scene.
4. Bloom: downsample chain, threshold on the first level only, additive upsample, add a small
   fraction back (`0.06` in Glass).
5. Tone map (filmic shoulder), convert to 8-bit RGB, read back.

### 6.4 Lessons that cost time. Do these from the start.

- **Fork the worker pool before creating the GL context.** Create
  `multiprocessing.get_context("fork").Pool(...)` for the skia overlay jobs first, then the
  moderngl context. Forking after a GL context exists breaks the context.
- **Guard every `pow()` base.** `pow(x, y)` with negative `x` is undefined in GLSL and produces
  NaN. Write `pow(max(x, 0.0), y)` or `pow(clamp(x, 0.0, 1.0), y)` every time.
- **Kill NaNs before bloom.** One NaN pixel spreads through the bloom pyramid and blacks out or
  whites out a large area. Sanitise before the first downsample
  (`if (any(isnan(c)) || any(isinf(c))) c = vec3(0.0);`).
- **Threshold the bloom.** Without a threshold (about `0.85` on the first downsample level) the
  bloom washes the whole image out to grey.
- **Skia gives premultiplied alpha only if you ask.** Read layers back with
  `toarray(colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kPremul_AlphaType)` and composite
  as premultiplied. Mixing straight and premultiplied gives dark or bright fringes.
- **Do not rely on fonts having a glyph.** Arrows, triangles and symbols may be missing and
  render as boxes. Draw them as paths.
- **Do not leave stray uniforms.** A uniform left at zero (for example an inverse sample count)
  silently produces a black frame. Set every uniform each pass.
- **Preview frames in a batch, not one by one.** The GPU clocks down between isolated frames, so
  single frames look slow. Continuous rendering runs at several frames per second.
- **Never poll `nvidia-smi`.** It wakes the NVIDIA card and raises the laptop's draw by more than
  20 W while it is awake.
- **Check power before a long render.** `animated-wallpaper gpu` says "on battery" or "on mains power". On battery,
  prefer the Intel device, or tell the user the render is waiting for mains.
- **Small or missing map shapes need a fallback.** If you draw from a dataset (countries, stars),
  check that the items you need exist in it; give missing ones explicit coordinates.
- **Labels must not collide.** When labels follow moving points, test candidate positions and
  move or fade a label that would overlap a bigger one or a reserved area.

### 6.5 Making the loop seamless

The video is 30.0 seconds and restarts with no blend. So the scene at `t = 30` must equal the
scene at `t = 0` exactly.

- Drive everything from a phase `p = (t / T) mod 1`.
- Every periodic motion completes a **whole number** of cycles in 30 s: rotations, orbits,
  sweeps, pulses. Use integer multipliers of `2 * pi * p`.
- Random flicker (twinkling stars, sparks) is a sum of sines with integer cycle counts and random
  phases, never a random number per frame.
- Noise that drifts must drift along a closed path (sample it on a circle in noise space).
- One-shot events (a slam, a burst) must start and finish inside the loop, with the scene back at
  rest before `t = 30`.
- Sub-frame times wrap too: use `(ts / T) mod 1` so motion blur at the last frame samples the
  start of the loop.

### 6.6 Output rules

| Property | Value |
|---|---|
| Resolution | the largest monitor's native resolution (`W` and `H` from `animated-wallpaper gpu render-env`; the reference machine is 2560x1600) |
| Frame rate | 20 fps |
| Length | exactly 30.0 s, 600 frames |
| Codec | H.264, `yuv420p` |
| Encoder | `libx264 -preset slow -crf 18 -tune animation` |
| Container | MP4 with `-movflags +faststart` |
| Audio | none |

Encoder command (raw frames on stdin):

```
ffmpeg -loglevel error -y -f rawvideo -pix_fmt rgb24 -s {W}x{H} -r 20 -i - \
  -c:v libx264 -preset slow -crf 18 -tune animation -pix_fmt yuv420p \
  -movflags +faststart OUT.mp4
```

If `ffmpeg -encoders` lists no `libx264` (Fedora's own `ffmpeg-free`), use `-c:v libopenh264 -b:v 12M`
instead (and say so in the report: the user can install the full ffmpeg from RPM Fusion for x264).

Render to a hidden name such as `.wallpaper.rendering.mp4` and rename when it is complete, so a
half-written file is never picked up.

20 fps is deliberate. With the sub-frame motion blur above, it looks the same as 30 fps and costs
about a third less to play. Do not render at 30 and drop frames afterwards: that breaks the
motion-blur cadence. Set the frame rate in the renderer.

Do not use AV1 (it decodes on the CPU here) and do not lower the resolution (text and fine lines
blur).

### 6.6.1 Other screens

The player fills every monitor with the video at the video's own shape: when a monitor's shape
differs (a 16:9 monitor, a square one, a portrait one), the video is enlarged until it covers the
monitor and the overflow is cut off evenly on both sides. Nothing is ever stretched. So keep the
hero and anything that must stay whole inside the middle 80 percent of the width and of the height.
A monitor of the same shape but another size shows the video scaled; the user can re-render it for
their screen with `animated-wallpaper pack render`.

### 6.7 Battery rules that do not cost quality

Playback cost comes mostly from how often the screen is repainted, then from how much of the
picture changes per frame.

- 20 fps, as above.
- Where it does not hurt the look, keep large areas still. A static, slightly textured background
  with a moving hero is cheaper than a full-screen drifting gradient. Do not remove motion the
  design needs.
- Avoid full-screen per-pixel flicker (film grain, constant noise). It multiplies the bitrate.
  Concrete's file is 87 MB (about 23 Mbit/s) for this reason; Glass's is 35 MB (about 9 Mbit/s).
  Aim for under 15 Mbit/s unless the scene truly needs more.
- Decoding is done by the GPU by default and you do not configure it.

### 6.8 Verify the wallpaper yourself

Do all of these and look at the results.

```
# stills at several moments
for t in 0 5 12 20 27; do
  ffmpeg -loglevel error -y -ss $t -i wallpaper.mp4 -frames:v 1 still_$t.png
done

# properties
ffprobe -v error -show_entries stream=codec_name,pix_fmt,width,height,r_frame_rate,nb_frames \
        -show_entries format=duration,bit_rate -of default=nw=1 wallpaper.mp4

# loop seam: last frame against first frame
ffmpeg -loglevel error -y -i wallpaper.mp4 -vf "select=eq(n\,0)" -frames:v 1 first.png
ffmpeg -loglevel error -y -sseof -0.06 -i wallpaper.mp4 -frames:v 1 last.png
```

Compare `first.png` and `last.png` numerically. The difference between them must be about the
same as the difference between two neighbouring frames in the middle of the video. If it is
several times larger, something does not complete a whole cycle.

Open the stills and check them against section 2.3: one clear hero, theme colours only, no dim
small text, calm left edge, nothing that looks like a rendering fault (black patches, blown-out
white areas, hard-edged squares, banding).

---

## 7. GNOME Shell CSS (top bar, menus, dock)

`shell/shell.css` restyles the shell on top of the stock Yaru theme. Start from
the template's `shell/shell.css` (the scaffold puts it in your pack) and change every colour. Style **every** group below; a missed group stays stock grey and the user
will see it.

### 7.1 Selector groups

| Group | Selectors | What to set |
|---|---|---|
| Top bar | `#panel` | background colour (translucent, 0.6 to 0.86 alpha), optional bottom border |
| Top bar buttons | `#panel .panel-button` and `:hover`, `:active`, `:checked`, `:focus` | text colour; hover and active backgrounds; an inset bottom line in the accent |
| Clock | `#panel .clock-display` | highlight text colour, bold |
| Menus and quick settings | `.popup-menu-content, .quick-settings` | surface colour (about 0.95 alpha), 1 px accent border, radius 12 to 16 px, `box-shadow: none` |
| Menu items | `.popup-menu-item:hover`, `:focus`, `.selected`; `.popup-separator-menu-item .popup-separator-menu-item-separator` | hover background, separator colour |
| Quick toggles | `.quick-toggle`, `:hover`, `:checked`; `.quick-toggle-menu` | unchecked: faint accent glass with border; checked: primary accent with contrasting text |
| Quick settings system buttons | `.quick-settings .icon-button`, `.quick-settings .power-item`, `.quick-settings .button`, and `:hover`, `:active`, `:checked` | same glass as an unchecked toggle. Without this the screenshot, settings, lock and power buttons and the battery pill stay stock dark grey |
| Flat icon buttons | `.quick-settings .icon-button.flat`, `:hover` | transparent background, accent icon colour (these are the slider icons) |
| Toggle icons and arrows | `.quick-toggle-icon`, `.quick-toggle:checked .quick-toggle-icon`, `.quick-toggle-arrow`, `:hover`, `:checked`, `:checked:hover` | accent icon colour; arrow part matches the toggle |
| Sliders | `.slider` | `-barlevel-active-background-color`, `-barlevel-background-color`, `-slider-handle-border-color` |
| Calendar and notifications | `.message, .events-button, .world-clocks-button, .weather-button`, `:hover`; `.calendar-today`; `.notification-banner` | card glass with border; today marker in primary accent |
| On-screen display | `.osd-window`, `.osd-window .level` | surface, border, level colour |
| Window switcher | `.switcher-list`, `.switcher-list .item-box:hover`, `:selected` | surface, border, selection |
| Dialogs | `.modal-dialog` | surface, border |
| Overview search | `.search-entry`, `:focus` | surface, border, text colour |
| Overview tiles | `.overview-tile:hover, .overview-tile:focus, .app-well-app:hover .overview-icon, .app-well-app:focus .overview-icon` | hover background |
| Dock bar | `#dashtodockContainer .dash-background` and the padding rules | see 7.3 |
| Dock icons | the `#dashtodockContainer .overview-tile` reset and the `.overview-icon` hover rules | see 7.3 |
| Lock screen | `.unlock-dialog-clock-time`, `.unlock-dialog-clock-date` | text colours |

### 7.2 Top bar

- Glass themes: a plain translucent colour. No image, no grid, no pattern. A 1 px bottom border
  in the bright accent is fine.
- Material themes: a real strip of the picture's material as `panel.png` (Concrete used a strip of
  the wall with a neon line along the bottom), with `background-size: cover`. Keep it dark
  enough that white text reads clearly on every part of it.

### 7.3 Dock

The dock is a floating, fully rounded bar on the left that hugs its icons. Copy this block and
change only the colours:

```css
#dashtodockContainer .dash-background { border: 1px solid rgba(R, G, B, 0.55); border-radius: 24px; }
#dashtodockContainer.left #dash, #dashtodockContainer.right #dash { padding-top: 6px; padding-bottom: 6px; }
#dashtodockContainer.left { padding-left: 8px; }
#dashtodockContainer.right { padding-right: 8px; }
#dashtodockContainer.bottom { padding-bottom: 8px; }
/* only the inner rounded highlight on hover, never the outer tile square */
#dashtodockContainer .overview-tile, #dashtodockContainer .overview-tile:hover,
#dashtodockContainer .overview-tile:focus, #dashtodockContainer .overview-tile:active,
#dashtodockContainer .overview-tile:selected, #dashtodockContainer .overview-tile:checked {
  background-color: transparent; box-shadow: none;
}
#dashtodockContainer .app-well-app:hover .overview-icon,
#dashtodockContainer .show-apps:hover .overview-icon { background-color: rgba(R, G, B, 0.16); }
#dashtodockContainer .app-well-app.focused .overview-icon { background-color: rgba(R, G, B, 0.34); }
```

The reset rule is required. The general `.overview-tile:hover` rule in 7.1 also matches dock
icons and paints a second, square highlight behind the rounded one. Without the reset every dock
icon shows two overlapping highlights.

Do not zero any side of the dock border. The bar floats, so it has a border all round.

### 7.4 Pitfalls

- **No large `box-shadow` on menus, quick settings, notifications or the OSD.** The shell draws a
  big blurred shadow as a hard-edged dark rectangle behind the rounded menu. Use
  `box-shadow: none`. Inset 1 to 2 px lines are fine.
- **No coloured glow around anything.** A coloured halo around windows and menus was explicitly
  rejected. Coloured 1 px borders are welcome.
- **The shell's CSS engine is limited.** No `transform`, no `filter` or blur, no gradients beyond
  simple `background-gradient-*`, no `:not()` chains. If a rule has no effect, the property is
  probably unsupported.
- **A theme reloads only when its name changes.** The installer and `animated-wallpaper theme` handle this.
  While you are still building, nothing is on the desktop yet: work from the template and the
  two reference files. To see an edit on the real desktop, run `animated-wallpaper pack install ./pack` again
  (it replaces the installed copy) and then `animated-wallpaper theme <id>`; do not try to reload the shell
  yourself.
- **Texture images must be opaque enough for text.** Check the top bar and a menu with white
  text over the lightest part of your texture.
- **Do not style the window focus hint.** The border flash around focused windows is turned off
  for all themes on purpose.

---

## 8. App window colours (GTK4 and GTK3)

### 8.1 GTK4 apps (Settings, Files, the control panel)

You only supply colours: the `gtk4_colors` block in `theme.json`. The installer applies them so
that they are exact in app windows and switch live when the theme changes. Do not write a
`gtk-4.0/gtk.css` yourself and do not touch `~/.config/gtk-4.0`.

How that works, so you know its limits: Ubuntu's app toolkit keeps one colour file per system
accent and re-reads it whenever the accent changes. Each theme owns one accent, and the installer
keeps a copy of that accent's file with your colours appended. That is why the accent must be one
of the ten system accents and must not be used by another installed theme, and why your
`accent_bg_color` should sit close to the accent you picked (buttons and switches in apps that
ignore theme colours still use the system accent itself). The substitution is switched on by a
session setting, so if the installer prints that live switching "starts at your next login", pass
that on to the user: until then, already-open app windows pick the colours up when they are next
opened.

How to choose them:

| Keys | Choose |
|---|---|
| `window_bg_color` | deep background |
| `view_bg_color` | slightly darker than the window (lists, text areas) |
| `headerbar_bg_color` | raised surface, slightly lighter than the window |
| `headerbar_backdrop_color` | between window and header bar (unfocused window) |
| `sidebar_bg_color`, `secondary_sidebar_bg_color`, `sidebar_backdrop_color` | between window and header bar; secondary a touch darker |
| `dialog_bg_color`, `popover_bg_color`, `thumbnail_bg_color` | raised surface or a touch lighter |
| `card_bg_color` | the primary accent at 0.05 to 0.10 alpha, or white at 0.05 |
| all `*_fg_color` | text colour; header bar may use highlight text |
| `accent_bg_color` | primary accent |
| `accent_color` | bright accent (must read as text on the window background) |
| `accent_fg_color` | text on the primary accent: very dark or white, whichever has more contrast |
| `headerbar_border_color`, `line` | bright accent |
| `*_shade_color` | keep the template values |

Contrast targets (WCAG ratio, compute them, section 14):

- body text on `window_bg_color`, `view_bg_color`, `sidebar_bg_color`: at least 7
- `accent_color` on `window_bg_color`: at least 4.5
- `accent_fg_color` on `accent_bg_color`: at least 4.5

Reference values:

| Key | Glass | Concrete |
|---|---|---|
| `accent_color` | `#5ee6d2` | `#ff8a4c` |
| `accent_bg_color` | `#2f9a8b` | `#e95420` |
| `accent_fg_color` | `#02110f` | `#ffffff` |
| `window_bg_color` | `#061513` | `#0b1320` |
| `window_fg_color` | `#d6f5ef` | `#e8edf3` |
| `view_bg_color` | `#04100e` | `#08101b` |
| `headerbar_bg_color` | `#0a201c` | `#121c2c` |
| `headerbar_fg_color` | `#e2fff9` | `#ffffff` |
| `headerbar_backdrop_color` | `#071815` | `#0e1726` |
| `sidebar_bg_color` | `#081b18` | `#0d1626` |
| `sidebar_fg_color` | `#cdeee8` | `#e1e7ee` |
| `secondary_sidebar_bg_color` | `#071815` | `#0c1422` |
| `card_bg_color` | `rgba(47, 154, 139, 0.09)` | `rgba(255, 255, 255, 0.05)` |
| `dialog_bg_color`, `popover_bg_color` | `#0b221e` | `#121c2c` |
| `line` | `#5ee6d2` | `#ff7a2e` |

The divider under title bars is drawn once under the whole top bar of a window, so the sidebar
and the main pane line up on the same pixel row. That is handled for you; you only choose `line`.

### 8.2 GTK3 apps (the terminal's title bar and other older apps)

`gtk/gtk3.css` is loaded live into GTK3 apps. Keep it to the title bar, exactly this shape:

```css
/* animated-wallpaper theme: <id> */
headerbar, .titlebar:not(headerbar) {
  background-color: #RAISED; background-image: none; color: #HIGHLIGHT_TEXT;
  border-color: rgba(R, G, B, 0.35); box-shadow: inset 0 -1px rgba(R, G, B, 0.70);
}
headerbar:backdrop, .titlebar:not(headerbar):backdrop { background-color: #BACKDROP; }
```

Rules:

- `background-image: none` is required; the stock theme paints a gradient there.
- The divider is the bright accent at 0.6 to 0.8 alpha. At 0.3 it reads as grey and the user
  will think it did not change.
- Use the same header colours as `headerbar_bg_color` and `headerbar_backdrop_color`.
- Do not restyle buttons, entries or anything else in this file.

---

## 9. Terminal colours

The `terminal` block sets the terminal's background tint, text colour, 16-colour palette, cursor
and selection. The terminal's transparency is the user's own setting and is never touched, so the
wallpaper shows through the background.

- `background`: the deep background colour.
- `foreground`: the body text colour.
- `cursor_background`: bright accent. `cursor_foreground`: deep background.
- `highlight_background`: primary accent. `highlight_foreground`: highlight text.

Palette, in ANSI order (0 to 7 normal, 8 to 15 bright):

| Slot | Name | Rule |
|---|---|---|
| 0, 8 | black, bright black | 0 is a little lighter than the background; 8 is a muted mid-tone of the theme hue (used for comments and hints, so it must be readable) |
| 1, 9 | red | stays red. Errors must look like errors |
| 2, 10 | green | the theme's main hue (this is the prompt in most shells) |
| 3, 11 | yellow | stays warm. Warnings must look like warnings |
| 4, 12 | blue | a second theme hue (directories in `ls`) |
| 5, 13 | magenta | a harmonising third hue |
| 6, 14 | cyan | a lighter relative of the main hue |
| 7, 15 | white, bright white | body text and highlight text |

Do not paint everything in one colour. Tools rely on the palette to tell things apart; the
green, blue and cyan family takes the theme's hues while red and yellow keep their meaning.

Contrast: every palette colour except slot 0 must reach at least 4.5 against `background`
(slot 8 at least 3). The palette is also used the other way round: `ls` highlights special
entries (other-writable folders, setuid files and the like) as slot 0 text on a slot 1 to 7
background, so slot 0 must reach at least 4.5 on each of colours 1 to 7 (`pack validate`
refuses below 3). Keep slot 0 dark and colours 1 to 7 bright. While a theme is applied, the app
writes a `~/.dircolors` that makes every `ls` highlight use slot 0 text (unless the user has their
own `~/.dircolors`); do not try to work around `ls` colours in the pack. Remember the wallpaper shows through, so also check the text colour against
the brightest region of your wallpaper darkened by the background at about 75 percent opacity.

Reference palettes:

```
Glass    #0b1a18 #e5636b #3fc1ab #d9c27a #3aa6c4 #8f9ff0 #4fd6c4 #c9dcd8
         #4c6b66 #ff8a8f #5ee6d2 #f2dc94 #7ad4f0 #b7c2ff #9af7ea #f0fffb
Concrete #0b1220 #e5484d #ff8a3d #f2c46d #6f9fd8 #b49be0 #8fc2e6 #d9dfe7
         #4a5873 #ff7b7f #ffb27a #ffd98f #9cc2f0 #d2bdf5 #bfe0f7 #ffffff
```

---

## 10. Icons

Every installed app (about 75), every folder type and places such as the trash get an icon in the
theme's style. You write one Python file that turns any source icon into a themed one; the
installer runs it over everything at sizes 16 to 512.

### 10.1 The API

`icons/style.py` is imported with `APP/src/render` on the path. It may `import awt_icons as ai`,
which gives you the helpers from `APP/src/render/icons.py`:

| Helper | Meaning |
|---|---|
| `ai.N` | master size, 512 |
| `ai.U`, `ai.V` | pixel coordinate grids, each `(N, N)`, running -1 to 1 |
| `ai.hexf("#rrggbb")` | float RGB triple |
| `ai.layer(rgb, alpha)` | make an `(N, N, 4)` float RGBA layer from a colour (or `(N, N, 3)` image) and an `(N, N)` alpha |
| `ai.over(dst, src)` | composite straight-alpha RGBA `src` over `dst` |
| `ai.blur(a, sigma)` | Gaussian blur of a mask or image |
| `ai.squircle(half)` | returns `(f, mask)`: a distance-like field that is 1 at the edge, and the anti-aliased mask of a rounded-square tile of half-size `half` |
| `ai.ring(f, at, width_px, half)` | a thin ring mask along the tile edge (rim lines, neon tubes) |
| `ai.lum(img)`, `ai.norm_lum(img)` | luminance, and luminance stretched to 0..1 over the icon's own range |
| `ai.seed_of(name)` | stable integer per icon name (for per-icon texture variation) |

| `ai.threshold_glyph(src)` | `(mask, tone)`: the app icon's shape as a crisp two-tone cut with an adaptive threshold; the reliable way to stay legible at 16 to 48 px |
| `ai.tinted_glyph(src, rgb)` | the app icon recoloured to one hue, keeping its shading and alpha (an RGBA image) |
| `ai.FOLDER_BACK`, `ai.FOLDER_FRONT` | masks of a folder's back panel with tab, and its front flap |
| `ai.empty()` | a fully transparent `(N, N, 4)` canvas |

All images are float arrays in 0..1 with straight (not premultiplied) alpha.

`animated-wallpaper pack new` gives you a working `icons/style.py` (a plain tinted-glass tile) that already
follows this API. Treat it as scaffolding to redesign, not as the finished style. If you define
`CUSTOM` but no `glyph_icon`, custom masks are drawn with `place_icon`.

You must define:

```python
def app_icon(src, name):
    """src: the original app icon, float RGBA (N, N, 4), already scaled to about 56 % and centred.
    Return the finished icon, float RGBA (N, N, 4)."""

def folder_icon(emblem, name):
    """emblem: (N, N) alpha mask of the folder's symbol (music note, download arrow...), or None."""

def place_icon(emblem, name):
    """trash, computer, network and similar non-folder places. emblem: (N, N) alpha mask."""
```

Optional:

```python
def glyph_icon(mask, name):
    """Put a hand-drawn (N, N) alpha mask on the tile. Used for CUSTOM entries."""

CUSTOM = {"icon-name": fn}      # fn(N) -> (N, N) alpha mask, drawn by hand
```

The scaffold's `icons/style.py` is a complete, plain style (a tinted-glass tile). Redesign it for this
theme; keep its API and its `CUSTOM` glyph for the app's own icon.

### 10.2 Design rules

- **One tile for everything.** Same shape (the squircle at `half = 0.84`), same background
  material, same rim. The family resemblance comes from the tile.
- **The tile is the theme's material.** Glass: dark glass, faint lattice, a sheen, a glowing rim,
  small corner ticks. Concrete: a patch of the actual concrete texture, bevelled, with an orange
  neon tube along the rim. Sample real texture from the reference picture where the theme has a
  material.
- **The glyph is recoloured into theme colours**, not pasted in its original colours. Two
  approaches that work:
  - *Tint by luminance* (Glass): map the source's dark-to-light range onto primary accent to
    highlight colour, keep the source alpha. Detail survives, hue is unified.
  - *Cut-out* (Concrete, `ai.threshold_glyph`): paint where the source is light, leave bare material where it is
    dark, with a soft edge.
- **Keep a margin.** The glyph arrives at about 56 percent of the tile. Do not enlarge it to the
  edge; the rim needs room.
- **Add depth sparingly.** A soft shadow or glow under the glyph (blur the alpha, composite under)
  lifts it off the tile.
- **Keep the outer glow tight.** A halo that extends far beyond the tile is clipped by the dock
  and reads as a smudge.

### 10.3 Legibility at small sizes

The dock shows icons at 48 px and lists show them at 16 to 32 px. A glyph that is fine at 512
can turn into a blob.

- **Use an adaptive threshold for cut-style glyphs.** A fixed luminance threshold turns dark
  icons into empty tiles and light icons into solid blobs. Take the threshold from the icon's own
  luminance distribution (`ai.threshold_glyph` paints the lightest 60 percent using a quantile, with a
  soft step), and fall back to the silhouette when the artwork is mostly dark.
- **Thin outlines disappear.** Neon-outline or hairline artwork does not survive any automatic
  conversion. Use a `CUSTOM` glyph for those.
- **Check the result at 48 px**, not just full size.

### 10.4 Review and fix: the contact sheet

```
animated-wallpaper pack icons-preview ./pack icons.png
```

Open `icons.png` and look at every icon. For each one ask: can I tell what app this is? Is it the
same family as its neighbours? Fix the style for general problems. For individual icons that
still fail, add a hand-drawn glyph:

```python
import numpy as np, skia

def _mask(draw, n):
    s = skia.Surface(n, n); cv = s.getCanvas(); cv.clear(skia.Color4f(0, 0, 0, 0))
    draw(cv, n)
    return s.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[..., 3].astype(np.float32) / 255

def cross_on_hill(n):
    def draw(cv, n):
        w = skia.Paint(AntiAlias=True, Color4f=skia.Color4f(1, 1, 1, 1)); u = n / 512.0
        ...                      # bold shapes, clear gaps, readable at 32 px
    return _mask(draw, n)

CUSTOM = {"org.biblemulti.thelife": cross_on_hill}
```

The scaffold's `icons/style.py` has complete examples (`control_panel` and `cross_on_hill`). Draw
custom glyphs with thick strokes (at least 30 px at master size), simple shapes and clear gaps.

**A Christian cross stays a prominent cross.** Bible, hymn, prayer and other Christian apps often
use a cross as their icon, frequently as thin neon or hairline artwork. Automatic conversion turns
that into a shapeless blob that only vaguely suggests a cross, and the user has rejected that blob
in more than one theme. When an app's icon is a cross, draw a `CUSTOM` glyph for it:

1. Make the cross the main element: a bold upright and beam (both at least 36 px thick at master
   size), the beam crossing about a third of the way down, centred, with clear space around it so
   it reads as a cross at 32 px.
2. Then add the other details of the app's own icon (a book, a dove, rays, music notes, a frame),
   simplified, smaller than the cross and separated from it by clear gaps, so the icon still reads
   as that app. Add only details the original icon has.

Look at the app's original icon before drawing (`animated-wallpaper pack icons-preview` shows the
automatic conversion; the original is in the app's icon theme or `.desktop` file).

**The Life (`org.biblemulti.thelife`)** is the user's own choice: a cross standing on a hill, with
the path cut into the hill (its original icon has a hill). The scaffold's `cross_on_hill` draws it;
keep that glyph and its `CUSTOM` entry, and restyle only the tile around it. The hill is particular
to this app: do not add a hill under other apps' crosses. Validation warns when the entry is
missing; that warning must be fixed.

Always give the control panel app (`io.github.animatedwallpaper.ControlPanel`) a clean icon in
your style (keep the scaffold's `CUSTOM` entry for it too). Its automatic conversion is poor; draw
a `CUSTOM` glyph for it (a globe with an orbit ring and two sliders is the existing motif; see
`control_panel()` in the scaffold's `icons/style.py`).

The dock's Show Apps button (at the end of the dock) is part of the set too. The installer puts the
app's own app-grid symbol (a 3 x 3 grid of rounded squares) on your tile with `glyph_icon` (or
`place_icon`), so it matches the other dock icons without any work. To draw your own symbol for it,
add a `CUSTOM` entry named `view-app-grid-ubuntu-symbolic` (the name the dock asks for). Never draw
a logo there. It is the last icon on the `icons-preview` contact sheet: check it.

### 10.5 Folders and places

- Folders keep a folder silhouette (back flap, front panel) in the theme's material, with the
  emblem on the front in the highlight colour and one accent detail (Glass: glowing top edge;
  Concrete: a neon line).
- Places without a folder shape (trash, computer, network server) use the app tile with the
  emblem as the glyph.
- `emblem` can be `None` (plain folder). Handle it.

---

## 11. Dock

From `theme.json`:

| Key | Meaning | Glass | Concrete |
|---|---|---|---|
| `dock.background` | bar colour | `#03120f` | `#0a1322` |
| `dock.opacity` | 0 to 1 | `0.62` | `0.72` |
| `dock.indicator` | running-app marker | `#5ee6d2` | `#ff7a2e` |
| `dock.indicator_border` | marker edge | `#2f9a8b` | `#e95420` |

Use the deep background (or slightly darker) for the bar and the bright accent for the indicator.
The border and hover highlight come from the shell CSS (section 7.3).

The dock's structure (floating bar, left side) and its hover magnification are provided by a
shared extension and shared settings. They work the same in every theme and need nothing from
you. Do not add CSS that fights them (no fixed widths, no clipping, no margins on dock icons).

---

## 12. Shared behaviour you must not re-implement or break

These already work for every theme. Your pack plugs into them. Do not write your own versions and
do not edit their files.

| Feature | What it does | Where |
|---|---|---|
| Player | shows the video on the desktop layer in a seamless loop, GPU-decoded by default | `APP/src/service/player.py` |
| Pause watcher | pauses the wallpaper behind an opaque maximized or fullscreen window, while the screen is locked, and after 3 minutes idle on battery; keeps it playing behind the terminal, VS Code and see-through windows; respects a manual pause | `APP/src/service/watcher.py` |
| Wallpaper switching | `animated-wallpaper wallpaper <id>` sets the video and, when linked, the matching desktop theme | `APP/src/model/wallpaper.py` |
| Desktop theme switching | shell theme, icon set, app colours, terminal, dock; "Ubuntu default" restores the user's original settings | `APP/src/model/desktops/` (one backend per desktop) |
| Live GTK3 colours | a small GTK module reloads `gtk3.css` into running apps | `APP/assets/gtk3-module/` |
| Dock magnification | shared GNOME Shell extension | `dock-magnify@animated-wallpaper` |
| Settings app | the "Animated Wallpaper" app lists installed themes and all settings | `APP/src/view/`, `APP/src/controller/` |

Consequences for your work:

- The wallpaper will sometimes be paused. That is intended; do not try to keep it alive.
- Do not set autostart entries, timers or background services.
- Do not change the player's settings or its decoding choice.
- Do not change GNOME settings with `gsettings` or `dconf`. The installer and `animated-wallpaper theme`
  set everything a theme needs and record the user's originals for restore.

### 12.1 Other desktops

The same pack also themes KDE Plasma and XFCE (and GNOME on other distributions and on Wayland). Their
looks are computed by the app from your pack's colours; you add nothing for them, and you must not
add desktop-specific files. Choose the colours knowing where they also go:

| Pack value | KDE Plasma | XFCE |
|---|---|---|
| `window_bg_color`, `window_fg_color` | window and panel colours | window colours |
| `view_bg_color`, `view_fg_color` | lists, text areas | lists, text areas |
| `headerbar_bg_color`, `headerbar_fg_color`, `headerbar_backdrop_color` | title bars (active, inactive) | xfwm4 window frames |
| `accent_bg_color`, `accent_fg_color` | selection, checked controls | selection, checked controls, frame close button |
| `accent_color`, `line` | focus, links, the title bar's underline | focus, links, the title bar's underline |
| `dock.background`, `dock.opacity` | | the panel |
| `terminal` | Konsole | xfce4-terminal |

The icon set inherits from Yaru on Ubuntu and from the desktop's own theme elsewhere (Adwaita,
Breeze). The wallpaper plays on every monitor and fills each at the video's own shape (6.6.1).

---

## 13. The every-theme rule

The most repeated complaint while the reference themes were built was a fix that worked in one
theme and not in the other. The rule that prevents it:

- **Everything theme-specific lives in the pack.** Colours, textures, icon style, wallpaper.
- **Never edit a shared script to special-case your theme.** If you find yourself adding
  `if theme == "<id>"` anywhere under `APP`, stop. Express it as data in
  `theme.json` or CSS in your pack.
- **Never edit another theme's files.**
- **If the pack format cannot express something you need**, do not work around it by patching
  shared code. Leave it out, and tell the user exactly what is missing so the format can be
  extended for all themes.
- **After installing, switch away and back** if another theme is installed:
  `animated-wallpaper wallpaper <other id>`, then `animated-wallpaper wallpaper <id>`. Your theme must
  come back complete, and the other theme must still look right while it is active.

---

## 14. Verification checklist

Run every item. Record the results in `./REPORT.md` and include them in your final message.

`animated-wallpaper pack install` builds everything in staging folders and swaps the finished theme into place, so
a reinstall never shows a half-written theme; if the theme is the active one it is applied again
automatically. After installing, switch to the theme (`animated-wallpaper wallpaper <id>`) and run
`animated-wallpaper theme check`. It compares the live desktop with
your pack: shell theme, dock apps that still show their stock icon, app-window and title-bar
colours, dock, terminal and wallpaper. Fix every `ERROR` line in the pack and check again. `WARN`,
`LIVE` and `REOPEN` lines are about this computer's session (for example apps that were open before
live window colours were on): record them in the report, do not work around them. If you are not
allowed to switch themes, say so in the report; the control panel runs the same check whenever the
user applies a theme.

`animated-wallpaper pack validate ./pack` enforces the minimums and refuses to install below them: H.264
`yuv420p`, at most 30 fps, 8 to 120 s, a loop seam no larger than about three normal frame steps;
every required shell selector group present, no `@import`, images referenced by bare file name, no
large drop shadow on menus; all app colours present and parseable with text contrast of at least
4.5; a 16-colour terminal palette with text contrast of at least 7; an `icons/style.py` that
defines the three functions and runs. It only warns about a frame rate other than 20, a size other
than the screen's, an audio track, more than 40 Mbit/s, text contrast under 7 and dim palette
entries. The targets in this checklist are stricter than those minimums on purpose: meet the
targets, not just the validator.

**Wallpaper**

- [ ] `ffprobe`: H.264, `yuv420p`, display resolution, 20 fps, 600 frames, 30.0 s, no audio.
- [ ] File size and bitrate noted. Above 15 Mbit/s: explain why or reduce full-screen flicker.
- [ ] Five stills extracted and looked at. No rendering faults.
- [ ] Loop seam measured: difference(last, first) is in line with difference between neighbours.
- [ ] One clear hero; left edge calm; no off-palette element; no text the user did not ask for.
- [ ] Decode cost estimate: `ffmpeg -benchmark -hwaccel vaapi -i wallpaper.mp4 -f null -`
      finishes several times faster than real time. (Do not run it while the laptop is on
      battery and the user is working.)

**Contrast** (compute, do not estimate)

```python
def lum(h):
    h = h.lstrip("#"); c = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)
```

- [ ] `window_fg_color` on `window_bg_color`, `view_bg_color`, `sidebar_bg_color`: at least 7.
- [ ] `accent_color` on `window_bg_color`: at least 4.5.
- [ ] `accent_fg_color` on `accent_bg_color`: at least 4.5.
- [ ] terminal `foreground` on `background`: at least 7; palette slots 1 to 7 and 9 to 15 at
      least 4.5; slot 8 at least 3.
- [ ] top bar text on the lightest part of the top bar background: at least 4.5.

**Shell CSS**

- [ ] Every group in section 7.1 is present.
- [ ] No `@import`. No large `box-shadow` on menus, quick settings, notifications or the OSD.
- [ ] The dock block from 7.3 is present, including the `.overview-tile` reset.
- [ ] Every `url(...)` file exists in `shell/`.

**Icons**

- [ ] `animated-wallpaper pack icons-preview` contact sheet opened and looked at.
- [ ] Every icon recognisable; blobs replaced with `CUSTOM` glyphs.
- [ ] Apps whose icon is a Christian cross show a bold, prominent cross with their own details, not a
      blob; The Life shows its cross on a hill (section 10.4).
- [ ] A sample checked at 48 px.
- [ ] Control panel icon drawn in the theme's style.
- [ ] Show Apps button (last on the contact sheet) matches the other tiles.

**Pack**

- [ ] `animated-wallpaper pack validate ./pack` exits 0. Paste its report.
- [ ] `render/render.py video OUT.mp4` reproduces the wallpaper.

**After install**

- [ ] `animated-wallpaper pack list` shows the theme.
- [ ] `animated-wallpaper wallpaper <id>` applied it; then another installed theme (if any) and back again.
- [ ] If you can take a screenshot (`ffmpeg -f x11grab -video_size WxH -i :1 -frames:v 1 s.png`),
      look at the top bar and dock. If the screen is locked or blank, the capture is black and
      proves nothing; say so.

You cannot open menus, hover the dock or click things from a script on this machine (there is no
input-automation tool installed). Anything that needs a hover or a click is unverified until the
user looks. List those items honestly.

---

## 15. What to tell the user at the end

Write for someone who was not watching. Lead with the outcome.

1. Whether the theme is installed and active, in one sentence.
2. What you made: the hero, what moves, the palette (three or four colours), the icon style.
3. Choices you made on their behalf (accent, anything the request left open).
4. Numbers that matter: video size and bitrate, loop check result, lowest contrast ratio.
5. **What you could not verify** and what they should look at: menus and quick settings, dock
   hover, the lock screen, anything light-scheme.
6. Anything that needs an action from them (for example a re-login the installer asked for).
7. How to switch (`animated-wallpaper wallpaper <id>` or the Settings app) and how to remove
   (`animated-wallpaper pack remove <id>`).

Do not say something works unless you saw it work. "The CSS loaded without errors" is not the
same as "the menu looks right"; say which one you mean.

---

## 16. Safety and conduct

- Work only inside the build workspace, and change the system only through `animated-wallpaper pack`,
  `animated-wallpaper wallpaper` and `animated-wallpaper theme`.
- Do not read, print, copy or log credentials, tokens or `.env` values. You do not need any.
- Do not include the user's name, email address or project names in anything you send to an
  outside service.
- Do not install packages from the network without saying so first and saying why. Prefer what
  is already in `DATA/venv`.
- Do not download large tools (a 3D suite, for example). The stack in section 6.2 is enough.
- Do not restart the session, the shell, the settings daemon or the user's apps. Do not kill
  processes you did not start. When you stop your own processes, target them by process id, not
  by a name pattern: a pattern can match the user's terminal or your own shell.
- Do not create autostart entries, systemd units or timers.
- Do not change files outside the workspace: not `~/.config`, not `/usr`, not other themes, not
  the app's files under `APP`.
- Do not lock, unlock or blank the screen, and do not send synthetic keyboard or mouse input.
- Do not run long GPU renders on battery without telling the user; check
  `/sys/class/power_supply/AC*/online`.
- Clean up large temporary files in the workspace when you are done (preview frame folders,
  raw captures). Keep `BRIEF.md`, `REPORT.md`, the stills and the contact sheet.
- Be honest about anything untested, approximate or skipped.

---

## 17. Quick reference: commands and paths

```
animated-wallpaper pack accents                                  which accents are free
animated-wallpaper pack new ./pack --id ID --name "Name" --accent ACCENT
animated-wallpaper pack icons-preview ./pack icons.png           contact sheet of the icon set
animated-wallpaper pack validate ./pack                          must exit 0
animated-wallpaper pack install ./pack
animated-wallpaper pack list
animated-wallpaper pack remove ID

animated-wallpaper wallpaper ID | list             wallpaper + matching desktop theme
animated-wallpaper theme ID | default | status | check

DATA/venv/bin/python render/render.py preview OUTDIR 0 150 300 450
DATA/venv/bin/python render/render.py video wallpaper.mp4
```

| Path | Contents |
|---|---|
| `APP/src/render/icons.py`, `awt_icons.py` | icon helpers |
| `APP/assets/builder/template/` | what `pack new` starts from: shell CSS, GTK3 CSS, colours, icon style |
| `DATA/themes/<id>/` | installed packs |
| `DATA/venv/bin/python` | Python with moderngl, skia, numpy, scipy, Pillow |
