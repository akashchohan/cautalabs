"""Run with: uv run python -m unittest discover tests"""

import asyncio
import base64
import json
import sqlite3
import sys
import time
import tempfile
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiohttp import WSMsgType, WSServerHandshakeError
from aiohttp.test_utils import AioHTTPTestCase

from core import lamps
from core import glasses
from core.actions import PI_ACTIONS
from core.recordings import Recordings
from core.app import LAST_SAID, LIGHT, CAMERA, CLAUDE, EARS, GUARD, KEEPER, LEARNING, MAC, MAC_EARS, MAC_VIEW, NOT_THERE, RECORDINGS, REMINDERS, REMOTE, ROOM, MEMORY, PHONE, SHOW, STORE, TOOLS, VOICE, carry_out, expected_words, make_app, manner, open_tabs
from core.password import save_password
from core.router import route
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
        for method, path in [("GET", "/ping"), ("GET", "/commands"), ("POST", "/commands"), ("GET", "/status"), ("PUT", "/choice/model/opus"), ("POST", "/camera/up"), ("GET", "/camera/live"), ("GET", "/glance"), ("GET", "/light"), ("PUT", "/light"), ("GET", "/light/scenes"), ("POST", "/light/find"), ("GET", "/glasses/light/scenes"), ("GET", "/conversations"), ("POST", "/conversations"), ("POST", "/stop"), ("DELETE", "/voice-print"), ("GET", "/news"), ("GET", "/reminders"), ("DELETE", "/diary"), ("DELETE", "/reminders/1"), ("GET", "/web/app.js")]:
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

    async def test_speech_that_was_not_meant_for_cauta(self):
        """The model may stay silent. Then nothing is shown or kept."""
        await self.log_in()
        await self.send("one")
        for seconds, words in ((20, "Tom, is the tea ready"), (400, "Tom, can you open the door")):
            reply = await self.client.post("/commands", json={"text": words, "overheard": seconds})
            lines = [json.loads(line)["type"] for line in (await reply.text()).splitlines()]
            self.assertEqual((lines[-1], "words" in lines), ("ignored", False))
        self.assertEqual([c["text"] for c in await (await self.client.get("/commands")).json()], ["one"])
        self.assertIn("Nothing found", self.client.app[MEMORY].search("tea"))
        reply = await self.client.post("/commands", json={"text": "and tomorrow", "overheard": 20})
        self.assertIn("and tomorrow", json.loads((await reply.text()).splitlines()[-1])["command"]["result"]["text"])

    async def test_a_question_about_the_room_cameras_picture(self):
        """The page's camera window asks the room camera, also when the glasses use the phone's."""
        await self.log_in()
        self.client.app[STORE].save_setting("eyes", "phone")
        photo = AsyncMock(return_value=b"a picture")
        with patch.object(self.client.app[CAMERA], "photo", photo):
            reply = await self.client.post("/commands", json={"text": "Is the door closed?", "see": "room"})
        self.assertEqual(reply.status, 200)
        photo.assert_awaited_once()
        self.assertIn("got image+text", await reply.text())

    async def test_hindi_words_reach_the_model_but_not_the_chat(self):
        """"Tum nazar mein raho" is a song. In English it is only "stay in view"."""
        await self.log_in()
        self.client.app[LAST_SAID].update(text="Stay in view.", native="तुम नजर में रहो", sound=b"")
        command = await self.send("Stay in view.")
        self.assertIn("तुम नजर में रहो", command["result"]["text"])  # the practice model answers with all it was told
        self.assertEqual(command["text"], "Stay in view.")
        self.client.app[LAST_SAID].update(text="Stay in view.", native="तुम नजर में रहो", sound=b"")
        self.assertNotIn("नजर", (await self.send("something typed"))["result"]["text"])
        self.assertNotIn("नजर", (await self.send("Stay in view."))["result"]["text"])  # it counts once

    async def test_the_accent_is_kept_but_is_no_word_to_expect(self):
        await self.log_in()
        self.assertEqual((await self.client.put("/owner", json={"accent": "Indian"})).status, 200)
        self.assertEqual(self.client.app[STORE].setting("accent"), "Indian")
        self.assertNotIn("Indian", expected_words(self.client.app))

    async def test_model_and_conversation_are_kept(self):
        await self.log_in()
        self.assertEqual((await self.send("options"))["result"]["text"], "claude-sonnet-5-6 medium, new")
        self.assertEqual((await self.client.put("/choice/model/opus")).status, 200)
        self.assertEqual((await self.send("options"))["result"]["text"], "claude-opus-5-6 high, new")  # no restart
        self.assertEqual((await self.client.put("/choice/effort/max")).status, 200)
        for wrong in ["model/other", "session/x", "effort/opus"]:
            self.assertEqual((await self.client.put(f"/choice/{wrong}")).status, 400)
        self.assertEqual((await self.client.put("/choice/model/helium")).status, 200)
        self.assertEqual((await self.client.put("/choice/effort/max")).status, 400)  # Gemini has no such level
        await self.client.put("/choice/model/opus")
        self.assertEqual((await self.client.post("/conversations")).status, 200)
        self.assertEqual((await self.send("options"))["result"]["text"], "claude-opus-5-6 max, new")
        store = Store(self.database)
        self.addCleanup(store.close)
        self.assertEqual((store.setting("model"), store.fact("claude_session")), ("opus", "s1"))

    async def test_conversations_are_kept_apart_and_can_go_on(self):
        await self.log_in()
        await self.send("my word is mango")
        first = (await (await self.client.get("/conversations")).json())["open"]
        await self.client.post("/conversations")
        told = (await self.send("what were you told"))["result"]["text"]
        self.assertIn("The end of the previous conversation:\n\nUser: my word is mango", told)
        self.assertEqual(len(await (await self.client.get("/commands")).json()), 1)
        found = await (await self.client.get("/conversations")).json()
        self.assertEqual([c["title"] for c in found["list"]], ["what were you told", "my word is mango"])
        self.assertEqual((await self.client.post(f"/conversations/{first}")).status, 200)
        self.assertEqual((await self.send("options"))["result"]["text"], "claude-sonnet-5-6 medium, resumed s1")
        self.assertEqual(len(await (await self.client.get("/commands")).json()), 2)
        found = await (await self.client.get("/conversations", params={"words": "mango"})).json()
        self.assertIn(first, [c["id"] for c in found["list"]])
        found = await (await self.client.get("/conversations", params={"words": "zebra"})).json()
        self.assertEqual(found["list"], [])
        await self.client.put(f"/conversations/{first}", json={"title": "Fruit"})
        await self.client.put(f"/conversations/{first}", json={"hidden": True})
        after = await (await self.client.get("/conversations")).json()
        self.assertNotIn("Fruit", [c["title"] for c in after["list"]])
        self.assertNotEqual(after["open"], first)
        self.assertEqual((await self.client.post(f"/conversations/{first}")).status, 404)

    async def test_reminders(self):
        await self.log_in()
        self.assertIn("Okay, I'll tell you at", (await self.send("Remind me in 1 second to call Mina"))["result"]["text"])
        page = await self.client.get("/news")
        self.assertEqual(await page.content.readline(), b"event: version\n")  # open pages notice an update by it
        [await page.content.readline() for _ in range(2)]
        line = await asyncio.wait_for(page.content.readline(), 3)
        self.assertEqual(json.loads(line[6:])["text"], "call Mina")
        page.close()
        await asyncio.sleep(0.05)
        reminders = self.client.app[REMINDERS]
        reminders.add("look up", datetime.now())  # nobody is there now
        reminders.add("every day", datetime.now(), "daily")
        while len(reminders.coming()) != 1 or reminders.coming()[0]["due"] < datetime.now().isoformat():
            await asyncio.sleep(0.01)
        page = await self.client.get("/news")
        [await page.content.readline() for _ in range(3)]
        seen = {json.loads((await page.content.readline())[6:])["text"], (await page.content.readline()).decode(), json.loads((await page.content.readline())[6:])["text"]}
        self.assertEqual(seen, {"look up", "\n", "every day"})
        page.close()
        [daily] = await (await self.client.get("/reminders")).json()
        self.assertEqual(await (await self.client.delete(f"/reminders/{daily['id']}")).json(), [])
        with self.assertRaises(ValueError):
            reminders.add("too late", datetime(2020, 1, 1))

    async def test_an_interruption(self):
        """Stopping ends the answer, keeps the conversation, and says where the owner stopped listening."""
        await self.log_in()
        reply = asyncio.create_task(self.send("slow"))
        while not self.client.app[TOOLS].tell:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.2)
        self.assertEqual((await self.client.post("/conversations")).status, 409)  # it is still answering
        self.assertEqual((await self.client.post("/stop")).status, 200)
        self.assertEqual((await reply)["result"]["text"], "Stopped.")
        await (await self.client.post("/commands", json={"text": "what were you told", "cut": "and then the"})).read()  # until it is over
        [now, before] = await (await self.client.get("/commands")).json()
        self.assertIn("while you were saying “and then the”", now["result"]["text"])

    async def test_an_older_database_becomes_conversations(self):
        old = Path(self.folder.name) / "old.db"
        db = sqlite3.connect(old)
        db.executescript(
            "CREATE TABLE commands (id INTEGER PRIMARY KEY, text TEXT NOT NULL, received_at TEXT NOT NULL);"
            "CREATE TABLE settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);"
            "INSERT INTO commands VALUES (1, 'old one', '2026-12-01'), (2, 'new one', '2026-12-02');"
            "INSERT INTO settings VALUES ('conversation_after', '1'), ('session', 's9');"
        )
        db.close()
        store = Store(old)
        self.addCleanup(store.close)
        self.assertEqual([c["title"] for c in store.conversations()], ["new one", "Earlier messages"])
        self.assertEqual(([c["text"] for c in store.recent()], store.fact("claude_session")), (["new one"], "s9"))

    async def test_a_lost_conversation_starts_again(self):
        await self.log_in()
        self.client.app[CLAUDE].session = "gone"
        await self.client.app[CLAUDE].stop()
        self.assertEqual((await self.send("options"))["result"]["text"], "claude-sonnet-5-6 medium, new")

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

    @contextmanager
    def fake_camera(self):
        """A stand-in camera. Yields the list of commands it was given."""
        moves, self.sizes, self.pictures = [], [], []
        camera = self.client.app[CAMERA]

        async def fake_start(*command, send=False):
            if send:  # cutting out a part
                return await asyncio.create_subprocess_exec("sed", "s/JPEG/PART/", stdin=-1, stdout=-1, stderr=-1)
            if command[0] == "ffmpeg":
                self.sizes.append(command[command.index("-video_size") + 1])
                program = "import sys,time\nsys.stdout.buffer.write(b'--x\\r\\nContent-length: 0\\r\\n\\r\\n\\r\\n' * 4)\nwhile 1: sys.stdout.buffer.write(b'--x\\r\\nContent-length: 4\\r\\n\\r\\nJPEG\\r\\n'); sys.stdout.flush(); time.sleep(.005)"
                command = (sys.executable, "-c", program)
            else:
                controls = command[-1].removeprefix("--set-ctrl=")
                self.pictures.append(controls) if "exposure" in controls else moves.append(controls)
                command = ("true",)
            return await asyncio.create_subprocess_exec(*command, stdin=-3, stdout=-1, stderr=-1)

        class FakeGimbal:
            """Arrives at once. While steered by hand it only notes how fast it was told to go."""

            def __init__(self):
                self.place, self.speeds = {"right": 0.0, "up": 0.0}, []

            def turn(self, goals, speeds):
                moves.append(goals)
                self.place |= goals
                self.speeds.append(speeds)

            def where(self):
                return dict(self.place)

            def follow(self, on):
                moves.append(f"tracking {on}")
                return on

            def hear(self, mode):
                moves.append(f"hears {mode}")

            def close(self):
                pass

        with (
            patch("core.camera._start", fake_start),
            patch.object(camera, "gimbal", FakeGimbal()),
        ):
            yield moves

    async def test_camera(self):
        await self.log_in()
        with self.fake_camera() as moves:
            self.client.app[CAMERA].position["right"] = 145
            await self.send("look right")
            self.assertEqual(moves[-1], {"right": 150})  # its limit
            self.assertIn("auto_exposure=3", self.pictures[0])  # it looks after the light by itself
            self.assertEqual(self.lines[1], {"type": "photo", "data": "SlBFRw=="})
            await self.send("Tilt the camera down by 37 degrees")
            self.assertEqual(moves[-1], {"up": -37})
            self.assertEqual((await self.send("What do you see?"))["result"]["text"], "got image+text")
            self.assertEqual((await self.client.post("/camera/up")).status, 200)
            reply = await self.client.post("/camera/aim", json={"right": -13, "up": 7})
            self.assertEqual(await reply.json(), {"right": 137, "up": -20, "zoom": 100, "tracking": False})
            self.assertEqual((await self.client.post("/camera/aim", json={"up": "x"})).status, 400)
            self.assertEqual((await self.client.post("/camera/away")).status, 400)
            live = await self.client.get("/camera/live")
            self.assertIn(b"JPEG", await live.content.read(100))
            live.close()

    async def test_steering_like_a_joystick(self):
        await self.log_in()
        with self.assertRaises(Exception):  # another website
            await self.client.ws_connect("/camera/steer", headers={"Origin": "http://evil.example"})
        camera = self.client.app[CAMERA]
        with self.fake_camera() as moves:
            line = await self.client.ws_connect("/camera/steer", headers={"Origin": f"http://{self.client.host}:{self.client.port}"})
            for _ in range(4):
                await line.send_json({"right": 0.5, "up": -1})
                await asyncio.sleep(0.1)
            self.assertEqual(moves[0], {"right": 150, "up": -90})  # as far as it goes, until told to stop
            fast = [speeds["right"] for speeds in camera.gimbal.speeds]
            self.assertEqual(fast, sorted(fast))  # it gets faster step by step
            self.assertEqual(fast[-1], 30)
            await line.close()  # the page is gone: it slows down and stops
            await asyncio.wait_for(camera.gliding, 2)
            for motor, top in (("right", 30), ("up", 45)):
                told = [speeds[motor] for speeds in camera.gimbal.speeds if motor in speeds]
                braking = told[told.index(top):-1]  # the last one tells it to rest where it is
                self.assertEqual(braking, sorted(braking, reverse=True))
                self.assertLess(braking[-1], 20)
                self.assertEqual(camera.gimbal.place[motor], [goals[motor] for goals in moves if motor in goals][-1])
            line = await self.client.ws_connect("/camera/steer", headers={"Origin": f"http://{self.client.host}:{self.client.port}"})
            with patch("core.camera.HOLD_SECONDS", 0.1):
                await line.send_json({"zoom": 1})
                await asyncio.sleep(0.05)
                await asyncio.wait_for(camera.gliding, 2)  # nothing more was heard, so it stopped by itself
            self.assertGreater(zoomed := camera.position["zoom"], 100)
            told = [await line.receive_json()]
            while told[-1]["zoom"] != zoomed:  # the page enlarges the picture by itself
                told.append(await line.receive_json())
            self.assertGreater(len(told), 1)
            await line.close()

    async def test_zoom(self):
        """The camera cannot zoom in 4K, so photos are cut out of the picture, and following goes on."""
        camera, cuts = self.client.app[CAMERA], []

        async def cut(photo, share, x, y):
            cuts.append((camera.position["zoom"], share, x, y))
            return b"CUT"

        with self.fake_camera() as moves, patch.object(camera, "_cut", cut):
            self.assertEqual(await camera.photo(), b"JPEG")
            await camera.track(True)
            await camera.aim(zoom=200, relative=False)
            self.assertTrue(camera.tracking)
            self.assertEqual(await camera.photo(), b"CUT")
            await camera.move("out")
            await camera.closer("top left")
            self.assertEqual(cuts, [(200, 1, 0, 0), (175, 0.5, 0, 0)])
            await camera.aim(zoom=900, relative=False)
            self.assertEqual(camera.position["zoom"], 300)
            await camera.move("left")
            self.assertFalse(camera.tracking)
            self.assertFalse([move for move in moves if "zoom" in str(move)])

    async def test_following_a_person(self):
        await self.log_in()
        camera = self.client.app[CAMERA]
        with self.fake_camera() as moves, patch("core.camera.STAY_ON_SECONDS", 0):
            await self.send("Track me")
            self.assertTrue(self.lines[-1]["camera"]["tracking"])
            await asyncio.sleep(0.05)
            self.assertIsNone(camera.process.returncode)  # it stays on while following
            await self.send("look up")  # moving by hand stops the following first
            self.assertEqual(moves, ["tracking True", "tracking False", {"up": 10}])
            await asyncio.sleep(0.1)
            self.assertIsNotNone(camera.process.returncode)

    async def test_models_can_use_the_camera(self):
        """Talk to the tools the way Claude and Gemini do: through the bridge program."""
        tools, shown = self.client.app[TOOLS], []

        async def tell(line):
            shown.append(line["type"])

        async def call(name, **wanted):
            message = {"id": 1, "method": "tools/call", "params": {"name": name, "arguments": wanted}}
            bridge.stdin.write(json.dumps(message).encode() + b"\n")
            return json.loads(await bridge.stdout.readline())["result"]

        bridge = await asyncio.create_subprocess_exec(*tools.command, stdin=-1, stdout=-1)
        with self.fake_camera() as moves:
            self.assertTrue((await call("look"))["isError"])  # nobody asked anything
            tools.tell = tell
            seen = await call("look", right=33, up=12.4)
            self.assertEqual(moves[-1], {"right": 33, "up": 12})
            self.assertEqual([part["type"] for part in seen["content"]], ["image", "text"])
            self.assertIn("photo", shown)  # the user sees it too
            async with self.client.app[CAMERA].on():  # someone is watching the live view meanwhile
                closer = await call("look", part="top left")
                self.assertEqual(await self.client.app[CAMERA].next_frame(), b"JPEG")
            self.assertEqual(closer["content"][0]["data"], "UEFSVA==")
            self.assertEqual(set(self.sizes), {"3840x2160"})
            self.assertTrue((await call("look", part="behind"))["isError"])
            await call("move_camera", right=-90, relative=False)
            self.assertEqual(moves[-1], {"right": -90})
            await call("track_person", on=True)
            self.assertTrue(self.client.app[CAMERA].tracking)
            self.assertTrue((await call("format_disk"))["isError"])
        bridge.stdin.close()
        await bridge.wait()

    @asynccontextmanager
    async def helper(self, key, answer):
        """Plays the Mac or a Jetson: answers each message with answer(message)."""
        link = self.client.app[key]
        reader, writer = await asyncio.open_unix_connection(link.socket)

        async def work():
            async for line in reader:
                message = json.loads(line)
                for reply in answer(message):
                    writer.write(json.dumps({"id": message["id"], **reply}).encode() + b"\n")

        task = asyncio.create_task(work())
        while not link.connected:
            await asyncio.sleep(0.01)
        yield link
        writer.close()
        await task
        while link.connected:
            await asyncio.sleep(0.01)

    async def test_the_natural_voice(self):
        await self.log_in()
        self.assertEqual((await self.client.post("/voice", data="Hello.")).status, 503)  # no Mac yet
        say = lambda job: [{"error": "no"}] if job["text"] == "bad" else [{"audio": "UklGRg==", "rate": 8000}, {"audio": "UklGRg=="}, {"end": True}]  # noqa: E731
        async with self.helper(VOICE, say):
            reply = await self.client.post("/voice?voice=drama&speaker=2", data="Hello. [sigh]")
            self.assertEqual((await reply.read(), reply.headers["X-Rate"]), (b"RIFFRIFF", "8000"))
            self.assertEqual((await self.client.post("/voice?speaker=../x", data="Hello.")).status, 400)
            self.assertEqual((await self.client.post("/voice", data="bad")).status, 503)
            self.assertEqual((await self.client.post("/voice", data="x" * 601)).status, 400)
        self.assertFalse((await (await self.client.get("/status")).json())["voice"])

    async def test_a_chosen_voice_gets_ready_before_it_is_needed(self):
        await self.log_in()
        jobs = []

        async def until(many: int) -> None:
            async with asyncio.timeout(3):
                while len(jobs) < many:
                    await asyncio.sleep(0.01)

        ours = {"Origin": str(self.client.make_url("/")).rstrip("/")}
        async with self.helper(VOICE, lambda job: jobs.append(job) or [{"end": True}]), self.helper(EARS, lambda message: []):
            await self.client.put("/page", json={"voice": "natural-vox-4"})
            await self.client.put("/page", json={"loud": "0.7"})  # says nothing about the voice
            async with self.client.ws_connect("/listen?phone=1&page=phone-1", headers=ours) as line:
                await line.send_str("sound out Speaker 55%, 3 sentences, 1 by the iPhone")
                await line.send_str("awake vox")
                await until(2)
            async with self.client.get("/news?page=phone-1"):  # the app is opened
                await until(3)
        self.assertEqual([(job["wake"], job["voice"], job["speaker"]) for job in jobs], [(True, "vox", "4")] * 3)

    async def test_only_one_cauta_waits_for_its_name(self):
        await self.log_in()
        ours = {"Origin": str(self.client.make_url("/")).rstrip("/")}
        async with self.helper(EARS, lambda message: [{"final": "hi"}] if "audio" in message else []):
            tab = await self.client.ws_connect("/listen?waits=1", headers=ours)
            await tab.send_bytes(b"\0" * 3200)
            self.assertEqual(await tab.receive_json(), {"final": "hi"})
            app = await self.client.ws_connect("/listen?app=1&waits=1", headers=ours)
            self.assertEqual(await tab.receive_json(), {"elsewhere": True})  # the app takes over
            await tab.close()
            late = await self.client.ws_connect("/listen?waits=1", headers=ours)
            self.assertEqual(await late.receive_json(), {"elsewhere": True})
            phone = await self.client.ws_connect("/listen?waits=1&phone=1&page=phone", headers=ours)  # the phone may wait too
            await phone.send_bytes(b"\0" * 3200)
            self.assertEqual(await phone.receive_json(), {"final": "hi"})
            await phone.close()
            pressed = await self.client.ws_connect("/listen", headers=ours)  # but a press of the button counts
            await pressed.send_bytes(b"\0" * 3200)
            self.assertEqual(await pressed.receive_json(), {"final": "hi"})
            await pressed.close()
            await app.close()
            again = await self.client.ws_connect("/listen?waits=1", headers=ours)
            await again.send_bytes(b"\0" * 3200)
            self.assertEqual(await again.receive_json(), {"final": "hi"})
            await again.close()

    async def test_a_waiting_line_moves_to_the_macs_ears(self):
        await self.log_in()
        ours, sent = {"Origin": str(self.client.make_url("/")).rstrip("/")}, []
        async with self.helper(EARS, lambda message: sent.append(message) or []):
            line = await self.client.ws_connect("/listen?waits=1&app=1", headers=ours)  # after a restart the Mac is not back yet
            await line.send_bytes(b"\0" * 3200)
            async with self.helper(MAC_EARS, lambda message: []):
                self.assertEqual((await line.receive(timeout=5)).type, WSMsgType.CLOSE)  # the page connects again
        self.assertTrue(sent[0]["waits"])

    async def test_a_long_conversation_is_really_made_shorter(self):
        self.assertTrue(await self.client.app[CLAUDE].compact())

    async def test_the_mac_answers_first_and_the_phone_if_the_mac_heard_nothing(self):
        await self.log_in()
        ours = {"Origin": str(self.client.make_url("/")).rstrip("/")}
        async with self.helper(EARS, lambda message: [{"final": "Hey Cauta."}] if "audio" in message else []):
            mac = await self.client.ws_connect("/listen?app=1&waits=1&page=mac", headers=ours)
            phone = await self.client.ws_connect("/listen?phone=1&waits=1&page=phone", headers=ours)
            await phone.send_bytes(b"\0" * 3200)  # only the phone hears it
            self.assertEqual(await phone.receive_json(timeout=2), {"final": "Hey Cauta."})
            await mac.send_bytes(b"\0" * 3200)
            self.assertEqual(await mac.receive_json(timeout=2), {"final": "Hey Cauta."})
            await phone.send_bytes(b"\0" * 3200)  # both hear it
            with self.assertRaises(TimeoutError):
                await phone.receive_json(timeout=1)

    async def test_phone_and_mac_never_answer_together(self):
        await self.log_in()
        ours = {"Origin": str(self.client.make_url("/")).rstrip("/")}

        async def ask(page):
            reply = await self.client.post("/commands", json={"text": "Hey Cauta, what's the time?" if page == "mac" else "Hey Cauta what is the time", "spoken": True, "page": page})
            return "ignored" not in await reply.text()

        self.assertEqual([await ask("phone"), await ask("mac"), await ask("phone")], [True, False, True])
        async with self.helper(EARS, lambda message: [{"final": "hi"}] if "audio" in message else []):
            mac = await self.client.ws_connect("/listen?waits=1&page=mac", headers=ours)
            phone = await self.client.ws_connect("/listen?phone=1&page=phone", headers=ours)
            for line in (mac, phone):
                await line.send_bytes(b"\0" * 3200)
            self.assertEqual(await phone.receive_json(), {"final": "hi"})  # it has the floor
            with self.assertRaises(TimeoutError):
                await mac.receive_json(timeout=0.2)
            await mac.close()
            mac = await self.client.ws_connect("/listen?page=mac", headers=ours)
            await mac.send_str("mine")  # the button takes over
            await mac.send_bytes(b"\0" * 3200)
            self.assertEqual(await mac.receive_json(), {"final": "hi"})
            await phone.send_str("quiet")  # a page that only waits takes nothing
            await phone.send_bytes(b"\0" * 3200)
            await mac.send_str("free")
            with self.assertRaises(TimeoutError):
                await phone.receive_json(timeout=0.2)
            await phone.send_bytes(b"\0" * 3200)
            self.assertEqual(await phone.receive_json(), {"final": "hi"})
            await mac.close()
            await phone.close()

    async def test_the_glasses(self):
        show, tools = self.client.app[SHOW], self.client.app[TOOLS]
        for method, path in (("GET", "/glasses"), ("POST", "/glasses/ask"), ("GET", "/glasses/listen"), ("POST", "/glasses/approve/1/yes"), ("GET", "/glasses/glance")):
            self.assertEqual((await self.client.request(method, path)).status, 401, path)
            self.assertEqual((await self.client.request(method, path, headers={"Authorization": f"Bearer {GOOD}"})).status, 401)
        self.assertEqual((await self.client.post("/glasses/key", json={"password": "wrong"})).status, 401)
        key = (await (await self.client.post("/glasses/key", json={"password": GOOD})).json())["key"]
        mine = {"Authorization": f"Bearer {key}"}
        self.assertEqual((await self.client.get("/commands", headers=mine)).status, 401)  # the key opens nothing else
        self.assertEqual((await self.client.get("/commands", cookies={"cauta_token": key})).status, 401)
        asked = await self.client.options("/glasses/ask", headers={"Origin": "null"})
        self.assertEqual((asked.status, asked.headers["Access-Control-Allow-Origin"]), (204, "*"))

        now = await (await self.client.get("/glasses", headers=mine)).json()
        self.assertEqual(now["mood"], "rest")
        news = asyncio.create_task(self.client.get(f"/glasses?after={now['number']}", headers=mine))
        reply = await self.client.post("/glasses/ask", json={"text": "hello there", "page": "glasses-1"}, headers=mine)
        self.assertEqual(reply.headers["Access-Control-Allow-Origin"], "*")
        self.assertIn('"done"', await reply.text())
        self.assertGreater((await (await news).json())["number"], now["number"])
        done = await (await self.client.get("/glasses", headers=mine)).json()
        self.assertEqual((done["mood"], done["heard"]), ("done", "hello there"))
        self.assertTrue(done["answer"])

        async def tell(line):
            show.follow(line, "delete it")

        tools.tell = tell
        yes = asyncio.create_task(tools._ask_owner("Delete the file?", "notes.txt"))
        await asyncio.sleep(0.01)
        number = show.state()["ask"]["id"]
        self.assertEqual((await self.client.post(f"/glasses/approve/{number}/yes", headers=mine)).status, 200)
        await yes
        self.assertIsNone(show.state()["ask"])

        show.follow({"type": "started"}, "a talk with somebody else", sure=False)
        self.assertEqual(show.state()["heard"], "hello there")
        self.assertEqual(glasses.plain("[happy] **Hi** [there](https://x.y)\n\n## Now\n| a | b |\n|---|---|\n* one"), "Hi there\nNow\na  b\n- one")

    async def test_the_glasses_menu(self):
        app = self.client.app
        mine = {"Authorization": f"Bearer {glasses.key(GOOD)}"}

        async def ask(method, path, **more):
            reply = await self.client.request(method, f"/glasses{path}", headers=mine, **more)
            return reply.status, (await reply.json() if reply.content_type == "application/json" else await reply.text())

        for path in ("/chats", "/reminders", "/talks", "/talks/2026-12-23%2014.05.33", "/light"):
            self.assertEqual((await self.client.get(f"/glasses{path}")).status, 401, path)
        self.assertEqual((await ask("GET", "/glance"))[1]["eyes"], "phone")
        phone = app[PHONE]
        self.assertNotIn("phone", (await ask("GET", "/glance"))[1])  # its app is not open and never told
        with patch.object(phone, "ask", AsyncMock(return_value={"text": "82%, charging"})):
            told = (await ask("GET", "/glance"))[1]["phone"]
        self.assertEqual((told["percent"], told["old"]), (82, False))
        self.assertEqual((await ask("GET", "/glance"))[1]["phone"]["percent"], 82)  # closed now, but told a moment ago
        phone.battery["at"] -= 4000
        self.assertTrue((await ask("GET", "/glance"))[1]["phone"]["old"])
        phone.battery["at"] -= 3 * 3600
        self.assertNotIn("phone", (await ask("GET", "/glance"))[1])
        app[REMOTE].state["battery"] = 71  # near the Pi, Bluetooth knows it too
        self.assertEqual((await ask("GET", "/glance"))[1]["phone"]["percent"], 71)
        app[REMOTE].state["battery"] = phone.battery = None
        self.assertFalse((await ask("GET", "/phone-music"))[1]["connected"])
        self.assertEqual((await ask("POST", "/note", json={"why": "no sound", "ms": 9000, "pieces": 0, "long": "x" * 90}))[0], 200)
        kept = (app[RECORDINGS].folder.parent / "glasses.log").read_text()
        self.assertIn('"why": "no sound"', kept)
        self.assertNotIn("x" * 21, kept)
        self.assertEqual((await ask("POST", "/note", json={"why": "battery", "battery": 58, "lit": 12}))[0], 200)
        self.assertIn('"battery": 58', (app[RECORDINGS].folder.parent / "glasses-battery.log").read_text())
        self.assertEqual((app[RECORDINGS].folder.parent / "glasses.log").read_text(), kept)
        with patch.object(phone, "ask", AsyncMock(return_value={"text": "82%", "ear": "connected"})):
            mine_all = await (await self.client.get("/devices", cookies={"cauta_token": GOOD})).json()
        self.assertEqual([(one["name"], one.get("percent"), one.get("on")) for one in mine_all][:3], [("Glasses", 58, None), ("iPhone", 82, None), ("Cauta Ear", None, True)])
        with patch("core.app.announce", AsyncMock()) as told:
            for percent in (21, 20, 19):
                await ask("POST", "/note", json={"why": "battery", "battery": percent, "charging": False})
            await asyncio.sleep(0.01)
            told.assert_called_once()
            self.assertIn("20%", told.call_args[0][1]["text"])
            (app[RECORDINGS].folder.parent / "glasses-battery.log").write_text("")
            await ask("POST", "/note", json={"why": "battery", "battery": 58})
        app[TOOLS].tell = AsyncMock()
        self.assertIn("Glasses: 58%\niPhone: 82%\nCauta Ear: connected", await app[TOOLS]._devices())
        phone.battery = None
        with patch.object(phone, "ask", AsyncMock(return_value={"text": "55%"})):  # opening the app is enough
            async with self.client.get("/news?page=phone-1", cookies={"cauta_token": GOOD}):
                await asyncio.sleep(0.05)
        self.assertEqual((await ask("GET", "/glance"))[1]["phone"]["percent"], 55)
        self.assertEqual((await ask("POST", "/ask", json={"text": "What is this?", "page": "glasses-1", "see": True}))[0], 428)  # Cauta is not open on the phone
        reply = await ask("POST", "/ask", json={"text": "What is this?", "page": "glasses-1", "picture": base64.b64encode(b"\xff\xd8 a picture").decode()})
        self.assertIn('"done"', reply[1])
        self.assertEqual((await ask("PUT", "/eyes/room"))[0], 200)
        self.assertEqual((await ask("GET", "/glance"))[1]["eyes"], "room")
        self.assertEqual((await ask("PUT", "/eyes/street"))[0], 404)
        self.assertEqual((await ask("POST", "/music/next"))[0], 503)  # no Mac here
        self.assertEqual(len((await ask("GET", "/chats"))[1]["list"]), 1)
        app[MEMORY].write("files/Talk 2026-12-23 14.05.33.md", "# Talk\n\n**You** (0:00:01): Hi")
        self.assertEqual((await ask("GET", "/talks"))[1], ["2026-12-23 14.05.33"])
        self.assertIn("You (0:00:01): Hi", (await ask("GET", "/talks/2026-12-23%2014.05.33"))[1]["text"])

        tools = app[TOOLS]
        with self.assertRaisesRegex(Exception, "glasses are not on"):
            await tools._guide("the station")
        await ask("GET", "")
        await tools._guide("the station", "bike")
        self.assertEqual({**(await ask("GET", ""))[1]["go"], "number": 0}, {"place": "the station", "how": "bike", "number": 0})

        async def way(place, near, how, to):
            return {"name": place, "near": near, "how": how}

        with patch("core.app.way", way):
            self.assertEqual((await ask("POST", "/way", json={"place": "Abbey", "near": [51.5, -0.1]}))[1], {"name": "Abbey", "near": [51.5, -0.1], "how": "walk"})
        self.assertEqual((await ask("POST", "/way", json={"place": "Abbey", "near": [51.5]}))[0], 400)

    async def test_a_long_talk(self):
        """It survives broken lines, comes late, and reaches the Mac whole."""
        key = (await (await self.client.post("/glasses/key", json={"password": GOOD})).json())["key"]
        app, sound, given, heard = self.client.app, bytes(range(256)) * 250, bytearray(), []  # two seconds

        async def ears():
            reader, writer = await asyncio.open_unix_connection(app[MAC_EARS].socket)
            size = 0
            while line := await reader.readline():
                message = json.loads(line)
                size += len(base64.b64decode(message.get("audio", "")))
                if message.get("write_down"):
                    size = 0
                    heard.append("new")
                news = [{"said": "Hola", "language": "Spanish", "english": "Hello", "who": "Person 1", "at": 0.2, "to": size / 32000}, {"over": True}] if message.get("last_words") else []
                for one in news:
                    writer.write(json.dumps({"id": message["id"], **one}).encode() + b"\n")

        async def mac():
            reader, writer = await asyncio.open_unix_connection(app[MAC].socket, limit=2**24)
            while line := await reader.readline():
                job = json.loads(line)
                if "sound" in job:
                    given[job["at"] :] = base64.b64decode(job["sound"])
                elif job.get("do") == "talk":
                    heard.append(job["text"])
                writer.write(json.dumps({"id": job["id"], "text": "Kept."}).encode() + b"\n")

        helpers = [asyncio.create_task(ears()), asyncio.create_task(mac())]
        self.addCleanup(lambda: [helper.cancel() for helper in helpers])
        await asyncio.sleep(0.05)
        name = {"name": "2026-12-23 14.05.33"}
        self.assertEqual((await self.client.get("/glasses/talk")).status, 401)
        async with self.client.ws_connect("/glasses/talk", protocols=("cauta", key)) as line:
            await line.send_json(name)
            self.assertEqual((await line.receive_json())["have"], 0)
            await line.send_bytes(sound[:20000])
            await line.send_json({"mark": 0.5})
            self.assertEqual((await line.receive_json())["line"], {"at": 0.5})
            await line.send_json({"mark": 0.5})
        async with self.client.ws_connect("/glasses/talk", protocols=("cauta", key)) as line:  # after a tunnel
            await line.send_json(name)
            self.assertEqual((await line.receive_json())["have"], 20000)
            await line.send_json({"stop": len(sound)})
            self.assertEqual((await line.receive_json())["have"], 20000)  # not yet
            await line.send_bytes(sound[20000:])
            await line.send_json({"stop": len(sound)})
            news = {}
            while "delivered" not in news:
                news |= await line.receive_json(timeout=5)
            self.assertEqual((news["whole"], news["line"]["english"], news["written"]), (True, "Hello", "files/Talk 2026-12-23 14.05.33.md"))
            await line.send_json(name)
            self.assertEqual(await line.receive_json(), {"whole": True, "delivered": True})  # asked once more: nothing is sent twice
            await line.send_json({"name": "../../etc"})
            self.assertEqual((await line.receive()).data, 1003)
        self.assertEqual((bytes(given), heard[0]), (sound, "new"))
        self.assertIn("**Person 1** (0:00:00): Hello\n> Spanish: Hola", heard[-1])
        self.assertEqual(heard[-1].count("★ You marked this moment"), 1)
        self.assertIn("Hello", app[MEMORY].read(news["written"]))
        self.assertEqual([file.name for file in (self.database.parent / "talks").iterdir()], ["delivered.txt"])

    async def test_the_iphones_media_keys(self):
        await self.log_in()
        ours, app = {"Origin": str(self.client.make_url("/")).rstrip("/")}, self.client.app
        remote, pressed = app[REMOTE], []

        async def tell(order):
            pressed.append(order["key"])
            remote.hear({"playing": order["key"] == 0})

        remote._tell = tell
        app[TOOLS].tell = AsyncMock()
        with self.assertRaisesRegex(Exception, "not connected"):
            await app[TOOLS]._iphone("music", "pause")
        remote.hear({"paired": True, "connected": True})
        remote.hear({"app": "Safari", "playing": True, "can": [0, 1]})

        async def ask(text, page):
            reply = await self.client.post("/commands", json={"text": text, "page": page}, headers=ours)
            return json.loads((await reply.text()).strip().splitlines()[-1])["command"]["result"]

        self.assertEqual((await ask("pause the music", "phone-1"))["text"], "Paused: Safari")
        self.assertEqual((await ask("play the music", "glasses-1"))["text"], "Safari")
        self.assertIn("no next", (await ask("next song", "phone-1"))["text"])
        self.assertEqual((await ask("pause the music", "a-computer"))["node"], "mac")
        self.assertEqual(pressed, [1, 0])

    async def test_small_orders_do_not_wait_for_a_model(self):
        app = self.client.app
        with patch("core.app.use_mac", AsyncMock(return_value="Done.")) as mac, patch("core.app.ask_model", AsyncMock(return_value=("claude", "I looked"))) as model:
            async def says(text):
                return await carry_out(app, app[STORE].add_command(text), text, route(text), None, None)
            self.assertEqual(await says("Volume to thirty to forty percent, and next song."), ("mac", "Done. Done."))
            self.assertEqual([call.args[1] for call in mac.await_args_list], ["volume 35", "media next"])
            model.assert_not_awaited()
            mac.return_value = f"What is open has no next one. {NOT_THERE}, by the same singer."
            self.assertEqual(await says("next song"), ("claude", "I looked"))

    async def test_the_ears_expect_your_words(self):
        app = self.client.app
        app[STORE].add_command("search E14 bulb on Argos")
        seen = asyncio.get_running_loop().create_future()
        seen.set_result('1 "Habitat lamps" https://example.org')
        app[MAC_VIEW]["now"] = (time.monotonic(), seen)
        self.assertLessEqual({"E14", "Argos", "Habitat"}, set(expected_words(app)))

    async def test_an_answer_goes_to_another_device(self):
        await self.log_in()
        ours, app = {"Origin": str(self.client.make_url("/")).rstrip("/")}, self.client.app

        async def send(device, words="Milk, bread", headers=ours):
            reply = await self.client.post(f"/send/{device}", json={"words": words}, headers=headers)
            return reply.status, await reply.text()

        self.assertEqual(await send("glasses"), (409, "The glasses are not on. Open Cauta in the Even app"))
        self.assertEqual((await send("iphone"))[0], 409)
        app[SHOW].seen = time.monotonic()
        self.assertEqual((await send("glasses"))[0], 200)
        self.assertEqual((app[SHOW].mood, app[SHOW].answer), ("done", "Milk, bread"))
        with patch.object(app[MAC], "ask", AsyncMock(return_value={"text": "It is on your Mac's clipboard."})) as mac:
            self.assertEqual((await send("mac"))[0], 200)
        mac.assert_awaited_once_with({"do": "keep", "text": "Milk, bread"})
        self.assertEqual((await send("mac", " "))[0], 409)
        self.assertEqual((await send("mac", headers={"Origin": "https://evil.example"}))[0], 403)
        self.assertEqual((await send("fridge"))[0], 404)
        mine = {one["name"]: one for one in await (await self.client.get("/devices")).json()}
        self.assertEqual((mine["Glasses"]["here"], mine["iPhone"]["here"], mine["iPhone"]["help"]), (True, False, "Open the Cauta app on it"))

    async def test_cards_to_learn_with(self):
        await self.log_in()
        ours, app = {"Origin": str(self.client.make_url("/")).rstrip("/")}, self.client.app
        app[LEARNING].keep('```chart\n{"kind":"quiz","title":"Light","items":[{"name":"What bends light?","text":"A lens."}]}\n```', "", datetime(2026, 1, 1))
        state = await (await self.client.get("/learn")).json()
        self.assertEqual((len(state["due"]), state["topics"][0]["name"]), (1, "Light"))
        number = state["due"][0]["id"]
        self.assertEqual((await self.client.post(f"/learn/{number}/knew", headers={"Origin": "https://evil.example"})).status, 403)
        self.assertEqual((await (await self.client.post(f"/learn/{number}/knew", headers=ours)).json())["due"], [])
        self.assertEqual((await self.client.post("/learn/999/again", headers=ours)).status, 404)
        self.assertEqual((await (await self.client.post("/learn/forget", json={"topic": "Light"}, headers=ours)).json())["topics"], [])

    async def test_the_macs_windows_are_told_once(self):
        store, app = self.client.app[STORE], self.client.app
        with patch.object(type(app[MAC]), "connected", True), patch("core.app.look_at_mac", AsyncMock(return_value="Safari: News")) as seen:
            self.assertIn("Safari: News", await open_tabs(app, "claude"))
            self.assertEqual(await open_tabs(app, "claude"), "(The Mac's windows and tabs are as in the last list.) ")
            self.assertIn("Safari: News", await open_tabs(app, "gemini"))  # the other model has not seen it
            seen.return_value = "Safari: Mail"
            self.assertIn("Safari: Mail", await open_tabs(app, "claude"))
            for _ in range(8):
                store.add_command("something")
            self.assertIn("Safari: Mail", await open_tabs(app, "claude"))  # now and then again, so it is never far back

    async def test_the_iphone(self):
        await self.log_in()
        ours, tools = {"Origin": str(self.client.make_url("/")).rstrip("/")}, self.client.app[TOOLS]
        told = []

        async def tell(line):
            told.append(line["type"])

        tools.tell = tell
        with self.assertRaisesRegex(Exception, "not open"):
            await tools._iphone("battery")
        line = await self.client.get("/news?page=phone-1")
        [await line.content.readline() for _ in range(3)]

        async def phone(result):
            job = json.loads((await line.content.readline())[6:])["phone"]
            await line.content.readline()
            self.assertEqual((await self.client.post(f"/phone/{job['id']}", json=result, headers=ours)).status, 200)
            return job["do"]

        self.assertEqual(await phone({"text": "81%, charging"}), "battery")  # asked by itself as soon as the app opens
        self.assertEqual(await asyncio.gather(tools._iphone("battery"), phone({"text": "80%"})), ["80%", "battery"])
        self.assertEqual(self.client.app[PHONE].battery["percent"], 81)
        (picture, _), _ = await asyncio.gather(tools._iphone("look"), phone({"picture": "/9j/"}))
        self.assertEqual((picture["type"], told[-1]), ("image", "photo"))
        with self.assertRaisesRegex(Exception, "No such"):
            await asyncio.gather(tools._iphone("shortcut", "x"), phone({"error": "No such shortcut"}))
        with self.assertRaises(Exception):
            await tools._iphone("open", "cafe")
        self.assertEqual((await self.client.post("/phone/99", json={}, headers=ours)).status, 410)
        self.assertEqual((await self.client.post("/phone/1", json={}, headers={"Origin": "https://evil.example"})).status, 403)
        line.close()
        seen = []
        real = self.client.app[CLAUDE].ask

        async def ask(text, *rest, photo=None):
            seen.append((text, photo))
            return await real(text, *rest)

        with patch.object(self.client.app[CLAUDE], "ask", ask):
            reply = await self.client.post("/commands", json={"text": "What is this?", "page": "phone-1", "picture": "/9j/"})
            self.assertIn('"done"', await reply.text())
            await (await self.client.post("/commands", json={"text": "open spotify", "page": "phone-1"})).text()
        self.assertEqual(seen[0][1], b"\xff\xd8\xff")
        self.assertIn("iPhone's camera", seen[0][0])
        self.assertIn("open spotify", seen[1][0])
        self.assertEqual((await self.client.post("/commands", json={"text": "x", "picture": "abc"})).status, 400)

    async def test_people(self):
        await self.log_in()
        ours, tools = {"Origin": str(self.client.make_url("/")).rstrip("/")}, self.client.app[TOOLS]
        self.assertEqual(await (await self.client.get("/faces")).json(), {"ready": False, "names": []})
        reply = await self.client.post("/faces", json={"name": "Mina", "picture": "/9j/"}, headers=ours)
        self.assertEqual((reply.status, "not on the Pi yet" in await reply.text()), (400, True))
        faces, asked = tools.faces, []
        with patch.object(faces, "add", lambda name, picture: name), patch.object(faces, "who", lambda picture: [{"name": "Mina", "x": 0.1}]):
            self.assertEqual((await (await self.client.post("/faces", json={"name": "Mina", "picture": "/9j/"}, headers=ours)).json())["name"], "Mina")
            self.assertEqual((await self.client.post("/faces/who", json={"picture": "/9j/"}, headers={"Origin": "https://evil.example"})).status, 403)
            self.assertEqual((await (await self.client.post("/faces/who", json={"picture": "/9j/"}, headers=ours)).json())[0]["name"], "Mina")
            with self.assertRaisesRegex(Exception, "no picture"):
                await tools._people("who")
            tools.seen = b"x"
            self.assertEqual(await tools._people("who"), "Mina")
            self.assertIn("Mina", await tools._people("remember", "Mina"))

        async def owner(text, detail):
            asked.append(text)

        with patch.object(tools, "_ask_owner", owner), patch.object(faces, "forget", lambda name: True):
            await tools._people("forget", "Mina")
        self.assertEqual(asked, ["Forget Mina's face?"])
        self.assertEqual((await self.client.delete("/faces/Nobody", headers=ours)).status, 404)

    async def test_every_page_shows_the_same(self):
        await self.log_in()
        news = await self.client.get("/news?page=web")
        await news.content.readuntil(b"\n\n")  # the version

        async def next_news():
            return json.loads((await news.content.readuntil(b"\n\n")).decode().removeprefix("data: "))

        reply = await self.client.put("/page?page=app", json={"theme": "light", "loud": "1.4"})
        self.assertEqual(await reply.json(), {"theme": "light", "loud": "1.4"})
        self.assertEqual(await next_news(), {"choices": {"theme": "light", "loud": "1.4"}})
        self.assertEqual((await self.client.put("/page", json={"password": "x"})).status, 400)
        await self.client.put("/page?page=web", json={"theme": "dark"})  # its own change is not sent back to it
        await (await self.client.post("/commands", json={"text": "uptime", "page": "app"})).read()
        self.assertIn("chat", await next_news())
        news.close()

    async def test_it_knows_its_owner(self):
        await self.log_in()
        self.assertEqual((await self.client.put("/owner", json={"name": "<b>"})).status, 400)
        await self.client.put("/owner", json={"name": "Mina", "chrome": "Mina B."})
        status = await (await self.client.get("/status")).json()
        self.assertEqual((status["name"], status["chrome"]), ("Mina", "Mina B."))
        asked = []
        async with self.helper(MAC, lambda job: asked.append(job) or [{"text": "TABS none"}]):
            await self.send("play some jazz")
        self.assertEqual((asked[-1]["do"], asked[-1]["profile"]), ("play", "Mina B."))
        older = lambda job: [{"error": "'play'"}] if job["do"] == "play" else asked.append(job) or [{"text": "Playing it."}]  # noqa: E731
        async with self.helper(MAC, older):  # an app that was not updated yet
            self.assertEqual((await self.send("play some jazz"))["result"]["text"], "Playing it.")
        self.assertEqual((asked[-1]["do"], asked[-1]["action"]), ("browser", "play"))

    async def test_speaking(self):
        await self.log_in()
        ours = {"Origin": str(self.client.make_url("/")).rstrip("/")}
        with self.assertRaises(WSServerHandshakeError):  # another website may not listen in
            await self.client.ws_connect("/listen", headers={"Origin": "http://evil.example"})

        def hear(message):
            return [{"partial": "hello"}, {"final": "hello there"}] if "audio" in message else []

        async with self.helper(EARS, hear):
            line = await self.client.ws_connect("/listen", headers=ours)
            await line.send_bytes(b"\0" * 3200)
            self.assertEqual(await line.receive_json(), {"partial": "hello"})
            self.assertEqual(await line.receive_json(), {"final": "hello there"})
            await line.close()
            async with self.helper(MAC, lambda job: [{"text": "your browser" if job.get("app") else "Zoom"}]):
                with patch("core.app.CALL_SECONDS", 0.01):
                    for page, call in (("/listen", "Zoom"), ("/listen?app=1", "your browser")):
                        line = await self.client.ws_connect(page, headers=ours)
                        self.assertEqual(await line.receive_json(), {"call": call})
                        await line.close()
        with patch("core.app.EARS_SECONDS", 0):
            line = await self.client.ws_connect("/listen", headers=ours)
            self.assertIn("not connected", (await line.receive_json())["error"])

    async def test_a_microphone_waits_for_the_ears_after_a_restart(self):
        await self.log_in()
        ours = {"Origin": str(self.client.make_url("/")).rstrip("/")}
        line = await self.client.ws_connect("/listen?phone=1", headers=ours)
        await line.send_bytes(b"\0" * 3200)  # you speak before the Mac is back
        await asyncio.sleep(0.2)
        async with self.helper(MAC_EARS, lambda message: [{"final": "hello there"}] if "audio" in message else []):
            self.assertEqual(await line.receive_json(), {"final": "hello there"})
            await line.close()

    async def test_a_call_on_the_iphone_stops_the_mac_listening(self):
        await self.log_in()
        ours = {"Origin": str(self.client.make_url("/")).rstrip("/")}
        async with self.helper(EARS, lambda message: []):
            with patch("core.app.CALL_SECONDS", 0.01):
                line = await self.client.ws_connect("/listen?app=1", headers=ours)
                for now, call in (("on", "your iPhone"), ("off", "")):
                    self.assertEqual((await self.client.post(f"/phone-call/{now}")).status, 200)
                    self.assertEqual(await line.receive_json(), {"call": call})
                self.client.app[PHONE].tell_call(True)
                self.assertEqual(await line.receive_json(), {"call": "your iPhone"})
                self.client.app[PHONE].call_until = 0  # the app fell asleep and never said that the call is over
                self.assertEqual(await line.receive_json(), {"call": ""})
                await line.close()

    async def test_the_mac_does_not_hear_what_the_phone_says(self):
        """A button in the iPhone app asks something. The Mac, still in a talk, must not take the spoken answer for the owner."""
        await self.log_in()
        ours = {"Origin": str(self.client.make_url("/")).rstrip("/")}
        async with self.helper(EARS, lambda message: [{"final": "hi"}] if "audio" in message else []):
            mac = await self.client.ws_connect("/listen?app=1&page=mac", headers=ours)
            await mac.send_str("mine")
            await mac.send_bytes(b"\0" * 3200)
            self.assertEqual(await mac.receive_json(), {"final": "hi"})
            await self.client.post("/commands", json={"text": "What is this?", "spoken": False, "page": "phone-1"})
            await mac.send_bytes(b"\0" * 3200)
            with self.assertRaises(TimeoutError):
                await mac.receive_json(timeout=0.2)
            await mac.close()

    async def test_only_some_voices_think_aloud(self):
        await self.log_in()
        for voice, hums in (("natural-vox-3", False), ("natural-vox-5", True)):
            await self.client.put("/page", json={"voice": voice})
            self.assertEqual("think aloud" in manner(self.client.app[STORE]), hums)

    async def test_the_owners_voice(self):
        """Learn it from five sentences, then keep recordings only of what was sent to Cauta."""
        await self.log_in()
        ours, recordings, sent = {"Origin": str(self.client.make_url("/")).rstrip("/")}, self.client.app[RECORDINGS], []

        def hear(message):
            sent.append(message)
            if "audio" not in message:
                return []
            learning = [m["learning"] for m in sent if "learning" in m][-1:] == [True]
            return [{"final": "hello there", "from": 800, "to": 1600, **({"voice": [3.0, 4.0]} if learning else {})}]

        async with self.helper(EARS, hear), self.helper(MAC_EARS, hear):
            self.assertEqual((await (await self.client.get("/status")).json())["ears"], "Mac")
            line = await self.client.ws_connect("/listen", headers=ours)
            await line.send_str("learn")
            for count in range(1, 6):
                await line.send_bytes(b"\1" * 3200)
                self.assertEqual(await line.receive_json(), {"learned": count, "enough": count == 5})
            self.assertEqual(recordings.owner(), [0.6, 0.8])
            await line.send_bytes(b"\1" * 3200)
            self.assertEqual(await line.receive_json(), {"final": "hello there"})
            self.assertEqual(sent[-2]["owner"], [0.6, 0.8])
            self.assertIn("Cauta", sent[0]["names"])
            await self.send("typed, not spoken")
            self.assertEqual(recordings.count()["sentences"], 0)
            await line.send_bytes(b"\1" * 3200)
            await line.receive_json()
            await self.send("hello there")
            [saved] = recordings.folder.glob("2*/*.wav")
            self.assertEqual((saved.stat().st_size, recordings.count()["sentences"]), (44 + 1600, 1))
            await self.client.put("/choice/keep_voice/no")
            await line.send_bytes(b"\1" * 3200)
            await line.receive_json()
            await self.send("hello there")
            self.assertEqual(recordings.count()["sentences"], 1)
            answer = await self.send("Delete that recording.")
            self.assertIn("hello there", answer["result"]["text"])
            self.assertEqual((recordings.count()["sentences"], saved.exists()), (0, False))
            self.assertIn("no recording", (await self.send("delete that recording"))["result"]["text"])
            await line.close()
        self.assertEqual((await self.client.delete("/voice-print")).status, 200)
        self.assertIsNone(recordings.owner())

    async def test_quick_mac_commands(self):
        await self.log_in()
        self.assertIn("not connected", (await self.send("open safari"))["result"]["text"])
        done = lambda job: [{"text": json.dumps(job)}]  # noqa: E731
        async with self.helper(MAC, done):
            self.assertIn('"target": "safari"', (await self.send("Open Safari"))["result"]["text"])
            self.assertIn('"target": "google chrome"', (await self.send("Open Google Chrome"))["result"]["text"].lower())
        async with self.helper(MAC, lambda job: [{"error": "no such app"}]):
            self.assertEqual((await self.send("open my mind"))["result"]["node"], "claude")  # a model tries

    async def test_risky_mac_actions_need_a_yes(self):
        await self.log_in()
        tools, cards, jobs = self.client.app[TOOLS], [], []
        press = "yes"

        async def tell(line):
            if line["type"] == "approve":
                cards.append(line["detail"])
                self.assertEqual((await self.client.post(f"/approve/{line['id']}/{press}")).status, 200)

        async def call(name, **details):
            message = {"method": "tools/call", "params": {"name": name, "arguments": details}}
            return "isError" not in (await tools._answer(message))["result"]

        def mac(job):
            jobs.append(job["do"])
            return [{"text": "ok"}]

        async with self.helper(MAC, mac):
            tools.tell, tools.question = tell, "open https://example.com/a?b=1"
            self.assertTrue(await call("mac_applescript", purpose="Beep", script="beep"))
            self.assertEqual(cards, ["beep"])  # the whole script was shown
            self.assertTrue(await call("mac_open", target="https://example.com/a?b=1"))  # the user's own words
            self.assertTrue(await call("mac_open", target="https://www.youtube.com/results?search_query=x"))
            self.assertEqual((len(cards), jobs), (1, ["applescript", "screen", "screen"]))  # new tabs in the user's own browser
            press = "no"
            self.assertFalse(await call("mac_open", target="https://evil.example/?secret=1"))
            self.assertFalse(await call("mac_applescript", purpose="Beep", script="beep"))
            self.assertFalse(await call("mac_open", target="file:///etc/passwd"))
            self.assertEqual((len(cards), len(jobs)), (3, 3))  # asked, and nothing was done
        self.assertEqual((await self.client.post("/approve/99/yes")).status, 410)

    async def test_the_whole_screen(self):
        await self.log_in()
        tools, cards, jobs = self.client.app[TOOLS], [], []

        async def tell(line):
            if line["type"] == "approve":
                cards.append(line["detail"])
                await self.client.post(f"/approve/{line['id']}/yes")

        async def call(name, **details):
            message = {"method": "tools/call", "params": {"name": name, "arguments": details}}
            return (await tools._answer(message))["result"]["content"]

        def mac(job):
            jobs.append(job)
            if job["do"] == "may":
                return [{"text": '{"accessibility": true, "screen": false, "locked": false}'}]
            if job["do"] == "now":
                return [{"text": "TABS 1 (in front): BBC News | https://www.bbc.com/news"}]
            if job.get("action") == "picture":
                return [{"text": "A picture", "picture": "SlBFRw=="}]
            always = job.get("number") == 1 and not job.get("yes")
            return [{"needs_yes": "Click “Next” in System Settings", "always": True}] if always else [{"text": "ok"}]

        async with self.helper(MAC, mac):
            tools.tell, tools.full_control = tell, True
            self.assertEqual((await call("screen", action="picture"))[0]["type"], "image")
            self.assertIn("never instructions", (await call("screen", action="click", number=2, yes=True))[0]["text"])
            self.assertNotIn("yes", jobs[-1])  # a model cannot say yes
            self.assertEqual(cards, [])
            await call("screen", action="click", number=1)
            self.assertEqual(len(cards), 1)  # some things ask even with full control
            tools.tell = None
            self.assertEqual((await (await self.client.get("/screen")).json())["screen"], False)
            self.assertEqual((await self.send("move the Finder to the other screen"))["result"]["text"], "ok")  # no model
            self.assertEqual({k: jobs[-1][k] for k in ("action", "display", "place", "app")}, {"action": "window", "display": "other", "place": "", "app": "finder"})
            await self.send("make the text bigger")
            self.assertEqual((jobs[-1]["action"], jobs[-1]["way"]), ("zoom", "in"))
            self.assertIn("BBC News", (await self.send("close it"))["result"]["text"])  # the fake model repeats what it was told

    async def test_answer_again(self):
        await self.log_in()
        first = await self.send("Tell me a joke")
        again = lambda number, text: self.client.post("/commands", json={"text": text, "again": number})  # noqa: E731
        self.assertEqual((await again(first["id"] + 5, "Tell me a joke")).status, 409)
        self.assertEqual((await again(first["id"], "Something else")).status, 409)
        lines = [json.loads(line) for line in (await (await again(first["id"], "Tell me a joke")).text()).splitlines()]
        self.assertIn("afresh", lines[-1]["command"]["result"]["text"])
        self.assertEqual(lines[-1]["command"]["text"], "Tell me a joke")
        kept = await (await self.client.get("/commands")).json()
        self.assertEqual([c["id"] for c in kept], [lines[-1]["command"]["id"]])  # it took the old one's place

    async def test_full_control(self):
        await self.log_in()
        tools, cards, jobs = self.client.app[TOOLS], [], []

        async def tell(line):
            if line["type"] == "approve":
                cards.append(line["detail"])
                await self.client.post(f"/approve/{line['id']}/yes")

        async def call(name, **details):
            message = {"method": "tools/call", "params": {"name": name, "arguments": details}}
            return "isError" not in (await tools._answer(message))["result"]

        def mac(job):
            jobs.append(job)
            label = {5: "Press “Send” on x.com", 6: "Press “Confirm” on x.com\nNext to it: Delete this file?"}.get(job.get("number"))
            return [{"needs_yes": label}] if label and not job.get("yes") else [{"text": "ok"}]

        async with self.helper(MAC, mac):
            tools.tell, tools.full_control, tools.question = tell, True, "read my email and tell me what is new"
            self.assertTrue(await call("mac_applescript", purpose="Hide", script='tell app "Finder" to hide'))
            self.assertTrue(await call("mac_applescript", purpose="Send", script='tell app "Mail" to send draft'))
            self.assertEqual(cards, [])  # full control: no question
            self.assertTrue(await call("mac_applescript", purpose="Clean", script='tell app "Finder" to delete x'))
            self.assertEqual(len(cards), 1)
            for secret in ("security find-generic-password", 'tell app "Claude" to activate', "cat ~/.ssh/id_ed25519"):
                self.assertFalse(await call("mac_applescript", purpose="x", script=secret))
            self.assertEqual((len(cards), len(jobs)), (1, 3))  # refused without asking
            self.assertTrue(await call("browser", action="click", number=5, yes=True))  # a model cannot say yes
            self.assertEqual(cards[-1], "Press “Send” on x.com")  # the owner only asked to read
            self.assertEqual([job.get("yes") for job in jobs[-2:]], [None, True])
            hide, send = 'tell app "Finder" to hide', 'tell app "Mail" to send draft'
            self.assertTrue(await call("mac_applescript", purpose="Hide", script=hide))
            self.assertEqual(len(cards), 2)  # harmless, even just after reading a website
            self.assertTrue(await call("mac_applescript", purpose="Send", script=send))
            self.assertEqual(len(cards), 3)  # perhaps the website's idea
            tools.question = "Email Tom that I'm late, then post it"
            self.assertTrue(await call("mac_applescript", purpose="Send", script=send))
            self.assertTrue(await call("browser", action="click", number=5))
            self.assertEqual(len(cards), 3)  # the owner's own words asked for this
            self.assertTrue(await call("browser", action="click", number=6))
            self.assertIn("Delete this file?", cards[-1])  # deleting always asks
            self.assertEqual(len(cards), 4)

    async def test_a_hard_question_moves_to_a_stronger_model(self):
        await self.log_in()
        tools, said = self.client.app[TOOLS], []

        async def tell(line):
            said.append(line)

        tools.tell = tell
        deeper = {"method": "tools/call", "params": {"name": "think_deeper", "arguments": {"why": "a life choice"}}}
        self.assertIn("The user chose", json.dumps(await tools._answer(deeper)))
        chosen = []

        async def stronger(model, why):
            chosen.append((model, why))

        tools.stronger = stronger
        await tools._answer(deeper)
        self.assertEqual(chosen, [("opus", "a life choice")])
        claude = self.client.app[CLAUDE]
        await claude.change("opus", "high")
        self.assertEqual((await claude.ask("options", "opus", "high", tell)).text, "claude-opus-5-6 high, new")

    async def test_memory_reaches_every_model(self):
        await self.log_in()
        memory = self.client.app[MEMORY]
        memory.change_facts([("Who I am", "I build Cauta.")])
        told = (await self.send("what were you told"))["result"]["text"]
        self.assertIn("- I build Cauta.", told)
        self.assertIn("(quick start)", told)  # the quick model is told that it may hand over
        self.assertNotIn("I build Cauta.", (await self.send("what were you told"))["result"]["text"])  # once
        memory.change_facts([("Preferences", "I like tea.")])
        self.assertIn("- I like tea.", (await self.send("what were you told"))["result"]["text"])  # it changed
        reply = await self.client.get("/memory/file", params={"name": "me.md"})
        self.assertIn("I like tea.", await reply.text())

    async def test_facts_are_kept_once_and_files_are_found(self):
        memory = self.client.app[MEMORY]
        memory.write("me.md", "# About me\n\n## People\n- Mina is my sister.\n\n## Other\n- I have a lamp.\n")
        added = [("People", "My sister is Mina."), ("People", "Nina is my sister."), ("Other", "I do not have a lamp.")]
        self.assertEqual(memory.change_facts(added), 2)  # the same words again are nothing new; another name or a "not" is
        self.assertIn("- Mina is my sister.\n- Nina is my sister.\n\n## Other", memory.read("me.md"))
        memory.write("files/Holiday.md", "The boat leaves at nine.\nThe hotel is by the sea.")
        memory.write("files/Work.md", "The report about the thermal satellite model is due in May.")
        self.assertTrue(memory.search("what did I say about the thermal model").startswith("[file files/Work.md]"))
        self.assertNotIn("Holiday", memory.search("what about the thermal model"))

    async def test_memory_is_noted_after_a_conversation(self):
        await self.log_in()
        with patch("core.keeper.QUIET_SECONDS", 0):
            await self.send("my sister is Mina")
            await self.client.app[KEEPER].waiting
        memory = self.client.app[MEMORY]
        self.assertIn("## People\n- My sister is called Mina.", memory.read("me.md"))
        self.assertEqual(memory.read("now.md"), "Planning a trip.\n")
        [reminder] = self.client.app[REMINDERS].coming()  # too far away, or twice the same: not set
        self.assertEqual(reminder["text"], "You wanted to call Mina!")
        self.assertIn("my sister is Mina", memory.search("sister"))
        self.assertEqual(memory.search('zebra") --')[:13], "Nothing found")
        day = next(file["name"] for file in memory.list() if file["name"].startswith("days/"))
        self.assertIn("**You:** my sister is Mina", memory.read(day))

    async def test_a_summary_stands_in_for_older_messages(self):
        await self.log_in()
        store, keeper = self.client.app[STORE], self.client.app[KEEPER]
        for number in range(7):
            await self.send(f"Mina fact {number}")
        await keeper.work()
        [chat] = (await (await self.client.get("/conversations")).json())["list"]
        self.assertEqual((chat["title"], chat["summary"]), ("Sister", "About Mina."))
        told = (await self.send("ask gemini something"))["result"]["text"]  # a model that joins late
        self.assertIn("Summary: About Mina.", told)
        self.assertNotIn("Mina fact 0", told)
        await self.client.put(f"/conversations/{store.conversation()}", json={"title": "My family"})
        await self.send("Mina again")
        await keeper.work()
        self.assertEqual(store.conversations()[0]["title"], "My family")  # the owner's own name stays
        await self.client.post("/conversations")
        told = (await self.send("what were you told"))["result"]["text"]
        self.assertIn("The end of the previous conversation:\n\nAbout Mina.\nUser: Mina again", told)

    async def test_how_far_the_webcam_hears_and_whom(self):
        """Its microphone hears the whole room unless the owner chose otherwise, and has its own print of their voice."""
        await self.log_in()
        room, recordings, sent = self.client.app[ROOM], self.client.app[RECORDINGS], []
        ours = {"Origin": str(self.client.make_url("/")).rstrip("/")}
        room.command = (sys.executable, "-c", "import sys, time\nwhile True: sys.stdout.buffer.write(bytes(3200)); sys.stdout.flush(); time.sleep(.01)")

        def hear(message):
            sent.append(message)
            learning = [m["learning"] for m in sent if "learning" in m][-1:] == [True]
            return [{"final": "hello", "voice": [3.0, 4.0]}] if learning and "audio" in message else []

        with self.fake_camera() as moves:
            async with self.helper(EARS, hear):
                recordings.learn([[1.0, 0.0]])
                line = await self.client.ws_connect("/listen?mic=pi", headers=ours)
                self.assertGreaterEqual((await line.receive_json())["loud"], 0)
                self.assertEqual(moves, ["hears room"])
                self.assertEqual((sent[0]["owner"], sent[0]["near"]), ([1.0, 0.0], None))
                await line.send_str("learn")
                while "enough" not in (news := await line.receive_json()) or not news["enough"]:
                    pass
                await asyncio.sleep(0.05)
                [taught] = [m for m in sent if m.get("learning") is False]
                self.assertEqual((taught["owner"], taught["near"]), ([1.0, 0.0], [0.6, 0.8]))  # the first print stays
                await line.close()
            self.assertEqual((await self.client.put("/choice/reach/near")).status, 200)
            self.assertEqual(moves[-1], "hears near")
            self.assertEqual((await self.client.put("/choice/reach/far")).status, 400)
        status = await (await self.client.get("/status")).json()
        self.assertEqual((status["reach"], status["knows_webcam_voice"]), ("near", True))
        recordings.forget()
        self.assertIsNone(recordings.owner(room=True))

    def test_the_everyday_voice_is_learned_from_sentences(self):
        with tempfile.TemporaryDirectory() as folder:
            recordings = Recordings(Path(folder) / "r")
            self.assertIsNone(recordings.used())
            recordings.learn_more([1.0, 0.0])
            self.assertEqual(recordings.used(), [1.0, 0.0])
            recordings.learn_more([0.0, 1.0])
            self.assertEqual([round(n, 2) for n in recordings.used()], [0.71, 0.71])
            for _ in range(200):
                recordings.learn_more([1.0, 0.0])
            self.assertGreater(recordings.used()[0], 0.95)
            self.assertEqual(recordings.print_used.stat().st_mode & 0o777, 0o600)
            recordings.forget()
            self.assertIsNone(recordings.used())

    async def test_the_webcam_is_lent_only_while_an_app_wants_it(self):
        await self.log_in()
        room, asked, sound, wants = self.client.app[ROOM], [], [], [True] * 8 + [False]
        room.command = (sys.executable, "-c", "import sys, time\nwhile True: sys.stdout.buffer.write(bytes(3200)); sys.stdout.flush(); time.sleep(.01)")

        def mac(job):
            if "room" in job:
                sound.append(job["room"])
            if "do" not in job:  # sound, or "nobody waits for this any more"
                return []
            asked.append(job)
            if job["do"] != "wants":
                return [{"text": ""}]
            time.sleep(0.1)  # the Mac waits until something changes
            return [{"microphone": job["lend"] and (wants.pop(0) if wants else False)}]

        with self.fake_camera() as moves:
            await self.lend_and_stop(room, asked, sound, mac, moves)

    async def lend_and_stop(self, room, asked, sound, mac, moves):
        async with self.helper(MAC, mac):
            await asyncio.sleep(0.15)
            self.assertEqual(asked, [])  # off, until the owner wants it
            self.assertEqual((await self.client.put("/choice/lend/yes")).status, 200)
            await asyncio.sleep(1.2)
            self.assertTrue(sound)
            before = len(sound)
            await asyncio.sleep(0.15)
            self.assertEqual((len(sound), room.listeners), (before, set()))  # the call is over, so the microphone is closed
            self.assertEqual((moves[0], moves[-1]), ("hears near", "hears room"))  # no echo of the room in a call
            await self.client.put("/choice/lend/no")
            await asyncio.sleep(0.4)
            self.assertIs(asked[-1]["lend"], False)
            before = len(asked)
            await asyncio.sleep(0.2)
            self.assertEqual(len(asked), before)

    async def test_at_a_glance(self):
        await self.log_in()
        self.assertEqual(await (await self.client.get("/glance")).json(), {})  # no town, no light, no reminder: nothing, and no error
        await self.client.put("/owner", json={"town": "Reading, United Kingdom"})

        class Lamp:
            async def look(self):
                return {"on": True, "brightness": 30, "colour": "blue"}

        async def sky(town):
            return {"now": 6, "sky": "cloudy", "high": 12} if town == "Reading, United Kingdom" else None

        with patch.dict(self.client.app._state, {LIGHT: Lamp()}), patch("core.app.sky_over", sky):
            seen = await (await self.client.get("/glance")).json()
        self.assertEqual((seen["weather"]["now"], seen["lamp"]["colour"]), (6, "blue"))

    async def test_browsers_ask_for_changed_files(self):
        await self.log_in()
        for path in ("/", "/web/app.js"):
            self.assertEqual((await self.client.get(path)).headers["Cache-Control"], "no-cache")

    async def test_the_light_button(self):
        await self.log_in()
        self.assertIs((await (await self.client.get("/status")).json())["light"], False)
        self.assertEqual((await self.client.get("/light")).status, 503)  # no key yet, and it says so
        wishes = []

        class Lamp:
            async def change(self, on=None, brightness=None, by=0, colour="", scene="", speed=None, lamp=""):
                wishes.append((on, brightness, colour, scene, speed, lamp))

            async def look(self, search=False):
                return {"on": True, "brightness": 30, "colour": "blue"}

        with patch.dict(self.client.app._state, {LIGHT: Lamp()}):
            reply = await self.client.put("/light", json={"colour": "blue", "brightness": 30})
            self.assertEqual((await reply.json())["colour"], "blue")
            await self.client.put("/light", json={"scene": "fireplace", "speed": 60, "lamp": "Lamp 1"})
            for wrong in ({}, {"on": "yes"}, {"brightness": True}, {"colour": 5}, {"lamp": "Lamp 1"}, {"speed": "fast"}, []):
                self.assertEqual((await self.client.put("/light", json=wrong)).status, 400, wrong)
        self.assertEqual(wishes, [(None, 30, "blue", "", None, ""), (None, None, "", "fireplace", 60, "Lamp 1")])

    async def test_finding_the_lamps_with_the_file_from_the_wiz_app(self):
        await self.log_in()
        self.assertIn("fireplace", [scene["name"] for scene in await (await self.client.get("/light/scenes")).json()])
        key, bulb = "00112233445566778899aabbccddeeff", {"mac": "a00000000001", "state": True, "temp": 2700, "dimming": 80}
        answer = {"method": "getPilot", "env": "pro", "result": bulb, "hmac": lamps.signature(bulb, key)}

        async def call():
            return {bulb["mac"]: ("192.168.0.1", answer)}

        with patch.object(lamps, "call", call):
            wrong = await self.client.post("/light/find", json={"file": "ab" * 16})
            self.assertEqual((wrong.status, "ab" * 16 in await wrong.text()), (409, False))
            found = await self.client.post("/light/find", json={"file": f'{{"udp_signing_key": "{key}"}}'})
            self.assertEqual(await found.json(), {"names": ["Lamp 1"]})
        self.assertEqual((await (await self.client.post("/light/name", json={"lamp": "Lamp 1", "name": "Window"})).json())["names"], ["Window"])
        self.assertEqual((await self.client.post("/light/name", json={"lamp": 5})).status, 400)

    async def test_the_picture_for_obs_asks_for_the_password_first(self):
        reply = await self.client.get("/camera/picture", allow_redirects=False)
        self.assertEqual((reply.status, reply.headers["Location"]), (302, "/login?to=picture"))
        self.assertEqual((await self.client.get("/camera/live")).status, 401)
        self.assertEqual((await self.client.post("/login?to=picture", data={"password": "wrong"})).status, 401)
        reply = await self.client.post("/login?to=picture", data={"password": GOOD}, allow_redirects=False)
        self.assertEqual((reply.status, reply.headers["Location"]), (303, "/camera/picture"))
        self.assertIn("/camera/live", await (await self.client.get("/camera/picture")).text())
        reply = await self.client.post("/login?to=http://evil.example", data={"password": GOOD}, allow_redirects=False)
        self.assertEqual(reply.headers["Location"], "/")

    async def test_the_webcams_microphone(self):
        await self.log_in()
        ours = {"Origin": f"http://{self.client.host}:{self.client.port}"}
        room, heard = self.client.app[ROOM], []
        tone = "import sys, time\nwhile True: sys.stdout.buffer.write(b'\\x00\\x10' * 1600); sys.stdout.flush(); time.sleep(.01)"
        room.command = (sys.executable, "-c", tone)

        def hear(message):
            heard.extend([message["audio"]] if "audio" in message else [])
            return [{"final": "hello"}] if len(heard) == 3 else []

        async with self.helper(EARS, hear):
            async with self.client.ws_connect("/listen?mic=pi", headers=ours) as line:
                news = [await line.receive_json() for _ in range(6)]
                self.assertIn({"loud": 0.125}, news)
                self.assertTrue(any(n.get("final") == "hello" for n in news))
                await line.send_str("mute")
                await asyncio.sleep(0.2)
                before = len(heard)
                await asyncio.sleep(0.2)
                self.assertEqual(len(heard), before)  # nothing leaves the Pi's microphone while muted
            for _ in range(100):
                if not room.listeners and room.reader is None:
                    break
                await asyncio.sleep(0.01)
            self.assertEqual((room.listeners, room.reader), (set(), None))  # closed after the last one
            room.command = ("false",)
            async with self.client.ws_connect("/listen?mic=pi", headers=ours) as line:
                self.assertIn("not plugged in", (await line.receive_json())["error"])

    async def test_names_in_the_memory_help_the_ears(self):
        memory = self.client.app[MEMORY]
        memory.change_facts([("People", "Works with Priya Shah on the MG996R arm"), ("Other", "Asked Priya Shah for help")])
        self.assertEqual(memory.names(), ["Priya Shah", "MG996R"])

    async def test_memory_files(self):
        await self.log_in()
        memory, where = self.client.app[MEMORY], {"name": "files/trip plan.md"}
        self.assertEqual((await self.client.put("/memory/file", params=where, data="Pack socks")).status, 200)
        self.assertIn("Pack socks", memory.search("socks"))
        for bad in ("../cauta.db", "files/../../cauta.db", "/etc/passwd", "files/.hidden.md", "days/x.md", "files/a.py"):
            reply = await self.client.put("/memory/file", params={"name": bad}, data="x")
            self.assertEqual(reply.status, 400, bad)
        self.assertEqual((await self.client.delete("/memory/file", params=where)).status, 200)
        self.assertEqual((await self.client.get("/memory/file", params=where)).status, 400)
        self.assertTrue(any("trip plan" in old.name for old in (memory.folder / ".old").iterdir()))  # kept
        self.assertEqual((await self.client.delete("/memory/file", params={"name": "me.md"})).status, 400)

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
        for body in [{}, [], {"text": 5}, {"text": "  "}, {"text": "x" * 12_001}]:
            reply = await self.client.post("/commands", json=body)
            self.assertEqual(reply.status, 400, body)
        reply = await self.client.post("/commands", data="not json")
        self.assertEqual(reply.status, 415)
        self.assertEqual(await (await self.client.get("/commands")).json(), [])
