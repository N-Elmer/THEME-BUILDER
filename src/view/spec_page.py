"""Spec sheet page: an editor for the instructions the AI follows when it builds a theme.

A view: the controller (controller/spec_controller.py) loads and saves the text.
"""

from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango     # noqa: E402

from src.view.widgets import pill     # noqa: E402


class SpecPage(Gtk.Box):
    def __init__(self, on) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=18, margin_bottom=14,
                         margin_start=18, margin_end=18)
        self.append(Gtk.Label(label="SPEC SHEET", xalign=0, css_classes=["title-big"]))
        self.append(Gtk.Label(
            label="This is what the AI follows when it builds a theme: the quality bar, the files a theme pack "
                  "must contain and the pitfalls to avoid. Edits here change every future build.",
            xalign=0, wrap=True, css_classes=["subtitle-dim"]))
        bar = Gtk.Box(spacing=8)
        self.save_button = Gtk.Button(label="Save", css_classes=["suggested-action"], tooltip_text="Ctrl+S")
        self.save_button.connect("clicked", lambda *_: on.save())
        restore = Gtk.Button(label="Restore default", css_classes=["destructive-action"],
                             tooltip_text="Replace your spec with the one this app shipped with")
        restore.connect("clicked", lambda *_: on.restore_default())
        self.state = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, css_classes=["status-off"])
        for w in (self.save_button,
                  pill("Revert", on.revert, tooltip_text="Throw away unsaved edits and reload the saved spec"),
                  restore, self.state):
            bar.append(w)
        self.append(bar)
        self.editor = Gtk.TextView(monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=14,
                                   right_margin=14, top_margin=12, bottom_margin=12)
        self.buffer = self.editor.get_buffer()
        self.buffer.connect("modified-changed", lambda *_: on.edited())
        frame = Gtk.Box(css_classes=["editor-frame"], overflow=Gtk.Overflow.HIDDEN, vexpand=True)
        frame.append(Gtk.ScrolledWindow(child=self.editor, hexpand=True, vexpand=True))
        self.append(frame)
        keys = Gtk.ShortcutController()                # active while focus is inside this page
        keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Control>s"),
                                           Gtk.CallbackAction.new(lambda *_: on.save() or True)))
        self.add_controller(keys)

    def text(self) -> str:
        return self.buffer.get_text(self.buffer.get_start_iter(), self.buffer.get_end_iter(), False)

    def set_text(self, text: str) -> None:
        """replace the whole text as the saved version (clears undo and the modified mark)"""
        self.buffer.begin_irreversible_action()
        self.buffer.set_text(text)
        self.buffer.end_irreversible_action()
        self.buffer.place_cursor(self.buffer.get_start_iter())
        self.buffer.set_modified(False)

    def modified(self) -> bool:
        return self.buffer.get_modified()

    def mark_saved(self) -> None:
        self.buffer.set_modified(False)

    def show_state(self, label: str, css: str) -> None:
        self.save_button.set_sensitive(self.modified())
        self.state.set_label(label)
        self.state.set_css_classes([css])
