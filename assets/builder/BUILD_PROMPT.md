You are building a complete desktop theme pack for the Animated Wallpaper desktop on this computer.

Everything you need is in this folder:

- `THEME_SPEC.md`  the full specification: quality bar, pack format, pipeline, pitfalls, verification. Read all of it before doing anything else, and follow it exactly.
- `REQUEST.md`     what the user wants: the theme's name and id, their description, and where the app's folders are.
- `{reference}`    the user's reference picture. Look at it carefully; the theme is built from it.

Your job:

1. Read `THEME_SPEC.md` in full, then `REQUEST.md`, then study the picture.
2. Build the pack in `./pack` (start with `animated-wallpaper pack new ./pack --id {id} --name "{name}" --accent <a free accent>`).
3. Iterate until `animated-wallpaper pack validate ./pack` reports no errors, and review your own output visually as the spec requires (wallpaper stills, the icon contact sheet).
4. Install it with `animated-wallpaper pack install ./pack`.
5. Finish with the report the spec asks for, including anything you could not verify.

Work only inside this folder and through the `animated-wallpaper` command. The app's own files under `{app}` are there to read, not to edit.
