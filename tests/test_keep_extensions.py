"""Keep GNOME extensions on: switched back on at log-in when the setting allows it."""

import os
import tempfile
import unittest
from unittest import mock

import tests                                         # noqa: F401  (sets the throwaway data folder)
from src.model import appcolors
from src.model.settings import SETTINGS


class KeepExtensionsTest(unittest.TestCase):
    def run_keep(self, off: bool):
        sets = []

        def fake(argv, **_kw):
            if argv[:2] == ["gsettings", "set"]:
                sets.append(argv)
            return mock.Mock(stdout="true" if off else "false", returncode=0)

        with mock.patch.object(appcolors.subprocess, "run", fake):
            return appcolors.keep_extensions_on(), sets

    def tearDown(self):
        SETTINGS.save(keep_extensions=True)

    def test_on_by_default_and_turns_them_back_on(self):
        self.assertTrue(SETTINGS.get("keep_extensions"))
        done, sets = self.run_keep(off=True)
        self.assertTrue(done)
        self.assertEqual(sets, [["gsettings", "set", "org.gnome.shell", "disable-user-extensions", "false"]])

    def test_switch_off_leaves_them_alone(self):
        SETTINGS.save(keep_extensions=False)
        done, sets = self.run_keep(off=True)
        self.assertIsNone(done)
        self.assertEqual(sets, [])

    def test_nothing_to_do_when_on(self):
        self.assertEqual(self.run_keep(off=False), (None, []))

    def test_reads_the_stack_report(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(appcolors, "DESKTOP_STACK", os.path.join(d, "s")):
            self.assertIsNone(appcolors.icons_above_wallpaper())          # no report yet
            with open(appcolors.DESKTOP_STACK, "w") as fh:
                fh.write("DESKTOP 0 Animated wallpaper\nDESKTOP 0 Desktop Icons 1\nNORMAL 2 Files\n")
            self.assertTrue(appcolors.icons_above_wallpaper())
            with open(appcolors.DESKTOP_STACK, "w") as fh:
                fh.write("DESKTOP 0 Desktop Icons 1\nDESKTOP 0 Animated wallpaper\n")
            self.assertFalse(appcolors.icons_above_wallpaper())

if __name__ == "__main__":
    unittest.main()
