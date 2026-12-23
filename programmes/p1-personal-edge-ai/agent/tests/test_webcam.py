"""Lending the webcam to Mac apps, with a pretend OBS. Run with: uv run python -m unittest tests.test_webcam"""

import math
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "mac"))
import webcam  # noqa: E402


@unittest.skipUnless(sys.platform == "darwin", "only on a Mac")
class WebcamTest(unittest.TestCase):
    def setUp(self):
        self.open, self.app, self.call, self.stopped = [], False, "", []

        def run(command, **_):
            self.open = [77]

        def stop(one, _):
            self.stopped.append(one)
            self.open = []

        # OBS itself switches its camera on as well
        self.ours = self.page = False
        fakes = {"started_here": lambda one: self.ours, "obs": lambda: list(self.open), "camera_used": lambda: self.app or bool(self.open), "cable_used": lambda: False}
        for name, fake in fakes.items():
            patch.object(webcam, name, fake).start()
        patch.object(webcam.calls, "call", lambda: self.call).start()
        patch.object(webcam.calls, "in_a_browser", lambda: self.page).start()
        patch.object(webcam.subprocess, "run", run).start()
        patch.object(webcam.os, "kill", stop).start()
        patch.object(webcam.time, "sleep", lambda _: None).start()
        self.addCleanup(patch.stopall)
        self.picture = webcam.Picture()

    def test_obs_comes_with_the_call_and_goes_after_it(self):
        self.picture.look(0)
        self.assertEqual(self.open, [])  # nobody asks
        self.app, self.call = True, "Zoom"
        self.picture.look(1)
        self.assertEqual(self.open, [77])
        self.picture.look(5000)
        self.assertEqual(self.stopped, [])  # a long call
        self.app, self.call = False, ""
        self.picture.look(5030)
        self.assertEqual(self.stopped, [])
        self.picture.look(5000 + webcam.QUIET + 1)
        self.assertEqual((self.stopped, self.open), ([77], []))
        self.picture.look(5200)
        self.assertEqual(self.open, [])

    def test_a_call_in_a_browser_counts_too(self):
        self.app = self.page = True
        for now in (0, 100, 1000):
            self.picture.look(now)
        self.assertEqual(self.stopped, [])

    def test_a_page_that_records_is_a_call_but_not_cautas_own_tab(self):
        self.page = True
        with patch.object(webcam, "cable_used", lambda: False):
            self.assertEqual((webcam.call(True), webcam.call(False)), ("your browser", ""))
        with patch.object(webcam, "cable_used", lambda: True):
            self.assertEqual(webcam.call(False), "your browser")
        self.call = "Zoom"
        self.assertEqual(webcam.call(True), "Zoom")

    def test_the_sound_is_on_every_channel(self):
        every = webcam.everywhere(b"\1\0\2\0")
        self.assertEqual(every, b"\1\0" * webcam.CHANNELS + b"\2\0" * webcam.CHANNELS)

    def test_a_far_voice_is_raised_and_silence_is_not(self):
        def sound(loud, times):
            piece = webcam.array("h", [round(loud * 32768 * 2**0.5 * math.sin(i / 5)) for i in range(1600)]).tobytes()
            for _ in range(times):
                out = webcam.array("h", level(piece))
            return (sum(s * s for s in out) / 1600) ** 0.5 / 32768

        level = webcam.Level()
        sound(0.0001, 30)
        self.assertAlmostEqual(sound(0.006, 40), 0.07, delta=0.01)
        self.assertLess(sound(0.0001, 100), 0.003)
        self.assertAlmostEqual(sound(0.3, 5), 0.3, delta=0.02)  # loud enough already

    def test_an_obs_of_the_owner_is_left_alone(self):
        self.open = [5]
        for now in (0, 1000, 9000):
            self.picture.look(now)
        self.assertEqual(self.stopped, [])

    def test_it_knows_its_own_obs_again_after_a_restart(self):
        self.open, self.ours = [77], True
        self.picture.look(1000)
        self.assertEqual(self.stopped, [])
        self.picture.look(1000 + webcam.QUIET + 1)
        self.assertEqual(self.stopped, [77])

    def test_a_camera_without_a_call_is_looked_at_rarely(self):
        self.app = True
        self.picture.look(0)
        self.picture.look(webcam.QUIET + 1)  # closed for a moment to see whether an app is still there
        self.assertEqual(self.stopped, [77])
        self.picture.look(webcam.QUIET + 2)
        self.assertEqual(self.open, [77])
        self.picture.look(webcam.QUIET + 300)
        self.assertEqual(self.stopped, [77])


if __name__ == "__main__":
    unittest.main()
