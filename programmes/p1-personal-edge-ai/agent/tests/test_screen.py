"""Windows and displays, with a pretend screen. Run with: uv run python -m unittest tests.test_screen"""

import io
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "mac"))
import alarm  # noqa: E402
import tabs  # noqa: E402
from browser import NeedsYes  # noqa: E402
from screen import Screen  # noqa: E402

DISPLAYS = [
    {"name": "Wide", "box": [0, 0, 5120, 1440], "free": [0, 30, 5120, 1328]},
    {"name": "Small", "box": [-1920, 360, 1920, 1080], "free": [-1920, 390, 1920, 1050]},
]


patch("screen.RING", Path("/nowhere")).start()  # no ring beside the cursor while testing
alarm.SONGS = Path("/dev/null")  # the owner's own list of songs stays as it is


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
        self.asked, self.spot, self.scrolled = [], {}, None
        cursor = patch("screen.cursor", lambda: tuple(self.cursor))
        cursor.start()
        self.dropped, self.cursor, self.drags = None, [2500, 50], 0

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
        self.asked.append(action)
        if "number" in job:
            job |= {"x": -1500, "y": 520}
        if action in ("move", "drag", "click"):  # like the real cursor: it gets stuck where there is no display
            for goal in [(job["x"], job["y"])] + ([(job["to_x"], job["to_y"])] if action == "drag" else []):
                if not self._clear(tuple(self.cursor), goal):
                    raise ValueError("The user moved the mouse")
                self.cursor = list(goal)
        if action == "see":
            return {"pid": 0, "cursor": self.cursor, "windows": [dict(w) for w in self.windows], "title": "", "app": "", "things": [], "text": [], "full": False, "address": ""}
        if action == "scroll":
            self.scrolled = self._at(job["x"], job["y"])["title"]
        if action == "what":
            w = self._at(job["x"], job["y"])
            return {"x": job["x"], "y": job["y"], "pid": w.get("pid", 0), "kind": "", "app": w.get("app", ""), "title": w.get("title", ""), "label": "file", "near": ""} | self.spot
        if action == "front":
            self.windows.sort(key=lambda w: (str(w["pid"]), w["title"]) != (job["app"], job["window"]))
        if action == "drag":
            self.drags += 1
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


TABS = [
    {"number": 1, "title": "BBC News", "address": "https://www.bbc.com/news", "front": False, "window": 1, "id": "a", "at": 1, "box": [100, 100, 900, 700], "name": "My chat"},
    {"number": 2, "title": "My chat", "address": "https://claude.ai/chat/1", "front": True, "window": 1, "id": "a", "at": 2, "box": [100, 100, 900, 700], "name": "My chat"},
    {"number": 3, "title": "Flights", "address": "https://example.com/flights", "front": False, "window": 1, "id": "a", "at": 3, "box": [100, 100, 900, 700], "name": "My chat"},
    {"number": 4, "title": "Old song - YouTube", "address": "https://www.youtube.com/watch?v=1", "front": True, "window": 2, "id": "b", "at": 1, "box": [-1500, 400, 900, 700], "name": "Old song - YouTube"},
    {"number": 5, "title": "Cauta", "address": "http://localhost:8420/", "front": False, "window": 2, "id": "b", "at": 2, "box": [-1500, 400, 900, 700], "name": "Old song - YouTube"},
]


@patch("screen.time.sleep", lambda seconds: None)
class ScreenTest(unittest.TestCase):
    def tearDown(self):
        patch.stopall()
        patch("screen.RING", Path("/nowhere")).start()

    def test_a_window_goes_to_the_other_display_and_fits(self):
        screen = Pretend()
        self.assertIn("display 2", screen.do({"action": "window", "app": "Downloads", "display": "other", "brief": True})["text"])
        left, top, wide, high = screen.box("Downloads")
        self.assertTrue(-1920 <= left and left + wide <= 0 and 390 <= top and top + high <= 1440)

    def test_halves_and_sizes(self):
        for job, box in (
            ({"place": "left"}, [0, 30, 2560, 1328]),
            ({"place": "right", "display": "small"}, [-960, 390, 960, 1050]),
            ({"place": "full"}, [0, 30, 5120, 1328]),
        ):
            screen = Pretend()
            screen.do({"action": "window", "window": "Downloads", "brief": True, **job})
            self.assertEqual(screen.box("Downloads"), box)
            self.assertLessEqual(screen.drags, 4)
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

    def test_a_click_by_number_goes_around_the_gap_without_a_new_look(self):
        screen = Pretend()
        screen.cursor = [600, 50]
        screen.do({"action": "click", "number": 3})
        self.assertEqual(screen.asked[:3], ["what", "move", "click"])  # a look in between would make the number useless

    def test_it_says_which_window_is_where(self):
        self.assertIn("Finder (display 2): Photos", Pretend()._see())
        self.assertIn("2 = Small, 1920 by 1080, to the left of 1", Pretend()._see())


    def test_it_scrolls_the_window_that_is_meant(self):
        screen = Pretend()
        for app, title in {"": "Downloads", "Photos": "Photos"}.items():  # never Cauta's own page, which is in front
            screen.do({"action": "scroll", "way": "down", "app": app, "brief": True})
            self.assertEqual(screen.scrolled, title)

    def test_what_asks_and_what_does_not(self):
        def asks(**spot):
            screen = Pretend()
            screen.spot = {"kind": "button", **spot}
            try:
                screen.do({"action": "click", "x": 0, "y": 0, "number": 1, "brief": True})
            except NeedsYes as question:
                return str(question)
            return ""
        self.assertEqual(asks(label="Play", near="Share this. Delete your account"), "")
        self.assertEqual(asks(label=""), "")
        self.assertEqual(asks(label="Wi-Fi", bundle="com.apple.systempreferences"), "")
        self.assertIn("Privacy", asks(label="Privacy & Security", bundle="com.apple.systempreferences"))
        self.assertIn("Delete 3 files?", asks(label="OK", near="Delete 3 files?"))
        self.assertIn("Send", asks(label="Send"))
        self.assertTrue(asks(label="x", bundle="com.apple.Terminal"))

    def test_tabs(self):
        screen = Pretend()
        listed = screen._tab_list(TABS)
        self.assertIn("1 BBC News", listed)
        self.assertNotIn("My chat", listed)  # only that it is claude.ai
        self.assertRegex(listed, r"window 1 \(in front, display 1\).*\n.*window 2 \(display 2\): 4 \(showing\) Old song.*5 Cauta's own page, never touch")
        for wish, number in {"next": 3, "previous": 1, "bbc": 1, "flights": 3, "": 2, "3": 3, "third": 3, "the first tab": 1, "last": 3, "the old song video": 4}.items():
            self.assertEqual(tabs.pick(TABS, wish)["number"], number, wish)
        self.assertEqual(tabs.pick([*TABS, {**TABS[0], "number": 6, "title": "Argos | Lamps", "address": "https://www.argos.co.uk/"}], "argus")["number"], 6)  # misheard
        with self.assertRaises(ValueError):
            tabs.pick(TABS, "weather")
        with self.assertRaisesRegex(ValueError, "claude.ai.*another tab"):
            screen._allowed({"app": "Safari", "address": "https://claude.ai/chat/1"})

    def test_a_tab_is_closed_where_it_is(self):
        asked = []

        class Own:  # Cauta's own Chrome window
            def do(self, job):
                asked.append(job)
                return {"text": "Closed it."}

        def close(open_tabs, own=9, **job):
            screen, closed = Pretend(), []
            screen.browser = Own()
            screen._their_browser, screen._own_pid = lambda job: ("Google Chrome", 1), lambda: own

            def ask(browser, pid, way="list", tab="", address=""):
                closed.extend([tab] if way == "close" else [])
                return open_tabs

            with patch("screen.tabs.ask", ask):
                return screen._tab({"way": "close", **job}), closed

        cauta = [{**TABS[0], "title": "Cauta", "address": "http://localhost:8420/", "front": True}, {**TABS[2], "front": False}]
        self.assertEqual([tab["number"] for tab in close(TABS, words="bbc")[1]], [1])
        self.assertEqual([tab["number"] for tab in close(TABS, display="2")[1]], [4])  # the one showing on that display
        with self.assertRaisesRegex(ValueError, "Cauta's own page"):
            close(TABS, number=5)
        self.assertEqual(asked, [])
        said, closed = close(TABS, words="weather")  # not in the owner's browser
        self.assertIn("your own browser window", said)
        self.assertEqual((closed, asked.pop()), ([], {"action": "close", "words": "weather"}))
        self.assertEqual((close(cauta)[1], asked.pop()), ([], {"action": "close"}))  # never Cauta's own page
        with self.assertRaisesRegex(ValueError, "Say which tab"):
            close(cauta, own=None)

    def test_videos_play_in_the_owners_profile(self):
        screen, done, whose = Pretend(), [], {"a": "Work", "b": "Mina"}
        screen.profile = "Mina"
        screen.browser = screen.music = type("Own", (), {"pause": lambda self, only: False})()
        screen._their_browser = lambda job: ("Google Chrome", 1)
        screen._profile_of = lambda pid, tab: screen.profiles.setdefault(tab["id"], whose[tab["id"]])
        screen._button = lambda pid, which: (7, "Pause keyboard shortcut k")

        def ask(browser, pid=0, way="", tab=None, address=""):
            done.extend([(way, tab["number"], address)] if way else [])
            return TABS

        with patch("screen.is_locked", lambda: False), patch("screen.tabs.ask", ask), patch("screen.player.find", lambda words: ("https://www.youtube.com/watch?v=2", "New song")):
            self.assertIn("display 2", screen.play("new song"))
            self.assertEqual(done, [("go", 4, "https://www.youtube.com/watch?v=2")])  # in the old video's tab, in their own profile
            done.clear()
            self.assertIn("Pressed Pause in “Old song", screen.media("pause"))  # also on the other display
            self.assertEqual(done[0][:2], ("switch", 4))
            self.assertEqual(screen.media("play"), "")  # it plays already
            done.clear()
            other = {**TABS[3], "number": 6, "title": "Theirs - YouTube", "address": "https://www.youtube.com/watch?v=9", "front": False}
            screen._button = lambda pid, which: None if done[-1][1] == 4 else (7, "Next (SHIFT+n)")
            TABS.append(other)
            self.addCleanup(lambda: other in TABS and TABS.remove(other))
            self.assertEqual(screen.media("next"), "")  # no such button here: the owner's other video is left alone
            self.assertEqual([number for _, number, _ in done], [4])
            TABS.remove(other)
            done.clear()
            screen._tab({"way": "new", "words": "bbc.com"})
            self.assertEqual(done, [("new", 4, "https://bbc.com")])

    def test_music_plays_behind_a_locked_screen(self):
        """No cursor and no look at the screen, or macOS refuses. The song still plays whole in the owner's own Chrome."""
        reserve, chrome, loud = [], [{"tab": "1", "id": "a", "at": 1, "address": "https://mail.example", "front": False}], [True]
        own = type("Own", (), {"process": None, "latest": True, "pause": lambda self, only: False, "do": lambda self, job: reserve.append(job["words"]) or {"text": "Playing it."}})()
        screen = Screen(own)
        screen._hands = lambda *a, **k: self.fail("the screen is locked")
        screen._chromes = lambda: {77}
        screen._loud_chromes = lambda: {77} if loud[0] and any("watch" in tab["address"] for tab in chrome) else set()

        def ask(browser, pid=0, way="", tab=None, address=""):
            if way == "new":
                chrome.append({"tab": str(len(chrome) + 1), "id": "a", "at": len(chrome) + 1, "address": address, "front": True})
            elif way == "go":
                next(one for one in chrome if one["tab"] == tab["tab"])["address"] = address
            elif way == "close":
                chrome.remove(tab)
            return list(chrome)

        find = lambda words: (f"https://www.youtube.com/watch?v={words}", words)
        with patch("screen.is_locked", lambda: True), patch("screen.tabs.ask", ask), patch("screen.player.find", find), patch("screen.time.sleep"):
            self.assertIn("behind the locked screen", screen.play("one"))
            self.assertFalse(own.latest)
            screen.since -= 40
            self.assertEqual(screen.media_unseen("pause"), "Paused it.")
            self.assertNotIn("watch", chrome[1]["address"])
            self.assertEqual(screen.media_unseen("play_pause"), "It goes on.")
            self.assertRegex(chrome[1]["address"], r"v=one&t=4\ds$")
            self.assertEqual(screen.media_unseen("pause"), "Paused it.")
            self.assertRegex(screen.rests, r"v=one&t=4\ds$")  # not from the start again
            screen.media_unseen("play")
            chrome[1]["address"] = "https://www.youtube.com/watch?v=next"  # YouTube went on by itself
            screen.play("two")
            self.assertEqual([tab["address"] for tab in chrome], ["https://mail.example", "https://www.youtube.com/watch?v=two"])
            loud[0] = False
            self.assertIn("about a minute", screen.play("three"))  # Chrome stays silent, so the reserve plays it
            self.assertEqual((reserve, len(chrome)), (["three"], 1))
            chrome[0]["address"] = "https://www.youtube.com/watch?v=theirs"
            loud[0], screen.player, screen.unseen = True, "", ""
            self.assertEqual(screen.media_unseen("pause"), "Paused it.")  # started before this program, or by the owner
            self.assertTrue(screen.rests.endswith("v=theirs&t=0s"))

    def test_a_locked_screen_says_what_still_works(self):
        screen = Screen(None)
        said = io.BytesIO(b'{"error": "The Mac\'s screen is locked. The user has to unlock it"}\n')
        screen.process = type("Hands", (), {"poll": lambda self: None, "stdin": io.BytesIO(), "stdout": said})()
        with self.assertRaisesRegex(ValueError, "mac_play"):
            screen._hands("see")

    def test_an_opened_app_gets_a_moment(self):
        screen, tries = Screen(None), []

        def hand(action, **details):
            tries.append(action)
            if len(tries) < 3:
                raise ValueError("Freeform is not open")
            return {}

        screen._hand = hand
        with patch("screen.time.sleep"):
            with self.assertRaises(ValueError):
                screen._hands("see")  # nothing was opened just now
            screen.opened = time.monotonic()
            self.assertEqual(screen._hands("see"), {})
        self.assertEqual(len(tries), 3)


if __name__ == "__main__":
    unittest.main()
