"""Spec sheet controller: loads, saves and restores the text the page edits."""

from __future__ import annotations

import os
import shutil

from src.files import read_text
from src import paths
from src.model.build import DEFAULT_SPEC


class SpecController:
    def __init__(self, window) -> None:
        self.window = window
        self.view = None
        self.source = None              # the file whose text is in the editor

    def attach(self, view) -> None:
        self.view = view
        self.load()

    def load(self) -> None:
        """show your copy, or the shipped default until you save one"""
        path = paths.USER_SPEC if os.path.exists(paths.USER_SPEC) else \
            (DEFAULT_SPEC if os.path.exists(DEFAULT_SPEC) else None)
        try:
            text = read_text(path, encoding="utf-8", errors="replace") if path else ""
        except OSError as e:
            text, path = "", None
            self.window.toast(f"Could not read the spec: {e}")
        self.source = path
        self.view.set_text(text)
        self.edited()

    def edited(self) -> None:
        if self.view.modified():
            label, css = "● Unsaved changes", "unsaved"
        elif self.source == paths.USER_SPEC:
            label, css = "Your spec · " + paths.USER_SPEC.replace(paths.HOME, "~"), "status-off"
        elif self.source == DEFAULT_SPEC:
            label, css = "Showing the shipped default; your own copy is created when you save", "status-off"
        else:
            label, css = "No spec sheet is installed; what you save here becomes the spec", "status-off"
        self.view.show_state(label, css)

    def save(self) -> bool:
        if not self.view.modified() and self.source == paths.USER_SPEC:
            return False
        try:
            os.makedirs(os.path.dirname(paths.USER_SPEC), exist_ok=True)
            tmp = paths.USER_SPEC + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(self.view.text())
            os.replace(tmp, paths.USER_SPEC)
        except OSError as e:
            self.window.toast(f"Could not save the spec: {e}")
            return False
        self.source = paths.USER_SPEC
        self.view.mark_saved()
        self.edited()
        self.window.toast("Spec saved: the next build follows it")
        return True

    def revert(self) -> None:
        if self.view.modified():
            self.window.confirm("Discard unsaved edits?", "The spec is reloaded as it was last saved.", "Discard",
                                self.load)
        else:
            self.load()

    def restore_default(self) -> None:
        if not os.path.exists(DEFAULT_SPEC):
            self.window.toast("The shipped default spec is missing, so there is nothing to restore")
            return

        def go() -> None:
            try:
                os.makedirs(os.path.dirname(paths.USER_SPEC), exist_ok=True)
                shutil.copyfile(DEFAULT_SPEC, paths.USER_SPEC)
            except OSError as e:
                self.window.toast(f"Could not restore the default: {e}")
                return
            self.load()
            self.window.toast("Default spec restored")

        self.window.confirm("Restore the default spec?", "Your edited spec sheet is replaced by the one this app "
                            "shipped with. This cannot be undone.", "Restore default", go)

    def close_request(self) -> bool:
        """True stops the window from closing (unsaved edits: ask first)"""
        if not self.view.modified():
            return False
        self.window.show_page("spec")

        def answer(response: str) -> None:
            if response == "save" and not self.save():
                return
            if response in ("save", "discard"):
                self.view.mark_saved()
                self.window.close()

        self.window.choose("Save the spec sheet?", "The spec sheet has edits that are not saved.",
                           [("cancel", "Cancel", ""), ("discard", "Discard", "destructive"),
                            ("save", "Save", "suggested")], answer)
        return True
