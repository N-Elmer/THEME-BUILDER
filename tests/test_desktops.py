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


class DircolorsTest(unittest.TestCase):
    """ls's light-on-colour highlights get dark text; the user's own ~/.dircolors is never touched"""

    def setUp(self):
        from unittest import mock
        from src import paths
        self.home = tempfile.mkdtemp(prefix="dircolors-")
        self.addCleanup(shutil.rmtree, self.home, True)
        for name, f in (("DIRCOLORS", ".dircolors"), ("DIR_COLORS", ".dir_colors")):
            p = mock.patch.object(paths, name, os.path.join(self.home, f))
            p.start()
            self.addCleanup(p.stop)

    def test_written_readable_and_removed(self):
        from src import paths
        from src.model import dircolors
        if not shutil.which("dircolors"):
            self.skipTest("no dircolors")
        self.assertTrue(dircolors.apply())
        db = open(paths.DIRCOLORS).read().splitlines()
        entry = {l.split()[0]: l.split()[1] for l in db if l and not l.startswith("#") and len(l.split()) > 1}
        self.assertEqual((entry["OTHER_WRITABLE"], entry["STICKY"], entry["SETUID"]), ("30;42", "30;44", "30;41"))
        self.assertEqual(entry["STICKY_OTHER_WRITABLE"], "30;42")                 # the rest stays as ls has it
        self.assertTrue(dircolors.apply())                                       # repeatable
        dircolors.restore()
        self.assertFalse(os.path.exists(paths.DIRCOLORS))

    def test_users_own_file_is_left_alone(self):
        from src import paths
        from src.model import dircolors
        for own in (paths.DIRCOLORS, paths.DIR_COLORS):
            with open(own, "w") as f:
                f.write("DIR 01;35\n")
            self.assertFalse(dircolors.apply())
            dircolors.restore()
            self.assertEqual(open(own).read(), "DIR 01;35\n")
            os.remove(own)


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

    def test_ptyxis_gets_a_palette_and_goes_see_through(self):
        """Ubuntu 25.10+ ships Ptyxis: a palette file per theme, the profile points at it, then back"""
        from unittest import mock
        from src.model.desktops import gnome
        prof = "/org/gnome/Ptyxis/Profiles/0123456789abcdef0123456789abcdef/"
        calls = []
        run = lambda argv, **kw: calls.append(argv[1:]) or mock.Mock(stdout="", returncode=0)
        rec = mock.Mock(terminal=dict(self.T, palette=[f"#0000{i:02x}" for i in range(16)]), id="cube")
        rec.name = "Cube"
        pal = tempfile.mkdtemp()
        with mock.patch.object(gnome, "term_profiles", lambda: [prof]), \
             mock.patch.object(gnome, "term_snapshot", lambda: {prof: {"palette": "'Ubuntu'", "opacity": ""}}), \
             mock.patch.object(gnome, "PTYXIS_PALETTES", pal), \
             mock.patch.object(gnome.LIBRARY, "themes", lambda: {"cube": rec}), \
             mock.patch.object(gnome.subprocess, "run", run):
            gnome.term_apply(rec)
            self.assertIn(["write", prof + "palette", "'animated-wallpaper-cube'"], calls)
            self.assertIn(["write", prof + "opacity", str(gnome.PTYXIS_OPACITY)], calls)
            text = open(os.path.join(pal, "animated-wallpaper-cube.palette")).read()
            self.assertIn("[Dark]\nBackground=#04131a", text)
            self.assertIn("Color15=#00000f", text)
            calls.clear()
            gnome.term_apply(None)
            self.assertIn(["write", prof + "palette", "'Ubuntu'"], calls)
            self.assertIn(["reset", prof + "opacity"], calls)
            self.assertEqual(os.listdir(pal), [])                              # our palettes go too
        shutil.rmtree(pal)


class Ubuntu2604Test(unittest.TestCase):
    """libadwaita 1.6+ (Ubuntu 25.04 on): renamed colour files, CSS variables, accent from the system"""

    def test_colour_file_is_found_by_looking(self):
        from unittest import mock
        from src.model import appcolors as A
        files = {"/org/gnome/Adwaita/styles/main-dark-yaru-blue.css": '@import url("default-dark-yaru-blue.css");',
                 "/org/gnome/Adwaita/styles/default-dark-yaru-blue.css": "@define-color window_bg_color #222;",
                 "/org/gnome/Adwaita/styles/default-light-yaru-blue.css": "@define-color window_bg_color #fff;"}
        with mock.patch.object(A, "_libadwaita", lambda: "/lib/x"), \
             mock.patch.object(A, "_resources", lambda lib: tuple(files)), \
             mock.patch.object(A, "_extract", lambda lib, n: files[n]):
            self.assertEqual(A.colour_file("dark", "blue")[0], "default-dark-yaru-blue.css")
            self.assertEqual(A.colour_file("dark", "red"), (None, None))

    def test_colours_also_written_as_variables(self):
        from unittest import mock
        from src.model import appcolors as A
        rec = mock.Mock(gtk4_colors={"window_bg_color": "#101418", "accent_bg_color": "#ff6a48"})
        self.assertNotIn(":root", A.defines(rec))
        css = A.defines(rec, variables=True)
        self.assertIn("--window-bg-color: #101418;", css)
        self.assertIn("--accent-bg-color: #ff6a48;", css)

    def test_extension_lists_the_running_shell(self):
        import json
        from src.model import appcolors as A
        meta = json.dumps({"uuid": "x", "shell-version": ["45", "49"]}).encode()
        self.assertEqual(json.loads(A.stamp_shell_version(meta, "50"))["shell-version"], ["45", "49", "50"])
        self.assertIs(A.stamp_shell_version(meta, "49"), meta)
        self.assertIs(A.stamp_shell_version(meta, None), meta)

    def test_vscode_glassit_alpha_goes_to_the_shell(self):
        """GlassIt only reaches X11 windows: on Wayland the shell applies its alpha"""
        from unittest import mock
        from src.model import appcolors as A
        home = tempfile.mkdtemp()
        settings = os.path.join(home, "settings.json")
        with mock.patch.object(A.paths, "HOME", home), mock.patch.object(A, "VSCODE_SETTINGS", settings):
            self.assertEqual(A.window_opacity_text(), "")                        # no GlassIt
            os.makedirs(os.path.join(home, ".vscode/extensions/s-nlf-fh.glassit-0.2.6"))
            self.assertIn("com.microsoft.vscode 220\n", A.window_opacity_text())   # GlassIt's default
            with open(settings, "w") as fh:
                fh.write('{\n  // mine\n  "glassit.alpha": 190,\n}')
            self.assertIn("code 190\n", A.window_opacity_text())
            with open(settings, "w") as fh:
                fh.write('{"glassit.alpha": 255}')
            self.assertEqual(A.window_opacity_text(), "")                        # fully opaque: nothing
        shutil.rmtree(home)

    def test_system_accent_selects_the_yaru_accent(self):
        from unittest import mock
        from src.model.desktops import gnome
        with mock.patch.object(gnome, "run", lambda *a: "accent-color color-scheme"), \
             mock.patch.object(gnome, "yaru", lambda: True):
            self.assertEqual(gnome.system_accent(mock.Mock(accent="default")), "orange")
            self.assertEqual(gnome.system_accent(mock.Mock(accent="magenta")), "pink")
            self.assertIsNone(gnome.system_accent(mock.Mock(accent="bark")))    # no such accent any more
        with mock.patch.object(gnome, "run", lambda *a: "color-scheme"):            # GNOME 46
            self.assertIsNone(gnome.system_accent(mock.Mock(accent="blue")))


if __name__ == "__main__":
    unittest.main()
