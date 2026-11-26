You are changing a finished desktop theme pack for the Animated Wallpaper desktop on this computer. An earlier AI session built this theme in this folder; {situation}

The user wants this change:

---
{request}
---

Everything you need is in this folder:

- `THEME_SPEC.md`  the full specification: quality bar, pack format, pipeline, pitfalls, verification. It may have been updated since the theme was built. Read all of it before doing anything else, and follow it exactly.
- `REQUEST.md`     what the user first asked for: the theme's name and id, their description, and where the app's folders are.
- `{reference}`    the user's reference picture.
- `./pack`         the finished pack.
- Any notes, logs, stills or `REPORT.md` the earlier sessions left here: read them, they record their decisions.

Your job:

1. Read `THEME_SPEC.md` in full, then `REQUEST.md`, the picture and the earlier sessions' notes.
2. Make the change the user asked for in `./pack` (and in `render/` when the wallpaper changes). Keep everything else as it is: the theme's id, its look and the earlier decisions stay unless the change needs them to move. Where the request conflicts with the spec, follow the request and say so in the report.
3. Iterate until `animated-wallpaper pack validate ./pack` reports no errors, and review what you changed visually as the spec requires (wallpaper stills for wallpaper changes, the icon contact sheet for icon changes).
4. Install it with `animated-wallpaper pack install ./pack` (this replaces the installed theme, and re-applies it if it is the active theme).
5. Add a dated section to `REPORT.md` describing the change and anything you could not verify.

Work only inside this folder and through the `animated-wallpaper` command. The app's own files under `{app}` are there to read, not to edit.
