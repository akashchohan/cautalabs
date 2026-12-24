"""The light bulb. It was added in the Smart Life app, and is made with Tuya.

Its key is needed once, to talk to it directly at home. Get it by typing the two codes of your Tuya project yourself:
    .venv/bin/python -m core.bulb
The two codes are used for this one question and are not kept. The bulb's key stays on the Pi, in a file only Cauta can read.
"""

import asyncio
import getpass
import hashlib
import hmac
import json
import os
import socket
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CLOUDS = {"Central Europe": "https://openapi.tuyaeu.com", "Western Europe": "https://openapi-weaz.tuyaeu.com"}
PORT = 6668  # a Tuya device listens here at home
VERSIONS = (3.5, 3.4, 3.3, 3.1)  # how it may speak, newest first
LOOKS = 6  # how often to look whether it really changed
# Colour as (hue, how strong), both 0 to 1; white as how cold it is, 0 to 100
COLOURS = {"red": (0, 1), "orange": (0.07, 1), "yellow": (0.14, 1), "green": (0.33, 1), "turquoise": (0.47, 1), "cyan": (0.5, 1),
           "blue": (0.65, 1), "purple": (0.76, 1), "pink": (0.91, 0.65)}  # fmt: skip
WHITES = {"warm white": 0, "white": 50, "cold white": 100}
HELP = {
    1004: "The Access Secret does not fit the Access ID. Copy both again.",
    1005: "Tuya does not know this Access ID in this data center.",
    2009: "Tuya does not know this Access ID. Copy it again from the project's Overview.",
    1106: "The project may not do this yet. Open Service API in your project, and add IoT Core and Authorization.",
    28841002: "The free IoT Core trial has ended. Extend it in your project, under Service API.",
    28841107: "This data center is not switched on in your project. That matters only if your Smart Life account is there.",
    28841105: "The project may not do this yet. Open Service API in your project, and add IoT Core and Authorization.",
}


class TuyaError(Exception):
    pass


class BulbError(Exception):
    """The light did not do it. The message is for the owner."""


class LineError(Exception):
    """The line to the light broke."""


def fine(answer: dict | None) -> dict:
    if answer and "Error" in answer:
        raise LineError(answer["Error"])
    return answer or {}


class Light:
    """The bulb, talked to directly at home. Its key is read from the file each time it changes, so no restart is needed."""

    def __init__(self, file: Path):
        self.file, self.read_at, self.bulb, self.one_at_a_time = file, 0.0, None, asyncio.Lock()
        self.now: dict = {}  # what it said when it was last asked
        self.far = True  # look through the whole home if it is not where it was

    @property
    def known(self) -> bool:
        return self.file.exists()

    async def look(self) -> dict:
        """How it shines now, for the page: on, brightness in percent, and the nearest colour with a name."""
        now = await self.shines()
        if "hue" in now:
            hue = now["hue"]
            colour = min(COLOURS, key=lambda name: min(abs(COLOURS[name][0] - hue), 1 - abs(COLOURS[name][0] - hue)))
        else:
            colour = min(WHITES, key=lambda name: abs(WHITES[name] - now["cold"]))
        return {"on": now["on"], "brightness": now["brightness"], "colour": colour}

    async def find(self) -> None:
        """It may have another address now. This takes about 10 seconds."""
        self.far = True
        try:
            await self.change()
        finally:
            self.far = False

    async def shines(self) -> dict:
        """The same in numbers: hue and strong for a colour, both 0 to 1, or cold for a white, 0 to 100."""
        await self.change()
        now, bulb = self.now, self.bulb
        if now.get("mode") == "colour":
            hue, strong, bright = bulb.colour_hsv(now)
            shade = {"hue": hue, "strong": strong}
        else:
            bright, shade = bulb.get_brightness_percentage(now) / 100, {"cold": bulb.get_colourtemp_percentage(now)}
        return {"on": bool(now.get("is_on")), "brightness": max(1, round(bright * 100)), **shade}

    async def change(self, on: bool | None = None, brightness: float | None = None, by: int = 0, colour: str = "", shade: tuple | float | None = None) -> str:
        """Returns what the light does now, in one sentence. shade: any colour or white, in the numbers of COLOURS and WHITES."""
        async with self.one_at_a_time:
            for last in (False, True):
                known = self.bulb is not None
                try:
                    return await asyncio.to_thread(self._change, on, brightness, by, colour.lower().strip(), shade)
                except LineError as error:  # the open line may be an old one, so try once more with a new one
                    if self.bulb:
                        self.bulb.close()
                    self.bulb = None
                    if last or not known:
                        raise BulbError(f"The light did not do it: {error}") from error

    def _connect(self):
        try:
            changed = self.file.stat().st_mtime
        except FileNotFoundError:
            raise BulbError("I don't have the light's key yet. Run core.bulb on the Pi once and type your two Tuya codes.") from None
        if self.bulb and changed == self.read_at:
            return self.bulb
        import tinytuya  # only here: it takes a moment to load

        known = json.loads(self.file.read_text())
        mine = next((one for one in known if one["kind"] in ("dj", "dd", "xdd", "")), known[0])
        places = [mine["address"]] if answers(mine.get("address", "")) else at_home() if self.far else []  # the router may have given it another one
        for address in places:
            for version in sorted(VERSIONS, key=lambda v: v != mine.get("version")):
                bulb = tinytuya.BulbDevice(mine["id"], address, mine["key"], version=version, connection_timeout=3, connection_retry_limit=1, persist=True)  # a new line each time costs a second
                if "dps" in (bulb.status() or {}):
                    if (mine.get("address"), mine.get("version")) != (address, version):
                        mine.update(address=address, version=version)
                        save(self.file, known)
                    self.bulb, self.read_at = bulb, self.file.stat().st_mtime
                    return bulb
        if places:
            raise BulbError("The light answers, but not to its key. If you added it to Smart Life again, get the new key.")
        raise BulbError("The light does not answer. Is it switched on at the wall?")

    def _change(self, on: bool | None, brightness: float | None, by: int, colour: str, shade: tuple | float | None) -> str:
        if colour and colour not in COLOURS and colour not in WHITES:
            raise BulbError(f"I know these colours: {', '.join([*COLOURS, *WHITES])}.")
        bulb = self._connect()
        try:
            if colour:
                shade = COLOURS.get(colour, WHITES.get(colour))
            return self._do(bulb, on, brightness, by, colour or "in its new colour", shade)
        except (RuntimeError, OSError) as error:  # TinyTuya's way to say it
            raise LineError(str(error)) from error

    def _do(self, bulb, on: bool | None, brightness: float | None, by: int, colour: str, shade: tuple | float | None) -> str:
        now = {}
        if by or shade is None and on is None:  # it may have been changed with the phone meanwhile
            fine(bulb.status())
            now = self.now = fine(bulb.state())
        if by:
            coloured = now.get("mode") == "colour"
            brightness = (bulb.colour_hsv(now)[2] * 100 if coloured else bulb.get_brightness_percentage(now)) + by
        if brightness is not None:
            brightness = min(100, max(1, round(brightness)))
        answer = None  # what the light said
        if on is False:
            answer, done = bulb.turn_off(), "The light is off."
        elif isinstance(shade, tuple):
            hue, strong = shade
            answer, done = bulb.set_hsv(hue, strong, (brightness or 100) / 100), f"The light is {colour}."
        elif shade is not None:
            answer, done = bulb.set_white_percentage(brightness or 100, shade), f"The light is {colour}."
        elif brightness is not None:
            answer, done = bulb.set_brightness_percentage(brightness), f"The light is at {brightness}%."
        elif on:
            answer, done = bulb.turn_on(), "The light is on."
        else:
            done = f"The light is {'on' if now.get('is_on') else 'off'}."
        fine(answer)
        if answer is not None:
            self._check(bulb, on is not False, None if on is False else shade)
        return done

    def _check(self, bulb, on: bool, shade: tuple | float | None) -> None:
        """Say "off" only when it is off: on an open line an answer can belong to an earlier question. From white to a
        colour it also says the old one for a moment, and the page would jump back to it."""
        for _ in range(LOOKS):
            switched = fine(bulb.status()).get("dps", {}).get(str(bulb.dpset["switch"])) is on
            if switched and (shade is None or self._shows(bulb, shade)):
                return
            time.sleep(0.05)
        if switched:
            return  # it obeyed, and the colour comes a little later
        raise LineError("it did not change")

    def _shows(self, bulb, shade: tuple | float) -> bool:
        now = fine(bulb.state())
        if not isinstance(shade, tuple):
            return now.get("mode") == "white" and abs(bulb.get_colourtemp_percentage(now) - shade) < 3
        apart = abs(bulb.colour_hsv(now)[0] - shade[0]) if now.get("mode") == "colour" else 1
        return min(apart, 1 - apart) < 0.02 and now.get("mode") == "colour"


def ask_tuya(cloud: str, project: str, secret: str, path: str, token: str = "") -> dict | list:
    now, nothing = str(int(time.time() * 1000)), hashlib.sha256(b"").hexdigest()
    signed = hmac.new(secret.encode(), f"{project}{token}{now}GET\n{nothing}\n\n{path}".encode(), hashlib.sha256)
    headers = {"client_id": project, "sign": signed.hexdigest().upper(), "t": now, "sign_method": "HMAC-SHA256"}
    if token:
        headers["access_token"] = token
    with urllib.request.urlopen(urllib.request.Request(cloud + path, headers=headers), timeout=15) as reply:
        answer = json.load(reply)
    if not answer.get("success"):
        code = answer.get("code")
        raise TuyaError(HELP.get(code) or f"Tuya says: {answer.get('msg')} ({code})")
    return answer["result"]


def devices(cloud: str, project: str, secret: str) -> list[dict]:
    """Everything in the Smart Life account that is linked to the project, with the keys."""
    token = ask_tuya(cloud, project, secret, "/v1.0/token?grant_type=1")["access_token"]
    found = ask_tuya(cloud, project, secret, "/v1.0/iot-01/associated-users/devices?size=50", token).get("devices", [])
    for device in found:
        if not device.get("local_key"):
            device["local_key"] = ask_tuya(cloud, project, secret, f"/v1.0/devices/{device['id']}", token).get("local_key", "")
    return found


def answers(address: str) -> bool:
    if not address:
        return False
    try:
        socket.create_connection((address, PORT), 1.5).close()
        return True
    except OSError:
        return False


def at_home() -> list[str]:
    """The addresses at home where a Tuya device answers."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
        line.connect(("192.0.2.1", 9))  # sends nothing: it only shows which address the Pi has at home
        home = line.getsockname()[0].rsplit(".", 1)[0]
    every = [f"{home}.{n}" for n in range(1, 255)]
    with ThreadPoolExecutor(40) as many:
        return [address for address, yes in zip(every, many.map(answers, every)) if yes]


def save(file: Path, bulbs: list[dict]) -> None:
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fresh = file.with_suffix(".new")
    fresh.unlink(missing_ok=True)
    with open(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(bulbs, out)
    fresh.replace(file)


def main() -> None:
    from core.settings import database_file

    project = input("Access ID of your Tuya project: ").strip()
    secret = getpass.getpass("Access Secret (nothing shows while you type or paste): ").strip()
    if not project or not secret:
        raise SystemExit("Both are needed. Nothing was saved.")
    found = []
    for name, cloud in CLOUDS.items():
        try:
            found = devices(cloud, project, secret)
            print(f"{name}: signed in, {len(found)} device(s) linked.")
        except (TuyaError, OSError) as error:
            print(f"{name}: {error}")
        if found:
            break
    bulbs = [{"name": d.get("name", ""), "id": d["id"], "key": d["local_key"], "kind": d.get("category", "")} for d in found if d.get("local_key")]
    if not bulbs:
        raise SystemExit("No bulb came back, so nothing was saved. If you were signed in with 0 devices, your codes are right and only the link is "
                         "missing: in your project open Devices, Link App Account, Add App Account, and scan the QR code with Smart Life "
                         "(Me, the scan button). If it is linked already, your app account is in the other data center: switch that one on too.")  # fmt: skip
    places = at_home()
    if len(places) == len(bulbs) == 1:
        bulbs[0]["address"] = places[0]
    save(database_file().parent / "bulbs.json", bulbs)
    print("Saved on the Pi:", ", ".join(bulb["name"] or bulb["id"][-4:] for bulb in bulbs))
    print("Answers at home:", ", ".join(places) or "no device yet. Is the bulb switched on, and on the same Wi-Fi as the Pi?")


if __name__ == "__main__":
    main()
