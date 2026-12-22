"""Run with: uv run python -m unittest discover tests"""

import tempfile
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import AioHTTPTestCase

from core.actions import PI_ACTIONS
from core.app import make_app
from core.store import Store

GOOD = "t" * 32


class CoreTest(AioHTTPTestCase):
    async def get_application(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.database = Path(self.folder.name) / "private" / "test.db"
        return make_app(GOOD, self.database)

    async def log_in(self):
        await self.client.post("/login", data={"token": GOOD})

    async def test_nothing_works_without_the_token(self):
        for method, path in [("GET", "/ping"), ("GET", "/commands"), ("POST", "/commands")]:
            reply = await self.client.request(method, path)
            self.assertEqual(reply.status, 401, path)
        reply = await self.client.post("/login", data={"token": "wrong"})
        self.assertEqual(reply.status, 401)

    async def test_a_command_is_on_disk_with_its_time(self):
        await self.log_in()
        text = "Robert'); DROP TABLE commands; -- <b>héllo</b>"
        reply = await self.client.post("/commands", json={"text": text})
        self.assertEqual(reply.status, 201)

        # Open the file a second time, as we would after a restart.
        store = Store(self.database)
        self.addCleanup(store.close)
        [command] = store.recent()
        self.assertEqual(command["text"], text)
        self.assertTrue(command["received_at"].endswith("+00:00"))
        self.assertEqual(command["result"]["node"], "none")  # refused, never run
        [step] = command["steps"]
        self.assertEqual((step["node"], step["name"]), ("pi", "save"))
        self.assertGreater(step["ms"], 0)

    async def test_a_known_command_runs_and_its_result_is_saved(self):
        await self.log_in()
        with patch.dict(PI_ACTIONS, {"uptime": ["echo", "up 1 day"]}):
            await self.client.post("/commands", json={"text": "Uptime"})
        [command] = await (await self.client.get("/commands")).json()
        self.assertEqual(command["result"]["text"], "up 1 day")
        self.assertEqual([s["name"] for s in command["steps"]], ["save", "uptime"])

    async def test_bad_commands_are_refused_and_not_saved(self):
        await self.log_in()
        for body in [{}, [], {"text": 5}, {"text": "  "}, {"text": "x" * 2001}]:
            reply = await self.client.post("/commands", json=body)
            self.assertEqual(reply.status, 400, body)
        reply = await self.client.post("/commands", data="not json")
        self.assertEqual(reply.status, 415)
        self.assertEqual(await (await self.client.get("/commands")).json(), [])
