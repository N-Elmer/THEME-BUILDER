"""Monitors, graphics cards and the player's per-monitor state: the parts that need no display."""

import os
import unittest

import tests                                         # noqa: F401  (sets the throwaway data folder)
from src import paths
from src.files import write_text
from src.model import gpu, screens
from src.model.player import PLAYER, decoder_name

XRANDR = """Monitors: 3
 0: +*DP-1 3840/600x2160/340+0+0  DP-1
 1: +HDMI-1 1920/530x1080/300+3840+0  HDMI-1
 2: +eDP-1 1080/170x1920/300+-1080+0  eDP-1
"""


class ScreensTest(unittest.TestCase):
    def test_monitor_list(self):
        found = screens.parse(XRANDR)
        self.assertEqual([(m["name"], m["x"], m["width"], m["height"]) for m in found],
                         [("DP-1", 0, 3840, 2160), ("HDMI-1", 3840, 1920, 1080), ("eDP-1", -1080, 1080, 1920)])
        self.assertTrue(found[0]["primary"])
        self.assertEqual(screens.largest_screen(found), (3840, 2160))
        self.assertEqual(screens.largest_screen([]), screens.DEFAULT)

    def test_cover_never_stretches(self):
        from src.service.player import cover        # the player module needs GStreamer, as installed
        self.assertEqual(cover(2560, 1600, 1280, 800), (1.0, 1.0))           # same shape: untouched
        sx, sy = cover(1600, 1000, 800, 600)                                  # 16:10 on 4:3: cut the sides
        self.assertAlmostEqual(sx, 1.2)
        self.assertEqual(sy, 1.0)
        sx, sy = cover(1600, 1000, 1600, 900)                                 # 16:10 on 16:9: cut top, bottom
        self.assertEqual(sx, 1.0)
        self.assertAlmostEqual(sy, (16 / 9) / 1.6)

    def test_a_window_covers_the_monitor_it_fills(self):
        from src.service.watcher import covered_monitors
        monitors = [(0, 0, 2560, 1600), (2560, 0, 1920, 1080)]
        maximised_left = (0, 32, 2560, 1568)                                  # below the top bar
        self.assertEqual(covered_monitors(maximised_left, monitors), {0})
        self.assertEqual(covered_monitors((2560, 0, 1920, 1080), monitors), {1})
        self.assertEqual(covered_monitors((0, 0, 4480, 1600), monitors), {0, 1})   # one window over both
        self.assertEqual(covered_monitors((2000, 0, 1200, 800), monitors), set())  # half on each: neither

    def test_wayland_windows_come_from_the_shell(self):
        """in a Wayland session GNOME Shell's extension reports the windows; the same rules apply"""
        from unittest import mock
        from src.service import watcher
        os.makedirs(paths.RUNTIME, exist_ok=True)
        write_text(watcher.WAYLAND_WINDOWS, "0 32 2560 1568 org.gnome.Nautilus\n"
                                            "2560 0 1920 1080 org.gnome.Ptyxis\n")    # a terminal: never pauses
        monitors = [(0, 0, 2560, 1600), (2560, 0, 1920, 1080)]
        try:
            with mock.patch.object(watcher, "wayland", lambda: True):
                covered, why = watcher.evaluate(monitors)
            self.assertEqual(covered, {0})
            self.assertIn("org.gnome.nautilus", why)
            write_text(watcher.WAYLAND_WINDOWS, "")
            with mock.patch.object(watcher, "wayland", lambda: True):
                self.assertEqual(watcher.evaluate(monitors), (set(), "desktop visible"))
        finally:
            os.remove(watcher.WAYLAND_WINDOWS)

    def test_the_player_publishes_each_monitor(self):
        os.makedirs(paths.RUNTIME, exist_ok=True)
        write_text(paths.PLAYER_STATUS, f"playing\n/v.mp4\n{os.getpid()}\nvaapi\ncovered 1\n"
                                        "monitor 0 0 0 2560 1600\nmonitor 1 2560 0 1920 1080\n")
        try:
            d = PLAYER.details()
            self.assertEqual((d["state"], d["decoder"], d["covered"]), ("playing", "vaapi", {1}))
            self.assertEqual(d["monitors"], [(0, 0, 2560, 1600), (2560, 0, 1920, 1080)])
            self.assertEqual(PLAYER.status(), ("playing", "/v.mp4", os.getpid(), "vaapi"))
            write_text(paths.PLAYER_STATUS, f"playing\n/v.mp4\n{os.getpid()}\nintel\n")    # written by 1.0.5
            self.assertEqual(PLAYER.details()["decoder"], "vaapi")
            self.assertEqual(PLAYER.details()["monitors"], [])
        finally:
            os.remove(paths.PLAYER_STATUS)

    def test_decoder_names(self):
        self.assertEqual(decoder_name("intel"), "vaapi")       # the setting saved by 1.0.5 still works
        self.assertEqual(decoder_name("gpu"), "auto")
        self.assertEqual(decoder_name("nvidia"), "nvidia")
        self.assertEqual(decoder_name("quantum"), "auto")


class GpuTest(unittest.TestCase):
    def test_cards_and_render_device(self):
        cards = gpu.gpus()
        for g in cards:
            self.assertTrue(g["node"].startswith("/dev/dri/renderD"))
            self.assertIn("integrated", g)
        index, card = gpu.render_device("battery")
        self.assertIsInstance(index, int)
        if any(g["integrated"] for g in cards) and card:
            self.assertTrue(card["integrated"])                # on battery: the card that uses least power


if __name__ == "__main__":
    unittest.main()
