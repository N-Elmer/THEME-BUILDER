"""Theme Builder page: the form for a new AI build, the builds and the installed themes.

A view: it shows what it is given and sends every click to the controller passed in as `on`
(controller/builder_controller.py).
"""

from __future__ import annotations

import os

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk     # noqa: E402

from src.view.widgets import Swatches, group, page_head, pill, row     # noqa: E402

BUILD_STATES = {"building": ("building…", "status-off"), "pack-ready": ("pack ready", "status-on"),
                "installed": ("installed", "status-on"), "stopped": ("not finished", "status-warn")}


class BuilderPage(Adw.PreferencesPage):
    def __init__(self, on) -> None:
        super().__init__()
        self.on = on
        self.image = None
        self.engines: list[str] = []
        head = page_head(self, "THEME BUILDER", "A picture and a few words in, a full animated theme out: "
                         "wallpaper, top bar, menus, dock, app colours, terminal and icons")
        self.notice = Gtk.Label(xalign=0, wrap=True, css_classes=["unsaved"], visible=False)
        head.add(self.notice)

        g = group(self, "New theme", "Built by the AI assistant you are signed in to on this computer, "
                  "following the Spec sheet")
        self.thumb = Gtk.Picture(can_shrink=True, css_classes=["thumb"], visible=False,
                                 overflow=Gtk.Overflow.HIDDEN, valign=Gtk.Align.CENTER)
        self.thumb.set_size_request(72, 46)
        try:
            self.thumb.set_content_fit(Gtk.ContentFit.COVER)
        except AttributeError:
            pass
        self.image_row = row(g, "Reference picture", "The image the theme takes its mood and colours from",
                             self.thumb, pill("Choose…", self.choose_picture))
        self.name = Adw.EntryRow(title="Theme name")
        self.name.connect("changed", lambda *_: on.form_changed())
        g.add(self.name)

        g = group(self, "Prompt", "What you want: the more specific, the closer the result")
        self.prompt = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=12, right_margin=12,
                                   top_margin=10, bottom_margin=10, accepts_tab=False)
        self.prompt.get_buffer().connect("changed", lambda *_: on.form_changed())
        self.placeholder = Gtk.Label(label="Describe the mood, what should move, colours to favour or avoid…",
                                     xalign=0, yalign=0, wrap=True, css_classes=["placeholder"],
                                     margin_start=14, margin_end=14, margin_top=11, can_target=False)
        overlay = Gtk.Overlay(child=Gtk.ScrolledWindow(child=self.prompt, min_content_height=120,
                                                      max_content_height=260, propagate_natural_height=True))
        overlay.add_overlay(self.placeholder)
        overlay.set_hexpand(True)
        frame = Gtk.Box(css_classes=["editor-frame"], overflow=Gtk.Overflow.HIDDEN)
        frame.append(overlay)
        g.add(frame)

        g = group(self, "Build")
        self.engine = Adw.ComboRow(title="AI engine", subtitle="Uses the account you are already signed in to")
        self.engine.set_model(Gtk.StringList.new([]))
        self.engine.connect("notify::selected", lambda *_: on.form_changed())
        g.add(self.engine)
        advanced = Adw.ExpanderRow(title="Advanced", expanded=False,
                                   subtitle="The AI runs with your own CLI permission settings and asks before "
                                            "acting, unless you pass flags here")
        self.flags = Adw.EntryRow(title="Extra CLI flags")
        advanced.add_row(self.flags)
        g.add(advanced)
        self.hint = Gtk.Label(css_classes=["status-off"], wrap=True, xalign=1, max_width_chars=34)
        self.build_button = Gtk.Button(label="Build theme", css_classes=["suggested-action"], valign=Gtk.Align.CENTER)
        self.build_button.connect("clicked", lambda *_: on.build())
        row(g, "Build theme", "Opens a terminal where the AI works; you can watch and answer its questions",
            self.hint, self.build_button)

        self.builds_group = group(self, "Builds", "Finished packs can be checked and installed from here")
        self.builds_rows: list = []
        self.themes_group = group(self, "Installed themes")
        self.themes_rows: list = []

    # ---------------------------------------------------------------- the form
    def form(self) -> dict:
        buf = self.prompt.get_buffer()
        engine = self.engines[min(self.engine.get_selected(), len(self.engines) - 1)] if self.engines else None
        return {"image": self.image, "name": self.name.get_text().strip(), "engine": engine,
                "prompt": buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False),
                "flags": self.flags.get_text().strip()}

    def show_form_state(self, hint: str, can_build: bool) -> None:
        self.placeholder.set_visible(not self.form()["prompt"])
        self.hint.set_label(hint)
        self.build_button.set_sensitive(can_build)

    def show_engines(self, engines: list[str], names: dict[str, str]) -> None:
        if engines == self.engines:
            return
        keep = self.form()["engine"]
        self.engines = engines
        self.engine.set_model(Gtk.StringList.new([names.get(e, e) for e in engines]))
        if keep in engines:
            self.engine.set_selected(engines.index(keep))
        self.engine.set_sensitive(bool(engines))
        self.engine.set_subtitle("Uses the account you are already signed in to" if engines else
                                 "No AI assistant found: install Claude Code or Codex and sign in, then press refresh")

    def show_notice(self, text: str | None) -> None:
        self.notice.set_label(text or "")
        self.notice.set_visible(bool(text))

    def choose_picture(self) -> None:
        dialog = Gtk.FileDialog(title="Choose a reference picture", modal=True)
        pictures = Gtk.FileFilter()
        pictures.set_name("Pictures")
        pictures.add_mime_type("image/*")
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(pictures)
        dialog.set_filters(store)
        dialog.set_default_filter(pictures)
        start = self.image and os.path.dirname(self.image) or \
            GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or GLib.get_home_dir()
        if start and os.path.isdir(start):
            dialog.set_initial_folder(Gio.File.new_for_path(start))

        def picked(d, result) -> None:
            try:
                chosen = d.open_finish(result)
            except GLib.Error:
                return                                 # cancelled
            if chosen and chosen.get_path():
                self.on.picture_chosen(chosen.get_path())

        dialog.open(self.get_root(), None, picked)

    def set_picture(self, path: str) -> str | None:
        """show the picture's thumbnail; returns an error message when the file is not a picture"""
        try:                                           # small decode: never the full-size image
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 288, 184, True)
            self.thumb.set_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))
        except GLib.Error as e:
            return e.message
        self.image = path
        self.thumb.set_visible(True)
        self.image_row.set_subtitle(os.path.basename(path))
        return None

    # ---------------------------------------------------------------- the lists
    def show_builds(self, builds: list[dict], busy: set[str], can_fix: bool, engine_names: dict[str, str]) -> None:
        """builds: Build.state() of each; busy: the long tasks running now ("install", "fix")"""
        for r in self.builds_rows:
            self.builds_group.remove(r)
        self.builds_rows = []
        if not builds:
            r = Adw.ActionRow(title="No builds yet", subtitle="Builds you start above appear here")
            self.builds_group.add(r)
            self.builds_rows.append(r)
            return
        on = self.on
        for b in builds[:12]:
            state, session, has_pack = str(b.get("state") or "stopped"), bool(b.get("session")), bool(b.get("pack"))
            building = state == "building"
            name = str(b.get("name") or b.get("id") or os.path.basename(str(b["dir"]).rstrip("/")))
            bits = [engine_names.get(str(b.get(k)), str(b.get(k))) for k in ("created", "engine") if b.get(k)]
            if state == "stopped":
                bits.append("the AI session ended before a pack was made")
            elif session and not building:
                bits.append("its AI terminal is still open")
            r = Adw.ActionRow(title=GLib.markup_escape_text(name), subtitle=GLib.markup_escape_text(" · ".join(bits)))
            label, css = BUILD_STATES.get(state, (state, "status-off"))
            box = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
            box.append(Gtk.Label(label=label, css_classes=[css]))

            def button(text, tip, handler, sensitive=True, build=b) -> None:
                btn = pill(text, lambda: handler(build), tooltip_text=tip)
                btn.set_sensitive(sensitive)
                box.append(btn)

            button("Open folder", "Show the build's files", on.open_folder)
            if state == "stopped":
                button("Continue with AI", "An AI session is already open in this build" if session else
                       "Open a new AI session that picks this build up where it stopped",
                       on.resume, not session and can_fix and "fix" not in busy)
            else:
                wait = "The AI is still working on this build" if building else None
                button("Validate", wait or "Check the pack against the spec's rules", on.validate,
                       has_pack and not building)
                button("Install", wait or ("An install is running" if "install" in busy else
                                           "Install the pack (replaces an installed theme with the same id)"),
                       on.install, has_pack and not building and "install" not in busy)
            rename = Gtk.Button(icon_name="document-edit-symbolic", valign=Gtk.Align.CENTER,
                                tooltip_text="An install is running" if "install" in busy else
                                "Rename this theme (also renames it under Installed themes)")
            rename.set_sensitive("install" not in busy)
            rename.connect("clicked", lambda _b, build=b: on.rename(build))
            box.append(rename)
            trash = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["destructive-action"],
                               valign=Gtk.Align.CENTER,
                               tooltip_text="Close this build's AI terminal before deleting it" if session
                               else "Delete this build's folder")
            trash.set_sensitive(not session and "install" not in busy)
            trash.connect("clicked", lambda _b, build=b: on.delete_build(build))
            box.append(trash)
            r.add_suffix(box)
            self.builds_group.add(r)
            self.builds_rows.append(r)

    def show_themes(self, themes: list[dict], installing: list[str]) -> None:
        for r in self.themes_rows:
            self.themes_group.remove(r)
        self.themes_rows = []
        if not themes:
            r = Adw.ActionRow(title="No themes installed yet", subtitle="Build one above: a picture, a name and a few words")
            self.themes_group.add(r)
            self.themes_rows.append(r)
        for t in themes:
            busy = t["id"] in installing
            r = Adw.ActionRow(title=GLib.markup_escape_text(t["name"]),
                              subtitle=GLib.markup_escape_text("being installed…" if busy
                                                               else str(t.get("description") or "")))
            box = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
            box.append(Swatches(t.get("colors")))
            apply_button = pill("Apply", lambda theme=t: self.on.apply_theme(theme),
                                tooltip_text="Wait for the install to finish" if busy
                                else "Switch to this wallpaper and its desktop look")
            apply_button.set_sensitive(not busy)
            box.append(apply_button)
            remove = Gtk.Button(label="Delete", css_classes=["destructive-action"], valign=Gtk.Align.CENTER,
                                tooltip_text="Uninstall this theme (switch to another theme first if it is the "
                                             "active one)")
            remove.set_sensitive(not busy)
            remove.connect("clicked", lambda _b, theme=t: self.on.remove_theme(theme))
            box.append(remove)
            r.add_suffix(box)
            self.themes_group.add(r)
            self.themes_rows.append(r)
