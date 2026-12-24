"""The lamps in the room: Philips WiZ bulbs, talked to directly at home, without a cloud.

A WiZ bulb hears small messages on port 38899. Newer ones obey only signed messages: the key for that is in the file the
WiZ app writes (Settings, Integrations, Local integrations). The owner gives that file to Cauta's Light page, and the key
stays on the Pi, in a file only Cauta can read. The older Tuya bulb (core/bulb.py) is one more lamp beside them, or the only one.
"""

import asyncio
import base64
import colorsys
import hashlib
import hmac
import json
import re
import socket
import time
from pathlib import Path
from typing import NamedTuple

from core.bulb import COLOURS, WHITES, BulbError, Light, save

PORT = 38899
EVERYBODY = "255.255.255.255"  # every device at home
WAITS = (0.3, 0.6, 1.0)  # a message can get lost, so it is sent again after these seconds
SEARCH_SECONDS = 2.1
SEARCH_AGAIN = 60  # a lamp that is off at the wall is not looked for at every step
OLD_AGAIN = 15  # seconds until the older bulb is asked again, after it did not answer
KELVIN = {"warm white": 2700, "white": 4000, "cold white": 6500}
COLDEST, WARMEST = 6500, 2200
NEEDS_KEY = "Your WiZ lamps obey only with your home's key. Open Light in Cauta and choose the file from the WiZ app."


class Scene(NamedTuple):
    number: int  # WiZ's own number: the bulb runs it by itself
    group: str
    moves: bool  # it has a speed; the flicker of a candle and the alarm have none (tried on the real lamps)
    looks: tuple[str, ...]  # colours for its picture on the pages


SCENES = {
    "fireplace": Scene(5, "Flames", True, ("#ff5a14", "#ff9a2e", "#c22d00")),
    "candlelight": Scene(29, "Flames", False, ("#ffb45c", "#ff8a2b", "#ffd08a")),
    "steampunk": Scene(32, "Flames", True, ("#d98a3d", "#8a4b1c", "#f2b872")),
    "cozy": Scene(6, "Calm", False, ("#ffc68a", "#ffa860")),
    "relax": Scene(16, "Calm", False, ("#ffd6a1", "#f2b37a")),
    "romance": Scene(2, "Calm", True, ("#ff5f8f", "#c94bd6", "#ff9ec0")),
    "sunset": Scene(3, "Calm", True, ("#ff7a3c", "#ff3f6e", "#ffc24d")),
    "ocean": Scene(1, "Calm", True, ("#0a5bd6", "#12c2d9", "#0b2f8f")),
    "forest": Scene(7, "Calm", True, ("#1f8f4a", "#8fd14f", "#0c5a35")),
    "deep dive": Scene(23, "Calm", True, ("#05308f", "#00a6c8", "#1a1070")),
    "pastel colours": Scene(8, "Calm", True, ("#ffc4dd", "#c5dcff", "#d3f7d0")),
    "golden white": Scene(30, "Calm", True, ("#ffdf9e", "#ffc65c")),
    "snowy sky": Scene(36, "Calm", True, ("#dbeaff", "#9fc3f5", "#ffffff")),
    "focus": Scene(15, "Day", False, ("#eef5ff", "#cfe2ff")),
    "daylight": Scene(12, "Day", False, ("#fff6e6", "#e6f0ff")),
    "tv time": Scene(18, "Day", False, ("#5b6fd6", "#2a2f66")),
    "true colours": Scene(17, "Day", False, ("#fff4e0", "#ffe3c2")),
    "plant growth": Scene(19, "Day", False, ("#d048ff", "#5a5dff")),
    "wake-up": Scene(9, "Day", False, ("#ffb070", "#fff1d6")),
    "bedtime": Scene(10, "Day", False, ("#ffb46b", "#5a2c14")),
    "night light": Scene(14, "Day", False, ("#a85a22", "#3a1c0a")),
    "party": Scene(4, "Party", True, ("#ff2d78", "#7a3cff", "#19d3ff", "#ffd60a")),
    "club": Scene(26, "Party", True, ("#ff1f4b", "#3a2bff", "#ff00d4")),
    "jungle": Scene(24, "Party", True, ("#14a44d", "#c8e01e", "#ff8a1f")),
    "mojito": Scene(25, "Party", True, ("#8bea5a", "#16c98d", "#f3ffb0")),
    "pulse": Scene(31, "Party", True, ("#ffe6c0", "#a87a4a")),
    "alarm": Scene(35, "Party", False, ("#ff2020", "#fff0f0")),
    "spring": Scene(20, "Seasons", True, ("#ff9ecb", "#9be870", "#fff08a")),
    "summer": Scene(21, "Seasons", True, ("#ffd23d", "#25c7f0", "#ff7a3c")),
    "autumn": Scene(22, "Seasons", True, ("#d9641e", "#a32c12", "#f0b030")),
    "halloween": Scene(28, "Seasons", True, ("#ff6a00", "#6a1fb8", "#1a0a24")),
    "christmas": Scene(27, "Seasons", True, ("#e02030", "#18a048", "#ffe0a0")),
    "diwali": Scene(33, "Seasons", True, ("#ffb300", "#ff3d71", "#8a2be2")),
}  # fmt: skip


# A screen shows half a step of green as a fifth of the light, a bulb as a half. And in these bulbs red is about twice and blue
# three times as strong as green, while their green is a little blue by itself. Told the numbers of a screen, Cauta's green
# came out teal and cyan came out blue. Measured with the room camera on 2026-12-24, its white balance and exposure held still.
BEND = 2.2
RED, BLUE, BLUE_IN_GREEN = 0.48, 0.33, 0.25


def rgb(look: str) -> dict:
    """The colour of a screen, as strong as it goes, in the bulb's numbers. How bright is said apart."""
    parts = bytes.fromhex(look.lstrip("#"))
    if not any(parts):
        raise BulbError("Black is no light. Switch it off instead.")
    red, green, blue = ((part / 255) ** BEND for part in parts)
    light = red * RED, green, max(0, blue - green * BLUE_IN_GREEN) * BLUE
    return {name: round(part / max(light) * 255) for name, part in zip("rgb", light)}


def on_screen(red: int, green: int, blue: int) -> str:
    """And back: how a screen shows the bulb's numbers."""
    light = red / RED, green, blue / BLUE + green * BLUE_IN_GREEN if blue else 0
    return "#" + "".join(f"{round((part / (max(light) or 1)) ** (1 / BEND) * 255):02x}" for part in light)


def dim(level: int, look: str = "", scene: str = "", speed: int = 0) -> dict:
    """One lamp's part in a look over all lamps: a colour, a white such as "2700K" or a scene."""
    if scene:
        return {"sceneId": SCENES[scene].number, "dimming": level} | ({"speed": speed} if speed else {})
    return ({"temp": int(look[:-1])} if look.endswith("K") else rgb(look)) | {"dimming": level}


OFF = {"state": False}
AS_SEEN = {"orange": "#ff8a00", "purple": "#a028ff"}  # the others are the names' own colours from core/bulb.py


class Look(NamedTuple):
    group: str
    up: dict  # shines up to the ceiling: the light of the whole room, it dazzles nobody
    behind: dict  # behind the desk, in a grey shade that swallows light: colour and depth
    desk: dict  # small and close to the desk: it falls on hands, paper and face, so it is mostly low and warm


# Cauta's own, made for a small room. By day bright and cool, in the last hours before bed
# dim and warm (Brown and others, PLOS Biology 2022: above 250 melanopic lux by day, below 10 in the last three hours).
# By a screen the light comes from the ceiling and from behind, and the lamp beside the screen stays low (av.se, office lighting).
TOGETHER = {
    "deep work": Look("Your desk", dim(100, "5000K"), dim(60, "4000K"), dim(70, "4500K")),
    "evening work": Look("Your desk", dim(60, "2700K"), dim(45, "2200K"), dim(45, "3000K")),
    "reading": Look("Your desk", dim(60, "3000K"), dim(40, "2700K"), dim(100, "4000K")),
    "video call": Look("Your desk", dim(90, "4000K"), dim(60, "#ff8a1f"), dim(35, "4000K")),
    "gaming": Look("Your desk", dim(35, "#3a1cff"), dim(100, "#ff1478"), dim(12, "#00b4ff")),
    "film night": Look("Your evening", dim(12, "#2a1cff"), dim(18, "2200K"), OFF),
    "campfire": Look("Your evening", dim(30, scene="fireplace", speed=60), dim(100, scene="fireplace", speed=120), dim(45, scene="candlelight")),
    "wind down": Look("Your evening", dim(18, "2200K"), dim(35, "2200K"), dim(8, "2200K")),
    "nearly asleep": Look("Your evening", OFF, dim(18, "#ff7a1e"), OFF),
    "christmas eve": Look("Your evening", dim(30, "2200K"), dim(100, scene="christmas", speed=50), dim(55, scene="candlelight")),
    "diwali night": Look("Your evening", dim(45, "#ffb400"), dim(100, scene="diwali", speed=60), dim(55, scene="candlelight")),
    "cauta": Look("Your colours", dim(80, "#14ff78"), dim(100, "#14ffaa"), dim(35, "#78ff14")),
    "northern lights": Look("Your colours", dim(70, "#00ff5a"), dim(100, "#7a28ff"), dim(12, "#00dcff")),
    "golden hour": Look("Your colours", dim(65, "#ffa03c"), dim(100, "#ff8264"), dim(30, "2200K")),
    "neon city": Look("Your colours", dim(65, "#ff1493"), dim(100, "#00d2ff"), dim(18, "#8a2bff")),
    "under water": Look("Your colours", dim(75, scene="ocean", speed=40), dim(100, "#00ffb4"), dim(12, "#0078ff")),
    "sunset sky": Look("Your colours", dim(75, scene="sunset", speed=30), dim(100, "#ff6414"), dim(25, "2200K")),
    "deep forest": Look("Your colours", dim(60, "#28dc3c"), dim(100, "#8cff28"), dim(22, "2700K")),
    "rose garden": Look("Your colours", dim(50, "#ff78a0"), dim(100, "#c83cff"), dim(22, "2200K")),
    "house party": Look("Your colours", dim(100, scene="party", speed=120), dim(100, scene="club", speed=140), dim(35, scene="party", speed=80)),
}  # fmt: skip
OTHER_WORDS = {
    "fire": "fireplace", "flame": "fireplace", "flames": "fireplace", "flame effect": "fireplace", "fire place": "fireplace", "camp fire": "campfire", "candle": "candlelight",
    "candles": "candlelight", "candle light": "candlelight", "cosy": "cozy", "relaxing": "relax", "romantic": "romance", "aurora": "northern lights", "movie": "film night",
    "movie night": "film night", "cinema": "film night", "film": "film night", "tv": "tv time", "sleep": "bedtime", "work": "deep work", "working": "deep work", "study": "deep work", "call": "video call", "meeting": "video call", "game": "gaming", "chill": "wind down", "northern light": "northern lights", "forest night": "deep forest", "bed time": "bedtime", "sunrise": "wake-up", "wake up": "wake-up",
    "nightlight": "night light", "fall": "autumn", "pastel": "pastel colours", "pastel colors": "pastel colours", "true colors": "true colours", "plants": "plant growth",
    "neon": "neon city", "disco": "party", "xmas": "christmas", "underwater": "deep dive", "sea": "ocean", "snow": "snowy sky",
}  # fmt: skip


def scene_named(words: str) -> str:
    words = " ".join(words.lower().split())
    words = OTHER_WORDS.get(words, words)
    if words not in SCENES and words not in TOGETHER:
        raise BulbError(f"I know these scenes: {', '.join([*TOGETHER, *SCENES])}.")
    return words


def catalogue() -> list[dict]:
    """Every scene, for the pages."""
    own = [{"name": name, "group": look.group, "together": True, "moves": any("speed" in part for part in look[1:]), "looks": [shine(part)["look"] if part is not OFF else "#1c1a18" for part in look[1:]]} for name, look in TOGETHER.items()]
    return own + [{"name": name, "group": scene.group, "moves": scene.moves, "looks": scene.looks} for name, scene in SCENES.items()]


# ---- Colours ----


def paint(colour: str) -> dict:
    """A colour in the bulb's own words: from a name, "#ff8800" or "3000K"."""
    colour = colour.lower().strip()
    if colour in WHITES:
        return {"temp": KELVIN[colour]}
    if warmth := re.fullmatch(r"(\d{4,5}) ?k", colour):
        return {"temp": min(COLDEST, max(WARMEST, int(warmth[1])))}
    if colour in AS_SEEN:
        return rgb(AS_SEEN[colour])
    if colour in COLOURS:
        return rgb("#" + "".join(f"{round(part * 255):02x}" for part in colorsys.hsv_to_rgb(*COLOURS[colour], 1)))
    if re.fullmatch(r"#?[0-9a-f]{6}", colour):
        return rgb(colour)
    raise BulbError(f"I know these colours: {', '.join([*COLOURS, *WHITES])}, and any other as #ff8800 or 3000K.")


def shine(pilot: dict) -> dict:
    """What the bulb says about itself, in words for the pages."""
    number = pilot.get("sceneId", 0)
    scene = next((name for name, one in SCENES.items() if one.number == number), "")
    kelvin = pilot.get("temp")
    colour, look = "", "#ffd9a0"
    if scene:
        look = SCENES[scene].looks[0]
    elif kelvin:
        colour = min(KELVIN, key=lambda name: abs(KELVIN[name] - kelvin))
        look = "#ffb866" if kelvin < 2450 else {"warm white": "#ffd9a0", "white": "#fff4e0", "cold white": "#e3efff"}[colour]
    elif any(pilot.get(part) for part in "rgb"):
        look = on_screen(*(pilot.get(part, 0) for part in "rgb"))
        hue, strong, _ = colorsys.rgb_to_hsv(*bytes.fromhex(look[1:]))
        colour = "white" if strong < 0.15 else min(COLOURS, key=lambda name: min(abs(COLOURS[name][0] - hue), 1 - abs(COLOURS[name][0] - hue)))
    return {"on": bool(pilot.get("state")), "brightness": pilot.get("dimming") or 100, "colour": colour, "look": look, "kelvin": kelvin, "scene": scene, "speed": pilot.get("speed") if scene else None}


def as_shade(wish: dict) -> tuple | float | None:
    """What a WiZ bulb is told, in the numbers of the older bulb."""
    if scene := next((one for one in SCENES.values() if one.number == wish.get("sceneId")), None):
        look = scene.looks[0]
    elif "temp" in wish:
        return min(100, max(0, (wish["temp"] - KELVIN["warm white"]) / (COLDEST - KELVIN["warm white"]) * 100))
    elif "r" in wish:
        look = on_screen(wish["r"], wish["g"], wish["b"])
    else:
        return None
    return colorsys.rgb_to_hsv(*(part / 255 for part in bytes.fromhex(look[1:])))[:2]


def as_pilot(now: dict) -> dict:
    """And back: how the older bulb shines, in the words of a WiZ bulb."""
    if "hue" in now:
        shade = rgb("#" + "".join(f"{round(part * 255):02x}" for part in colorsys.hsv_to_rgb(now["hue"], now["strong"], 1)))
    else:
        shade = {"temp": round(KELVIN["warm white"] + now["cold"] / 100 * (COLDEST - KELVIN["warm white"]))}
    return {"state": now["on"], "dimming": now["brightness"], "sceneId": 0, **shade}


# ---- The line to the bulbs ----


def packed(details: dict) -> bytes:
    return json.dumps(details, separators=(",", ":")).encode()


def signature(details: dict, key: str) -> str:
    return base64.b64encode(hmac.digest(bytes.fromhex(key), packed(details), hashlib.sha256)).decode()


def message(method: str, params: dict, key: str = "") -> bytes:
    if not key:
        return packed({"method": method, "params": params})
    params = params | {"sigTs": int(time.time())}  # the bulb refuses an old message, so nobody can play it again later
    return packed({"method": method, "env": "pro", "params": params, "hmac": signature(params, key)})


def genuine(answer: dict, key: str) -> bool:
    """Whether a bulb with this key said it. Older bulbs do not sign."""
    return "hmac" not in answer or hmac.compare_digest(str(answer["hmac"]), signature(answer.get("result") or answer.get("error") or {}, key))


class Ear(asyncio.DatagramProtocol):
    def __init__(self):
        self.heard = asyncio.Queue()

    def datagram_received(self, data: bytes, address: tuple) -> None:
        try:
            answer = json.loads(data)
        except ValueError:
            return
        if isinstance(answer, dict):
            self.heard.put_nowait((address[0], answer))

    def error_received(self, error: OSError) -> None:
        pass  # nobody there: the wait ends by itself


async def talk(address: str, method: str, params: dict, key: str = "") -> dict:
    """Ask one bulb. Only its own answer counts. TimeoutError if it stays silent."""
    line, ear = await asyncio.get_running_loop().create_datagram_endpoint(Ear, remote_addr=(address, PORT))
    try:
        for wait in WAITS:
            line.sendto(message(method, params, key))
            try:
                async with asyncio.timeout(wait):
                    while True:
                        _, answer = await ear.heard.get()
                        if answer.get("method") == method:
                            return answer
            except TimeoutError:
                continue
        raise TimeoutError
    finally:
        line.close()


def at_home() -> list[str]:
    """Every address the router can give."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
        try:
            line.connect(("192.0.2.1", 9))  # sends nothing: it only shows which address the Pi has at home
        except OSError:
            return []
        home = line.getsockname()[0].rsplit(".", 1)[0]
    return [f"{home}.{n}" for n in range(1, 255)]


async def call() -> dict[str, tuple[str, dict]]:
    """Every WiZ bulb that answers at home: its number, its address and its answer."""
    line, ear = await asyncio.get_running_loop().create_datagram_endpoint(Ear, local_addr=("0.0.0.0", 0), allow_broadcast=True)
    found, one_by_one = {}, at_home()
    try:
        for _ in range(3):
            for address in (EVERYBODY, *one_by_one):  # Wi-Fi loses many messages to everybody: only one of three lamps heard it once
                line.sendto(message("getPilot", {}), (address, PORT))
                await asyncio.sleep(0.001)
            try:
                async with asyncio.timeout(SEARCH_SECONDS / 3):
                    while True:
                        address, answer = await ear.heard.get()
                        if mac := (answer.get("result") or {}).get("mac"):
                            found[mac] = (address, answer)
            except TimeoutError:
                continue
    finally:
        line.close()
    return found


# ---- All of them together ----


class Lamps:
    def __init__(self, file: Path, old: Light):
        self.file, self.old = file, old
        known = json.loads(file.read_text()) if file.exists() else {}
        self.key: str = known.get("key", "")
        self.lamps: list[dict] = known.get("lamps", [])
        self.one_at_a_time, self.finding, self.searched = asyncio.Lock(), asyncio.Lock(), -1e9
        self.free = False  # they obeyed without a key
        self.together: tuple[str, dict] = ("", {})  # the last look over all lamps, and what each lamp was told
        self.old_lost, self.old_searched, self.old_search = -1e9, -1e9, None
        self._add_old()
        old.far = not self.lamps  # beside others it must not keep them waiting

    def _add_old(self) -> None:
        """The older bulb comes last: the first three have their parts in a look over all lamps."""
        if self.lamps and self.old.known and not any(one.get("old") for one in self.lamps):
            self.lamps.append({"mac": "older bulb", "address": "", "name": "Energizer", "old": True})
        self.lamps.sort(key=lambda one: bool(one.get("old")))

    @property
    def known(self) -> bool:
        return bool(self.lamps) or self.old.known

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(one["name"] for one in self.lamps)

    async def look(self, search: bool = False) -> dict:
        """How they shine now. The first fields sum all of them up."""
        if not self.lamps:
            return await self.old.look()
        answers = await asyncio.gather(*(self._ask(one, "getPilot", {}, search) for one in self.lamps), return_exceptions=True)
        each, locked, same, older = [], False, bool(self.together[0]), [one["name"] for one in self.lamps if one.get("old")]
        for one, answer in zip(self.lamps, answers):
            row = {"name": one["name"], "there": isinstance(answer, dict)}
            if isinstance(answer, dict):
                pilot = answer.get("result") or {}
                locked = locked or answer.get("env") == "pro" and not self.key and not self.free
                same = same and (one.get("old") or all(pilot.get(part) == value for part, value in self.together[1].get(one["mac"], {"state": None}).items() if part in ("state", "sceneId", "temp", "r", "g", "b")))
                row |= shine(pilot)
            elif not isinstance(answer, BulbError):
                raise answer
            each.append(row)
        here = [row for row in each if row["there"]]
        if not here:
            raise BulbError(silent(self.names))
        lit = [row for row in here if row["on"]]
        alike = [row for row in lit if row["name"] not in older] or lit or here  # it has no scenes, so it does not count beside the others
        first = alike[0]
        summary = {part: first[part] if len({row[part] for row in alike}) == 1 else None for part in ("colour", "scene", "kelvin", "speed")}
        if same:
            summary["scene"] = self.together[0]
        return {
            "on": bool(lit), "brightness": round(sum(row["brightness"] for row in lit or here) / len(lit or here)), "look": first["look"],
            **summary, "colour": summary["colour"] or "", "scene": summary["scene"] or "", "lamps": each, "locked": locked,
        }  # fmt: skip

    async def change(
        self, on: bool | None = None, brightness: float | None = None, by: int = 0, colour: str = "",
        scene: str = "", speed: float | None = None, pace: int = 0, lamp: str = "",
    ) -> str:  # fmt: skip
        """Change all lamps, or the one with this name. Returns what they do now, in one sentence."""
        if not self.lamps:
            if scene or lamp or speed is not None or pace:
                raise BulbError("That needs your WiZ lamps. Open Light in Cauta to add them.")
            return await self.old.change(on, brightness, by, colour)
        chosen, scene = self._chosen(lamp), scene and scene_named(scene)
        if not (scene or colour or by or pace) and on is None and brightness is None and speed is None:
            return self._told(await self.look(search=True), chosen)
        paint(colour) if colour else None  # a wrong word is said before any lamp changes
        async with self.one_at_a_time:
            levels = [brightness] * len(chosen)
            if len(chosen) > 1 and on is None and not (scene or colour):  # brighter, darker, faster: what is off stays off, and the mix stays
                chosen, levels = await self._lit(chosen, brightness)
            wishes = await asyncio.gather(*(self._wish(one, on, level, by, colour, scene, speed, pace) for one, level in zip(chosen, levels)), return_exceptions=True)
            done = await asyncio.gather(*(self._do(one, wish) for one, wish in zip(chosen, wishes)), return_exceptions=True)
        failed = [error for error in done if isinstance(error, BaseException)]
        if other := [error for error in failed if not isinstance(error, BulbError)]:
            raise other[0]
        if len(failed) < len(chosen):  # nobody wants to hear each time that the older bulb is off at the wall
            failed = [error for one, error in zip(chosen, done) if isinstance(error, BaseException) and not (one.get("old") and len(chosen) > 1)]
        else:
            raise failed[0] if len(failed) == 1 or NEEDS_KEY in str(failed[0]) else BulbError(silent([one["name"] for one in chosen]))
        if scene or colour:
            self.together = (scene, {one["mac"]: wish for one, wish in zip(chosen, wishes)}) if scene in TOGETHER and not lamp else ("", {})
        who = "The lights are" if len(chosen) > 1 else f"{chosen[0]['name']} is"
        level = min(100, max(1, round(brightness))) if brightness is not None else wishes[0].get("dimming") if by and isinstance(wishes[0], dict) else None
        what = "off" if on is False else scene and f"on {scene}" or colour.lower().strip() or level and f"at {level}%" or (speed is not None or pace) and ("faster" if pace > 0 else "slower" if pace else f"at speed {round(speed)}") or "on"  # fmt: skip
        return " ".join([f"{who} {what}.", *map(str, failed)])

    async def _lit(self, chosen: list[dict], brightness: float | None) -> tuple[list[dict], list[float | None]]:
        """The lamps that are on, or all if none is, and how bright each gets so that they shine as wished on average."""
        answers = await asyncio.gather(*(self._ask(one, "getPilot", {}) for one in chosen), return_exceptions=True)
        lit = [(one, answer["result"].get("dimming", 100)) for one, answer in zip(chosen, answers) if isinstance(answer, dict) and answer.get("result", {}).get("state")]
        if not lit:
            return chosen, [brightness] * len(chosen)
        usual = sum(level for _, level in lit) / len(lit)
        return [one for one, _ in lit], [brightness and (100 if brightness >= 100 else level * brightness / usual) for _, level in lit]

    def _chosen(self, name: str) -> list[dict]:
        name = re.sub(r"^(the|my) ", "", name.lower().strip())
        if name in ("", "all", "both", "all lamps", "all lights", "lights", "light"):
            return self.lamps
        for fits in (lambda own: own == name, lambda own: name in own or own in name, lambda own: words(own) & words(name)):  # "desk lamp" is also "Big desk bulb"
            if found := [one for one in self.lamps if fits(one["name"].lower())]:
                return found
        raise BulbError(f"There is no lamp called {name}. You have: {', '.join(self.names)}.")

    async def _wish(self, one: dict, on: bool | None, brightness: float | None, by: int, colour: str, scene: str, speed: float | None, pace: int) -> dict:
        """What this lamp is told."""
        if on is False:
            return {"state": False}
        wish = {"state": True}
        if scene in TOGETHER:
            wish |= TOGETHER[scene][1 + self.lamps.index(one) % 3]  # the lamps are kept in this order: up, behind, desk
            if not wish["state"]:
                return wish
            wish["dimming"] = max(1, round(wish["dimming"] * (100 if brightness is None else brightness) / 100))
        elif scene:
            wish |= {"sceneId": SCENES[scene].number}
        elif colour:
            wish |= paint(colour)
        now = (await self._ask(one, "getPilot", {})).get("result", {}) if by or pace or speed is not None and not scene else {}
        if by:
            brightness = now.get("dimming", 50) + by
        if brightness is not None and scene not in TOGETHER:
            wish["dimming"] = min(100, max(1, round(brightness)))
        if speed is not None or pace:
            if "sceneId" not in wish and now.get("sceneId"):
                wish["sceneId"] = now["sceneId"]
            if "sceneId" in wish:
                wish["speed"] = min(200, max(10, round(speed if speed is not None else now.get("speed", 100) + pace)))
        return wish

    async def _do(self, one: dict, wish: dict | BaseException) -> None:
        if isinstance(wish, BaseException):
            raise wish
        answer = await self._ask(one, "setPilot", wish)
        if not (error := answer.get("error")):
            self.free = self.free or not self.key
        elif error.get("code") in (-32602, -32605) and answer.get("env") == "pro" and not self.key:
            raise BulbError(NEEDS_KEY)
        elif error.get("code") == -32605:
            raise BulbError(f"{one['name']} does not accept the key. Make a new file in the WiZ app and choose it under Light.")
        else:
            raise BulbError(f"{one['name']} did not do it: {error.get('message', 'no reason')}.")

    async def _ask_old(self, one: dict, method: str, params: dict) -> dict:
        """The older bulb, asked in the words of the others. A scene becomes its first colour, held still."""
        if time.monotonic() - self.old_lost < OLD_AGAIN:
            raise BulbError(silent([one["name"]]))
        try:
            if method == "getPilot":
                return {"result": as_pilot(await self.old.shines())}
            now = {} if "dimming" in params and method == "setPilot" else await self.old.shines()
            level = params.get("dimming") or now["brightness"]
            if method == "pulse":
                await self.old.change(brightness=100 if level < 50 else 10)
                await asyncio.sleep(params["duration"] / 1000)
                await (self.old.change(brightness=level) if now["on"] else self.old.change(on=False))
            elif not params["state"]:
                await self.old.change(on=False)
            elif (shade := as_shade(params)) is not None:
                await self.old.change(brightness=level, shade=shade)
            else:
                await (self.old.change(brightness=level) if "dimming" in params else self.old.change(on=True))
        except BulbError as error:
            self.old_lost = time.monotonic()
            if self.old_lost - self.old_searched > SEARCH_AGAIN:  # the router may have given it another address. Nobody waits for that
                self.old_searched, self.old_search = self.old_lost, asyncio.create_task(self._find_old())
            raise BulbError(silent([one["name"]]) if "answer. Is it" in str(error) else str(error)) from None
        return {"result": {"success": True}}

    async def _find_old(self) -> None:
        try:
            await self.old.find()
            self.old_lost = -1e9
        except BulbError:
            pass

    async def _ask(self, one: dict, method: str, params: dict, search: bool = True) -> dict:
        if one.get("old"):
            return await self._ask_old(one, method, params)
        address = one["address"]
        try:
            return await talk(address, method, params, self.key)
        except (TimeoutError, OSError):  # the router may have given it another address
            if search:
                async with self.finding:
                    if one["address"] == address and time.monotonic() - self.searched > SEARCH_AGAIN:
                        self._keep(await call())
                if one["address"] != address:
                    try:
                        return await talk(one["address"], method, params, self.key)
                    except (TimeoutError, OSError):
                        pass
            raise BulbError(silent([one["name"]])) from None

    def _keep(self, found: dict) -> None:
        self.searched = time.monotonic()
        moved = False
        for one in self.lamps:
            address, answer = found.get(one["mac"], ("", {}))
            if address and address != one["address"] and (not self.key or genuine(answer, self.key)):
                one["address"], moved = address, True
        if moved:
            self._save()

    def _save(self) -> None:
        save(self.file, {"key": self.key, "lamps": self.lamps})

    async def learn(self, text: str = "") -> None:
        """Find the lamps. With the WiZ app's file, or only the key from it, they obey too."""
        keys = re.findall(r'udp_signing_key"?\s*[:=]\s*"?([0-9a-fA-F]{32})\b', text) or re.findall(r"^\s*([0-9a-fA-F]{32})\s*$", text)
        if text.strip() and not keys:
            raise BulbError("There is no key in it. In the WiZ app: Settings, Integrations, Local integrations. Export your home and choose that file.")
        found = await call()
        if not found:
            raise BulbError("No WiZ lamp answers. Are they switched on at the wall, and on the same Wi-Fi as the Pi?")
        if keys or self.key:  # with a key, a neighbour's lamps on the same Wi-Fi are left out
            key, mine = max(((key.lower(), {mac: one for mac, one in found.items() if genuine(one[1], key)}) for key in keys or [self.key]), key=lambda pair: len(pair[1]))
            if not mine:
                raise BulbError("This key is not for the lamps that answer here.")
            strange = found.keys() - mine.keys()
            self.key, found = key, mine
        else:
            strange = set()
        names, old = names_in(text), {one["mac"]: one for one in self.lamps}
        lamps = [one | {"address": found[mac][0]} if mac in found else one for mac, one in old.items() if mac not in strange]
        for mac in sorted(found.keys() - old.keys()):
            taken = {one["name"] for one in lamps}
            fresh = next(name for n in range(1, 99) if (name := f"Lamp {n}") not in taken)
            lamps.append({"mac": mac, "address": found[mac][0], "name": names.get(mac) if names.get(mac) not in (None, *taken) else fresh})
        self.lamps = lamps
        self._add_old()
        self.old.far = False
        self._save()

    def rename(self, name: str, new: str) -> None:
        new = " ".join(new.split())[:24]
        if not new or new.lower() in (other.lower() for other in self.names if other != name) or new.lower() in ("all", "both", "light", "lights", "lamp", "lamps"):
            raise BulbError("Give it a name of its own.")
        next(one for one in self._chosen(name))["name"] = new
        self._save()

    async def blink(self, name: str) -> None:
        """So that you see which one it is."""
        for one in self._chosen(name):
            answer = await self._ask(one, "pulse", {"delta": -80, "duration": 700})
            if answer.get("error"):
                raise BulbError(f"{one['name']} did not blink." if self.key else NEEDS_KEY)

    def _told(self, now: dict, chosen: list[dict]) -> str:
        """For a model: every lamp in words."""
        rows = [row for row in now["lamps"] if row["name"] in {one["name"] for one in chosen}]
        return " ".join(f"{row['name']}: " + ("does not answer." if not row["there"] else "off." if not row["on"] else f"on, {row['brightness']}%, {row['scene'] and 'scene ' + row['scene'] or row['colour'] or 'own colour'}.") for row in rows)


def words(name: str) -> set[str]:
    return set(name.split()) - {"lamp", "light", "bulb", "the", "side", "one"}


def silent(names) -> str:
    return f"{names[0]} does not answer. Is it switched on at the wall?" if len(names) == 1 else "The lamps do not answer. Are they switched on at the wall?"


def names_in(text: str) -> dict[str, str]:
    """The names the owner gave the lamps in the WiZ app, if the file has them."""
    names = {}

    def walk(part) -> None:
        if isinstance(part, dict):
            mac = next((re.sub(r"[^0-9a-f]", "", str(value).lower()) for name, value in part.items() if "mac" in name.lower() and isinstance(value, str)), "")
            if len(mac) == 12 and isinstance(part.get("name"), str) and part["name"].strip():
                names[mac] = part["name"].strip()[:24]
        for one in part.values() if isinstance(part, dict) else part if isinstance(part, list) else ():
            walk(one)

    try:
        walk(json.loads(text))
    except ValueError:
        pass
    return names
