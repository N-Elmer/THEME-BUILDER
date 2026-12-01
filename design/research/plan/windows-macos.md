# Windows and macOS: port plan

Status: design only (decided 2026-11-27). Nothing here is built yet; this machine cannot run either
system, so every part of it needs a real Windows and a real Mac to build and test.

## 1. What the port is

On Linux the app does three things: it plays the animated wallpaper, it applies a matching desktop
look (top bar, menus, dock, window colours, terminal, every icon), and its Theme Builder makes new
themes with an AI CLI. Windows and macOS allow the first and third fully, and only a little of the
second.

| | Linux (today) | Windows 10/11 | macOS 13+ |
|---|---|---|---|
| Animated wallpaper behind the desktop icons | yes | yes (WorkerW) | yes (desktop-level window) |
| Pause behind covering windows, on lock, on battery idle | yes | yes | yes |
| Theme Builder (Claude Code, Codex) | yes | yes (both CLIs run on Windows) | yes |
| Wallpaper renderers (moderngl, skia, numpy) | yes | yes (WGL instead of EGL) | yes (CGL; OpenGL 4.1 at most) |
| Accent colour | exact | close (any colour) | one of 8 fixed colours |
| Light / dark | yes | yes | yes |
| Top bar / taskbar / menu colours | exact (shell CSS) | accent on taskbar and title bars only | no |
| App window colours | exact (GTK, libadwaita, KDE) | no (apps draw themselves) | no |
| Terminal colours | yes | Windows Terminal scheme | Terminal.app / iTerm2 profile |
| Every app and folder icon | yes (icon theme) | no system icon theme: per shortcut only | per app bundle only, opt-in |

So the port is **"Animated Wallpaper + Theme Builder, with the look the system allows"**: the
wallpaper exactly as on Linux; accent, light/dark and terminal colours from the same pack; icons
only where the user opts in.

## 2. What carries over unchanged

- The pack format (`theme.json`, the wallpaper video, `render/`, `icons/style.py`). A pack built on
  Linux plays on Windows and macOS; the parts those systems cannot use are ignored.
- Validation (`src/model/validation.py`), the build workspaces and prompts (`src/model/build.py`,
  `assets/builder/`), the spec sheet. The spec needs a platform section: what the AI may assume on
  each system.
- Renderers. moderngl makes standalone contexts on Windows (WGL) and macOS (CGL); the spec's
  `animated-wallpaper gpu render-env` becomes a per-platform device choice. macOS stops at OpenGL 4.1,
  so the spec's `require=430` must drop to 410 there (no compute shaders; the fragment-shader
  pipeline the spec describes works).
- Icon drawing (`src/render/`). Only applying the icons differs.

## 3. What is new per system

### Windows

- **Wallpaper**: a borderless window per monitor parented into the WorkerW behind the desktop icons
  (send `0x052C` to `Progman`, find the new `WorkerW`, `SetParent`). Playback with GStreamer
  (`d3d11h264dec` → `d3d11videosink`, zero-copy on every GPU vendor) or Media Foundation. The loop
  uses the same segment seek as on Linux.
- **Pause watcher**: `EnumWindows` + `IsZoomed`/fullscreen test per monitor (`MonitorFromWindow`),
  the same "fills at least half the monitor" rule; lock via `WTSRegisterSessionNotification`; battery
  via `GetSystemPowerStatus`; idle via `GetLastInputInfo`.
- **Look**: `HKCU\Software\Microsoft\Windows\DWM\AccentColor` + `ColorPrevalence` (taskbar and title
  bars), `...\Themes\Personalize` (`AppsUseLightTheme`, `SystemUsesLightTheme`), a Windows Terminal
  colour scheme in its `settings.json`. Originals recorded first, exactly as `Originals` does today.
- **Icons (opt-in)**: rewrite `IconLocation` of Start-menu and desktop shortcuts (`.lnk`) and folder
  `desktop.ini` files to `.ico` files built from the icon set. Reversible, but it touches the user's
  shortcuts, so it is off unless asked for.
- **Login**: a shortcut in the Startup folder (the counterpart of the XDG autostart entry).
- **Package**: an installer built with Briefcase or PyInstaller (MSI); code signing to avoid
  SmartScreen warnings.

### macOS

- **Wallpaper**: one `NSWindow` per screen at `kCGDesktopWindowLevel`, `canJoinAllSpaces`,
  `stationary`, `ignoresMouseEvents`, playing through `AVPlayerLayer` with `AVPlayerLooper` (seamless,
  hardware decoding through VideoToolbox). Through PyObjC, or a small Swift helper the Python app
  starts (more robust; recommended).
- **Pause watcher**: `CGWindowListCopyWindowInfo` for window bounds per screen (bounds need no
  permission; titles would need Screen Recording, which is not needed); lock and unlock from the
  `com.apple.screenIsLocked` / `screenIsUnlocked` distributed notifications; battery from
  `IOPSCopyPowerSourcesInfo`.
- **Look**: `AppleAccentColor` and `AppleHighlightColor` (8 fixed accents: the nearest is chosen, as
  `nearest_accent` does for GNOME 47), dark mode through System Events, a Terminal.app profile and an
  iTerm2 colour preset.
- **Icons (opt-in)**: `NSWorkspace setIcon:forFile:` per app bundle. Not possible for system apps
  (System Integrity Protection) and undone by app updates; offered as "my apps only".
- **Login**: a Login Item (`SMAppService`).
- **Package**: a signed and notarised `.app` (Briefcase or py2app); needs an Apple Developer account.

## 4. Architecture

The Linux code already has the seams this needs:

- `src/model/desktops/` is a backend layer with one class per desktop. Windows and macOS each become
  a backend with the same interface (`apply`, `restore`, `check`, `set_icons`, `current`, ...).
- The player and the watcher (`src/service/`) become platform modules behind the interface
  `PlayerControl` already defines (`set_video`, `watch_pause`, `watch_cover`, `user_pause`,
  `details`); KDE Plasma already proves the player can be something other than the GTK window.
- `src/paths.py` gains the platform folders (`%APPDATA%`, `~/Library/Application Support`).
- The Settings app. GTK 4 and libadwaita run on Windows (MSYS2) and macOS (Homebrew) but look
  foreign there and are hard to package. Two options:
  1. Keep GTK on Linux, write the Windows/macOS Settings app in Qt for Python (PySide6). Two UIs.
  2. Move the whole Settings app to PySide6. One UI, native enough everywhere, and KDE users get a
     native app too; the controllers stay, only `src/view/` is rewritten.

  **Recommendation: option 2**, done as its own step on Linux first, before any port starts. It is
  testable here, and it halves the work of each port.

## 5. Order of work and effort

| Step | Where it can be built and tested | Rough size |
|---|---|---|
| 1. Settings app on PySide6 (all of `src/view/`) | here, on Linux | 1 to 2 weeks |
| 2. Platform layer: paths, autostart, player/watcher interfaces | here | 3 to 5 days |
| 3. Windows: player, watcher, look, installer | a Windows 11 machine (any GPU) | 2 to 3 weeks |
| 4. macOS: Swift wallpaper helper, watcher, look, notarised app | a Mac (Apple silicon) | 2 to 3 weeks |
| 5. Spec sheet: a section per platform; renderer device choice per platform | each | 2 to 3 days |
| 6. Icons, opt-in, per platform | each | 1 week each |

## 6. Risks

- **Windows WorkerW** is undocumented behaviour; it has worked from Windows 7 to 11 and every
  wallpaper engine depends on it, but an update could change it.
- **macOS permissions and notarisation** need an Apple Developer account (USD 99 a year) and a Mac to
  sign on.
- **Battery**: both systems are strict about background video. The Linux rules (20 fps, pause when
  covered, idle pause on battery) carry over and should be measured on each.
- **No themes in the app** stays true everywhere: packs come from the user's own pictures.

## 7. What to decide before starting

1. Option 1 or 2 for the Settings app (section 4).
2. Whether icons are worth offering at all on Windows/macOS, given they are per shortcut or per app.
3. Who owns signing: a code-signing certificate for Windows, an Apple Developer account for macOS.
