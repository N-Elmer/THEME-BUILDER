"""AI theme builds: a workspace with a picture, a request and the spec sheet, and the AI CLI session
(Claude Code or Codex) that turns them into a theme pack.

The CLI runs in a terminal with your own settings: it asks before acting unless you pass flags that
change that.  Nothing here grants it extra permissions.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shlex
import shutil
import subprocess

from src import paths
from src.model.theme import LIBRARY
from src.model.validation import validate

ENGINES = {"claude": "Claude Code", "codex": "Codex"}
# AWT_CLAUDE_BIN / AWT_CODEX_BIN: run this program instead of the one on PATH (a non-standard install
# location; also how the launch path is tested without starting a real AI session)
ENGINE_BIN = {e: os.environ.get(f"AWT_{e.upper()}_BIN") or e for e in ENGINES}
_WRAPPERS = {"node", "MainThread", "bun", "deno"}       # CLIs that run inside a runtime
DEFAULT_SPEC = os.path.join(paths.BUILDER_ASSETS, "THEME_SPEC.default.md")
CLI_DIR = os.path.join(paths.APP_DIR, "bin")            # holds the "animated-wallpaper" command


class BuildError(Exception):
    """A build operation that cannot go ahead; the message is for the user."""


def engines() -> list[str]:
    """the AI CLIs installed on this computer"""
    return [e for e in ENGINES if shutil.which(ENGINE_BIN[e])]


def spec_path() -> str:
    """your edited spec sheet when there is one, else the one that ships with the app"""
    return paths.USER_SPEC if os.path.exists(paths.USER_SPEC) else DEFAULT_SPEC


def slug(name: str) -> str:
    """a free theme id made from a display name"""
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24].strip("-")
    if len(s) < 2:
        s = "theme-" + s if s else "theme"
    taken = LIBRARY.taken_ids()
    base, n = s, 2
    while s in taken:
        s = f"{base[:21]}-{n}"
        n += 1
    return s


def ai_sessions() -> dict[str, list[int]]:
    """{working folder: [pid, ...]} for every AI CLI session of this user.
    One pass over /proc: the process name is read first, and only matches are looked at further.
    A terminal's own shell is not counted: it stays open after the AI exits.  Neither is Codex's
    background server (codex app-server), which outlives the session that started it."""
    uid, out = os.getuid(), {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            comm = open(f"/proc/{pid}/comm").read().strip()
            if comm not in ENGINES:
                if comm not in _WRAPPERS:
                    continue
                argv = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")[:2]
                if not any(os.path.basename(a.decode(errors="ignore")) in ENGINES for a in argv):
                    continue
            if os.stat(f"/proc/{pid}").st_uid != uid:
                continue
            argv = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")
            if b"app-server" in argv:
                # Codex's shared background server: started from whichever folder a session ran in and
                # left running there afterwards, so it says nothing about a build being worked on
                continue
            out.setdefault(os.path.realpath(os.readlink(f"/proc/{pid}/cwd")), []).append(int(pid))
        except OSError:
            continue
    return out


def _write_json(path: str, data: dict) -> None:
    tmp = f"{path}.tmp-{os.getpid()}"
    with open(tmp, "w") as fh:
        json.dump(data, fh, indent=1)
        fh.write("\n")
    os.replace(tmp, path)


def _same_file(a: str, b: str) -> bool:
    try:
        return open(a, "rb").read() == open(b, "rb").read()
    except OSError:
        return False


def codex_args(user_flags: list[str]) -> list[str]:
    """Codex's options for a build session.

    Codex reads every folder anyway; --add-dir names folders it may also *write*, and it refuses that
    option (and quits) in its read-only mode, which is what it starts in for a folder it has not been
    told to trust.  So the session runs in Codex's normal "workspace-write" sandbox: the build folder
    plus the folders `pack install` writes to.  Anything else (applying the theme to the desktop,
    rendering on the GPU, which its sandbox hides) it asks you to approve.  Flags you pass that choose
    a sandbox yourself win."""
    chosen = next((f for f in user_flags if f in ("-s", "--sandbox") or f.startswith("--sandbox=")
                   or f.startswith("--dangerously") or f == "--full-auto"), None)
    if chosen and (chosen.startswith("--dangerously") or
                   any(v in ("read-only", "danger-full-access") or v.endswith(("=read-only", "=danger-full-access"))
                       for v in user_flags)):
        return user_flags                      # read-only takes no writable folders; full access needs none
    args = [] if chosen else ["--sandbox", "workspace-write"]
    for folder in (paths.DATA_DIR, paths.ICONS, paths.SHELL_THEMES):
        os.makedirs(folder, exist_ok=True)     # Codex rejects a folder that does not exist
        args += ["--add-dir", folder]
    return args + user_flags


class Build:
    """One build workspace: a direct child folder of the builds folder that holds a build.json."""

    def __init__(self, folder: str) -> None:
        self.dir = os.path.realpath(folder)
        if os.path.dirname(self.dir) != os.path.realpath(paths.BUILDS) or \
                not os.path.isfile(os.path.join(self.dir, "build.json")):
            raise BuildError(f"not a build folder: {folder}")          # this check guards every delete

    # ---------------------------------------------------------------- reading
    @classmethod
    def all(cls) -> list["Build"]:
        """every build, newest first"""
        out = []
        if os.path.isdir(paths.BUILDS):
            for d in sorted(os.listdir(paths.BUILDS), reverse=True):
                try:
                    out.append(cls(os.path.join(paths.BUILDS, d)))
                except BuildError:
                    continue
        return out

    @classmethod
    def for_pack(cls, pack_dir: str) -> "Build | None":
        """the build a pack folder belongs to (its ./pack), if any"""
        pack_dir = os.path.abspath(pack_dir)
        if os.path.basename(pack_dir) != "pack":
            return None
        try:
            return cls(os.path.dirname(pack_dir))
        except BuildError:
            return None

    @property
    def pack_dir(self) -> str:
        return os.path.join(self.dir, "pack")

    @property
    def manifest_path(self) -> str:
        return os.path.join(self.pack_dir, "theme.json")

    def info(self) -> dict:
        try:
            d = json.load(open(os.path.join(self.dir, "build.json")))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def sessions(self, known: dict | None = None) -> list[int]:
        """PIDs of the AI sessions working in this build"""
        return (ai_sessions() if known is None else known).get(self.dir, [])

    def state(self, installed: dict | None = None, sessions: dict | None = None) -> dict:
        """What the build is doing right now, as the Settings app shows it:
             building    an AI session is working in it and has not written its report yet
             stopped     no AI session and no pack: the session ended before a pack was made
             pack-ready  it holds a pack that is not the installed one
             installed   its pack is the one installed under that id"""
        b = self.info()
        installed = LIBRARY.themes() if installed is None else installed
        has = os.path.exists(self.manifest_path)
        tid = b.get("id", "")
        if has:
            try:
                tid = json.load(open(self.manifest_path)).get("id", tid)
            except (ValueError, AttributeError):
                pass
        session = bool(self.sessions(sessions))
        report = os.path.exists(os.path.join(self.dir, "REPORT.md"))
        if session and not report:
            state = "building"
        elif has:
            same = _same_file(self.manifest_path, os.path.join(paths.PACKS, tid, "theme.json"))
            state = "installed" if tid in installed and same else "pack-ready"
        else:
            state = "stopped"
        return {"dir": self.dir, "id": tid, "name": b.get("name", ""), "created": b.get("created", ""),
                "engine": b.get("engine", ""), "state": state, "session": session, "report": report, "pack": has}

    # ---------------------------------------------------------------- changing
    def delete(self) -> None:
        """Delete the workspace.  An installed theme is a separate copy and is not touched."""
        if self.sessions():
            raise BuildError("an AI session is still open in this build: close its terminal window first")
        shutil.rmtree(self.dir)

    def rename(self, name: str) -> str:
        """Change the display name: in the build, in its pack, and in the installed theme made from it.
        The id (folder names, shell and icon theme names) stays, so nothing is rebuilt or re-applied.
        Returns what was renamed, for the user."""
        name = " ".join(name.split())
        if not name or len(name) > 40 or any(ord(c) < 32 for c in name):
            raise BuildError("the name must be 1 to 40 characters")
        b = self.info()
        if not b:
            raise BuildError("cannot read build.json")
        old, m = b.get("name", ""), None
        if os.path.exists(self.manifest_path):
            try:
                m = json.load(open(self.manifest_path))
            except (OSError, ValueError) as e:
                raise BuildError(f"cannot read the pack's theme.json: {e}")
        tid = (m or {}).get("id")
        theme = LIBRARY.get(tid) if tid else None
        inst = os.path.join(paths.PACKS, tid, "theme.json") if theme else None
        if theme and theme.installing:
            raise BuildError("this theme is being installed right now: rename it when the install has finished")
        same = bool(inst) and _same_file(self.manifest_path, inst)
        b["name"], b["renamed"] = name, True
        _write_json(os.path.join(self.dir, "build.json"), b)
        self._set_request_line("Name", name)
        if m is not None:
            m["name"] = name
            _write_json(self.manifest_path, m)
        if inst:
            if same:
                shutil.copyfile(self.manifest_path, inst + ".tmp")
                os.replace(inst + ".tmp", inst)
            else:                                  # the installed copy is another version of this pack: name only
                im = json.load(open(inst))
                im["name"] = name
                _write_json(inst, im)
        return f"renamed '{old}' to '{name}'" + (" (build and installed theme)" if inst else " (build)")

    def apply_name(self) -> None:
        """A renamed build keeps its name in build.json.  If the pack says something else (the AI wrote
        it after the rename), the pack follows the build.  Called before validating and installing."""
        b = self.info()
        try:
            m = json.load(open(self.manifest_path))
        except (OSError, ValueError):
            return
        if b.get("renamed") and b.get("name") and isinstance(m, dict) and m.get("name") != b["name"]:
            m["name"] = b["name"]
            _write_json(self.manifest_path, m)

    def _set_request_line(self, key: str, value: str) -> None:
        req = os.path.join(self.dir, "REQUEST.md")
        try:
            text = open(req).read()
            new = re.sub(rf"(?m)^- {key}: .*$", lambda _m: f"- {key}: {value}", text, count=1)
            if new != text:
                with open(req, "w") as fh:
                    fh.write(new)
        except OSError:
            pass

    # ---------------------------------------------------------------- AI sessions
    @classmethod
    def create(cls, name: str, image: str, prompt: str, engine: str, flags: str = "", dry: bool = False) -> "Build":
        """Make a workspace and open the AI session that builds the theme."""
        if engine not in engines():
            raise BuildError(f"engine '{engine}' is not installed (installed: " + (", ".join(engines()) or "none") + ")")
        if not os.path.isfile(image):
            raise BuildError(f"picture not found: {image}")
        if not prompt.strip():
            raise BuildError("the prompt is empty")
        if not os.path.exists(spec_path()):
            raise BuildError("the spec sheet is missing")
        tid = slug(name)
        now = datetime.datetime.now()
        ws = os.path.join(paths.BUILDS, f"{tid}-{now.strftime('%Y%m%d-%H%M%S')}")
        os.makedirs(ws)
        ref = "reference" + (os.path.splitext(image)[1].lower() or ".png")
        shutil.copyfile(image, os.path.join(ws, ref))
        shutil.copyfile(spec_path(), os.path.join(ws, "THEME_SPEC.md"))
        with open(os.path.join(ws, "REQUEST.md"), "w") as fh:
            fh.write(f"# Theme request\n\n- Name: {name}\n- Id: {tid}\n- Reference picture: {ref}\n"
                     f"- Program folder (APP in the spec): {paths.APP_DIR}\n"
                     f"- Data folder (DATA in the spec): {paths.DATA_DIR}\n\n"
                     f"## What the user asked for\n\n{prompt.strip()}\n")
        text = open(os.path.join(paths.BUILDER_ASSETS, "BUILD_PROMPT.md")).read().format(
            reference=ref, id=tid, name=name, app=paths.APP_DIR)
        with open(os.path.join(ws, "PROMPT.txt"), "w") as fh:
            fh.write(text)
        _write_json(os.path.join(ws, "build.json"), {"id": tid, "name": name, "engine": engine,
                                                     "created": now.strftime("%Y-%m-%d %H:%M"), "flags": flags})
        build = cls(ws)
        build._launch(engine, flags, "PROMPT.txt", ref, f"Theme build: {name}", dry)
        return build

    def resume(self, engine: str | None = None, flags: str | None = None, findings: str = "",
               dry: bool = False) -> str:
        """A second AI session in this build: finish it, or fix what validation (and the desktop check,
        passed in as findings) reports.  Returns the engine used."""
        if self.sessions():
            raise BuildError("an AI session is already open in this build: switch to its terminal window")
        b = self.info()
        if not b:
            raise BuildError("cannot read build.json")
        installed = engines()
        engine = engine or (b.get("engine") if b.get("engine") in installed else (installed or [None])[0])
        if engine not in installed:
            raise BuildError("no AI assistant is installed (Claude Code or Codex)")
        flags = b.get("flags", "") if flags is None else flags
        refs = sorted(f for f in os.listdir(self.dir) if f.startswith("reference."))
        if not refs:
            raise BuildError("the build's reference picture is missing")
        old_id = b.get("id", "")
        if os.path.exists(self.manifest_path):
            rep, _ = validate(self.pack_dir)
            out = rep.text()
            if rep.errors:
                situation = "the pack it made does not pass validation yet."
                problems = ("`animated-wallpaper pack validate ./pack` currently reports:\n\n```\n" + out + "\n```\n\n"
                            "Fix every ERROR, and the WARNINGs where the spec says to.")
            else:
                situation = "its pack passes validation; the user asked for another pass over it."
                problems = ("`animated-wallpaper pack validate ./pack` currently passes:\n\n```\n" + out + "\n```\n\n"
                            "Check the work against the spec's quality bar and its checklist, and fix what falls short.")
        else:
            situation = "it stopped before the pack was finished (its session was closed or interrupted)."
            problems = "There is no finished pack yet (`./pack/theme.json` is missing). Build or finish it."
            if old_id in LIBRARY.themes():
                # a theme was installed under this id after this build started (by another build of the
                # same name): give this one a free id, so finishing it cannot replace that theme
                b["id"] = slug(b.get("name") or old_id)
                problems += (f" Use the theme id `{b['id']}`: `{old_id}` belongs to a theme that is already "
                             "installed and must not be replaced.")
        if findings.strip():
            if "passes validation" in situation:
                situation = "its pack passes validation, but the installed theme shows problems on the desktop."
            problems += ("\n\nThe pack was installed and applied. Checking the live desktop against it "
                         "(`animated-wallpaper theme check`) reported:\n\n```\n" + findings.strip() + "\n```\n\n"
                         "Fix every ERROR line in the pack. WARN, LIVE and REOPEN lines are about this computer's "
                         "session, not the pack: mention them in the report and do not work around them.")
        text = open(os.path.join(paths.BUILDER_ASSETS, "FIX_PROMPT.md")).read().format(
            situation=situation, problems=problems, reference=refs[0], app=paths.APP_DIR)
        self._refresh_spec()
        if not dry:
            if b.get("id") != old_id:
                self._set_request_line("Id", b["id"])
            b.setdefault("resumed", []).append({"engine": engine,
                                                "at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")})
            _write_json(os.path.join(self.dir, "build.json"), b)
        with open(os.path.join(self.dir, "FIX_PROMPT.txt"), "w") as fh:
            fh.write(text)
        self._launch(engine, flags, "FIX_PROMPT.txt", refs[0], f"Theme fix: {b.get('name', '')}", dry)
        return engine

    def edit(self, request: str, engine: str | None = None, flags: str | None = None, dry: bool = False) -> str:
        """An AI session that makes the change the user describes to this build's finished pack, then
        validates and reinstalls it.  Returns the engine used."""
        if not request.strip():
            raise BuildError("describe the change first")
        if self.sessions():
            raise BuildError("an AI session is already open in this build: switch to its terminal window")
        if not os.path.exists(self.manifest_path):
            raise BuildError("this build has no finished pack to edit yet: continue it with AI first")
        b = self.info()
        if not b:
            raise BuildError("cannot read build.json")
        installed = engines()
        engine = engine or (b.get("engine") if b.get("engine") in installed else (installed or [None])[0])
        if engine not in installed:
            raise BuildError("no AI assistant is installed (Claude Code or Codex)")
        flags = b.get("flags", "") if flags is None else flags
        refs = sorted(f for f in os.listdir(self.dir) if f.startswith("reference."))
        if not refs:
            raise BuildError("the build's reference picture is missing")
        try:
            tid = json.load(open(self.manifest_path)).get("id", b.get("id", ""))
        except (ValueError, AttributeError):
            tid = b.get("id", "")
        situation = (f"it is installed as the theme `{tid}`." if tid in LIBRARY.themes() and
                     _same_file(self.manifest_path, os.path.join(paths.PACKS, tid, "theme.json"))
                     else "its pack is finished but is not the installed version of the theme.")
        text = open(os.path.join(paths.BUILDER_ASSETS, "EDIT_PROMPT.md")).read().format(
            situation=situation, request=request.strip(), reference=refs[0], app=paths.APP_DIR)
        self._refresh_spec()
        if not dry:
            b.setdefault("edits", []).append({"engine": engine, "request": request.strip(),
                                              "at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")})
            _write_json(os.path.join(self.dir, "build.json"), b)
        with open(os.path.join(self.dir, "EDIT_PROMPT.txt"), "w") as fh:
            fh.write(text)
        self._launch(engine, flags, "EDIT_PROMPT.txt", refs[0], f"Theme edit: {b.get('name', '')}", dry)
        return engine

    def _refresh_spec(self) -> None:
        """a later session follows the spec sheet as it is now, not the copy made when the build started"""
        if os.path.exists(spec_path()):
            shutil.copyfile(spec_path(), os.path.join(self.dir, "THEME_SPEC.md"))

    def _launch(self, engine: str, flags: str, prompt_file: str, ref: str, title: str, dry: bool) -> None:
        """Open a terminal in the build folder running the AI CLI on the prompt file."""
        cli, pf = shlex.quote(ENGINE_BIN[engine]), shlex.quote(prompt_file)
        args = shlex.split(flags or "")
        if engine == "claude":
            # Claude Code works in the build folder; --add-dir lets it read the app's own files
            args = ["--add-dir", paths.APP_DIR] + args
        else:
            args = codex_args(args) + ["-i", ref]
        # "--" ends the options: --add-dir (claude) and -i (codex) take several values and would
        # otherwise swallow the prompt
        cmd = f'{cli} {" ".join(shlex.quote(x) for x in args)} -- "$(cat {pf})"'
        # the session uses the app through its command, whichever way the app was installed
        script = (f'export PATH={shlex.quote(CLI_DIR)}:"$PATH"; cd {shlex.quote(self.dir)} && {cmd}; echo; '
                  'echo "[theme build session ended - you can close this window]"; exec bash')
        if dry:                                    # prepare the folder but do not start the AI
            return
        term = shutil.which("gnome-terminal")
        if not term:
            raise BuildError("gnome-terminal is not installed")
        subprocess.Popen([term, f"--title={title}", f"--working-directory={self.dir}", "--", "bash", "-lc", script],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
