"""Paths, themes, validation, settings and the player's remembered state."""

import json
import os
import shutil
import subprocess
import unittest

import tests                                         # noqa: F401  (sets the throwaway data folder)
from src import paths
from src.model.player import PLAYER
from src.model.settings import SETTINGS
from src.model.pack import TEMPLATE, Pack
from src.model.theme import LIBRARY, Theme, gtk_theme
from src.model.validation import contrast, rgb, validate

SAMPLE = tests.make_pack(os.path.join(tests.DATA, "sample-pack"))


class PathsTest(unittest.TestCase):
    def test_data_folder_is_the_override(self):
        self.assertEqual(paths.DATA_DIR, tests.DATA)
        self.assertTrue(paths.PACKS.startswith(tests.DATA))

    def test_no_path_of_one_computer_in_the_code(self):
        """nothing may name a particular user's home folder"""
        out = subprocess.run(["grep", "-rIl", "--exclude-dir=data", "--exclude-dir=.git", "--exclude-dir=dist",
                              "--exclude-dir=logs", "--exclude-dir=__pycache__", "-e", "/home/", paths.APP_DIR],
                             capture_output=True, text=True).stdout.split("\n")
        self.assertEqual([p for p in out if p and not p.endswith(("test_core.py", ".so"))], [])

    def test_command_runs_this_checkout(self):
        self.assertEqual(paths.command("pack", "list")[1:], [paths.APP_ENTRY, "pack", "list"])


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
        text = open(style).read()
        open(style, "w").write(text[:text.rindex("\nCUSTOM = {") + 1] + "CUSTOM = {}\n")
        report, _ = validate(pack, deep=False)
        self.assertIn("org.biblemulti.thelife", "\n".join(report.warnings))

    def test_broken_pack_is_refused(self):
        pack = os.path.join(tests.DATA, "broken")
        shutil.rmtree(pack, ignore_errors=True)
        shutil.copytree(SAMPLE, pack, ignore=shutil.ignore_patterns("*.mp4"))
        manifest = json.load(open(os.path.join(pack, "theme.json")))
        manifest.update(id="Bad Id", accent="pink")
        manifest["terminal"]["foreground"] = manifest["terminal"]["background"]
        json.dump(manifest, open(os.path.join(pack, "theme.json"), "w"))
        report, _ = validate(pack, deep=False)
        text = "\n".join(report.errors)
        for expected in ('"id"', '"accent"', "wallpaper", "terminal: foreground on background"):
            self.assertIn(expected, text)

    def test_scaffold(self):
        folder = os.path.join(tests.DATA, "scaffolded")
        shutil.rmtree(folder, ignore_errors=True)
        self.assertEqual(Pack.new(folder, "night-sea", "Night Sea", "olive"), 0)
        manifest = json.load(open(os.path.join(folder, "theme.json")))
        self.assertEqual((manifest["id"], manifest["name"], manifest["accent"]), ("night-sea", "Night Sea", "olive"))
        self.assertEqual(sorted(os.listdir(folder)), sorted(os.listdir(TEMPLATE)))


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


if __name__ == "__main__":
    unittest.main()
