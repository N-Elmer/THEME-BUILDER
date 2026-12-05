"""GNOME's crash guard switches every extension off; the app switches them back on once per event."""

import os
import unittest
from unittest import mock

import tests                                         # noqa: F401  (sets the throwaway data folder)
from src.model import appcolors


class GuardTest(unittest.TestCase):
    def run_heal(self, off: bool, journal: str):
        calls = []

        def fake(argv, **_kw):
            calls.append(argv)
            out = ""
            if argv[:2] == ["gsettings", "get"]:
                out = "true" if off else "false"
            elif argv[0] == "journalctl":
                out = journal
            return mock.Mock(stdout=out, returncode=0)

        with mock.patch.object(appcolors.subprocess, "run", fake):
            result = appcolors.heal_extensions()
        return result, [c for c in calls if c[:2] == ["gsettings", "set"]]

    def setUp(self):
        if os.path.exists(appcolors.GUARD_MARK):
            os.remove(appcolors.GUARD_MARK)

    def test_turns_back_on_once_per_event(self):
        event = "1764870360.000000 DELTA systemd[1851]: Started org.gnome.Shell-disable-extensions.service - x\n"
        done, sets = self.run_heal(True, event)
        self.assertTrue(done)
        self.assertEqual(sets, [["gsettings", "set", "org.gnome.shell", "disable-user-extensions", "false"]])
        done, sets = self.run_heal(True, event)      # switched off again by you: left alone
        self.assertIsNone(done)
        self.assertEqual(sets, [])

    def test_leaves_your_choice_alone_without_an_event(self):
        done, sets = self.run_heal(True, "")
        self.assertIsNone(done)
        self.assertEqual(sets, [])

    def test_nothing_to_do_when_on(self):
        done, sets = self.run_heal(False, "1764870360.0 h systemd[1]: Started x\n")
        self.assertIsNone(done)
        self.assertEqual(sets, [])


if __name__ == "__main__":
    unittest.main()
