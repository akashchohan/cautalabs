"""Lending the webcam to Mac apps, with a pretend OBS. Run with: uv run python -m unittest tests.test_webcam"""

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
        self.ours = False
        fakes = {"started_here": lambda one: self.ours, "obs": lambda: list(self.open), "camera_used": lambda: self.app or bool(self.open), "cable_used": lambda: False}
        for name, fake in fakes.items():
            patch.object(webcam, name, fake).start()
        patch.object(webcam.calls, "call", lambda: self.call).start()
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
