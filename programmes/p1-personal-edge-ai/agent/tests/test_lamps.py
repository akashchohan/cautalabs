"""Several WiZ lamps: the signed messages, scenes, one lamp by name, and what happens when something is wrong."""

import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import tinytuya
from core import bulb, lamps
from core.bulb import BulbError, Light
from core.router import route
from tests.test_bulb import KEY as OLD_KEY
from tests.test_bulb import PretendBulb as PretendOldBulb

KEY = "00112233445566778899aabbccddeeff"
NAMES = ("Lamp 1", "Lamp 2", "Small lamp")


class PretendBulb(asyncio.DatagramProtocol):
    """Behaves like the real ones did on 2026-12-23 (firmware 1.39): anybody may ask, only signed messages change it."""

    def __init__(self, mac: str, key: str = KEY):
        self.mac, self.key, self.pilot, self.deaf, self.heard = mac, key, {"state": True, "sceneId": 0, "temp": 2200, "dimming": 100}, 0, []

    def connection_made(self, line):
        self.line = line

    def datagram_received(self, data, address):
        if self.deaf:
            self.deaf -= 1
            return
        self.line.sendto(lamps.packed(self.answer(json.loads(data))), address)

    def answer(self, asked: dict) -> dict:
        method, params = asked["method"], dict(asked["params"])
        self.heard.append(method)
        if method == "getPilot":
            return self.signed(method, "result", {"mac": self.mac, "rssi": -40, **self.pilot})
        if "sigTs" not in params:
            return self.signed(method, "error", {"code": -32602, "message": "Invalid params"})
        if asked.get("hmac") != lamps.signature(params, self.key) or abs(time.time() - params.pop("sigTs")) > 30:
            return self.signed(method, "error", {"code": -32605, "message": "Security error"})
        if method == "setPilot":
            if {"sceneId", "temp", "r"} & params.keys():
                self.pilot = {"dimming": self.pilot["dimming"], "sceneId": 0}
            self.pilot |= {"state": True} | params
        return self.signed(method, "result", {"success": True})

    def signed(self, method, part, body) -> dict:
        body = body | {"sigTs": int(time.time())}
        return {"method": method, "env": "pro", part: body, "hmac": lamps.signature(body, self.key)}


class LampsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "lamps.json"
        self.home = {f"192.168.0.{n}": PretendBulb(f"a0000000000{n}") for n in (1, 2, 3)}
        self.lamps = lamps.Lamps(self.file, Light(self.file.with_name("bulbs.json")))

        async def talk(address, method, params, key=""):
            if address not in self.home:
                raise TimeoutError
            return self.home[address].answer(json.loads(lamps.message(method, params, key)))

        async def call():
            self.calls += 1
            return {bulb.mac: (address, bulb.answer({"method": "getPilot", "params": {}})) for address, bulb in self.home.items()}

        self.calls = 0
        self.enterContext(patch.object(lamps, "talk", talk))
        self.enterContext(patch.object(lamps, "call", call))

    async def ready(self):
        await self.lamps.learn(json.dumps({"home": {"udp_signing_key": KEY}, "devices": [{"mac": "A0:00:00:00:00:03", "name": "Small lamp"}]}))
        return [self.home[f"192.168.0.{n}"] for n in (1, 2, 3)]

    async def test_all_of_them(self):
        one, two, small = await self.ready()
        self.assertEqual(self.lamps.names, NAMES)
        self.assertEqual(await self.lamps.change(on=False), "The lights are off.")
        self.assertEqual([bulb.pilot["state"] for bulb in (one, two, small)], [False] * 3)
        self.assertEqual(await self.lamps.change(colour="blue", brightness=30), "The lights are blue.")
        self.assertEqual((small.pilot["b"], small.pilot["dimming"], small.pilot["state"]), (255, 30, True))
        self.assertEqual(await self.lamps.change(by=25), "The lights are at 55%.")
        self.assertEqual((one.pilot["b"], one.pilot["dimming"]), (255, 55))  # it stays blue
        now = await self.lamps.look()
        self.assertEqual((now["on"], now["brightness"], now["colour"], now["scene"], now["locked"]), (True, 55, "blue", "", False))
        await self.lamps.change(colour="3000K")
        self.assertEqual(one.pilot["temp"], 3000)

    async def test_the_older_bulb_is_one_more_lamp(self):
        places = ["192.168.0.9"]
        PretendOldBulb.now = {"20": True, "21": "white", "22": 1000, "23": 0, "24": "000003e803e8"}
        self.enterContext(patch.object(tinytuya, "BulbDevice", PretendOldBulb))
        self.enterContext(patch.object(bulb, "answers", lambda address: address in places))
        self.enterContext(patch.object(bulb, "at_home", lambda: places))
        bulb.save(self.file.with_name("bulbs.json"), [{"name": "x", "id": "bulb-1", "key": OLD_KEY, "kind": "dj", "address": "192.168.0.9"}])
        one, *_ = await self.ready()
        now = PretendOldBulb.now
        self.assertEqual(self.lamps.names, (*NAMES, "Energizer"))
        self.assertEqual(await self.lamps.change(colour="blue", brightness=40, lamp="energizer"), "Energizer is blue.")
        self.assertEqual((now["21"], one.pilot["temp"]), ("colour", 2200))  # only this one
        row = (await self.lamps.look())["lamps"][3]
        self.assertEqual((row["colour"], row["brightness"], row["on"], row["there"]), ("blue", 40, True, True))
        await self.lamps.change(colour="cold white", lamp="energizer")
        self.assertEqual((now["21"], now["22"], now["23"]), ("white", 400, 1000))  # as bright as before
        await self.lamps.change(on=False)
        self.assertEqual((now["20"], one.pilot["state"]), (False, False))
        await self.lamps.change(scene="fireplace")
        self.assertEqual((now["20"], now["21"], (await self.lamps.look())["scene"]), (True, "colour", "fireplace"))
        await self.lamps.change(scene="campfire")
        self.assertEqual((await self.lamps.look())["scene"], "campfire")
        await self.lamps.blink("energizer")
        self.lamps.rename("Energizer", "Corner")
        self.assertEqual(lamps.Lamps(self.file, Light(self.file.with_name("bulbs.json"))).names, (*NAMES, "Corner"))

        places.clear()  # off at the wall: the others go on, and nobody hears about it each time
        self.lamps.old.bulb = None
        self.assertEqual(await self.lamps.change(on=True), "The lights are on.")
        self.assertFalse((await self.lamps.look())["lamps"][3]["there"])
        with self.assertRaisesRegex(BulbError, "Corner does not answer"):
            await self.lamps.change(on=True, lamp="corner")
        places.append("192.168.0.20")  # back, at another address
        self.lamps.old_lost = self.lamps.old_searched = -1e9
        with self.assertRaises(BulbError):
            await self.lamps.change(on=True, lamp="corner")
        await self.lamps.old_search
        self.assertEqual(await self.lamps.change(on=True, lamp="corner"), "Corner is on.")

    async def test_one_by_name(self):
        one, _, small = await self.ready()
        self.assertEqual(await self.lamps.change(colour="#804000", lamp="the small lamp"), "Small lamp is #804000.")
        self.assertEqual((small.pilot["r"], small.pilot["g"], one.pilot["temp"]), (255, 116, 2200))  # in the bulb's own numbers
        self.assertEqual((await self.lamps.look())["lamps"][2]["look"], "#ff8000")  # and back
        self.assertEqual((await self.lamps.look())["colour"], "")  # not the same everywhere
        with self.assertRaisesRegex(BulbError, "You have: Lamp 1, Lamp 2, Small lamp"):
            await self.lamps.change(on=True, lamp="kitchen")
        self.lamps.rename("Lamp 2", "Big desk bulb")
        self.assertEqual(await self.lamps.change(brightness=40, lamp="desk lamp"), "Big desk bulb is at 40%.")
        self.lamps.rename("big desk", "Lamp 2")
        await self.lamps.change(brightness=100)
        self.lamps.rename("Lamp 1", "Window")
        await self.lamps.change(on=False, lamp="window")
        self.assertFalse(one.pilot["state"])
        self.assertIn("Window: off. Lamp 2: on, 100%, warm white. Small lamp: on, 100%, orange.", await self.lamps.change())
        for wrong in ("", "  ", "lamp 2", "all"):
            with self.assertRaises(BulbError):
                self.lamps.rename("Window", wrong)
        await self.lamps.blink("Window")
        self.assertEqual(one.heard[-1], "pulse")

    async def test_scenes_and_their_speed(self):
        one, two, small = await self.ready()
        self.assertEqual(await self.lamps.change(scene="flame"), "The lights are on fireplace.")
        self.assertEqual(one.pilot["sceneId"], 5)
        await self.lamps.change(speed=60)
        self.assertEqual((one.pilot["sceneId"], one.pilot["speed"]), (5, 60))
        self.assertEqual(await self.lamps.change(pace=40), "The lights are faster.")
        self.assertEqual(two.pilot["speed"], 100)
        self.assertEqual(await self.lamps.change(scene="campfire", brightness=50), "The lights are on campfire.")
        self.assertEqual([(bulb.pilot["sceneId"], bulb.pilot["dimming"]) for bulb in (one, two, small)], [(5, 15), (5, 50), (29, 22)])
        self.assertEqual((await self.lamps.look())["scene"], "campfire")
        small.pilot = {"state": True, "sceneId": 0, "temp": 2700, "dimming": 10}  # changed in the WiZ app
        self.assertEqual((await self.lamps.look())["scene"], "")
        await self.lamps.change(scene="film night")
        self.assertEqual(([bulb.pilot["state"] for bulb in (one, two, small)], (await self.lamps.look())["scene"]), ([True, True, False], "film night"))
        await self.lamps.change(brightness=30)  # twice as bright: the mix stays, and the lamp by the screen stays off
        self.assertEqual([(bulb.pilot["state"], bulb.pilot["dimming"]) for bulb in (one, two)], [(True, 24), (True, 36)])
        self.assertEqual((small.pilot["state"], (await self.lamps.look())["scene"]), (False, "film night"))
        await self.lamps.change(scene="campfire")
        await self.lamps.change(speed=150)
        self.assertEqual((await self.lamps.look())["scene"], "campfire")
        await self.lamps.change(scene="cauta")
        self.assertTrue(all(bulb.pilot["g"] == 255 and bulb.pilot["b"] < 25 and bulb.pilot["r"] < 35 for bulb in (one, two, small)))  # green, not mint
        with self.assertRaisesRegex(BulbError, "these scenes"):
            await self.lamps.change(scene="volcano")

    async def test_every_scene_can_be_chosen_and_shown(self):
        await self.ready()
        for scene in lamps.catalogue():
            await self.lamps.change(scene=scene["name"])
            self.assertEqual((await self.lamps.look())["scene"], scene["name"])
            self.assertTrue(all(len(look) == 7 for look in scene["looks"]), scene)
        self.assertTrue(set(lamps.OTHER_WORDS.values()) <= {*lamps.SCENES, *lamps.TOGETHER})

    async def test_without_the_key_and_with_a_wrong_one(self):
        await self.lamps.learn()
        self.assertEqual((self.lamps.names, (await self.lamps.look())["locked"]), (("Lamp 1", "Lamp 2", "Lamp 3"), True))
        with self.assertRaisesRegex(BulbError, "home's key"):
            await self.lamps.change(on=False)
        with self.assertRaisesRegex(BulbError, "not for the lamps"):
            await self.lamps.learn("ff" * 16)
        with self.assertRaisesRegex(BulbError, "no key in it"):
            await self.lamps.learn('{"home": 1}')
        await self.lamps.learn(f"  {KEY.upper()} \n")
        self.assertFalse((await self.lamps.look())["locked"])
        self.assertEqual(await self.lamps.change(on=False), "The lights are off.")
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        again = lamps.Lamps(self.file, self.lamps.old)
        self.assertEqual((again.names, again.key), (self.lamps.names, KEY))

    async def test_a_neighbours_lamp_is_left_alone(self):
        self.home["192.168.0.9"] = PretendBulb("b00000000009", key="ab" * 16)
        await self.lamps.learn()
        self.assertEqual(len(self.lamps.names), 4)  # without the key nobody can tell
        await self.ready()
        self.assertNotIn("b00000000009", [one["mac"] for one in self.lamps.lamps])

    async def test_a_lamp_that_is_off_at_the_wall_or_has_moved(self):
        _, two, small = await self.ready()
        self.home["192.168.0.44"] = self.home.pop("192.168.0.2")
        self.assertEqual(await self.lamps.change(on=False, lamp="lamp 2"), "Lamp 2 is off.")
        self.assertFalse(two.pilot["state"])
        self.lamps.searched, before = -1e9, self.calls
        del self.home["192.168.0.1"]
        self.assertEqual(await self.lamps.change(colour="red"), "The lights are red. Lamp 1 does not answer. Is it switched on at the wall?")
        self.assertEqual(await self.lamps.change(brightness=50), "The lights are at 50%.")
        await self.lamps.change(colour="green")
        self.assertEqual(self.calls - before, 1)  # not looked for again at every step
        self.assertEqual([row["there"] for row in (await self.lamps.look())["lamps"]], [False, True, True])
        self.home.clear()
        with self.assertRaisesRegex(BulbError, "The lamps do not answer"):
            await self.lamps.change(on=True)
        with self.assertRaisesRegex(BulbError, "do not answer"):
            await self.lamps.look()

    async def test_without_wiz_the_old_bulb_is_the_light(self):
        self.assertFalse(self.lamps.known)
        with self.assertRaisesRegex(BulbError, "key yet"):
            await self.lamps.look()
        with self.assertRaisesRegex(BulbError, "WiZ lamps"):
            await self.lamps.change(scene="party")


class LineTest(unittest.IsolatedAsyncioTestCase):
    async def test_over_a_real_line(self):
        bulb = PretendBulb("a00000000001")
        line, _ = await asyncio.get_running_loop().create_datagram_endpoint(lambda: bulb, local_addr=("127.0.0.1", 0))
        self.addCleanup(line.close)
        with patch.object(lamps, "PORT", line.get_extra_info("sockname")[1]), patch.object(lamps, "EVERYBODY", "127.0.0.1"), patch.object(lamps, "at_home", lambda: []), patch.object(lamps, "WAITS", (0.05, 0.05, 0.5)), patch.object(lamps, "SEARCH_SECONDS", 0.3):
            self.assertEqual([*await lamps.call()], ["a00000000001"])
            bulb.deaf = 2  # two messages get lost
            self.assertEqual((await lamps.talk("127.0.0.1", "setPilot", {"state": False}, KEY))["result"]["success"], True)
            self.assertFalse(bulb.pilot["state"])
            bulb.deaf = 9
            with self.assertRaises(TimeoutError):
                await lamps.talk("127.0.0.1", "getPilot", {})

    def test_the_signature_is_the_one_wiz_expects(self):
        # The known answer from the tests of pywizlight 0.6.7
        self.assertEqual(lamps.signature({"state": True, "sigTs": 1790441723}, KEY), "vARMv4JpVsxYabcBovABd25ISBzYT8+71v0CUtpU1sg=")


class WordsTest(unittest.TestCase):
    def test_which_words_are_for_the_lamps(self):
        for text, action in {
            "Turn off all the lights": "off", "turn on both lamps": "on", "turn off the small lamp": "off @small", "lamp two to 30 percent": "level 30 @lamp 2",
            "make lamp 1 blue": "colour blue @lamp 1", "dim the small lamp": "by -25 @small", "fireplace effect": "scene fireplace",
            "Set the lights to sunset.": "scene sunset", "put the flame effect on the small lamp": "scene fireplace @small", "start the party scene": "scene party", "set the lights to deep work": "scene deep work", "film night scene": "scene film night",
            "turn on the christmas lights": "scene christmas", "make the flames slower": "pace -40", "lights to northern lights": "scene northern lights",
            "turn on the candle": "on @candle", "candle light off": "off @candle", "candle effect": "scene candlelight", "put the candle on fireplace": "scene fireplace @candle",
            "candlelight effect on the candle": "scene candlelight @candle", "make the big desk lamp red": "colour red @big desk",
        }.items():  # fmt: skip
            said = route(text, (*NAMES, "Candle", "Big desk bulb"))
            self.assertEqual((said.node, said.action), ("light", action), text)
        for text in ("tell me about the ocean", "show me christmas lights in London", "play party music", "focus", "make it slower", "what is a campfire", "speak faster", "autumn colours"):
            self.assertNotEqual(route(text, NAMES).node, "light", text)


if __name__ == "__main__":
    unittest.main()
