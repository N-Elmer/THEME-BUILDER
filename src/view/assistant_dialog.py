"""The AI assistant window: which CLI the Theme Builder runs, its model, its effort level and extra flags.

A view: it is given what each installed engine offers (model/assistant.py, catalog()) and the choice to
start from, and hands the new choice to on_save.  It decides nothing itself.
"""

from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk     # noqa: E402

OTHER = "\0other"                       # the "Other…" model: a name typed in by hand
EFFORT_NAMES = {"minimal": "Minimal", "low": "Low", "medium": "Medium", "high": "High", "xhigh": "Extra high",
                "max": "Max", "ultra": "Ultra"}


def effort_name(effort: str) -> str:
    return EFFORT_NAMES.get(effort, effort.capitalize())


class AssistantDialog(Adw.Window):
    """catalog: {engine: {"name", "models": [{"id", "label", "efforts"}], "all_efforts", "configured",
    "choice": {"model", "effort", "flags"}}}; choice: {"engine", ...} to start from;
    on_save({"engine", "model", "effort", "flags"})"""

    def __init__(self, parent, catalog: dict, choice: dict, on_save) -> None:
        super().__init__(transient_for=parent, modal=True, title="AI assistant", default_width=560,
                         default_height=560)
        self.catalog, self.on_save = catalog, on_save
        self.engines = list(catalog)
        self.model_keys: list[str] = []
        self.effort_keys: list[str] = []
        self._quiet = False

        view = Adw.ToolbarView()
        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        header.pack_start(cancel)
        self.save_button = Gtk.Button(label="Save", css_classes=["suggested-action"])
        self.save_button.connect("clicked", lambda *_: self.save())
        header.pack_end(self.save_button)
        view.add_top_bar(header)

        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(
            title="AI assistant",
            description="Used for every AI session the Theme Builder opens: new builds, Continue with AI, "
                        "Fix with AI and Edit with AI. Each engine remembers its own model and effort.")
        page.add(group)
        self.engine = Adw.ComboRow(title="Engine", subtitle="Uses the account you are already signed in to")
        self.engine.set_model(Gtk.StringList.new([catalog[e]["name"] for e in self.engines]))
        self.engine.connect("notify::selected", lambda *_: self._quiet or self.engine_changed())
        group.add(self.engine)
        self.model = Adw.ComboRow(title="Model")
        self.model.connect("notify::selected", lambda *_: self._quiet or self.model_changed())
        group.add(self.model)
        self.custom = Adw.EntryRow(title="Model name", visible=False)
        self.custom.connect("changed", lambda *_: self.update_save())
        group.add(self.custom)
        self.effort = Adw.ComboRow(title="Effort", subtitle="How long the model thinks before it acts: higher "
                                   "is more careful and slower, and uses more of your plan")
        group.add(self.effort)

        advanced = Adw.PreferencesGroup(title="Advanced")
        page.add(advanced)
        self.flags = Adw.EntryRow(title="Extra CLI flags")
        advanced.add(self.flags)
        note = Gtk.Label(label="The AI runs with your own CLI permission settings and asks before acting, unless "
                               "you pass flags here. An option given here wins over the choices above.",
                         wrap=True, xalign=0, css_classes=["dim-label"], margin_top=8)
        advanced.add(note)

        view.set_content(page)
        self.set_content(view)
        start = choice.get("engine") if choice.get("engine") in self.engines else (self.engines or [None])[0]
        if start:
            self._quiet = True
            self.engine.set_selected(self.engines.index(start))
            self._quiet = False
            self.load_engine(start, choice)

    # ---------------------------------------------------------------- filling the rows
    def current_engine(self) -> str | None:
        i = self.engine.get_selected()
        return self.engines[i] if self.engines and 0 <= i < len(self.engines) else None

    def load_engine(self, engine: str, choice: dict) -> None:
        """show this engine's models with the given model, effort and flags selected"""
        info = self.catalog[engine]
        conf = info.get("configured") or {}
        known = {m["id"]: m["label"] for m in info["models"]}
        default = "Default"
        if conf.get("model"):
            default += f" ({known.get(conf['model'], conf['model'])}, as set in {info['name']})"
        else:
            default += f" (as set in {info['name']})"
        options = [("", default)] + [(m["id"], m["label"]) for m in info["models"]] + [(OTHER, "Other…")]
        self.model_keys = [k for k, _ in options]
        model = choice.get("model") or ""
        typed = model and model not in self.model_keys
        self._quiet = True
        self.model.set_model(Gtk.StringList.new([label for _, label in options]))
        self.model.set_selected(self.model_keys.index(OTHER if typed else model))
        self.custom.set_text(model if typed else "")
        self.custom.set_visible(bool(typed))
        self.flags.set_text(choice.get("flags") or "")
        self._quiet = False
        self.fill_efforts(choice.get("effort") or "")
        self.update_save()

    def fill_efforts(self, keep: str) -> None:
        engine = self.current_engine()
        if not engine:
            return
        info = self.catalog[engine]
        model = self.chosen_model()
        levels = next((m["efforts"] for m in info["models"] if m["id"] == model), None) or info["all_efforts"]
        conf = (info.get("configured") or {}).get("effort")
        default = f"Default ({effort_name(conf)}, as set in {info['name']})" if conf else \
            f"Default (as set in {info['name']})"
        self.effort_keys = [""] + list(levels)
        self._quiet = True
        self.effort.set_model(Gtk.StringList.new([default] + [effort_name(e) for e in levels]))
        self.effort.set_selected(self.effort_keys.index(keep) if keep in self.effort_keys else 0)
        self._quiet = False

    def chosen_model(self) -> str:
        i = self.model.get_selected()
        key = self.model_keys[i] if 0 <= i < len(self.model_keys) else ""
        return " ".join(self.custom.get_text().split()) if key == OTHER else key

    def chosen_effort(self) -> str:
        i = self.effort.get_selected()
        return self.effort_keys[i] if 0 <= i < len(self.effort_keys) else ""

    # ---------------------------------------------------------------- reacting
    def engine_changed(self) -> None:
        engine = self.current_engine()
        if engine:
            self.load_engine(engine, self.catalog[engine].get("choice") or {})

    def model_changed(self) -> None:
        i = self.model.get_selected()
        other = 0 <= i < len(self.model_keys) and self.model_keys[i] == OTHER
        self.custom.set_visible(other)
        if other:
            self.custom.grab_focus()
        self.fill_efforts(self.chosen_effort())
        self.update_save()

    def update_save(self) -> None:
        i = self.model.get_selected()
        other = 0 <= i < len(self.model_keys) and self.model_keys[i] == OTHER
        self.save_button.set_sensitive(bool(self.current_engine()) and (not other or bool(self.chosen_model())))

    def save(self) -> None:
        engine = self.current_engine()
        if not engine:
            return
        choice = {"engine": engine, "model": self.chosen_model(), "effort": self.chosen_effort(),
                  "flags": self.flags.get_text().strip()}
        self.close()
        self.on_save(choice)
