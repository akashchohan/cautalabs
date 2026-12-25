"""Run with: uv run python -m unittest tests.test_displays"""

import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core.app import MAC, REMINDERS, good_morning, screens_job
from core.reminders import Reminders
from core.link import LinkError
from core.router import route
from core.tools import Tools

if sys.platform == "darwin":
    sys.path.insert(0, str(Path(__file__).parent.parent / "mac"))
    import alarm
    import displays


class WordsTest(unittest.TestCase):
    def test_screens_by_voice_need_no_model(self):
        for said, action in {
            "Good morning": "screens on", "Hey Cauta, wake up my Mac": "screens on", "Wake the Mac from sleep please": "screens on", "turn on the screens": "screens on",
            "turn off my screens": "screens off", "Turn the screen off": "screens off", "Brightness 40": "screens at 40", "set the brightness to forty percent": "screens at 40",
            "Set the screen brightness to full": "screens at 100", "make the screen a little darker": "screens by -20", "turn my screen brighter": "screens by 20",
            "brightness up a little": "screens by 20", "Set the brightness of my Mac to 60%": "screens at 60",
        }.items():  # fmt: skip
            with self.subTest(said):
                self.assertEqual((route(said).node, route(said).action), ("mac", action))

    def test_lamps_and_questions_stay_what_they_were(self):
        for said in ("make the light brighter", "set the lights to 40", "lamp brightness to 30"):
            self.assertEqual(route(said).node, "light", said)
        for said in ("good morning, what's on today?", "wake me up at seven", "turn on my Mac at seven every day", "what is a good monitor?"):
            self.assertEqual(route(said).node, "model", said)

    def test_what_the_mac_is_asked(self):
        self.assertEqual(screens_job("on"), {"do": "screens", "way": "on", "percent": None})
        self.assertEqual(screens_job("on 60"), {"do": "screens", "way": "on", "percent": 60.0})
        self.assertEqual(screens_job("by -20"), {"do": "screens", "way": "bright", "by": -20.0})


class WakeTest(unittest.IsolatedAsyncioTestCase):
    async def test_an_old_list_of_reminders_learns_to_wake(self):
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE reminders (id INTEGER PRIMARY KEY, text TEXT NOT NULL, due TEXT NOT NULL, repeat TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT 'waiting')")
        db.execute("INSERT INTO reminders (text, due) VALUES ('tea', '2099-01-01T08:00:00')")
        rang = []

        async def announce(reminder):
            rang.append(reminder)
            return True

        reminders = Reminders(db, announce)
        number = reminders.add("Your Mac's screens come on", datetime.now() - timedelta(seconds=1), "daily", '{"bright": 60}')
        await reminders._ring(reminders.coming()[0])
        self.assertEqual(rang[0]["does"], '{"bright": 60}')
        again = next(one for one in reminders.coming() if one["id"] == number)
        self.assertEqual((again["does"], again["due"] > datetime.now().isoformat()), ('{"bright": 60}', True))
        self.assertEqual({one["text"]: one["does"] for one in reminders.coming()}["tea"], "")


    async def test_an_alarm_wakes_the_mac_with_a_song(self):
        jobs = []

        async def ask(job, seconds=30):
            jobs.append(job)
            return {"text": "Done."}

        reminders = Reminders(sqlite3.connect(":memory:"), None)
        reminders.db.row_factory = sqlite3.Row
        tools = Tools.__new__(Tools)
        tools.reminders = reminders
        said = await tools._mac_screens(percent=60, when="2099-01-01T08:00", repeat="daily", song="mine", loud=100)
        self.assertIn("your own music rising to 60%", said)  # never at full strength
        does = json.loads(reminders.coming()[0]["does"])
        app = {MAC: SimpleNamespace(ask=ask), REMINDERS: reminders}
        with mock.patch("core.app.facts_now", mock.AsyncMock(return_value={"weather": {"now": 7, "sky": "cloudy", "high": 9}})):
            told = await good_morning(app, **does)
        self.assertTrue(told.startswith("Good morning. 7°, cloudy, up to 9°."))
        self.assertEqual(jobs, [{"do": "screens", "way": "on", "percent": 60}, {"do": "wake_song", "words": "", "percent": 60}])


    async def test_an_alarm_tries_again(self):
        ask = mock.AsyncMock(side_effect=[LinkError("gone"), {"text": "On."}, LinkError("gone"), {"text": "It plays."}])
        app = {MAC: SimpleNamespace(ask=ask), REMINDERS: SimpleNamespace(coming=list)}
        with mock.patch("core.app.facts_now", mock.AsyncMock(return_value={})), mock.patch("core.app.RETRY", 0), self.assertLogs(level="WARNING"):
            self.assertTrue((await good_morning(app, song="")).endswith("On. It plays."))


@unittest.skipUnless(sys.platform == "darwin", "the sound of a Mac")
class AlarmTest(unittest.TestCase):
    def test_it_rises_slowly_and_never_above_its_goal(self):
        way = alarm.levels(45)
        self.assertEqual((way[-1], max(way), way == sorted(way)), (45, 45, True))
        self.assertEqual((way[0], set(alarm.levels(20))), (30, {20}))
        self.assertLessEqual(max(b - a for a, b in zip([alarm.START, *way], way)), 2)

    def test_a_hand_on_the_knob_stops_it(self):
        now, waker = [6], alarm.Alarm(None)

        def volume(new=None):
            now[0] = now[0] if new is None else new
            return now[0]

        with mock.patch.object(alarm.sound, "volume", volume), mock.patch.object(alarm, "STEP_SECONDS", 0):
            with mock.patch.object(alarm, "levels", lambda goal: [7, 8, 9]):
                waker._rise(9, threading.Event())
                self.assertEqual(now[0], 9)
                stopped = threading.Event()
                stopped.set()  # "stop the music"
                waker._rise(45, stopped)
                self.assertEqual(now[0], 9)

    def test_songs_are_remembered_once_each(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(alarm, "SONGS", Path(folder) / "songs.json"):
            for address, title in (("https://y/1", "One"), ("https://y/2", "Two"), ("https://y/1&list=RDMM", "One")):
                alarm.note(address, title)
            self.assertEqual([one["title"] for one in alarm.songs()], ["Two", "One"])
            waker = alarm.Alarm(None)
            waker.latest = "https://y/1"
            self.assertEqual(waker._choose("")[1], "Two")  # not the same as yesterday


@unittest.skipUnless(sys.platform == "darwin", "the screens of a Mac")
class CableTest(unittest.TestCase):
    def test_the_words_a_screen_understands(self):
        self.assertEqual(displays.packet(0x01, 0x10).hex(), "820110ac")
        self.assertEqual(displays.packet(0x03, 0x10, 0, 50).hex(), "8403100032" + "%02x" % (0x6E ^ 0x51 ^ 0x84 ^ 0x03 ^ 0x10 ^ 50))

    def test_an_answer_and_an_empty_one(self):
        self.assertEqual(displays.level_in(bytes.fromhex("6e88020010000064002 6e600".replace(" ", ""))), (38, 100))
        self.assertIsNone(displays.level_in(bytes.fromhex("6e80be6e80be6e80be6e80be")))  # switched off with its button

    def test_no_screen_is_changed_only_by_asking(self):
        class Screen:
            line, name, now = None, "Wide", 38
            read = lambda self: (self.now, 100)
            def write(self, value): self.now = value

        class Dark(Screen):
            name = "Small"
            read = lambda self: None

        one = Screen()
        with mock.patch.object(displays, "outside", lambda: [one, Dark()]), mock.patch.object(displays, "_built_in", lambda *_: []), mock.patch.object(displays.base, "CFRelease"), mock.patch.object(displays, "better", lambda name, new=None: None):
            self.assertEqual(displays.brightness(patience=0), "Wide: 38%. Small does not answer, it may be switched off.")
            displays.brightness(by=20, patience=0)
            self.assertEqual(one.now, 58)
            displays.brightness(150, patience=0)
            self.assertEqual(one.now, 100)

    def test_a_silent_screen_goes_through_betterdisplay(self):
        class Silent:
            line, name, read = None, "Small", lambda self: None

        kept = {"Small": 1.0}
        better = lambda name, new=None: kept.update({name: kept[name] if new is None else new}) or kept[name]
        with mock.patch.object(displays, "outside", lambda: [Silent()]), mock.patch.object(displays, "_built_in", lambda *_: []), mock.patch.object(displays.base, "CFRelease"), mock.patch.object(displays, "better", better):
            self.assertEqual(displays.brightness(40, patience=0), "Small: 40%, if it is switched on.")
            self.assertEqual(displays.brightness(by=20, patience=0), "Small: 60%, if it is switched on.")
