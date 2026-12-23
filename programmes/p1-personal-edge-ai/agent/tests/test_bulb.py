import hashlib
import hmac
import io
import json
import stat
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import tinytuya

from core import bulb
from core.router import route

PROJECT, SECRET, KEY = "project-1", "secret-1", "0123456789abcdef"


class Tuya(BaseHTTPRequestHandler):
    """Checks the signature like the real one, and knows one bulb."""

    def do_GET(self):
        given, token = self.headers, self.headers.get("access_token", "")
        text = f"{PROJECT}{token}{given['t']}GET\n{hashlib.sha256(b'').hexdigest()}\n\n{self.path}"
        if hmac.new(SECRET.encode(), text.encode(), hashlib.sha256).hexdigest().upper() != given["sign"]:
            answer = {"success": False, "code": 1004, "msg": "sign invalid"}
        elif self.path.startswith("/v1.0/token"):
            answer = {"success": True, "result": {"access_token": "token-1"}}
        elif "associated-users" in self.path:
            answer = {"success": True, "result": {"devices": [{"id": "bulb-1", "name": "Desk light", "category": "dj", "local_key": ""}]}}
        else:
            answer = {"success": True, "result": {"id": "bulb-1", "local_key": KEY}}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    def log_message(self, *_):
        pass


class BulbKeyTest(unittest.TestCase):
    def setUp(self):
        server = HTTPServer(("127.0.0.1", 0), Tuya)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", CAUTA_DB=str(self.folder / "cauta.db")))
        self.enterContext(patch.object(bulb, "CLOUDS", {"Test": f"http://127.0.0.1:{server.server_port}"}))
        self.enterContext(patch.object(bulb, "at_home", lambda: ["192.168.0.9"]))

    def run_with(self, secret):
        out = io.StringIO()
        with patch("builtins.input", lambda _: PROJECT), patch("getpass.getpass", lambda _: secret), redirect_stdout(out):
            bulb.main()
        return out.getvalue()

    def test_the_key_is_saved_for_cauta_only_and_never_shown(self):
        shown = self.run_with(SECRET)
        file = self.folder / "bulbs.json"
        self.assertEqual(json.loads(file.read_text()), [{"name": "Desk light", "id": "bulb-1", "key": KEY, "kind": "dj", "address": "192.168.0.9"}])
        self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
        self.assertNotIn(KEY, shown)
        self.assertNotIn(SECRET, shown + file.read_text())

    def test_a_wrong_secret_saves_nothing(self):
        with self.assertRaises(SystemExit):
            self.run_with("wrong")
        self.assertFalse((self.folder / "bulbs.json").exists())


class PretendBulb(tinytuya.BulbDevice):
    """TinyTuya's own bulb, but the line to it is replaced by a table of its settings."""

    now: dict = {}
    made = broken = 0

    def __init__(self, *args, **details):
        super().__init__(*args, **details)
        type(self).made += 1
        self.fits = details["version"] == 3.4 and args[2] == KEY

    def status(self, nowait=False):
        return {"dps": dict(self.now)} if self.fits else {"Error": "Check device key or version", "Err": "914"}

    def cached_status(self, nowait=False, **_):
        return self.status()

    def set_status(self, on, switch=1, nowait=False):
        if type(self).broken:
            type(self).broken -= 1
            return {"Error": "Network Error: Unable to Connect", "Err": "901"}
        self.now[str(switch)] = on
        return self.status()

    def set_multiple_values(self, data, nowait=False):
        self.now.update({str(name): value for name, value in data.items()})
        return self.status()


class LightTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "bulbs.json"
        PretendBulb.now = {"20": True, "21": "white", "22": 1000, "23": 0, "24": "000003e803e8"}
        PretendBulb.made = 0
        self.there = ["192.168.0.9"]
        self.enterContext(patch.object(tinytuya, "BulbDevice", PretendBulb))
        self.enterContext(patch.object(bulb, "at_home", lambda: self.there))
        self.enterContext(patch.object(bulb, "answers", lambda address: address in self.there))
        self.light = bulb.Light(self.file)

    def know(self, key=KEY):
        bulb.save(self.file, [{"name": "Desk light", "id": "bulb-1", "key": key, "kind": "dj"}])

    async def test_on_off_brightness_and_colour(self):
        self.know()
        now = PretendBulb.now
        self.assertEqual(await self.light.change(), "The light is on.")
        self.assertEqual((await self.light.change(on=False), now["20"]), ("The light is off.", False))
        self.assertEqual((await self.light.change(on=True), now["20"]), ("The light is on.", True))
        self.assertEqual((await self.light.change(brightness=30), now["22"]), ("The light is at 30%.", 300))
        self.assertEqual(await self.light.change(by=25), "The light is at 55%.")
        self.assertEqual((await self.light.change(colour="blue"), now["21"]), ("The light is blue.", "colour"))
        self.assertEqual((await self.light.change(by=-25), now["21"]), ("The light is at 75%.", "colour"))  # it stays blue
        self.assertEqual((await self.light.change(colour="cold white"), now["21"], now["23"]), ("The light is cold white.", "white", 1000))
        await self.light.change(brightness=0)  # "dim to 0" stays on, very dark
        self.assertEqual((now["20"], now["22"]), (True, 10))
        self.assertEqual(json.loads(self.file.read_text())[0]["version"], 3.4)  # found once, then kept
        self.assertEqual(PretendBulb.made, 2)

    async def test_it_says_what_is_wrong(self):
        with self.assertRaisesRegex(bulb.BulbError, "key yet"):
            await self.light.change(on=True)
        self.know("another-key-0000")
        with self.assertRaisesRegex(bulb.BulbError, "not to its key"):
            await self.light.change(on=True)
        self.there = []
        with self.assertRaisesRegex(bulb.BulbError, "at the wall"):
            await self.light.change(on=True)
        self.know()
        self.there = ["192.168.0.20"]  # a new address and the right key: no restart needed
        self.assertEqual(await self.light.change(on=True), "The light is on.")
        with self.assertRaisesRegex(bulb.BulbError, "these colours"):
            await self.light.change(colour="plaid")

    async def test_how_it_shines_for_the_page(self):
        self.know()
        self.assertEqual(await self.light.look(), {"on": True, "brightness": 100, "colour": "warm white"})
        await self.light.change(brightness=40, colour="pink")
        self.assertEqual(await self.light.look(), {"on": True, "brightness": 40, "colour": "pink"})
        await self.light.change(on=False)
        self.assertIs((await self.light.look())["on"], False)

    async def test_it_does_not_claim_what_did_not_happen(self):
        self.know()
        with patch.object(PretendBulb, "set_status", lambda *_, **__: {"dps": {"20": False}}):
            with self.assertRaisesRegex(bulb.BulbError, "did not change"):
                await self.light.change(on=False)

    async def test_an_old_line_is_opened_again(self):
        self.know()
        await self.light.change(on=True)
        PretendBulb.broken = 1
        self.assertEqual((await self.light.change(on=False), PretendBulb.now["20"]), ("The light is off.", False))
        PretendBulb.broken = 2
        with self.assertRaisesRegex(bulb.BulbError, "did not do it"):
            await self.light.change(on=True)

    def test_which_words_are_for_the_light(self):
        for text, action in {
            "Hey Cauta, Turn off the light.": "off", "Turn on the light, please.": "on", "lights on": "on",
            "dim the light to thirty percent": "level 30", "make the light brighter": "by 25", "dim the light": "by -25",
            "Set the light to warm white": "colour warm white", "make the light blue": "colour blue",
        }.items():  # fmt: skip
            self.assertEqual((route(text).node, route(text).action), ("light", action), text)
        for text in ("turn on light mode", "what is the speed of light", "open lightroom", "make it blue"):
            self.assertNotEqual(route(text).node, "light", text)


if __name__ == "__main__":
    unittest.main()
