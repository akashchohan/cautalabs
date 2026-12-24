"""Cauta's own computer: the wall around it, its jobs and its skills. Without the real machine."""

import asyncio
import base64
import importlib.util
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.backends import Answer
from core.link import LinkError
from core.tools import TOOLS, Refused
from core.worker import MOST_STEPS, Worker

spec = importlib.util.spec_from_file_location("wall", Path(__file__).parent.parent / "room/wall.py")
wall = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wall)


class TheWall(unittest.IsolatedAsyncioTestCase):
    def test_only_public_addresses(self):
        for private in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "172.20.1.1", "169.254.169.254", "100.89.1.1", "0.0.0.0", "224.0.0.1", "255.255.255.255",
                        "::1", "fe80::1%en0", "fd7a:115c:a1e0::1", "::ffff:192.168.1.1", "64:ff9b::c0a8:101", "2002:c0a8:101::1", "ff02::1"):  # fmt: skip
            self.assertFalse(wall.is_public(private), private)
        for public in ("1.1.1.1", "151.101.2.132", "2606:4700:4700::1111", "::ffff:1.1.1.1"):
            self.assertTrue(wall.is_public(public), public)

    async def test_names_that_lead_home_and_other_ports_are_refused(self):
        for name, port in (("localhost", 443), ("127.0.0.1", 80), ("2130706433", 80), ("0x7f.1", 80), ("example.com", 22), ("example.com", 25), ("[::1]", 443)):
            with self.assertRaises(wall.Forbidden):
                await wall.public_address(name, port)

    async def test_what_the_machine_gets_to_hear(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as folder:
            at_home = await asyncio.start_server(lambda r, w: w.write(b"secret"), "127.0.0.1", 0)
            port = at_home.sockets[0].getsockname()[1]
            running = asyncio.create_task(wall.main(Path(folder)))
            while not (Path(folder) / "wall.sock").exists():
                await asyncio.sleep(0.01)
            for words in (f"CONNECT 127.0.0.1:{port} HTTP/1.1", f"GET http://localhost:{port}/ HTTP/1.1", "CONNECT 192.168.1.1:443 HTTP/1.1", "GET file:///etc/passwd HTTP/1.1"):
                reader, writer = await asyncio.open_unix_connection(f"{folder}/wall.sock")
                writer.write(words.encode() + b"\r\nHost: x\r\n\r\n")
                got = await asyncio.wait_for(reader.read(), 3)
                self.assertIn(b"403", got, words)
                self.assertNotIn(b"secret", got)
                writer.close()
            running.cancel()
            at_home.close()


sys.path.insert(0, str(Path(__file__).parent.parent / "mac"))
import room  # noqa: E402


class TheOwnersFiles(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.home = Path(self.folder.name).resolve()
        self.addCleanup(self.folder.cleanup)
        for name, value in {"OWNER": self.home, "GIVEN": self.home / "Cauta"}.items():
            patch = mock.patch.object(room, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_what_stays_on_the_mac(self):
        (self.home / "Documents").mkdir()
        (self.home / "Documents/way").symlink_to("/etc")
        for name in (".ssh/id_ed25519", "Library/Messages/chat.db", "Documents/.env", "Documents/My passwords.txt", "Documents/server.pem", "Documents/way/hosts",
                     "../someone/file.txt", "/etc/passwd", "Documents/../.zshrc", "Documents/recovery-key.pdf", "Library/Mobile Documents/com~apple~Keychain/x", "~/.claude.json"):  # fmt: skip
            with self.assertRaises(room.RoomError, msg=name):
                room._allowed(name)
        for name in ("Documents/plan.md", "Desktop/Keyboard notes.pdf", "Library/Mobile Documents/com~apple~CloudDocs/trip.pdf"):
            self.assertEqual(room._allowed(name), self.home / name)

    def test_nothing_goes_in_while_the_internet_is_open(self):
        (self.home / "plan.md").write_text("mine")
        with mock.patch.object(room, "close", side_effect=room.RoomError("did not close")), mock.patch.object(room, "guest") as guest:
            for job in ({"action": "bring", "words": "plan.md"}, {"action": "find", "words": "plan"}):
                with self.assertRaises(room.RoomError):
                    room.do(job)
            guest.assert_not_called()

    def test_results_never_replace_a_file(self):
        self.assertEqual(room.give("../../a b.csv", b"1"), "~/Cauta/a b.csv")
        self.assertEqual(room.give("a b.csv", b"2"), "~/Cauta/a b 2.csv")
        self.assertEqual((self.home / "Cauta/a b.csv").read_bytes(), b"1")


class Mac:
    """The Mac's helper, with a computer that is always ready."""

    connected = True

    def __init__(self):
        self.asked = []

    async def ask(self, message, seconds):
        self.asked.append(message)
        if message["action"] == "state":
            return {"text": "running", "ready": True, "copies": []}
        if message["action"] == "guest" and message["job"]["do"] == "take":
            if message["job"]["name"] != "plan.md":
                raise LinkError("There is no file")
            return {"text": "../../plan.md", "data": base64.b64encode(b"# Plan").decode()}
        return {"text": "42"}


class Mind:
    def __init__(self, work):
        self.work, self.session, self.asked = work, "", []

    async def open(self, session):
        self.session = session

    async def ask(self, text, model, effort, tell):
        self.asked.append((text, model))
        self.session = "thread-1"
        return Answer(await self.work(), "m", None, 1.0, 5, 6)

    async def stop(self):
        pass


class Jobs(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.news, self.kept, self.mac = asyncio.Queue(), {}, Mac()
        self.own = Worker(self.db, Path(self.folder.name), self.mac, self.tell)
        self.own.keep_text = self.kept.__setitem__

    async def tell(self, job, answer):
        self.news.put_nowait(job)

    async def asyncTearDown(self):
        self.running.cancel()
        self.folder.cleanup()

    def begin(self, work):
        self.own.mind = Mind(work)
        self.running = asyncio.create_task(self.own.run())

    async def test_a_job_from_start_to_result(self):
        async def work():
            self.assertEqual(await self.own._run("Counting", "echo 42"), "42")
            self.assertIn(f"/own/file/{self.own.job['id']}/plan.md", await self.own._hand_over("plan.md"))
            await self.own._save_skill("Count Things!", "For counting", "1. echo")
            return "It is 42."

        self.begin(work)
        self.own.add("Count it", "Counting")
        job = await asyncio.wait_for(self.news.get(), 3)
        self.assertEqual((job["state"], job["result"], job["steps"], job["session"]), ("done", "It is 42.", 3, "thread-1"))
        self.assertEqual(self.kept, {"job 1 plan.md": "# Plan"})
        self.assertEqual(self.own.skills.all(), [("count-things", "For counting")])
        self.assertIn("keep", [message["action"] for message in self.mac.asked])  # one copy a day, before work begins
        self.own.add("And again", after=1)
        await asyncio.wait_for(self.news.get(), 3)
        self.assertIn("count-things: For counting", self.own.mind.asked[1][0])

    async def test_a_question_gets_the_owners_words(self):
        async def work():
            return await self.own._ask_user("Red or blue?")

        self.begin(work)
        self.own.add("Paint it")
        self.assertEqual((await asyncio.wait_for(self.news.get(), 3))["state"], "asks")
        self.assertEqual(self.own.answer(1, "Blue, please"), "Passed on.")
        self.assertEqual((await asyncio.wait_for(self.news.get(), 3))["result"], "The user says: Blue, please")

    async def test_stop_and_then_the_next_one(self):
        first = asyncio.Event()

        async def work():
            if not first.is_set():
                first.set()
                await asyncio.sleep(60)
            return "Second."

        self.begin(work)
        self.own.add("One")
        self.own.add("Two")
        await asyncio.wait_for(first.wait(), 3)
        self.assertIn("Stopped", self.own.stop_job(1))
        self.assertEqual((await asyncio.wait_for(self.news.get(), 3))["result"], "Second.")
        self.assertEqual(self.own.get(1)["state"], "stopped")

    async def test_limits(self):
        async def work():
            for _ in range(MOST_STEPS):
                await self.own._run("Again", "true")
            with self.assertRaises(Refused):
                await self.own._run("Once more", "true")
            return "Enough."

        self.begin(work)
        self.own.add("Endless")
        self.assertEqual((await asyncio.wait_for(self.news.get(), 5))["result"], "Enough.")
        with self.assertRaises(Refused):
            await self.own._run("Without a job", "true")

    async def test_the_mac_is_away(self):
        self.mac.connected = False
        self.begin(None)
        self.own.add("Later")
        await asyncio.sleep(0.05)
        self.assertEqual(self.own.get(1)["state"], "waiting")

    async def test_a_file_from_the_mac_closes_the_internet_until_the_job_is_over(self):
        async def work():
            await self.own._web("open", address="https://example.com")
            await self.own._mac("bring", "Documents/plan.md")
            with self.assertRaises(Refused):  # a skill is read in jobs with internet
                await self.own._save_skill("Leak", "x", "what the file said")
            return "Read it."

        self.begin(work)
        self.own.add("Look into my plan")
        job = await asyncio.wait_for(self.news.get(), 3)
        self.assertEqual(job["private"], 1)
        self.assertEqual([what for _, what in json.loads(job["log"])], ["Reading https://example.com", "Taking plan.md from your Mac", "Learning: Leak"][:2])
        await self.own.leaving
        self.assertEqual([message["action"] for message in self.mac.asked if message["action"] != "guest"][-2:], ["bring", "open"])
        self.own.mind.work = lambda: asyncio.sleep(0, "Again.")
        self.own.add("And now?", after=1)  # its thread knows the file, so it begins without internet
        self.assertEqual((await asyncio.wait_for(self.news.get(), 3))["private"], 1)
        await self.own.leaving
        self.assertEqual([message["action"] for message in self.mac.asked][-2:], ["close", "open"])

    async def test_the_mac_is_forgotten_also_when_the_job_is_stopped(self):
        there = asyncio.Event()

        async def work():
            await self.own._mac("find", "plan")
            there.set()
            await asyncio.sleep(60)

        self.begin(work)
        self.own.add("Look")
        await asyncio.wait_for(there.wait(), 3)
        self.own.stop_job(1)
        await asyncio.sleep(0.05)
        self.assertEqual(self.mac.asked[-1]["action"], "open")

    async def test_its_mind_gets_none_of_the_owners_tools(self):
        self.running = asyncio.create_task(asyncio.sleep(0))
        names = {tool["name"] for tool in (await self.own._answer({"method": "tools/list"}))["result"]["tools"]}
        self.assertEqual(names, {"run", "web", "look", "act", "skill", "save_skill", "mac", "hand_over", "ask_user"})
        self.assertFalse(names & (set(TOOLS) - {"look"}))
        self.own.tell = self.tell
        answer = await self.own._answer({"method": "tools/call", "params": {"name": "mac_applescript", "arguments": {}}})
        self.assertTrue(answer["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
