"""Theme Builder controller: the new-build form, the builds and the installed themes."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

from src import paths
from src.controller.tasks import later
from src.model import assistant, build as builds
from src.model.build import ENGINES, Build
from src.model.environment import ENVIRONMENT
from src.model.theme import LIBRARY, installing


class BuilderController:
    def __init__(self, app) -> None:
        self.app, self.window, self.tasks = app, app.window, app.tasks
        self.view = None
        self.engines: list[str] = []
        self.ai: dict = {"engine": None, "model": "", "effort": "", "flags": ""}   # what AI sessions run
        self._shown = None              # what the lists were last drawn from

    def attach(self, view) -> None:
        self.view = view
        self.refresh()
        self.form_changed()

    # ---------------------------------------------------------------- showing state
    def refresh(self) -> None:
        """Read themes, builds and AI engines (a few milliseconds) and redraw what changed."""
        library = LIBRARY.themes()
        sessions = builds.ai_sessions()
        themes = [t.public() for t in library.values()]
        states = [b.state(library, sessions) for b in Build.all()]
        busy_ids = [tid for tid in library if installing(tid)]
        self.engines = builds.engines()
        self.ai = assistant.chosen(self.engines)
        shown = json.dumps([themes, states, busy_ids, self.engines, self.ai,
                            sorted(self.tasks.busy & {"install", "fix"})], sort_keys=True)
        if shown == self._shown:
            return
        self._shown = shown
        themes_changed = themes != self.app.themes
        self.app.themes, self.app.builds = themes, states
        self.view.show_assistant(assistant.describe(self.ai), bool(self.engines))
        self.view.show_builds(states, self.tasks.busy, bool(self.engines), ENGINES)
        self.view.show_themes(themes, busy_ids)
        self.form_changed()
        if themes_changed:
            self.app.themes_changed()

    def redraw(self) -> None:
        self._shown = None
        self.refresh()

    def form_changed(self) -> None:
        if self.view is None:
            return
        form = self.view.form()
        missing = [what for what, have in (("a picture", form["image"]), ("a name", form["name"]),
                                           ("a prompt", form["prompt"].strip())) if not have]
        if not ENVIRONMENT.ready():
            hint = "Finish the setup first (top of the window)"
        elif not self.engines:
            hint = "No AI assistant available"
        elif missing:
            hint = "Needs " + ", ".join(missing)
        else:
            hint = ""
        starting = "build" in self.tasks.busy
        self.view.show_form_state("starting…" if starting else hint, not hint and not starting)

    def can_fix(self, build: dict) -> bool:
        return bool(self.engines) and not build.get("session") and "fix" not in self.tasks.busy

    # ---------------------------------------------------------------- the form
    def picture_chosen(self, path: str) -> None:
        error = self.view.set_picture(path)
        if error:
            self.window.toast(f"That file is not a picture I can read: {error}")
            return
        if not self.view.form()["name"]:               # a starting point for the name, from the file name
            stem = re.sub(r"[_\-.]+", " ", os.path.splitext(os.path.basename(path))[0]).strip()
            if stem and len(stem) <= 28 and not re.search(r"\d{4}", stem):
                self.view.name.set_text(stem.title())
        self.form_changed()

    def _temp_file(self, prefix: str, text: str) -> str:
        os.makedirs(paths.CACHE, exist_ok=True)
        fd, path = tempfile.mkstemp(prefix=prefix, suffix=".md", dir=paths.CACHE)
        with os.fdopen(fd, "w") as fh:
            fh.write(text.strip() + "\n")
        return path

    # ---------------------------------------------------------------- the AI assistant
    def choose_assistant(self) -> None:
        """the AI assistant window: engine, model, effort and extra flags"""
        if not self.engines:
            self.window.toast("No AI assistant available")
            return

        def save(choice: dict) -> None:
            try:
                self.ai = assistant.choose(choice["engine"], choice["model"], choice["effort"], choice["flags"])
            except (OSError, ValueError) as e:
                self.window.toast(f"Not saved: {e}")
                return
            self.window.toast("AI assistant: " + assistant.describe(self.ai))
            self.redraw()

        self.view.ask_assistant(assistant.catalog(self.engines), self.ai, save)

    def _ai_argv(self) -> list[str]:
        """the options that make a build command run the chosen engine, model and effort"""
        return ["--engine", self.ai["engine"], "--model", self.ai["model"], "--effort", self.ai["effort"],
                "--flags", self.ai["flags"]]

    def build(self) -> None:
        form = self.view.form()
        if "build" in self.tasks.busy or not self.ai.get("engine"):
            return
        prompt_file = self._temp_file("prompt-", form["prompt"])
        argv = paths.command("build", "--name", form["name"], "--image", form["image"], "--prompt-file",
                             prompt_file) + self._ai_argv()
        engine = self.ai["engine"]

        def done(ok: bool, out: str) -> None:
            os.remove(prompt_file)
            lines = [line for line in (out or "").splitlines() if line.strip()]
            if ok:
                self.window.toast(f"Building “{form['name']}” with {ENGINES[engine]}: see the terminal window")
            else:
                self.window.toast("Could not start the build: " + (lines[-1] if lines else "no message"))
            self.redraw()

        if self.tasks.run("build", argv, done):
            self.form_changed()

    # ---------------------------------------------------------------- builds
    @staticmethod
    def _name(item: dict, fallback: str) -> str:
        return str(item.get("name") or item.get("id") or fallback)

    @staticmethod
    def _pack_dir(build: dict) -> str:
        return os.path.join(str(build["dir"]), "pack")

    def _fix_actions(self, build: dict):
        if not self.can_fix(build):
            return None
        return [("Fix with AI", "Open an AI session in this build that fixes these problems, validates again "
                 "and reinstalls", lambda: self.resume(build))]

    def open_folder(self, build: dict) -> None:
        subprocess.Popen(["xdg-open", str(build["dir"])], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)

    def validate(self, build: dict) -> None:
        name = self._name(build, "pack")

        def done(ok: bool, out: str) -> None:
            self.window.show_report(f"{name}: {'passes validation' if ok else 'validation found problems'}", out,
                                    None if ok else self._fix_actions(build))

        if not self.tasks.run("validate", paths.command("pack", "validate", self._pack_dir(build)), done):
            self.window.toast("A validation is already running")

    def install(self, build: dict) -> None:
        name = self._name(build, "pack")

        def done(ok: bool, out: str) -> None:
            self.window.show_report(f"{name}: {'installed' if ok else 'could not be installed'}", out,
                                    None if ok else self._fix_actions(build))
            self.window.toast(f"“{name}” installed: choose it under Installed themes" if ok
                              else f"“{name}” was not installed")
            self.redraw()
            self.app.refresh(full=True)
            if ok and "applying the new version" in (out or ""):
                later(1500, self.app.settings.check_desktop)

        if not self.tasks.run("install", paths.command("pack", "install", self._pack_dir(build)), done):
            self.window.toast("An install is already running")
            return
        self.redraw()                                  # grey out the Install buttons while it runs

    def resume(self, build: dict, findings: str | None = None) -> None:
        """Open an AI session in the build that finishes it, or fixes what validation (and, when given,
        the desktop check) reports."""
        name = self._name(build, "build")
        if not self.engines or not self.ai.get("engine"):
            self.window.toast("No AI assistant available")
            return
        engine = self.ai["engine"]
        argv = paths.command("build", "--resume", str(build["dir"])) + self._ai_argv()
        problems = self._temp_file("check-", findings) if findings else None
        if problems:
            argv += ["--problems-file", problems]

        def done(ok: bool, out: str) -> None:
            if problems:
                os.remove(problems)
            lines = [line for line in (out or "").splitlines() if line.strip()]
            self.window.toast(f"{ENGINES.get(engine, engine)} is working on “{name}”: see the terminal window" if ok
                              else "Could not start the AI: " + (lines[-1] if lines else "no message"))
            self.redraw()

        if not self.tasks.run("fix", argv, done):
            self.window.toast("An AI session is already being started")

    def _why_not_ai_edit(self, build: dict) -> str:
        if build.get("state") == "building":
            return "The AI is still working on this build."
        if build.get("session"):
            return "An AI session is already open in this build: switch to its terminal window."
        if not build.get("pack"):
            return "This build has no finished theme yet: use Continue with AI first."
        if not self.engines:
            return "No AI assistant is installed (Claude Code or Codex)."
        if self.tasks.busy & {"fix", "install"}:
            return "Wait for the AI session or install that is starting to finish."
        return ""

    def edit(self, build: dict) -> None:
        """the Edit button: rename the theme, or have the AI change it"""
        name = self._name(build, "build")
        why = self._why_not_ai_edit(build)
        body = ("Rename it, or describe a change and let the AI make it: it opens in a terminal in this build, "
                "changes the theme, checks it against the Spec Sheet and installs it again.")
        if why:
            body += "\n\nEdit with AI is not available now. " + why
        disabled = ({"ai"} if why else set()) | ({"rename"} if "install" in self.tasks.busy else set())

        def picked(response: str) -> None:
            if response == "rename":
                self.rename(build)
            elif response == "ai":
                self.edit_with_ai(build)

        self.window.choose(f"Edit “{name}”", body, [("cancel", "Cancel", ""), ("rename", "Rename…", ""),
                                                   ("ai", "Edit with AI…", "suggested")], picked, disabled)

    def edit_with_ai(self, build: dict) -> None:
        name = self._name(build, "build")
        why = self._why_not_ai_edit(build)
        if why:
            self.window.toast(why)
            return
        engine = self.ai["engine"]

        def go(request: str) -> None:
            if self._why_not_ai_edit(build):
                self.window.toast(self._why_not_ai_edit(build))
                return
            request_file = self._temp_file("edit-", request)
            argv = paths.command("build", "--edit", str(build["dir"]), "--request-file", request_file) + \
                self._ai_argv()

            def done(ok: bool, out: str) -> None:
                os.remove(request_file)
                lines = [line for line in (out or "").splitlines() if line.strip()]
                self.window.toast(f"{ENGINES.get(engine, engine)} is editing “{name}”: see the terminal window" if ok
                                  else "Could not start the AI: " + (lines[-1] if lines else "no message"))
                self.redraw()

            if not self.tasks.run("fix", argv, done):
                os.remove(request_file)
                self.window.toast("An AI session is already being started")

        self.window.ask_long_text(
            f"Edit “{name}” with AI",
            f"Describe what should change. {ENGINES.get(engine, engine)} makes the change in a terminal you can "
            "watch, follows the Spec Sheet, then installs the theme again. Everything else stays as it is.\n\n"
            f"Runs: {assistant.describe(self.ai)} (change it under Build, AI assistant).",
            "For example: draw The Life's icon as a clear cross on a hill, not a blob",
            "Edit with AI", go)

    def rename(self, build: dict) -> None:
        old = self._name(build, "")

        def renamed(new: str) -> None:
            def done(ok: bool, out: str) -> None:
                last = out.splitlines()[-1] if out else ""
                self.window.toast(f"Renamed to “{new}”" if ok else f"Not renamed: {last}")
                self.redraw()
            if not self.tasks.run("rename", paths.command("pack", "rename-build", str(build["dir"]), new), done):
                self.window.toast("A rename is already running")

        self.window.ask_text("Rename theme", "The new name is shown under Builds and, once the theme is installed, "
                             "under Installed themes. Nothing is rebuilt.", old, "Rename", renamed)

    def delete_build(self, build: dict) -> None:
        name = self._name(build, "build")
        folder = os.path.basename(str(build["dir"]).rstrip("/"))
        body = (f"The folder {folder} is deleted with everything in it: the picture copy, notes, renders and the "
                "pack. " + ("The installed theme is a separate copy and stays installed."
                            if build.get("state") == "installed" else "This cannot be undone."))

        def go() -> None:
            def done(ok: bool, out: str) -> None:
                last = out.splitlines()[-1] if out else ""
                self.window.toast(f"Build “{name}” deleted" if ok else f"Not deleted: {last}")
                self.redraw()
            self.tasks.run("delete-build", paths.command("pack", "delete-build", str(build["dir"])), done)

        self.window.confirm(f"Delete this “{name}” build?", body, "Delete", go)

    # ---------------------------------------------------------------- installed themes
    def apply_theme(self, theme: dict) -> None:
        if theme.get("video"):
            self.app.settings.pick_scene(theme["id"])
        else:
            self.app.settings.pick_theme(theme["id"])

    def remove_theme(self, theme: dict) -> None:
        def go() -> None:
            def done(ok: bool, out: str) -> None:
                last = out.splitlines()[-1] if out else ""
                self.window.toast(f"“{theme['name']}” deleted" if ok else f"Not deleted: {last}")
                self.redraw()
                self.app.refresh(full=True)
            self.tasks.run("remove", paths.command("pack", "remove", theme["id"]), done)

        self.window.confirm(f"Delete “{theme['name']}”?", "Its wallpaper, icons and desktop look are uninstalled. "
                            "The build folder it came from is kept (delete that under Builds), so it can be "
                            "installed again.", "Delete", go)
