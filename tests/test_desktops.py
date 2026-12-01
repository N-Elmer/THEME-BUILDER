"""Desktop backends: which one a session gets, and the looks derived for KDE and XFCE."""

import os
import shutil
import tempfile
import unittest

import tests                                         # noqa: F401  (sets the throwaway data folder)
from src.model import derive
from src.model.desktops import backend, detect
from src.model.desktops.base import Originals
from src.model.theme import Theme

SAMPLE = tests.sample_pack()


class DetectTest(unittest.TestCase):
    def test_sessions(self):
        self.assertEqual(detect({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}), "gnome")
        self.assertEqual(detect({"XDG_CURRENT_DESKTOP": "KDE"}), "kde")
        self.assertEqual(detect({"XDG_CURRENT_DESKTOP": "XFCE"}), "xfce")
        self.assertEqual(detect({"DESKTOP_SESSION": "plasma"}), "kde")
        self.assertEqual(detect({}), "gnome")                                  # unknown: the reference
        self.assertEqual(detect({"XDG_CURRENT_DESKTOP": "GNOME", "ANIMATED_WALLPAPER_DESKTOP": "xfce"}), "xfce")

    def test_every_backend_loads(self):
        for name in ("gnome", "kde", "xfce"):
            d = backend(name)
            self.assertEqual(d.name, name)
            self.assertTrue(d.label)
        self.assertTrue(backend("kde").player_hosted())         # Plasma plays the video itself
        self.assertFalse(backend("xfce").player_hosted())


class DeriveTest(unittest.TestCase):
    def setUp(self):
        self.theme = Theme.load(SAMPLE)

    def test_colours(self):
        self.assertEqual(derive.parse("#ff8000"), (255, 128, 0))
        self.assertEqual(derive.parse("rgba(255, 255, 255, 0.5)", (0, 0, 0)), (128, 128, 128))
        self.assertEqual(derive.hexc((255, 128, 0)), "#ff8000")

    def test_kde_colour_scheme(self):
        text = derive.kde_colors(self.theme)
        for group in ("[Colors:Window]", "[Colors:View]", "[Colors:Selection]", "[Colors:Header]", "[WM]"):
            self.assertIn(group, text)
        self.assertIn("ColorScheme=AWT-sample", text)
        self.assertIn("BackgroundNormal=6,21,19", text)          # window_bg_color #061513

    def test_konsole_keeps_your_transparency(self):
        text = derive.konsole_scheme(self.theme, opacity=0.85)
        self.assertIn("Opacity=0.85", text)
        for i in range(8):
            self.assertIn(f"[Color{i}Intense]", text)

    def test_xfce(self):
        term = derive.xfce_terminal(self.theme)
        self.assertEqual(len(term["color-palette"].split(";")), 16)
        css = derive.gtk3_widgets(self.theme)
        self.assertIn("@define-color theme_bg_color #061513;", css)
        self.assertIn(".xfce4-panel", css)
        folder = tempfile.mkdtemp()
        try:
            derive.xfwm4_theme(self.theme, folder)
            for f in ("themerc", "close-active.png", "title-3-inactive.png", "maximize-toggled-active.png"):
                self.assertTrue(os.path.exists(os.path.join(folder, f)), f)
        finally:
            shutil.rmtree(folder)


class OriginalsTest(unittest.TestCase):
    def test_recorded_once(self):
        path = os.path.join(tempfile.mkdtemp(), "state", "original-test.json")
        o = Originals(path)
        o.record({"a": lambda: "first"})
        o.record({"a": lambda: "second", "b": lambda: "later"})     # a is kept, b is added
        self.assertEqual(o.load(), {"a": "first", "b": "later"})


class TerminalTest(unittest.TestCase):
    def test_each_desktop_prefers_its_own(self):
        from unittest import mock
        from src.model import build
        with mock.patch.object(build.shutil, "which", lambda name: f"/usr/bin/{name}"):
            self.assertEqual(build.terminal_command("T", "/w", ["sh"], "kde")[0], "konsole")
            self.assertEqual(build.terminal_command("T", "/w", ["sh"], "xfce")[0], "xfce4-terminal")
            self.assertEqual(build.terminal_command("T", "/w", ["sh"], "gnome")[0], "gnome-terminal")
        with mock.patch.object(build.shutil, "which", lambda name: None):
            self.assertIsNone(build.terminal_command("T", "/w", ["sh"], "gnome"))


class GnomeTerminalColoursTest(unittest.TestCase):
    """A fresh Ubuntu profile has use-theme-colors=true, which hides every colour a theme writes"""
    T = {"background": "#04131a", "foreground": "#d3f4f7", "palette": ["#000000"] * 16,
         "cursor_background": "#4cecf5", "cursor_foreground": "#04131a",
         "highlight_background": "#1a9aa6", "highlight_foreground": "#eefeff"}

    def test_theme_sets_every_key_and_turns_theme_colours_off(self):
        from src.model.desktops import gnome
        v = gnome.term_values(self.T)
        self.assertEqual(set(v), set(gnome.TERM_KEYS))
        self.assertEqual(v["use-theme-colors"], "false")

    def test_apply_then_restore(self):
        from unittest import mock
        from src.model.desktops import gnome
        prof = "/org/gnome/terminal/legacy/profiles:/:b1dcc9dd-5262-4d8d-a863-c897e6d979b9/"
        calls = []
        run = lambda argv, **kw: calls.append(argv[1:]) or mock.Mock(stdout="", returncode=0)
        original = {prof: {k: "" for k in gnome.TERM_KEYS}}                   # fresh profile: all defaults
        rec = mock.Mock(terminal=self.T)
        with mock.patch.object(gnome, "term_profiles", lambda: [prof]), \
             mock.patch.object(gnome, "term_snapshot", lambda: original), \
             mock.patch.object(gnome.subprocess, "run", run):
            gnome.term_apply(rec)
            self.assertIn(["write", prof + "use-theme-colors", "false"], calls)
            calls.clear()
            gnome.term_apply(None)
            self.assertIn(["reset", prof + "use-theme-colors"], calls)        # back to your own setting


if __name__ == "__main__":
    unittest.main()
