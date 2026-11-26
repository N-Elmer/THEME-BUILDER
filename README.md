# Animated Wallpaper

A TERRA-X project (https://terraexploration.space), MIT License.

Animated wallpapers for GNOME with a desktop that matches them everywhere: top bar, menus, dock,
app windows, terminal, and every app and folder icon. The built-in **Theme Builder** turns a
picture and a short description into a complete new theme with the help of an AI command line
assistant (Claude Code or Codex) that you have installed and signed in to.

Built for Ubuntu 24.04 with GNOME 46 on X11 and an Intel GPU. Other setups are on the list in
[todo.txt](todo.txt).

## What it does

- **Plays a looping video as the desktop background**, decoded on the GPU, with a seamless loop.
  It pauses behind opaque maximised or fullscreen windows, while the screen is locked, and after
  three idle minutes on battery.
- **Applies a matching desktop theme** with each wallpaper, and restores your original settings on
  request.
- **Builds new themes.** Give it a picture, a name and a prompt; an AI session follows the spec sheet
  (`assets/builder/THEME_SPEC.default.md`, editable in the app) and produces a theme pack that the
  app validates and installs. A finished build can be renamed or changed later with Edit, which
  opens an AI session that makes the change you describe and installs the theme again.

The app ships no themes: every theme is built from your own picture.

## Install

Build the package and install it:

```
packaging/build_deb.sh
sudo apt install ./dist/animated-wallpaper_1.0.5_amd64.deb
```

Then open **Animated Wallpaper** from the app grid. On first start the window offers one setup step:
it downloads the drawing libraries (about 150 MB, into your data folder). Then build your first theme
in the Theme Builder. If an earlier version of this app is found (`~/.local/share/animated-wallpaper`), it offers to
bring your themes and settings over instead.

To remove it: `sudo apt remove animated-wallpaper`, then delete `~/AnimatedWallpaper` if you no
longer want your themes.

## Where things are

| What | Where |
|---|---|
| The program (code and bundled assets) | `/opt/animated-wallpaper` (this checkout while developing) |
| Your data: installed themes, videos, builds, settings, logs | `~/AnimatedWallpaper` (`data/` in this checkout while developing) |
| Icon sets and shell themes of installed themes | `~/.local/share/icons/AWT-<id>`, `~/.local/share/themes/AWT-<id>` (GNOME only looks there) |
| Login entry | `~/.config/autostart/animated-wallpaper.desktop` |

`animated-wallpaper paths` prints the exact folders. All of them are decided in one file,
`src/paths.py`.

## Run from this checkout (development)

```
python3 app.py setup            # once: the drawing libraries, into data/venv
ANIMATED_WALLPAPER_INSTANCE=dev python3 app.py     # the Settings app, beside an installed copy
```

`ANIMATED_WALLPAPER_INSTANCE` gives the copy its own D-Bus names and runtime folder, so it does not
talk to an installed app. Tests: `python3 -m unittest discover -v tests`.

## Command line

```
animated-wallpaper                      open the Settings app
animated-wallpaper wallpaper <id>       switch wallpaper (and its desktop theme, when linked)
animated-wallpaper theme <id>|default   apply a desktop theme, or restore your original settings
animated-wallpaper theme check          compare the desktop with the active theme
animated-wallpaper pack list            installed themes
animated-wallpaper pack validate <dir>  check a theme pack
animated-wallpaper pack install <dir>   install a theme pack
animated-wallpaper player status        the wallpaper player
animated-wallpaper help                 everything else
```

## How the code is organised

Layered: one core library, thin front-ends on top, drawing code as plain functions.

| Folder | Role |
|---|---|
| `app.py` | the single entry point; dispatches to a command (no command opens the Settings app) |
| `src/paths.py` | every folder and file the app uses, decided in one place |
| `src/model/` | the core library, object-oriented: `Theme`, `ThemeLibrary`, `Pack`, `Build`, `Desktop`, `Wallpaper`, `PlayerControl`, `Settings`. Every rule lives here |
| `src/view/` | the Settings app's GTK windows, pages and widgets. They show what they are given |
| `src/controller/` | the Settings app's controllers: react to clicks, call the model, refresh the views |
| `src/service/` | long-running processes: the wallpaper player and the pause watcher |
| `src/render/` | drawing: icon helpers and the icon set builder (numpy, skia) |
| `src/cli/` | command line front-ends, thin |
| `assets/builder/` | the spec sheet, the AI prompts and the template a new pack starts from (a plain, working teal-glass pack) |
| `assets/shell-extensions/`, `assets/gtk3-module/` | two GNOME Shell extensions and a small C module for live GTK3 colours |
| `packaging/` | builds the `.deb` |
| `tests/` | unit tests of the core library |
| `design/` | the objective, the plan and the class diagram |

A theme pack is a folder with a `theme.json`, a wallpaper video, shell CSS, GTK colours and an
`icons/style.py`. The format is specified in the spec sheet; `assets/builder/template/` is a
working starting point.

## License

MIT License, copyright TERRA-X: free to use, copy, modify, redistribute and sell, as long as the
TERRA-X copyright notice and the license text stay with every copy. See LICENSE.txt and NOTICE.md.
