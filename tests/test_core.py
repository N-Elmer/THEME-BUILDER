"""Paths, themes, validation, settings and the player's remembered state."""

import os
import shutil
import subprocess
import unittest

import tests                                         # noqa: F401  (sets the throwaway data folder)
from src.files import read_json, read_text, write_json, write_text
from src import paths
from src.model.player import PLAYER
from src.model.settings import SETTINGS
from src.model.pack import TEMPLATE, Pack
from src.model.theme import LIBRARY, Theme, gtk_theme
from src.model.validation import contrast, rgb, validate

SAMPLE = tests.sample_pack()


class PathsTest(unittest.TestCase):
    def test_data_folder_is_the_override(self):
        self.assertEqual(paths.DATA_DIR, tests.DATA)
        self.assertTrue(paths.PACKS.startswith(tests.DATA))

    def test_no_path_of_one_computer_in_the_code(self):
        """nothing may name a particular user's home folder"""
        # (/home/tester is the user inside the test containers, scripts/containers)
        out = subprocess.run(["grep", "-rIlP", "--exclude-dir=data", "--exclude-dir=venv", "--exclude-dir=.git", "--exclude-dir=dist",
                              "--exclude-dir=logs", "--exclude-dir=__pycache__", "-e", r"/home/(?!tester\b)", paths.APP_DIR],
                             capture_output=True, text=True).stdout.split("\n")
        self.assertEqual([p for p in out if p and not p.endswith(("test_core.py", ".so"))], [])

    def test_videos_go_through_git_lfs(self):
        """a wallpaper video in normal git history would weigh on every clone forever (todo: Git LFS)"""
        if not os.path.isdir(os.path.join(paths.APP_DIR, ".git")) or not shutil.which("git"):
            self.skipTest("not a git checkout, or no git")
        for name in ("themes/example/wallpaper.mp4", "a.webm", "b.mkv", "c.mov"):
            out = subprocess.run(["git", "-C", paths.APP_DIR, "check-attr", "filter", "--", name],
                                 capture_output=True, text=True).stdout
            self.assertTrue(out.strip().endswith("filter: lfs"), out)

    def test_command_runs_this_checkout(self):
        self.assertEqual(paths.command("pack", "list")[1:], [paths.APP_ENTRY, "pack", "list"])


class VersionTest(unittest.TestCase):
    def test_every_spelling_prints_the_version(self):
        import contextlib
        import io
        from src import __version__
        from src.cli.main import main
        for arg in ("version", "--version", "-V"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main([arg]), 0)
            self.assertEqual(out.getvalue().strip(), __version__)


class ThemeTest(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(paths.PACKS, ignore_errors=True)

    def test_a_pack_loads(self):
        theme = Theme.load(SAMPLE)
        self.assertEqual((theme.id, theme.accent, theme.shell, theme.gtk_theme), ("sample", "blue", "AWT-sample", "Yaru-blue-dark"))
        self.assertEqual(theme.video, os.path.join(paths.VIDEOS, "sample.mp4"))
        self.assertEqual(theme.public()["colors"]["bg"], "#061513")
        self.assertNotIn("builtin", theme.public())

    def test_no_themes_ship_with_the_app(self):
        self.assertFalse(os.path.exists(os.path.join(paths.ASSETS, "themes")))
        self.assertEqual(LIBRARY.themes(), {})

    def test_library_lists_installed_packs(self):
        os.makedirs(os.path.join(paths.PACKS, "sample"))
        shutil.copy(os.path.join(SAMPLE, "theme.json"), os.path.join(paths.PACKS, "sample"))
        self.assertEqual(list(LIBRARY.themes()), ["sample"])
        self.assertEqual(LIBRARY.accent_owners(), {"blue": "sample"})
        self.assertIn("default", LIBRARY.taken_ids())

    def test_icon_set_only_keeps_the_active_theme(self):
        """"Icon set only" changes the icons, not which theme is active; a theme whose icons are on screen
        cannot be deleted"""
        from unittest import mock
        from src.model import desktop
        from src.model.desktops import gnome
        os.makedirs(os.path.join(paths.PACKS, "sample"))
        shutil.copy(os.path.join(SAMPLE, "theme.json"), os.path.join(paths.PACKS, "sample"))
        screen = {"name": "'AWT-elsewhere'", "icon-theme": "'AWT-sample'"}
        with mock.patch.object(gnome, "gget", lambda _schema, key: screen.get(key, "''")), \
                mock.patch.object(desktop, "DESKTOP", gnome.GnomeDesktop()), \
                mock.patch("src.model.pack.DESKTOP", gnome.GnomeDesktop()):
            self.assertIsNone(desktop.DESKTOP.current())
            self.assertEqual(desktop.DESKTOP.icons_in_use(), "sample")
            self.assertEqual(Pack.remove("sample"), 1)
            self.assertTrue(os.path.exists(os.path.join(paths.PACKS, "sample", "theme.json")))
            screen["name"] = "'AWT-sample'"
            screen["icon-theme"] = "'Yaru'"
            self.assertEqual(desktop.DESKTOP.current(), "sample")

    def test_accent_names(self):
        self.assertEqual(gtk_theme("default"), "Yaru-dark")
        self.assertEqual(gtk_theme("blue", "light"), "Yaru-blue")


class ValidationTest(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(paths.PACKS, ignore_errors=True)

    def test_colours(self):
        self.assertEqual(rgb("#ffffff"), (1.0, 1.0, 1.0, 1.0))
        self.assertIsNone(rgb("white"))
        self.assertAlmostEqual(contrast(rgb("#000000"), rgb("#ffffff")), 21.0, places=1)

    def test_the_template_makes_a_valid_pack(self):
        report, manifest = validate(SAMPLE, deep=False)        # deep would also draw icons (needs setup)
        self.assertEqual(report.errors, [])
        self.assertEqual(manifest["id"], "sample")
        self.assertEqual([w for w in report.warnings if w.startswith("icons")], [])

    def test_a_style_without_the_scaffold_glyphs_is_warned(self):
        pack = os.path.join(tests.DATA, "no-glyphs")
        shutil.rmtree(pack, ignore_errors=True)
        shutil.copytree(SAMPLE, pack)
        style = os.path.join(pack, "icons", "style.py")
        text = read_text(style)
        write_text(style, text[:text.rindex("\nCUSTOM = {") + 1] + "CUSTOM = {}\n")
        report, _ = validate(pack, deep=False)
        self.assertIn("org.biblemulti.thelife", "\n".join(report.warnings))

    def test_broken_pack_is_refused(self):
        pack = os.path.join(tests.DATA, "broken")
        shutil.rmtree(pack, ignore_errors=True)
        shutil.copytree(SAMPLE, pack, ignore=shutil.ignore_patterns("*.mp4"))
        manifest = read_json(os.path.join(pack, "theme.json"))
        manifest.update(id="Bad Id", accent="pink")
        manifest["terminal"]["foreground"] = manifest["terminal"]["background"]
        write_json(os.path.join(pack, "theme.json"), manifest)
        report, _ = validate(pack, deep=False)
        text = "\n".join(report.errors)
        for expected in ('"id"', '"accent"', "wallpaper", "terminal: foreground on background"):
            self.assertIn(expected, text)

    def test_palette0_must_be_readable_on_the_ansi_colours(self):
        pack = os.path.join(tests.DATA, "light-black")
        shutil.rmtree(pack, ignore_errors=True)
        shutil.copytree(SAMPLE, pack)
        manifest = read_json(os.path.join(pack, "theme.json"))
        manifest["terminal"]["palette"][0] = manifest["terminal"]["palette"][2]   # "black" = green
        write_json(os.path.join(pack, "theme.json"), manifest)
        report, _ = validate(pack, deep=False)
        self.assertIn("palette[0] as text", "\n".join(report.errors))

    def test_scaffold(self):
        folder = os.path.join(tests.DATA, "scaffolded")
        shutil.rmtree(folder, ignore_errors=True)
        self.assertEqual(Pack.new(folder, "night-sea", "Night Sea", "olive"), 0)
        manifest = read_json(os.path.join(folder, "theme.json"))
        self.assertEqual((manifest["id"], manifest["name"], manifest["accent"]), ("night-sea", "Night Sea", "olive"))
        self.assertEqual(sorted(os.listdir(folder)), sorted(os.listdir(TEMPLATE)))


class FilesTest(unittest.TestCase):
    def test_writes_are_whole_and_leave_nothing_behind(self):
        from src.files import write_json
        folder = os.path.join(tests.DATA, "files")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "state.json")
        write_json(path, {"a": 1})
        write_json(path, {"a": 2})
        self.assertEqual(read_json(path), {"a": 2})
        self.assertEqual(os.listdir(folder), ["state.json"])
        with self.assertRaises(TypeError):                       # a failed write keeps the old file
            write_json(path, {"a": object()})
        self.assertEqual(read_json(path), {"a": 2})
        self.assertEqual(os.listdir(folder), ["state.json"])


@unittest.skipUnless(os.environ.get("DISPLAY"), "needs an X session")
class WatcherTest(unittest.TestCase):
    def test_reads_windows_in_process(self):
        from src.service import watcher
        stack, _desk = watcher.root_props()
        self.assertIsInstance(stack, list)
        gone = watcher.window_info(0x1fffffe)                     # no such window: an empty answer, no crash
        self.assertEqual((gone["cls"], gone["covers"]), ([], False))
        covered, why = watcher.evaluate()
        self.assertIsInstance(covered, set)                       # the monitors a window hides
        self.assertIsInstance(why, str)


class StateTest(unittest.TestCase):
    def test_settings_round_trip(self):
        self.assertTrue(SETTINGS.get("link_theme"))
        SETTINGS.save(link_theme=False)
        self.assertFalse(SETTINGS.get("link_theme"))
        SETTINGS.save(link_theme=True)

    def test_player_remembers(self):
        self.assertIsNone(PLAYER.status())
        PLAYER.remember(video="/x/y.mp4", decoder="cpu")
        self.assertEqual(PLAYER.current(), "/x/y.mp4")
        self.assertEqual(PLAYER.state()["decoder"], "cpu")
        with self.assertRaises(ValueError):
            PLAYER.set_decoder("quantum")



class EnvironmentTest(unittest.TestCase):
    """an OS upgrade with a new Python (24.04 to 26.04: 3.12 to 3.14) leaves the drawing libraries behind"""

    def test_stale_after_a_python_upgrade(self):
        import sys
        from src.model.environment import ENVIRONMENT
        os.makedirs(paths.VENV, exist_ok=True)
        cfg = os.path.join(paths.VENV, "pyvenv.cfg")
        try:
            self.assertFalse(ENVIRONMENT.stale())                         # no environment yet
            write_text(cfg, "home = /usr/bin\nversion = 3.1.4\n")
            self.assertTrue(ENVIRONMENT.stale())
            self.assertFalse(ENVIRONMENT.ready())
            write_text(cfg, "version_info = %d.%d.0.final.0\n" % sys.version_info[:2])
            self.assertFalse(ENVIRONMENT.stale())
        finally:
            shutil.rmtree(paths.VENV)


if __name__ == "__main__":
    unittest.main()
