"""Settings controller: reads the state the Settings page shows and carries out its actions."""

from __future__ import annotations

import re

from src import paths
from src.controller.tasks import later, run_async
from src.model import appcolors
from src.model.desktop import DESKTOP
from src.model.player import PLAYER
from src.model.session import DOCK, DOCK_EXTENSION, LOGIN
from src.model.settings import SETTINGS
from src.model.wallpaper import WALLPAPER
from src.service import watcher as watcher_service

LIVE_HOW = ("Press Alt+F2, type the letter r, and press Enter. GNOME Shell restarts in a second and your "
            "apps stay open.\n\nAfter that, close and reopen any app that was already open. From then on, "
            "every open app changes colours together with the theme.\n\nLogging out and back in works too.")


class SettingsController:
    def __init__(self, app) -> None:
        self.app, self.window, self.tasks = app, app.window, app.tasks
        self.view = None
        self.live_state = None
        self.status_text = ""

    def attach(self, view) -> None:
        self.view = view
        view.show_features(DESKTOP.features, DESKTOP.label)

    # ---------------------------------------------------------------- showing state
    def themes_changed(self) -> None:
        self.view.show_themes(self.app.themes)
        self.view.show_scene(WALLPAPER.current())
        self.show_desktop()

    def refresh(self, full: bool) -> None:
        """full: also the slow parts (each runs in the background and fills in when it answers)"""
        self.view.show_scene(WALLPAPER.current())
        self.view.show_link(bool(SETTINGS.get("link_theme")))
        self.view.show_auto_icons(bool(SETTINGS.get("auto_icons")))
        self.view.show_keep_extensions(bool(SETTINGS.get("keep_extensions")))
        st = PLAYER.status()
        self.view.show_playback(st[0] if st else None)
        self.view.show_watcher(bool(watcher_service.running_pid()))
        if self.app.shell_settings:
            self.view.show_dock(DOCK_EXTENSION in self.app.shell_settings.get_strv("enabled-extensions"))
        self.view.show_autostart(LOGIN.enabled())
        if full and "live-colours" in DESKTOP.features:
            self.refresh_live()
            self.refresh_status()
            self.view.show_decoder("cpu" if PLAYER.state().get("decoder") == "cpu" else "gpu")
            if "decoder" not in self.tasks.busy:
                self.view.show_decoder_status("checking…")
                run_async(paths.command("decoder", "status"),
                          lambda _ok, out: self.view.show_decoder_status(out or "unknown"))

    def refresh_status(self) -> None:
        run_async(paths.command("theme", "status"), self._got_status)

    def _got_status(self, _ok: bool, out: str) -> None:
        self.status_text = out or ""
        self.show_desktop()

    def show_desktop(self) -> None:
        out = self.status_text
        profile = re.search(r"profile: (\S+)", out)
        profile = profile.group(1) if profile else ""
        ids = {t["id"] for t in self.app.themes}
        icons = re.search(r"icons: (\S+)", out)
        by_icons = {t.get("icons"): t["id"] for t in self.app.themes if t.get("icons")}
        self.app.set_active(profile if profile in ids else None)
        self.view.show_desktop(profile if profile in ids else ("default" if "default" in profile else None),
                               by_icons.get(icons.group(1) if icons else "", "default") if out else None,
                               out.replace(" | ", "\n"))

    # ---------------------------------------------------------------- running a command
    def job(self, key: str, argv: list[str], message: str, check: bool = False) -> None:
        """Run a command with a toast for the result.  check: compare the desktop with the theme after."""
        def done(ok: bool, out: str) -> None:
            last = out.splitlines()[-1] if out else ""
            self.window.toast(message if ok else f"Failed: {last}")
            if not ok and out and check:
                self.window.show_report(f"{message}: could not be applied", out)
            elif ok and check:
                later(1500, self.check_desktop)            # let the shell settle first
            self.app.refresh(full=True)

        self.tasks.run(key, argv, done)

    def check_desktop(self) -> None:
        """After applying a theme: compare the desktop with it and show what is wrong, with ways to fix
        it.  Nothing is shown when everything is as it should be."""
        def done(_ok: bool, out: str) -> None:
            lines = [line.strip() for line in (out or "").splitlines()]
            errors = [line for line in lines if line.startswith("ERROR")]
            warnings = [line for line in lines if line.startswith("WARN")]
            reopen = [line for line in lines if line.startswith("REOPEN")]
            if not (errors or warnings):
                if reopen:
                    self.window.toast("Applied. " + reopen[0].split(":", 1)[-1].strip().capitalize())
                return
            m = re.search(r"checking the desktop against '(.+)' \((.+)\)", out or "")
            name, tid = (m.group(1), m.group(2)) if m else ("Theme", "")
            actions = []
            build = next((b for b in self.app.builds if b.get("id") == tid and b.get("state") == "installed"), None)
            if errors and build and self.app.builder.can_fix(build):
                actions.append(("Fix with AI", "Open an AI session in this theme's build folder with these findings",
                                lambda: self.app.builder.resume(build, out)))
            if tid:
                actions.append(("Apply again", "Apply the theme again (resets the top bar, icons, dock and colours)",
                                lambda: self.pick_theme(tid)))
            n = len(errors) + len(warnings)
            self.window.show_report(f"{name}: {n} problem{'s' if n != 1 else ''} on the desktop", out, actions)

        run_async(paths.command("theme", "check"), done)

    # ---------------------------------------------------------------- actions (called by the view)
    def pick_scene(self, theme_id: str) -> None:
        self.job("scene", paths.command("wallpaper", theme_id), f"Wallpaper: {self.app.theme_name(theme_id)}",
                 check=bool(SETTINGS.get("link_theme")))

    def set_link(self, linked: bool) -> None:
        SETTINGS.save(link_theme=linked)

    def toggle_playback(self) -> None:
        st = PLAYER.status()
        if st is None:
            PLAYER.start()
            self.window.toast("Starting the wallpaper player…")
        else:                                  # a manual pause: the watcher respects it until you press Play
            pause = st[0] != "user-paused"
            PLAYER.user_pause(pause)
            self.window.toast("Paused" if pause else "Playing")
        later(600, lambda: self.refresh(False))

    def toggle_watcher(self) -> None:
        running = bool(watcher_service.running_pid())
        run_async(paths.command("watcher", "stop" if running else "start"),
                  lambda *_: later(600, lambda: self.refresh(False)))
        self.window.toast("Pause watcher stopped" if running else "Pause watcher started")

    def pick_theme(self, theme_id: str) -> None:
        self.job("theme", paths.command("theme", theme_id), f"Desktop theme: {self.app.theme_name(theme_id)}",
                 check=theme_id != "default")

    def pick_icons(self, theme_id: str) -> None:
        self.job("icons", paths.command("theme", "icons", theme_id), f"Icons: {self.app.theme_name(theme_id)}")

    def set_auto_icons(self, on: bool) -> None:
        SETTINGS.save(auto_icons=on)
        self.window.toast("Apps installed later get theme icons automatically" if on
                          else "Icons for new apps: only with Update now")

    def set_keep_extensions(self, on: bool) -> None:
        SETTINGS.save(keep_extensions=on)
        if on and appcolors.keep_extensions_on():          # off right now: on at once, not only at log-in
            self.window.toast("GNOME extensions switched back on")
        else:
            self.window.toast("GNOME extensions are kept on at log-in" if on
                              else "GNOME extensions are left as they are")

    def update_icons(self) -> None:
        """draw the icons of apps installed since the themes were built (pack update-icons)"""
        def done(ok: bool, out: str) -> None:
            self.view.show_icons_busy(False)
            last = out.strip().splitlines()[-1] if out and out.strip() else ""
            self.window.toast(last if ok and last else f"Failed: {last}" if last else "Icons updated")
            self.app.refresh(full=True)

        if self.tasks.run("icons-update", paths.command("pack", "update-icons"), done):
            self.view.show_icons_busy(True)

    def set_dock(self, on: bool) -> None:
        note = DOCK.set(on)
        self.window.toast(note or "Dock magnification " + ("on" if on else "off"))
        later(600, lambda: self.refresh(False))

    def pick_decoder(self, key: str) -> None:
        self.view.show_decoder_status("restarting the player…")
        self.job("decoder", paths.command("decoder", key), f"Decoding on {key.upper()}")

    def restart_player(self) -> None:
        self.job("decoder", paths.command("decoder", "restart"), "Wallpaper player restarted")

    def set_autostart(self, on: bool) -> None:
        try:
            LOGIN.set(on)
            self.window.toast("Animated wallpaper " + ("starts" if on else "does not start") + " at login")
        except OSError as e:
            self.window.toast(f"Failed: {e}")
            self.refresh(False)

    def reset(self) -> None:
        self.window.confirm("Restore Ubuntu defaults?", "Your original theme, icons, dock and app colours come "
                            "back. The animated wallpaper keeps playing.", "Restore",
                            lambda: self.job("theme", paths.command("theme", "default"), "Ubuntu defaults restored"))

    # ---------------------------------------------------------------- live window colours
    def refresh_live(self) -> None:
        run_async(paths.command("theme", "live-colours"), self._got_live)

    def _got_live(self, _ok: bool, out: str) -> None:
        lines = (out or "").splitlines()
        state = lines[0].replace("LIVE ", "").strip() if lines and lines[0].startswith("LIVE ") else "unknown"
        self.live_state = state
        self.view.show_live(state)
        packs = bool(self.app.themes)
        if packs and state == "off":
            self.window.set_banner("live", "Live window colours are off: open apps can show wrong colours after "
                                   "a switch", "Turn on…")
        elif packs and state == "restart":
            self.window.set_banner("live", "Live window colours: press Alt+F2, type r, press Enter to finish", "How…")
        else:
            self.window.set_banner("live", None)

    def live_colours(self) -> None:
        if self.live_state == "restart":
            self.window.message("One step left", LIVE_HOW, self.refresh_live)
            return

        def go() -> None:
            def done(ok: bool, out: str) -> None:
                self._got_live(ok, out)
                if self.live_state == "on":
                    self.window.toast("Live window colours are on")
                else:
                    self.window.message("Set up. One step left", LIVE_HOW, self.refresh_live)
            self.tasks.run("live", paths.command("theme", "live-colours", "on"), done)

        self.window.confirm(
            "Turn on live window colours?",
            "Each theme has a colour file for app windows. For apps to load it, this adds one setting to your "
            "session and a small GNOME Shell extension (Animated Wallpaper Session) that passes the setting to "
            "apps you open. Nothing else changes.\n\nRestore Ubuntu defaults removes both.",
            "Turn on", go, destructive=False)
