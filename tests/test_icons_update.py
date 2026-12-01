"""New apps get theme icons: the pause watcher notices them and runs  pack update-icons  once."""

import unittest
from unittest import mock

import tests                                         # noqa: F401  (sets the throwaway data folder)
from src.model.settings import SETTINGS
from src.service import watcher


class AppsWatchTest(unittest.TestCase):
    def test_runs_once_when_the_app_folders_settle(self):
        w = watcher.Watcher()
        w.log = lambda *a: None
        sigs = iter([("a",), ("a",), ("a",), ("b",), ("c",), ("c",), ("c",)])
        job = mock.Mock()
        job.poll.return_value = 0                      # finished at once
        with mock.patch.object(watcher, "apps_signature", lambda: next(sigs)), \
                mock.patch.object(watcher.subprocess, "Popen", return_value=job) as popen:
            w.check_apps()                             # first look after login: remembered only
            self.assertEqual(popen.call_count, 0)
            w.check_apps()                             # unchanged since: catch up once
            self.assertEqual(popen.call_count, 1)
            w.check_apps()                             # nothing new
            w.check_apps()                             # an install is touching the folders ...
            w.check_apps()
            self.assertEqual(popen.call_count, 1)
            w.check_apps()                             # ... and has finished
            self.assertEqual(popen.call_count, 2)
            w.check_apps()
            self.assertEqual(popen.call_count, 2)
        self.assertEqual(popen.call_args[0][0][-2:], ["pack", "update-icons"])

    def test_switch_off_waits_and_catches_up_when_on(self):
        self.assertTrue(SETTINGS.get("auto_icons"))      # on by default
        w = watcher.Watcher()
        w.log = lambda *a: None
        try:
            SETTINGS.save(auto_icons=False)
            with mock.patch.object(watcher, "apps_signature", lambda: ("a",)), \
                    mock.patch.object(watcher.subprocess, "Popen") as popen:
                for _ in range(3):
                    w.check_apps()
                self.assertEqual(popen.call_count, 0)
                SETTINGS.save(auto_icons=True)            # turned on: the apps added meanwhile get icons
                w.check_apps()
                self.assertEqual(popen.call_count, 1)
        finally:
            SETTINGS.save(auto_icons=True)

    def test_waits_for_a_running_update(self):
        w = watcher.Watcher()
        w.icons_job = mock.Mock()
        w.icons_job.poll.return_value = None           # still drawing
        with mock.patch.object(watcher.subprocess, "Popen") as popen:
            w.check_apps()
            w.check_apps()
        self.assertEqual(popen.call_count, 0)

    def test_signature_covers_user_and_system_folders(self):
        folders = watcher.app_folders()
        self.assertTrue(any(f.endswith(".local/share/applications") for f in folders))
        self.assertIn("/usr/share/applications", folders)


if __name__ == "__main__":
    unittest.main()
