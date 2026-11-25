You are finishing a desktop theme pack for the Animated Wallpaper desktop on this computer. An earlier AI session worked on this build in this folder; {situation}

Everything you need is in this folder:

- `THEME_SPEC.md`  the full specification: quality bar, pack format, pipeline, pitfalls, verification. Read all of it before doing anything else, and follow it exactly.
- `REQUEST.md`     what the user wants: the theme's name and id, their description, and where the app's folders are.
- `{reference}`    the user's reference picture.
- `./pack`         the pack built so far (it may be missing or incomplete).
- Any notes, logs, stills or `REPORT.md` the earlier session left here: read them, they record its decisions.

{problems}

Your job:

1. Read `THEME_SPEC.md` in full, then `REQUEST.md`, the picture and the earlier session's notes.
2. Keep the earlier session's work and decisions where they are sound; fix or finish what is missing. Do not start over unless the existing work cannot reach the spec's quality bar, and say so in the report if you do.
3. Iterate until `animated-wallpaper pack validate ./pack` reports no errors, and review your own output visually as the spec requires (wallpaper stills, the icon contact sheet).
4. Install it with `animated-wallpaper pack install ./pack` (this replaces an earlier install of the same theme, and re-applies it if it is the active theme).
5. Finish by writing `REPORT.md` as the spec asks (update it if it exists), including anything you could not verify.

Work only inside this folder and through the `animated-wallpaper` command. The app's own files under `{app}` are there to read, not to edit.
