"""The Settings app's window: header bar, the three pages, banners, toasts and dialogs."""

from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk     # noqa: E402

from src import __version__                       # noqa: E402


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app, on_refresh, on_close) -> None:
        super().__init__(application=app, title="Animated Wallpaper", default_width=760, default_height=900)
        view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.spinner = Gtk.Spinner()
        header.pack_end(self.spinner)
        header.pack_end(Gtk.Label(label=f"v{__version__}", css_classes=["dim-label", "caption"],
                                  tooltip_text=f"Animated Wallpaper {__version__}"))
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh status")
        refresh.connect("clicked", lambda *_: on_refresh())
        header.pack_start(refresh)
        self.stack = Adw.ViewStack()
        header.set_title_widget(Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE))
        view.add_top_bar(header)
        self.banners: dict[str, Adw.Banner] = {}
        self._bar = view
        self.toasts = Adw.ToastOverlay()
        self.toasts.set_child(self.stack)
        view.set_content(self.toasts)
        self.set_content(view)
        self._colours = Gtk.CssProvider()
        self._colours_css = None
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self._colours,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.connect("close-request", lambda *_: on_close())

    # ---------------------------------------------------------------- pages and banners
    def add_page(self, widget, name: str, title: str, icon: str) -> None:
        self.stack.add_titled_with_icon(widget, name, title, icon)

    def page(self) -> str:
        return self.stack.get_visible_child_name()

    def show_page(self, name: str) -> None:
        self.stack.set_visible_child_name(name)

    def add_banner(self, key: str, on_click) -> None:
        banner = Adw.Banner(revealed=False)
        banner.connect("button-clicked", lambda *_: on_click())
        self._bar.add_top_bar(banner)
        self.banners[key] = banner

    def set_banner(self, key: str, title: str | None, button: str = "") -> None:
        """title None hides the banner"""
        banner = self.banners[key]
        if title is not None:
            banner.set_title(title)
            banner.set_button_label(button)
        banner.set_revealed(title is not None)

    def set_busy(self, busy: bool) -> None:
        self.spinner.start() if busy else self.spinner.stop()

    def paint_colours(self, css: str) -> None:
        """Paint this window in a theme's colours directly, so it is right whatever the session does
        about live colours.  An empty string clears them."""
        if css == self._colours_css:
            return
        self._colours_css = css
        if hasattr(self._colours, "load_from_string"):
            self._colours.load_from_string(css)
        else:
            self._colours.load_from_data(css, -1)

    # ---------------------------------------------------------------- messages
    def toast(self, message: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(message[:160]), timeout=3))

    def confirm(self, heading: str, body: str, label: str, action, destructive: bool = True, on_cancel=None):
        d = Adw.MessageDialog(transient_for=self, heading=heading, body=body)
        d.add_response("cancel", "Cancel")
        d.add_response("go", label)
        d.set_response_appearance("go", Adw.ResponseAppearance.DESTRUCTIVE if destructive
                                  else Adw.ResponseAppearance.SUGGESTED)
        d.connect("response", lambda _d, r: action() if r == "go" else (on_cancel and on_cancel()))
        d.present()
        return d

    def message(self, heading: str, body: str, on_close=None) -> None:
        d = Adw.MessageDialog(transient_for=self, heading=heading, body=body)
        d.add_response("ok", "OK")
        d.connect("response", lambda *_: on_close and on_close())
        d.present()

    def choose(self, heading: str, body: str, responses: list[tuple[str, str, str]], on_response,
               disabled: set[str] | frozenset = frozenset()) -> None:
        """responses: [(id, label, "" | "suggested" | "destructive")]; on_response(id);
        disabled: ids shown but not clickable"""
        d = Adw.MessageDialog(transient_for=self, heading=heading, body=body)
        looks = {"suggested": Adw.ResponseAppearance.SUGGESTED, "destructive": Adw.ResponseAppearance.DESTRUCTIVE}
        for rid, label, look in responses:
            d.add_response(rid, label)
            if look:
                d.set_response_appearance(rid, looks[look])
            d.set_response_enabled(rid, rid not in disabled)
        d.set_close_response("cancel")
        d.connect("response", lambda _d, r: on_response(r))
        d.present()

    def ask_text(self, heading: str, body: str, text: str, label: str, on_text, max_length: int = 40) -> None:
        """a one-line question; on_text(new) fires only for a changed, non-empty answer"""
        d = Adw.MessageDialog(transient_for=self, heading=heading, body=body)
        entry = Gtk.Entry(text=text, max_length=max_length, activates_default=True)
        d.set_extra_child(entry)
        d.add_response("cancel", "Cancel")
        d.add_response("go", label)
        d.set_response_appearance("go", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("go")
        d.set_close_response("cancel")

        def answer() -> str:
            return " ".join(entry.get_text().split())
        entry.connect("changed", lambda *_: d.set_response_enabled("go", bool(answer()) and answer() != text))
        d.set_response_enabled("go", False)
        d.connect("response", lambda _d, r: r == "go" and answer() and answer() != text and on_text(answer()))
        d.present()
        entry.grab_focus()

    def ask_long_text(self, heading: str, body: str, placeholder: str, label: str, on_text) -> None:
        """a question answered in a few lines of text; on_text(text) fires only for a non-empty answer"""
        d = Adw.MessageDialog(transient_for=self, heading=heading, body=body)
        view = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=12, right_margin=12, top_margin=10,
                            bottom_margin=10, accepts_tab=False)
        buf = view.get_buffer()
        hint = Gtk.Label(label=placeholder, xalign=0, yalign=0, wrap=True, css_classes=["placeholder"],
                         margin_start=14, margin_end=14, margin_top=11, can_target=False)
        overlay = Gtk.Overlay(child=Gtk.ScrolledWindow(child=view, min_content_height=140, max_content_height=280,
                                                      propagate_natural_height=True))
        overlay.add_overlay(hint)
        frame = Gtk.Box(css_classes=["editor-frame"], overflow=Gtk.Overflow.HIDDEN)
        overlay.set_hexpand(True)
        frame.append(overlay)
        d.set_extra_child(frame)
        d.add_response("cancel", "Cancel")
        d.add_response("go", label)
        d.set_response_appearance("go", Adw.ResponseAppearance.SUGGESTED)
        d.set_close_response("cancel")

        def answer() -> str:
            return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()

        def changed(*_) -> None:
            hint.set_visible(not answer())
            d.set_response_enabled("go", bool(answer()))
        buf.connect("changed", changed)
        changed()
        d.connect("response", lambda _d, r: r == "go" and answer() and on_text(answer()))
        d.present()
        view.grab_focus()

    def show_report(self, title: str, text: str, actions=None):
        """a window with a command's output; actions: optional [(label, tooltip, callback)] in its header"""
        win = Adw.Window(transient_for=self, modal=True, title=title, default_width=720, default_height=520)
        view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        for i, (label, tip, fn) in enumerate(actions or []):
            btn = Gtk.Button(label=label, tooltip_text=tip,
                             css_classes=["suggested-action" if i == 0 else "pill-action"])
            btn.connect("clicked", lambda _b, f=fn: (win.close(), f()))
            header.pack_start(btn)
        view.add_top_bar(header)
        out = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                           left_margin=14, right_margin=14, top_margin=12, bottom_margin=12)
        out.get_buffer().set_text(text or "(no output)")
        view.set_content(Gtk.ScrolledWindow(child=out, vexpand=True))
        win.set_content(view)
        win.present()
        return win
