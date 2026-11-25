"""Settings page: wallpaper, desktop look, dock, video decoding, startup and reset.

A view: it builds the widgets and shows what it is told to show.  Every click goes to the
controller passed in as `on` (controller/settings_controller.py).
"""

from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk     # noqa: E402

from src.view.widgets import Segmented, group, page_head, pill, quiet_switch, row, switch_row     # noqa: E402

DEFAULT_CHOICE = ("default", "Ubuntu default")
PLAYBACK = {None: ("not running", "status-off", "Start player"), "playing": ("playing", "status-on", "Pause"),
            "paused": ("paused automatically", "status-off", "Pause"),
            "user-paused": ("paused by you", "status-off", "Play"), "error": ("error", "status-warn", "Pause")}
LIVE = {"on": ("on", "status-on"), "restart": ("restart needed", "status-warn"), "off": ("off", "status-off")}


class SettingsPage(Adw.PreferencesPage):
    def __init__(self, on) -> None:
        super().__init__()
        page_head(self, "ANIMATED WALLPAPER", "Wallpapers · desktop themes · decoding · startup")

        g = group(self, "Wallpaper", "The animated scene on the desktop")
        self.scene = Segmented([], on.pick_scene)
        row(g, "Scene", "Switching also applies the matching desktop theme when linked", self.scene)
        self.link = switch_row("Link desktop theme to wallpaper",
                               "Each wallpaper brings its own top bar, menus, dock, colours and icons", on.set_link)
        g.add(self.link)
        self.play_label = Gtk.Label(css_classes=["status-on"])
        self.play_button = pill("", on.toggle_playback)
        row(g, "Playback", "The pause watcher may take over again when windows change",
            self.play_label, self.play_button)
        self.watch_label = Gtk.Label()
        self.watch_button = pill("", on.toggle_watcher)
        row(g, "Pause behind opaque windows", "Keeps playing behind transparent apps (terminal, code editor)",
            self.watch_label, self.watch_button)

        g = group(self, "Desktop look", "Top bar, menus, dock, app colours and icons")
        self.theme = Segmented([], on.pick_theme)
        row(g, "Desktop theme", "Shell theme, GTK colours, dock colours and icon set together", self.theme)
        self.icons = Segmented([], on.pick_icons)
        row(g, "Icon set only", "Change just the icons, keep everything else", self.icons)
        self.theme_status = Gtk.Label(css_classes=["mono"], wrap=True, xalign=1, max_width_chars=40)
        row(g, "Current", None, self.theme_status)
        self.live_label = Gtk.Label(label="checking…", css_classes=["status-off"])
        self.live_button = pill("Turn on…", on.live_colours, visible=False)
        row(g, "Live window colours",
            "Open app windows change colours with the theme, without being closed and reopened",
            self.live_label, self.live_button)

        g = group(self, "Dock")
        self.dock = switch_row("Magnify icons on hover",
                               "First time only: press Alt+F2, type r, Enter (or log out and in)", on.set_dock)
        g.add(self.dock)

        g = group(self, "Video decoding", "GPU (Intel VA-API) is the default and uses the least power")
        self.decoder = Segmented([("gpu", "GPU"), ("cpu", "CPU")], on.pick_decoder)
        row(g, "Decode on", "Changing this restarts the wallpaper player", self.decoder)
        self.decoder_status = Gtk.Label(css_classes=["mono"], wrap=True, xalign=1, max_width_chars=44)
        row(g, "Status", None, self.decoder_status, pill("Restart player", on.restart_player))

        g = group(self, "Startup", "What starts when you log in")
        self.autostart = switch_row("Animated wallpaper",
                                    "Starts the wallpaper at login and pauses it only behind opaque maximised "
                                    "or fullscreen windows", on.set_autostart)
        g.add(self.autostart)

        g = group(self, "Reset")
        reset = Gtk.Button(label="Restore Ubuntu defaults", css_classes=["destructive-action"],
                           valign=Gtk.Align.CENTER)
        reset.connect("clicked", lambda *_: on.reset())
        row(g, "Desktop look", "Puts back your original theme, icons, dock and app colours", reset)

    # ---------------------------------------------------------------- showing state
    def show_themes(self, themes: list[dict]) -> None:
        """themes: the public form of every installed theme"""
        choices = [(t["id"], t["name"]) for t in themes]
        self.scene.set_options([(t["id"], t["name"]) for t in themes if t.get("video")])
        self.theme.set_options(choices + [DEFAULT_CHOICE])
        self.icons.set_options(choices + [DEFAULT_CHOICE])

    def show_scene(self, theme_id: str | None) -> None:
        self.scene.show_value(theme_id)

    def show_link(self, linked: bool) -> None:
        quiet_switch(self.link, linked)

    def show_playback(self, state: str | None) -> None:
        label, css, button = PLAYBACK.get(state, PLAYBACK["playing"])
        self.play_label.set_label(label)
        self.play_label.set_css_classes([css])
        self.play_button.set_label(button)

    def show_watcher(self, running: bool) -> None:
        self.watch_label.set_label("on" if running else "off")
        self.watch_label.set_css_classes(["status-on" if running else "status-off"])
        self.watch_button.set_label("Stop" if running else "Start")

    def show_desktop(self, theme_id: str | None, icons_id: str | None, text: str) -> None:
        self.theme.show_value(theme_id)
        self.icons.show_value(icons_id)
        self.theme_status.set_label(text)

    def show_live(self, state: str) -> None:
        label, css = LIVE.get(state, ("unknown", "status-off"))
        self.live_label.set_label(label)
        self.live_label.set_css_classes([css])
        self.live_button.set_visible(state in ("off", "restart"))
        self.live_button.set_label("Turn on…" if state == "off" else "How…")

    def show_dock(self, magnify: bool) -> None:
        quiet_switch(self.dock, magnify)

    def show_decoder(self, key: str) -> None:
        self.decoder.show_value(key)

    def show_decoder_status(self, text: str) -> None:
        self.decoder_status.set_label(text)

    def show_autostart(self, enabled: bool) -> None:
        quiet_switch(self.autostart, enabled)
