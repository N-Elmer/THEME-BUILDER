"""Background commands for the Settings app: nothing here blocks the window."""

from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib     # noqa: E402


def run_async(argv: list[str], done=None) -> None:
    """Run a command; done(ok, output) is called on the main loop when it has finished."""
    try:
        proc = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)
    except GLib.Error as e:
        if done:
            done(False, e.message)
        return

    def finished(p, result) -> None:
        try:
            _, out, _ = p.communicate_utf8_finish(result)
            ok = p.get_successful()
        except GLib.Error as e:
            out, ok = e.message, False
        if done:
            done(ok, (out or "").strip())

    proc.communicate_utf8_async(None, None, finished)


def later(milliseconds: int, action) -> None:
    GLib.timeout_add(milliseconds, lambda: (action(), False)[1])


class Tasks:
    """Named long-running commands, one at a time per name, with the window's spinner while any runs."""

    def __init__(self, window) -> None:
        self.window = window
        self.busy: set[str] = set()

    def run(self, key: str, argv: list[str], done) -> bool:
        """False when a task with this key is already running"""
        if key in self.busy:
            return False
        self.busy.add(key)
        self.window.set_busy(True)

        def finished(ok: bool, out: str) -> None:
            self.busy.discard(key)
            self.window.set_busy(bool(self.busy))
            done(ok, out)

        run_async(argv, finished)
        return True
