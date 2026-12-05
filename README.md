# THEME 🏗️🖥️ BUILDER

<p align="center"><img src="docs/banner.jpg" alt="THEME BUILDER: animated wallpapers with a desktop that matches them" width="100%"></p>

A personal project by Elmer ([N-Elmer](https://github.com/N-Elmer)), MIT License. Source: https://github.com/N-Elmer/THEME-BUILDER

Animated wallpapers for Linux desktops, with a desktop that matches them everywhere: top bar or
panel, menus, dock, app windows, terminal, and every app and folder icon. The built-in **Theme
Builder** turns a picture and a short description into a complete new theme with the help of an AI
command line assistant (Claude Code or Codex) that you have installed and signed in to.

| Desktop | How the look is applied | The wallpaper |
|---|---|---|
| **GNOME** (the reference; Ubuntu 24.04 to 26.04, GNOME 46 to 50) | shell theme, live app colours, dock, GNOME Terminal and Ptyxis, icons | the app's player (X11; Wayland through Xwayland) |
| **KDE Plasma 6** | a colour scheme made from the theme (apps, panels, title bars), Konsole, icons | a Plasma wallpaper plug-in (X11 and Wayland; needs Qt Multimedia for QML) |
| **XFCE** | live GTK3 colours (apps and panel), an xfwm4 window frame theme, xfce4-terminal, icons | the app's player (X11) |

Packs are made for GNOME; KDE and XFCE get their looks computed from the same colours, so every theme
works on all three. Video decodes on the GPU: VA-API on Intel and AMD, NVDEC on NVIDIA. Tested on
Ubuntu 24.04 (GNOME 46, X11) and Ubuntu 26.04 (GNOME 50, Wayland), both on Intel and NVIDIA, and in
containers on Debian 13 with KDE Plasma and XFCE;
the installer is tested in containers of every supported family. What is still open is in
[todo.txt](todo.txt).

## What it does

- **Plays a looping video as the desktop background**, decoded on the GPU, with a seamless loop, on
  every monitor. A video whose shape differs from a monitor's fills it and is trimmed evenly, never
  stretched. Each monitor pauses on its own behind an opaque maximised or fullscreen window; all of
  them pause while the screen is locked, and after three idle minutes on battery.
- **Applies a matching desktop theme** with each wallpaper, and restores your original settings on
  request. On GNOME the dock's icons swell as the pointer passes over them (Settings, Dock
  magnification), and the theme's extensions are switched back on at log-in if GNOME turned them
  off by itself (Settings, Keep GNOME extensions on). Apps installed later get icons in the
  theme's style (Settings, Icons for new apps).
- **Keeps see-through apps see-through on Wayland.** GlassIt (the VS Code extension) can only fade X11
  windows; in a GNOME Wayland session the app's shell extension applies GlassIt's `glassit.alpha` to
  VS Code's window instead, and follows changes to it within half a minute.
- **Builds new themes.** Give it a picture, a name and a prompt; an AI session follows the spec sheet
  (`assets/builder/THEME_SPEC.default.md`, editable in the app) and produces a theme pack that the
  app validates and installs. A finished build can be renamed or changed later with Edit, which
  opens an AI session that makes the change you describe and installs the theme again. Under
  **AI assistant** you choose the engine (Claude Code or Codex), its model and its effort level; each
  engine remembers its own choice, and "Default" leaves it to the CLI's own settings.

The app ships no themes: every theme is built from your own picture.

## Demo

A 76 second tour, recorded on a fresh Ubuntu 24.04 with two themes built for it, Hyperlane and
Orbital: the matching desktop, a live switch with apps open, and the Theme Builder.

<!-- the demo video goes on the next line (uploaded through GitHub's editor so it plays inline) -->

https://github.com/user-attachments/assets/8a98f8da-958a-49de-8740-9f48bd49507c

## Install

One installer for every supported Linux, one file per processor architecture:

```
sh theme-builder-<version>-linux-x86_64.run           # detects, recommends, asks, installs
sh theme-builder-<version>-linux-x86_64.run --check   # only shows what it found and whether it is supported
```

It finds the distribution family, the desktop and session, the processor, memory and graphics cards,
recommends a setup (or lets you choose the desktop yourself), and installs the package of your
family through your system's own package manager, together with what your desktop and graphics card
need (for example Qt Multimedia on KDE, the User Themes extension on GNOME, VA-API drivers for
hardware video decoding). On anything it does not support it stops and says why, before changing
anything.

| Supported | |
|---|---|
| Processors | x86_64 (any; the installer for it is built here), aarch64 (build the installer on an ARM machine) |
| Debian family | Debian 13+, Ubuntu 24.04+, and the distributions built on them (Linux Mint 22+, Pop!_OS 24.04+, ...) |
| Fedora family | Fedora 40+ |
| Arch family | Arch, Manjaro, EndeavourOS, ... (kept up to date) |
| Desktops | GNOME 46 to 50 (X11 and Wayland; GNOME 50 is Wayland only), KDE Plasma 6 (X11 and Wayland), XFCE (X11) |
| Terminals themed | GNOME Terminal and Ptyxis (GNOME; Ptyxis is Ubuntu's default from 25.10), Konsole (KDE), xfce4-terminal (XFCE) |

The installer has no themes in it, and sets nothing up for your user: on first start the app installs
its drawing libraries from the copies the installer brought (offline, under a minute). To remove it:
`sh theme-builder-<version>-linux-x86_64.run --uninstall` (or your package manager), then delete
`~/AnimatedWallpaper` if you no longer want your themes.

**After an OS upgrade** (for example Ubuntu 24.04 to 26.04) there is nothing to redo: at the next
log-in the app finds GTK's renamed colour files, sets the accent the new libadwaita reads, themes a new
default terminal, keeps its GNOME Shell extension on for the new GNOME version, and rebuilds its
drawing libraries for a new Python (then draws the icons of apps the upgrade added). Run
`animated-wallpaper theme check` to confirm.

After installing, logging in again or rebooting, run `animated-wallpaper doctor`: it checks that
everything came back on its own, and after you lock and unlock the screen once, that the wallpaper
paused and resumed. On XFCE the desktop icons are hidden while the animated wallpaper plays (XFCE
draws them in its own opaque desktop window). On Fedora, H.264 video uses the openh264 plug-in
(Cisco's repository, on by default); hardware decoding drivers for it come from RPM Fusion.

### Building the installer

```
packaging/build_installer.sh     # -> dist/theme-builder-<version>-linux-<arch>.run (Docker)
packaging/test_installer.sh      # installs it in fresh containers of each family, and checks refusals
```

The build makes one package per family from the same files (`packaging/debian`, `packaging/fedora`,
`packaging/arch`): the GTK3 module is compiled on Ubuntu 24.04, the oldest supported system, for the
baseline of the architecture (any x86-64, any ARMv8), so it runs on every supported system and
processor. numpy, scipy and Pillow come from each distribution (built for it); only the libraries no
distribution packages (skia-python, moderngl) are bundled, as wheels for Python 3.12 to 3.15.

## Where things are

| What | Where |
|---|---|
| The program (code and bundled assets) | `/opt/animated-wallpaper` (this checkout while developing) |
| Your data: installed themes, videos, builds, settings, logs | `~/AnimatedWallpaper` (`data/` in this checkout while developing) |
| Icon sets and shell themes of installed themes | `~/.local/share/icons/AWT-<id>`, `~/.local/share/themes/AWT-<id>` (GNOME shell theme, XFCE window frames) |
| KDE colour schemes, Konsole schemes, the Plasma wallpaper plug-in | `~/.local/share/color-schemes`, `~/.local/share/konsole`, `~/.local/share/plasma/wallpapers` |
| Login entry | `~/.config/autostart/animated-wallpaper.desktop` |

`animated-wallpaper paths` prints the exact folders. All of them are decided in one file,
`src/paths.py`.

## Run from this checkout (development)

```
scripts/dev-venv.sh             # once: venv with the system's GTK bindings and the drawing libraries
. venv/bin/activate
python app.py setup             # once: the app's own drawing environment, data/venv
python app.py                   # the Settings app, beside an installed copy
python -m unittest discover -v tests
```

Activating `venv` sets `ANIMATED_WALLPAPER_INSTANCE=dev`, which gives the copy its own D-Bus names
and runtime folder, so it does not talk to (or just raise the window of) an installed app. Its data
folder is `data/` in the checkout, so it starts with no themes. It still shares the desktop with an
installed copy: applying a theme, restoring defaults or switching the wallpaper from it changes the
real desktop and starts a second wallpaper player.

To try other desktops without touching yours, `scripts/containers/` has Debian 13 images with KDE
Plasma and with XFCE, and `desktop-test.sh` runs one in a nested X server (Xephyr) on your screen with
this checkout mounted read-only:

```
docker build -t awt-test/debian-xfce -f scripts/containers/debian-xfce.Dockerfile scripts/containers
scripts/containers/desktop-test.sh awt-test/debian-xfce startxfce4 /tmp/xfce-home steps.sh
```

## Command line

```
animated-wallpaper                      open the Settings app
animated-wallpaper wallpaper <id>       switch wallpaper (and its desktop theme, when linked)
animated-wallpaper theme <id>|default   apply a desktop theme, or restore your original settings
animated-wallpaper theme check          compare the desktop with the active theme
animated-wallpaper pack list            installed themes
animated-wallpaper pack validate <dir>  check a theme pack
animated-wallpaper pack install <dir>   install a theme pack
animated-wallpaper pack render <dir>    render a pack's wallpaper again for this screen (its own renderer)
animated-wallpaper player status        the wallpaper player (per monitor)
animated-wallpaper decoder gpu|cpu      decode on the GPU that uses least power, or in software
animated-wallpaper gpu                  the graphics cards, and which one renders wallpapers
animated-wallpaper doctor               check that everything is in place
animated-wallpaper version              the app's version (also --version, -V)
animated-wallpaper help                 everything else
```

## How the code is organised

Layered: one core library, thin front-ends on top, drawing code as plain functions.

| Folder | Role |
|---|---|
| `app.py` | the single entry point; dispatches to a command (no command opens the Settings app) |
| `src/paths.py` | every folder and file the app uses, decided in one place |
| `src/model/` | the core library, object-oriented: `Theme`, `ThemeLibrary`, `Pack`, `Build`, `Wallpaper`, `PlayerControl`, `Settings`, `assistant` (AI engine, model and effort), `gpu` and `screens`. Every rule lives here |
| `src/model/desktops/` | one backend per desktop (`gnome`, `kde`, `xfce`) behind one interface; `derive.py` computes KDE and XFCE looks from a pack |
| `src/files.py` | reading and writing the app's small files (every write is atomic) |
| `src/view/` | the Settings app's GTK windows, pages and widgets. They show what they are given |
| `src/controller/` | the Settings app's controllers: react to clicks, call the model, refresh the views |
| `src/service/` | long-running processes: the wallpaper player and the pause watcher |
| `src/render/` | drawing: icon helpers and the icon set builder (numpy, skia) |
| `src/cli/` | command line front-ends, thin |
| `assets/builder/` | the spec sheet, the AI prompts and the template a new pack starts from (a plain, working teal-glass pack) |
| `assets/shell-extensions/`, `assets/gtk3-module/` | two GNOME Shell extensions and a small C module for live GTK3 colours |
| `assets/plasma-wallpaper/` | the KDE Plasma wallpaper plug-in that plays the video |
| `packaging/` | the universal installer (`installer/`, `build_installer.sh`, `test_installer.sh`) and the family packages in it (`debian/`, `fedora/`, `arch/`) |
| `scripts/` | development helpers: `dev-venv.sh`, and `containers/` (Debian KDE and XFCE desktops for testing) |
| `tests/` | unit tests of the core library |
| `design/` | the objective, the plan, the Windows/macOS port plan and the class diagram |

A theme pack is a folder with a `theme.json`, a wallpaper video, shell CSS, GTK colours and an
`icons/style.py`. The format is specified in the spec sheet; `assets/builder/template/` is a
working starting point.

## License

MIT License, copyright Elmer (N-Elmer, https://github.com/N-Elmer): free to use, copy, modify, redistribute and sell, as long as the
copyright notice crediting Elmer (N-Elmer) and the license text stay with every copy. See LICENSE.txt and NOTICE.md.
