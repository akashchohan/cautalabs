"""Run with: uv run python -m unittest tests.test_diary"""

import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from core.backup import Backup
from core.diary import Diary
from core.memory import Memory, MemoryProblem
from core.store import Store
from core.tools import Tools

sys.path.insert(0, str(Path(__file__).parent.parent / "mac"))
import diary as on_mac  # noqa: E402

NINE = datetime(2026, 12, 22, 9, 0, 0)
VIDEO = {"idle": 1, "app": "Google Chrome", "site": "youtube.com", "title": "How echo works"}
SEARCH = {"idle": 1, "app": "Google Chrome", "site": "google.com", "title": "ring mic", "search": "ring mic price"}


class Mac:
    def __init__(self):
        self.jobs = []

    async def ask(self, job, seconds=0):
        self.jobs.append(job)
        return {"text": "Saved."}


class DiaryTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        home = Path(self.temp.name)
        self.store, self.mac, self.told, self.thought = Store(home / "t.db"), Mac(), [], []
        self.memory = Memory(home / "memory", self.store)

        async def announce(news):
            self.told.append(news["text"])

        async def think(day, page):
            self.thought.append(page)

        self.diary = Diary(self.store, home / "memory" / "diary", self.mac, announce, think)
        self.store.save_setting("diary", "private")

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def watch(self, seen, minutes, start=NINE):
        for seconds in range(0, minutes * 60 + 1, 20):
            self.diary.note(seen, start + timedelta(seconds=seconds))
        return start + timedelta(minutes=minutes, seconds=20)

    def test_a_day_is_counted(self):
        after = self.watch(VIDEO, 30)
        after = self.watch(SEARCH, 5, after)
        self.watch({"idle": 1, "app": "Notes"}, 10, after + timedelta(hours=2))
        page = self.diary.write("2026-12-22")
        for part in ("Tuesday 22 December 2026", "45 min", "between 09:00 and 11:45", "- Google Chrome: 35 min", "- youtube.com: 30 min", "How echo works (youtube.com): 30 min", "- 09:30 ring mic price (google.com)", "- 11:00 Notes", "Last updated 11:45"):
            self.assertIn(part, page)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM seen").fetchone()[0], 3)

    def test_nobody_there_is_not_noted(self):
        self.watch(VIDEO | {"idle": 500}, 10)
        self.assertEqual(self.diary.minutes("2026-12-22"), 0)
        self.assertIn("Nothing noted", self.diary.page("2026-12-22"))

    def test_the_last_hour_can_be_forgotten(self):
        self.watch(VIDEO, 5, datetime.now() - timedelta(minutes=10))
        self.assertIn(self.diary.forget(1), (1, 2))  # just after midnight it is noted on two days
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM seen").fetchone()[0], 0)

    async def test_models_see_it_only_when_shared(self):
        self.watch(VIDEO, 30)
        self.diary.write("2026-12-22")
        tools = Tools(None, self.memory, None, Path(self.temp.name) / "tools.sock", None)
        async def tell(news):
            pass

        tools.tell = tell
        self.assertEqual(self.diary.recent(), "")
        with self.assertRaises(MemoryProblem):
            await tools._read_file("diary/2026-12-22.md")
        self.assertNotIn("echo", self.memory.search("echo works"))
        self.store.save_setting("diary", "shared")
        self.assertIn("youtube.com", self.diary.recent())
        self.assertNotIn("How echo works", self.diary.recent())  # a website wrote that title
        self.assertIn("How echo works", await tools._read_file("diary/2026-12-22.md"))
        self.assertTrue(tools.wary)

    async def test_the_evening(self):
        self.watch(VIDEO, 30)
        self.store.save_setting("diary_told", "2026-12-21")
        await self.diary._evening(NINE.replace(hour=20))
        self.assertEqual((self.told, self.thought), ([], []))
        await self.diary._evening(NINE.replace(hour=21))
        await self.diary._evening(NINE.replace(hour=22))
        self.assertEqual((len(self.told), self.thought, self.mac.jobs), (1, [], []))  # private: no model, no copy
        self.store.save_setting("diary", "shared")
        self.store.save_setting("diary_drive", "yes")
        self.store.save_setting("diary_told", "2026-12-21")
        await self.diary._evening(NINE + timedelta(days=1))  # the Mac slept in the evening: the next morning
        self.assertEqual((len(self.told), len(self.thought), self.mac.jobs), (1, 1, []))

    async def test_the_last_hours_reach_the_copy(self):
        self.watch(VIDEO, 30)
        self.diary._close(NINE + timedelta(days=1))
        backup = Backup(self.store, self.memory, self.mac, self.memory.folder.parent / "backup")
        self.assertEqual(await backup.to_drive(), 0)  # only if the owner wants it
        self.store.save_setting("diary_drive", "yes")
        self.assertGreaterEqual(await backup.to_drive(), 2)
        self.assertEqual({job["name"] for job in self.mac.jobs} & {"Diary/2026-12-22.md", "Memory/me.md"}, {"Diary/2026-12-22.md", "Memory/me.md"})
        self.assertEqual(await backup.to_drive(), 0)  # nothing changed

    def test_the_database_is_copied_whole_and_old_copies_go(self):
        folder = self.memory.folder.parent / "backup"
        backup = Backup(self.store, self.memory, self.mac, folder)
        self.store.save_setting("sign", "here")
        for day in range(1, 18):
            self.assertTrue(backup.copy_database(f"2026-12-{day:02}"))
        self.assertFalse(backup.copy_database("2026-12-17"))
        files = sorted(folder.iterdir())
        self.assertEqual((len(files), files[0].name, files[0].stat().st_mode & 0o777), (14, "cauta-2026-12-04.db", 0o600))
        with closing(sqlite3.connect(files[-1])) as copy:
            self.assertEqual(copy.execute("SELECT value FROM settings WHERE name = 'sign'").fetchone(), ("here",))

    def test_habits_go_along_only_when_shared(self):
        self.diary.learn(["Starts at about nine."])
        self.assertEqual(self.diary.recent(), "")
        self.store.save_setting("diary", "shared")
        self.assertIn("Starts at about nine.", self.diary.recent())
        self.watch(VIDEO, 30)
        self.assertIn("youtube.com", self.diary.week("2026-12-23"))
        self.assertEqual(self.diary.week("2026-12-22"), "")

    def test_a_thought_stays_when_the_page_is_counted_again(self):
        self.watch(VIDEO, 30)
        self.diary.write("2026-12-22")
        self.diary.add_thought("2026-12-22", "## In short\n\nYou learned about echo.")
        self.diary.write("2026-12-22")
        with patch("core.diary.datetime", wraps=datetime) as clock:
            clock.now.return_value = NINE + timedelta(days=1)
            self.diary.add_thought("2026-12-22", "## In short\n\nYou learned about echo.\n\n## For tomorrow\n\n- Try the ring mic.\n- Rest.")
            self.assertEqual(self.diary.idea(), "")  # private: no suggestions
            self.store.save_setting("diary", "shared")
            self.assertEqual(self.diary.idea(), "Try the ring mic.")
        self.assertEqual(self.memory.read("diary/2026-12-22.md").count("You learned about echo."), 1)
        with self.assertRaises(MemoryProblem):
            self.memory.write("diary/2026-12-22.md", "x")


class OnMacTest(unittest.TestCase):
    def test_what_may_be_noted_of_a_page(self):
        self.assertEqual(on_mac.page("(3) Ring mics - YouTube", "https://www.youtube.com/watch?v=1&t=2"), {"site": "youtube.com", "title": "Ring mics"})
        self.assertEqual(on_mac.page("x", "https://www.google.co.uk/search?q=ring+mic&sca=1")["search"], "ring mic")
        for title, address in (("Inbox", "https://mail.google.com/mail/u/0"), ("Hello", "https://my.bank.com"), ("Sign in", "https://a.com/login?token=1"), ("Online Banking", "https://a.com"), ("Secret", "file:///Users/me/x.pdf"), ("New Tab", "chrome://newtab")):
            self.assertEqual(on_mac.page(title, address), {}, address)
        self.assertEqual(on_mac.page("Router", "http://192.168.1.1/")["site"], "this Mac")

    def test_a_copy_for_drive_needs_a_real_day_and_a_drive(self):
        with tempfile.TemporaryDirectory() as home, patch.object(on_mac.Path, "home", return_value=Path(home)):
            for name in ("../x.md", "Diary/../../x.md", "Diary/2026-12-22.md"):
                with self.assertRaises(ValueError):
                    on_mac.to_drive(name, "x")
            (Path(home) / "Library/CloudStorage/GoogleDrive-me/My Drive").mkdir(parents=True)
            on_mac.to_drive("Diary/2026-12-22.md", "a day")
            self.assertEqual(next(Path(home).rglob("*.md")).read_text(), "a day")


if __name__ == "__main__":
    unittest.main()
