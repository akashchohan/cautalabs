"""Run with: uv run python -m unittest discover tests"""

import asyncio
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import AioHTTPTestCase

from core.actions import PI_ACTIONS
from core.app import CAMERA, CLAUDE, GUARD, make_app
from core.password import save_password
from core.status import gemini_sign_in
from core.store import Store

GOOD = "t" * 32
FAKE_GEMINI = Path(__file__).with_name("fake_gemini.py")
FAKE_CLAUDE = Path(__file__).with_name("fake_claude.py")


class CoreTest(AioHTTPTestCase):
    async def get_application(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.database = Path(self.folder.name) / "private" / "test.db"
        return make_app(GOOD, self.database, FAKE_CLAUDE, FAKE_GEMINI)

    async def log_in(self):
        await self.client.post("/login", data={"password": GOOD})

    async def test_nothing_works_without_the_token(self):
        for method, path in [("GET", "/ping"), ("GET", "/commands"), ("POST", "/commands"), ("GET", "/status"), ("PUT", "/choice/model/opus"), ("POST", "/camera/up"), ("GET", "/camera/live"), ("POST", "/new-conversation"), ("GET", "/web/app.js")]:
            reply = await self.client.request(method, path)
            self.assertEqual(reply.status, 401, path)
        reply = await self.client.post("/login", data={"password": "wrong"})
        self.assertEqual(reply.status, 401)

    async def test_a_command_is_on_disk_with_its_time(self):
        await self.log_in()
        text = "Robert'); DROP TABLE commands; -- <b>héllo</b>"
        reply = await self.client.post("/commands", json={"text": text})
        self.assertEqual(reply.status, 200)
        await reply.read()

        # Open the file a second time, as we would after a restart.
        store = Store(self.database)
        self.addCleanup(store.close)
        [command] = store.recent()
        self.assertEqual(command["text"], text)
        self.assertTrue(command["received_at"].endswith("+00:00"))
        self.assertEqual(command["result"]["node"], "claude")  # asked, never run
        step = command["steps"][0]
        self.assertEqual((step["node"], step["name"]), ("pi", "save"))
        self.assertGreater(step["ms"], 0)

    async def test_a_known_command_runs_and_its_result_is_saved(self):
        await self.log_in()
        with patch.dict(PI_ACTIONS, {"uptime": ["echo", "up 1 day"]}):
            await self.send("Uptime")
        [command] = await (await self.client.get("/commands")).json()
        self.assertEqual(command["result"]["text"], "up 1 day")
        self.assertEqual([s["name"] for s in command["steps"]], ["save", "uptime"])

    async def send(self, text):
        reply = await self.client.post("/commands", json={"text": text})
        self.lines = [json.loads(line) for line in (await reply.text()).splitlines()]
        return self.lines[-1]["command"]

    async def test_claude_answers_in_one_conversation(self):
        await self.log_in()
        first = await self.send("one")
        self.assertEqual(first["result"]["text"], "answer 1 to: one")
        names = [s["name"] for s in first["steps"]]
        self.assertEqual(names, ["save", "first words", "whole answer"])
        self.assertEqual((first["usage"]["tokens_in"], first["usage"]["tokens_out"]), (111, 5))
        self.assertEqual((await self.send("two"))["result"]["text"], "answer 2 to: two")
        self.assertEqual([line["type"] for line in self.lines], ["started", "choice", "words", "done"])

    async def test_model_and_conversation_are_kept(self):
        await self.log_in()
        self.assertEqual((await self.send("options"))["result"]["text"], "haiku low, new")
        self.assertEqual((await self.client.put("/choice/model/opus")).status, 200)
        self.assertEqual((await self.send("options"))["result"]["text"], "opus high, resumed s1")
        self.assertEqual((await self.client.put("/choice/effort/max")).status, 200)
        for wrong in ["model/other", "session/x", "effort/opus"]:
            self.assertEqual((await self.client.put(f"/choice/{wrong}")).status, 400)
        self.assertEqual((await self.client.post("/new-conversation")).status, 200)
        self.assertEqual((await self.send("options"))["result"]["text"], "opus max, new")
        store = Store(self.database)
        self.addCleanup(store.close)
        self.assertEqual((store.setting("model"), store.setting("session")), ("opus", "s1"))

    async def test_a_lost_conversation_starts_again(self):
        await self.log_in()
        self.client.app[CLAUDE].session = "gone"
        await self.client.app[CLAUDE].stop()
        self.assertEqual((await self.send("options"))["result"]["text"], "haiku low, new")

    async def test_status_reports_facts_without_personal_details(self):
        await self.log_in()
        await self.send("one")
        reply = await self.client.get("/status")
        self.assertNotIn("private@example.com", await reply.text())
        status = await reply.json()
        self.assertEqual(status["claude"]["state"], "ready")
        self.assertEqual(status["used_today"][0]["questions"], 1)

    async def test_cauta_recovers_when_claude_fails(self):
        await self.log_in()
        self.assertEqual((await self.send("error"))["result"]["text"], "Claude: limit reached")
        self.assertIn("stopped before", (await self.send("crash"))["result"]["text"])
        self.assertEqual((await self.send("again"))["result"]["text"], "answer 1 to: again")

    async def test_a_slow_answer_is_dropped_not_mixed_up(self):
        await self.log_in()
        with patch("core.backends.claude.LONGEST_SECONDS", 0.5):
            self.assertIn("longer than", (await self.send("slow"))["result"]["text"])
        self.assertEqual((await self.send("next"))["result"]["text"], "answer 1 to: next")

    async def test_claude_never_sees_the_token(self):
        await self.log_in()
        with patch.dict("os.environ", {"CAUTA_TOKEN": GOOD}):
            await self.send("crash")
            self.assertNotIn("CAUTA", (await self.send("environment"))["result"]["text"])

    async def test_password(self):
        save_password(self.database.parent / "password", "correct horse")
        self.assertNotIn("correct", (self.database.parent / "password").read_text())
        for _ in range(5):
            reply = await self.client.post("/login", data={"password": "wrong"})
            self.assertEqual(reply.status, 401)
        reply = await self.client.post("/login", data={"password": "correct horse"})
        self.assertEqual(reply.status, 429)  # locked, even for the right one
        self.client.app[GUARD].wrong.clear()
        reply = await self.client.post("/login", data={"password": "correct horse"})
        self.assertEqual((reply.status, reply.url.path), (200, "/"))

    async def test_choosing_the_first_password(self):
        page = await (await self.client.get("/login")).text()
        self.assertIn("Choose your password", page)
        ours = {"Origin": str(self.client.make_url("/")).rstrip("/")}
        new = {"password": "correct horse", "again": "correct horse"}

        async def choose(form, headers=ours):
            return (await self.client.post("/first-password", data=form, headers=headers)).status

        self.assertEqual(await choose(new, {"Origin": "http://evil.example"}), 403)
        self.assertEqual(await choose(new, {}), 403)
        with patch("core.app.is_on_the_pi", return_value=False):  # another device
            self.assertEqual(await choose(new), 403)
            page = await (await self.client.get("/login")).text()
            self.assertIn("No password has been chosen yet", page)
            self.assertNotIn("Choose your password", page)
        self.assertEqual(await choose({"password": "short", "again": "short"}), 400)
        self.assertEqual(await choose({**new, "again": "different"}), 400)
        self.assertFalse((self.database.parent / "password").exists())
        self.assertEqual(await choose(new), 200)  # saved and logged in
        self.assertEqual((await self.client.get("/status")).status, 200)
        self.assertEqual(await choose(new), 403)  # only once

    async def test_switching_to_gemini_and_back_keeps_the_thread(self):
        await self.log_in()
        await self.send("my word is mango")
        gemini = await self.send("ask gemini something")
        self.assertEqual(gemini["result"]["node"], "gemini")
        self.assertIn("User: my word is mango", gemini["result"]["text"])
        self.assertIn("gemini-helium-medium", gemini["result"]["text"])
        await self.client.put("/choice/model/helium")
        self.assertIn("resumed g1", (await self.send("again"))["result"]["text"])
        await self.client.put("/choice/model/haiku")
        back = (await self.send("back"))["result"]["text"]
        self.assertIn("ask gemini something", back)
        self.assertIn("assistant:\nUser: ask gemini something", back)  # not what Claude knew

    async def test_other_programs_never_get_the_token(self):
        with patch.dict("os.environ", CAUTA_TOKEN=GOOD), patch.dict("core.status._kept", clear=True):
            self.assertEqual(await gemini_sign_in(FAKE_GEMINI), {"state": "signed in"})
            await self.log_in()
            self.assertIn("heard", (await self.send("ask gemini hello"))["result"]["text"])

    async def test_camera(self):
        await self.log_in()
        moves = []

        async def fake_start(*command):
            if command[0] == "ffmpeg":
                program = "import sys,time\nwhile 1: sys.stdout.buffer.write(b'--x\\r\\nContent-length: 4\\r\\n\\r\\nJPEG\\r\\n'); sys.stdout.flush(); time.sleep(.005)"
                command = (sys.executable, "-c", program)
            else:
                moves.append(command[-1])
                command = ("true",)
            return await asyncio.create_subprocess_exec(*command, stdin=-3, stdout=-1, stderr=-1)

        with patch("core.camera._start", fake_start), patch("core.camera.TURN_SECONDS", 0.01):
            self.client.app[CAMERA].position["pan_absolute"] = 530000
            await self.send("look right")
            self.assertEqual(moves[-1], "--set-ctrl=pan_absolute=540000")  # stops at its limit
            self.assertEqual(self.lines[1], {"type": "photo", "data": "SlBFRw=="})
            self.assertEqual((await self.send("What do you see?"))["result"]["text"], "got image+text")
            self.assertEqual((await self.client.post("/camera/up")).status, 200)
            self.assertEqual((await self.client.post("/camera/away")).status, 400)
            live = await self.client.get("/camera/live")
            self.assertIn(b"JPEG", await live.content.read(100))
            live.close()

    async def test_a_missing_camera_is_explained(self):
        await self.log_in()

        async def no_camera(*command):
            words = "print('Permission denied', file=__import__('sys').stderr)"
            return await asyncio.create_subprocess_exec(sys.executable, "-c", words, stdin=-3, stdout=-1, stderr=-1)

        with patch("core.camera._start", no_camera):
            self.assertIn("not allowed", (await self.send("take a photo"))["result"]["text"])
            self.assertEqual((await self.client.get("/camera/live")).status, 503)

    async def test_bad_commands_are_refused_and_not_saved(self):
        await self.log_in()
        for body in [{}, [], {"text": 5}, {"text": "  "}, {"text": "x" * 2001}]:
            reply = await self.client.post("/commands", json=body)
            self.assertEqual(reply.status, 400, body)
        reply = await self.client.post("/commands", data="not json")
        self.assertEqual(reply.status, 415)
        self.assertEqual(await (await self.client.get("/commands")).json(), [])
