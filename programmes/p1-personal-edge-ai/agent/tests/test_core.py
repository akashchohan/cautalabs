"""Run with: uv run python -m unittest discover tests"""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import AioHTTPTestCase

from core.actions import PI_ACTIONS
from core.app import CLAUDE, make_app
from core.store import Store

GOOD = "t" * 32
FAKE_CLAUDE = Path(__file__).with_name("fake_claude.py")


class CoreTest(AioHTTPTestCase):
    async def get_application(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.database = Path(self.folder.name) / "private" / "test.db"
        return make_app(GOOD, self.database, FAKE_CLAUDE, Path("/nowhere"))

    async def log_in(self):
        await self.client.post("/login", data={"token": GOOD})

    async def test_nothing_works_without_the_token(self):
        for method, path in [("GET", "/ping"), ("GET", "/commands"), ("POST", "/commands"), ("GET", "/status"), ("PUT", "/choice/model/opus"), ("POST", "/camera"), ("POST", "/new-conversation"), ("GET", "/web/app.js")]:
            reply = await self.client.request(method, path)
            self.assertEqual(reply.status, 401, path)
        reply = await self.client.post("/login", data={"token": "wrong"})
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

    async def test_camera(self):
        await self.log_in()
        moves = []

        async def fake_run(*command):
            moves.append(command[-1])
            return b"pan_absolute: 530000" if "--get" in command[-1] else b"JPEG"

        with patch("core.camera._run", fake_run), patch("core.camera.asyncio.sleep"):
            await self.send("look right")
            self.assertIn("--set-ctrl=pan_absolute=540000", moves)  # stops at its limit
            self.assertEqual(self.lines[1], {"type": "photo", "data": "SlBFRw=="})
            seen = await self.send("What do you see?")
            self.assertEqual(seen["result"]["text"], "got image+text")
            self.assertEqual((await self.client.post("/camera?move=up")).status, 200)
            self.assertEqual((await self.client.post("/camera?move=away")).status, 400)

    async def test_bad_commands_are_refused_and_not_saved(self):
        await self.log_in()
        for body in [{}, [], {"text": 5}, {"text": "  "}, {"text": "x" * 2001}]:
            reply = await self.client.post("/commands", json=body)
            self.assertEqual(reply.status, 400, body)
        reply = await self.client.post("/commands", data="not json")
        self.assertEqual(reply.status, 415)
        self.assertEqual(await (await self.client.get("/commands")).json(), [])
