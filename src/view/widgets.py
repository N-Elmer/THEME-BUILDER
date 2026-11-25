"""Small reusable widgets and layout helpers for the Settings app."""

from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gtk     # noqa: E402


def group(page, title, description=None):
    """a titled group of rows on a preferences page"""
    g = Adw.PreferencesGroup(title=title)
    if description:
        g.set_description(description)
    page.add(g)
    return g


def row(parent, title, subtitle, *widgets):
    """a row with a title on the left and the given widgets on the right"""
    r = Adw.ActionRow(title=title)
    if subtitle:
        r.set_subtitle(subtitle)
    box = Gtk.Box(spacing=10, valign=Gtk.Align.CENTER)
    for w in widgets:
        box.append(w)
    r.add_suffix(box)
    parent.add(r)
    return r


def page_head(page, title, subtitle):
    head = Adw.PreferencesGroup()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_bottom=6)
    box.append(Gtk.Label(label=title, xalign=0, css_classes=["title-big"]))
    box.append(Gtk.Label(label=subtitle, xalign=0, css_classes=["subtitle-dim"], wrap=True))
    head.add(box)
    page.add(head)
    return head


def pill(label, on_click, **props):
    """the app's standard small button"""
    b = Gtk.Button(label=label, css_classes=["pill-action"], valign=Gtk.Align.CENTER, **props)
    b.connect("clicked", lambda *_: on_click())
    return b


def switch_row(title, subtitle, on_change):
    """a row with a switch; on_change(active) fires only on user action (see quiet_switch)"""
    r = Adw.SwitchRow(title=title, subtitle=subtitle)
    r._quiet = False
    r.connect("notify::active", lambda rr, _p: None if rr._quiet else on_change(rr.get_active()))
    return r


class Segmented(Gtk.Box):
    """A choice between options: linked toggle buttons while they fit, a drop-down when there are many.
    on_pick(key) fires only on user action. set_options() can be called again when themes change."""

    def __init__(self, options, on_pick):
        super().__init__(valign=Gtk.Align.CENTER)
        self.buttons, self.drop, self._quiet, self.on_pick = {}, None, False, on_pick
        self.options, self.value = None, None
        self.set_options(options)

    def set_options(self, options):
        options = [(str(k), str(v)) for k, v in options]
        if options == self.options:
            return
        self.options = options
        child = self.get_first_child()
        while child is not None:
            self.remove(child)
            child = self.get_first_child()
        self.buttons, self.drop = {}, None
        if len(options) <= 3 and sum(len(v) for _, v in options) <= 40:
            self.set_css_classes(["linked", "seg"])
            group = None
            for key, label in options:
                b = Gtk.ToggleButton(label=label)
                if group:
                    b.set_group(group)
                group = group or b
                b.connect("toggled", self._toggled, key)
                self.buttons[key] = b
                self.append(b)
        else:
            self.set_css_classes([])
            self.drop = Gtk.DropDown.new_from_strings([v for _, v in options])
            self.drop.set_valign(Gtk.Align.CENTER)
            self.drop.connect("notify::selected", self._selected)
            self.append(self.drop)
        self.show_value(self.value)

    def keys(self):
        return [k for k, _ in self.options]

    def label_of(self, key):
        return dict(self.options).get(key, key)

    def _toggled(self, b, key):
        if b.get_active() and not self._quiet:
            self.value = key
            self.on_pick(key)

    def _selected(self, drop, _):
        i = drop.get_selected()
        if self._quiet or i == Gtk.INVALID_LIST_POSITION or i >= len(self.options):
            return
        self.value = self.options[i][0]
        self.on_pick(self.value)

    def show_value(self, key):
        self.value = key
        self._quiet = True
        if self.drop is not None:
            ks = self.keys()
            self.drop.set_selected(ks.index(key) if key in ks else Gtk.INVALID_LIST_POSITION)
        else:
            for k, b in self.buttons.items():
                b.set_active(k == key)
            if key not in self.buttons:              # no matching option: show none selected
                for b in self.buttons.values():
                    b.set_active(False)
        self._quiet = False


class Swatches(Gtk.DrawingArea):
    """three dots: a theme's accent, background and text colours"""

    def __init__(self, colors):
        super().__init__(content_width=46, content_height=16, valign=Gtk.Align.CENTER)
        self.cols = []
        for k in ("accent", "bg", "fg"):
            c = Gdk.RGBA()
            if isinstance(colors, dict) and colors.get(k) and c.parse(str(colors[k])):
                self.cols.append(c)
        self.set_visible(bool(self.cols))
        self.set_draw_func(self._draw)

    def _draw(self, _area, cr, w, h):
        for i, c in enumerate(self.cols):
            cr.arc(8 + i * 15, h / 2, 6, 0, 6.2832)
            cr.set_source_rgba(c.red, c.green, c.blue, 1)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.35)
            cr.set_line_width(1)
            cr.stroke()


def quiet_switch(row, value):
    row._quiet = True
    row.set_active(value)
    row._quiet = False
