"""The Settings app: builds the window, wires views to controllers and keeps the shown state fresh."""

from __future__ import annotations

import os
import sys

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk     # noqa: E402

from src import paths                                                   # noqa: E402
from src.controller.builder_controller import BuilderController         # noqa: E402
from src.controller.settings_controller import SettingsController       # noqa: E402
from src.controller.spec_controller import SpecController               # noqa: E402
from src.controller.tasks import Tasks                                  # noqa: E402
from src.model.desktop import DESKTOP                                   # noqa: E402
from src.model.environment import ENVIRONMENT                           # noqa: E402
from src.model.session import DOCK                                      # noqa: E402
from src.view.builder_page import BuilderPage                           # noqa: E402
from src.view.settings_page import DEFAULT_CHOICE, SettingsPage         # noqa: E402
from src.view.spec_page import SpecPage                                 # noqa: E402
from src.view.style import CSS                                          # noqa: E402
from src.view.window import MainWindow                                  # noqa: E402

MIGRATED = os.path.join(paths.STATE, "migrated")


def settings(schema: str):
    """Gio.Settings for a schema, or None when the schema is not installed"""
    source = Gio.SettingsSchemaSource.get_default()
    return Gio.Settings.new(schema) if source and source.lookup(schema, True) else None
USER_THEME = "org.gnome.shell.extensions.user-theme"


class AppController:
    """One per window.  Holds what the pages share: the themes and builds last read."""

    def __init__(self, application) -> None:
        self.themes: list[dict] = []
        self.builds: list[dict] = []
        self.ticks = 0
        self.window = MainWindow(application, on_refresh=lambda: self.refresh(full=True), on_close=self.closing)
        self.tasks = Tasks(self.window)
        self.active: str | None = None             # id of the theme on the desktop (from "theme status")
        # GNOME tells when its theme settings change; elsewhere the regular refresh notices it.  A schema
        # that is not installed (GNOME Shell's, on another desktop) must not be opened: GLib aborts.
        self.shell_settings = settings("org.gnome.shell")
        self.interface = settings("org.gnome.desktop.interface")
        self.user_theme = settings(USER_THEME)
        self.window.add_banner("setup", self.set_up)
        self.settings = SettingsController(self)
        self.window.add_banner("live", self.settings.live_colours)
        self.builder = BuilderController(self)
        self.spec = SpecController(self.window)
        settings_page, builder_page, spec_page = SettingsPage(self.settings), BuilderPage(self.builder), SpecPage(self.spec)
        self.window.add_page(settings_page, "settings", "Settings", "preferences-system-symbolic")
        self.window.add_page(builder_page, "builder", "Theme Builder", "applications-graphics-symbolic")
        self.window.add_page(spec_page, "spec", "Spec Sheet", "text-x-generic-symbolic")
        self.settings.attach(settings_page)
        self.builder.attach(builder_page)          # reads themes and builds: fills self.themes
        self.spec.attach(spec_page)
        self.window.stack.connect("notify::visible-child-name", lambda *_: self.builder.refresh())
        for source, key in ((self.interface, "gtk-theme"), (self.user_theme, "name")):
            if source and DESKTOP.name == "gnome":
                source.connect(f"changed::{key}", lambda *_: self.settings.refresh_status())
        self.themes_changed()
        try:
            if DOCK.sync():                        # the app was updated: the dock extension follows
                self.window.toast("Dock magnification updated: it takes effect after Alt+F2, r, Enter")
        except OSError:
            pass
        self.refresh(full=True)
        GLib.timeout_add_seconds(4, self.tick)

    # ---------------------------------------------------------------- shared state
    def theme_name(self, theme_id: str) -> str:
        return dict([(t["id"], t["name"]) for t in self.themes] + [DEFAULT_CHOICE]).get(theme_id, theme_id)

    def themes_changed(self) -> None:
        self.settings.themes_changed()
        self.paint()

    def paint(self) -> None:
        """this window in the active theme's colours (cleared when no theme of ours is active).  The active
        theme is the one the desktop backend reports (Desktop.current); "Icon set only" does not change it."""
        theme = next((t for t in self.themes if t["id"] == self.active), None)
        css = ""
        if theme and theme.get("gtk4"):
            colours = dict(theme["gtk4"])
            line = colours.pop("line", "") or colours.get("accent_color", "#888888")
            css = "".join(f"@define-color {k} {v};\n" for k, v in colours.items())
            css += f"@define-color awt_line_color alpha({line}, 0.7);\n"
        self.window.paint_colours(css)

    def set_active(self, theme_id: str | None) -> None:
        if theme_id != self.active:
            self.active = theme_id
            self.paint()

    def refresh(self, full: bool) -> None:
        self.settings.refresh(full)
        if full:
            self.builder.redraw()                  # also re-reads the AI CLIs' own default model and effort
            self.show_setup()

    def tick(self) -> bool:
        self.ticks += 1
        self.settings.refresh(full=False)
        if self.window.page() == "builder":
            self.builder.refresh()                 # builds change state on their own
        if self.settings.live_state in ("off", "restart") and self.ticks % 4 == 0:
            self.settings.refresh_live()           # notices the shell restart that turns them on
        return GLib.SOURCE_CONTINUE

    def closing(self) -> bool:
        return self.spec.close_request()

    # ---------------------------------------------------------------- first run
    def setup_needed(self) -> str | None:
        """"migrate", "setup", or None when the app is ready to use"""
        if os.path.isdir(paths.LEGACY_DIR) and not os.path.exists(MIGRATED):
            return "migrate"
        if not ENVIRONMENT.ready():
            return "setup"
        return None

    def show_setup(self) -> None:
        need = self.setup_needed()
        if "setup" in self.tasks.busy:
            self.window.set_banner("setup", "Setting up… this takes a few minutes", "")
        elif need == "migrate":
            self.window.set_banner("setup", "Themes and settings from the earlier version of this app were found",
                                   "Bring over…")
        elif need == "setup":
            self.window.set_banner("setup", "One step before building or installing themes: the drawing "
                                   "libraries", "Set up…")
        else:
            self.window.set_banner("setup", None)

    def set_up(self) -> None:
        need = self.setup_needed()
        if not need or "setup" in self.tasks.busy:
            return
        if need == "migrate":
            heading, argv = "Bring over your themes and settings?", paths.command("migrate")
            body = ("Your installed themes, builds, settings and the record of your original desktop settings are "
                    "copied into this app's data folder, the themes are installed again from their packs, and "
                    "the wallpaper restarts from here. The old folder is kept until you remove it "
                    "(animated-wallpaper migrate --delete-old).\n\nTakes a few minutes.")
        else:
            heading, argv = "Finish setting up?", paths.command("setup")
            body = ("The drawing libraries that build icon sets and wallpapers are installed into the app's data "
                    "folder, from the app's own package (no download). Takes about a quarter of a minute; a copy "
                    "of the app without them downloads them instead (about 65 MB).")

        def go() -> None:
            def done(ok: bool, out: str) -> None:
                actions = None
                if need == "migrate" and os.path.exists(MIGRATED) and os.path.isdir(paths.LEGACY_DIR):
                    actions = [("Delete the old folder", f"Delete {paths.LEGACY_DIR}: everything in it was "
                                "brought over or is no longer used", self.delete_old)]
                self.window.show_report("Setup finished" if ok else "Setup did not finish", out, actions)
                self.builder.redraw()
                self.refresh(full=True)
            self.tasks.run("setup", argv, done)
            self.show_setup()

        self.window.confirm(heading, body, "Start", go, destructive=False)


    def delete_old(self) -> None:
        def go() -> None:
            self.tasks.run("setup", paths.command("migrate", "--delete-old"),
                           lambda ok, out: self.window.toast(out.splitlines()[-1] if out else "Done"))
        self.window.confirm("Delete the old folder?", f"{paths.LEGACY_DIR} is deleted with everything in it, "
                            "including the old copies of the code and its backups. This cannot be undone.",
                            "Delete", go)


class Application(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=paths.APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.controller = None

    def do_activate(self) -> None:
        if self.controller is None:
            Gtk.Window.set_default_icon_name("io.github.animatedwallpaper.ControlPanel")
            # dark unless the desktop asks for light; the colours themselves come from the active theme
            Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.PREFER_DARK)
            provider = Gtk.CssProvider()
            if hasattr(provider, "load_from_string"):
                provider.load_from_string(CSS)
            else:
                provider.load_from_data(CSS, -1)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            self.controller = AppController(self)
        self.controller.window.present()


def main(args: list[str]) -> int:
    GLib.set_prgname(paths.APP_ID)       # X11 WM_CLASS = app id, so the dock shows our icon
    paths.ensure_data_dirs()
    return Application().run([sys.argv[0]])
