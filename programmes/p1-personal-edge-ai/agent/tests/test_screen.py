"""Windows and displays, with a pretend screen. Run with: uv run python -m unittest tests.test_screen"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "mac"))
from screen import Screen  # noqa: E402

DISPLAYS = [
    {"name": "Wide", "box": [0, 0, 5120, 1440], "free": [0, 30, 5120, 1328]},
    {"name": "Small", "box": [-1920, 360, 1920, 1080], "free": [-1920, 360, 1920, 1080]},
]


class Pretend(Screen):
    """Moves its windows the way macOS does when they are dragged."""

    def __init__(self):
        super().__init__(None)
        self.windows = [
            {"app": "Google Chrome", "pid": 1, "id": 1, "title": "Cauta", "box": [100, 100, 900, 700]},
            {"app": "Finder", "pid": 2, "id": 2, "title": "Downloads", "box": [200, 200, 2400, 1200]},
            {"app": "Finder", "pid": 2, "id": 3, "title": "Photos", "box": [-1800, 500, 800, 600]},
            {"app": "Passwords", "pid": 3, "id": 4, "title": "Passwords", "box": [0, 40, 500, 500]},
        ]
        self.dropped = None

    def _displays(self):
        return DISPLAYS

    def _own_pid(self):
        return 0

    def _at(self, x, y):
        for w in self.windows:
            left, top, wide, high = w["box"]
            if left <= x < left + wide and top <= y < top + high:
                return w
        return {}

    def _hands(self, action, **job):
        if action == "see":
            return {"windows": [dict(w) for w in self.windows], "title": "", "app": "", "things": [], "text": [], "full": False, "address": ""}
        if action == "what":
            w = self._at(job["x"], job["y"])
            return {"x": job["x"], "y": job["y"], "pid": w.get("pid", 0), "kind": "", "app": w.get("app", ""), "title": w.get("title", ""), "label": "file"}
        if action == "front":
            self.windows.sort(key=lambda w: (str(w["pid"]), w["title"]) != (job["app"], job["window"]))
        if action == "drag":
            if not any(d["box"][0] <= job["to_x"] < d["box"][0] + d["box"][2] and d["box"][1] <= job["to_y"] < d["box"][1] + d["box"][3] for d in DISPLAYS):
                raise ValueError("That is outside the screen")
            w = self._at(job["x"], job["y"])
            dx, dy = job["to_x"] - job["x"], job["to_y"] - job["y"]
            left, top, wide, high = w["box"]
            if job["x"] > left + wide - 6 and job["y"] > top + high - 6:
                w["box"] = [left, top, wide + dx, high + dy]
            elif job["y"] < top + 30:
                w["box"] = [left + dx, top + dy, wide, high]
            else:
                self.dropped = self._at(job["to_x"], job["to_y"])["title"]
        return {}

    def box(self, title):
        return [round(n) for n in next(w["box"] for w in self.windows if w["title"] == title)]


@patch("screen.time.sleep", lambda seconds: None)
class ScreenTest(unittest.TestCase):
    def test_a_window_goes_to_the_other_display_and_fits(self):
        screen = Pretend()
        self.assertIn("display 2", screen.do({"action": "window", "app": "Downloads", "display": "other", "brief": True})["text"])
        left, top, wide, high = screen.box("Downloads")
        self.assertTrue(-1920 <= left and left + wide <= 0 and 360 <= top and top + high <= 1440)

    def test_halves_and_sizes(self):
        for job, box in (
            ({"place": "left"}, [0, 30, 2560, 1328]),
            ({"place": "right", "display": "small"}, [-960, 360, 960, 1080]),
            ({"place": "full"}, [0, 30, 5120, 1328]),
        ):
            screen = Pretend()
            screen.do({"action": "window", "window": "Downloads", "brief": True, **job})
            self.assertEqual(screen.box("Downloads"), box)
        screen = Pretend()
        screen.do({"action": "window", "window": "Downloads", "place": "smaller", "brief": True})
        self.assertEqual(screen.box("Downloads")[2:], [1920, 960])

    def test_without_a_name_it_never_takes_cautas_own_page(self):
        screen = Pretend()
        screen.do({"action": "window", "display": "other", "brief": True})
        self.assertEqual(screen.box("Cauta"), [100, 100, 900, 700])
        self.assertLess(screen.box("Downloads")[0], 0)
        with self.assertRaises(ValueError):
            screen.do({"action": "window", "app": "Passwords", "display": "other"})

    def test_a_file_is_dropped_in_a_window_on_the_other_display(self):
        screen = Pretend()
        screen.windows[1]["box"] = [1200, 200, 2400, 1200]  # not covered
        screen.last = {"from": [0, 0], "shrink": 1}
        screen.do({"action": "drag", "x": 1500, "y": 800, "to_window": "Photos"})
        self.assertEqual(screen.dropped, "Photos")

    def test_it_says_which_window_is_where(self):
        self.assertIn("Finder (display 2): Photos", Pretend()._see())
        self.assertIn("2 = Small, 1920 by 1080, to the left of 1", Pretend()._see())


if __name__ == "__main__":
    unittest.main()
