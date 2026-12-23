"""The light bulb. It was added in the Smart Life app, and is made with Tuya.

Its key is needed once, to talk to it directly at home. Get it by typing the two codes of your Tuya project yourself:
    .venv/bin/python -m core.bulb
The two codes are used for this one question and are not kept. The bulb's key stays on the Pi, in a file only Cauta can read.
"""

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
HELP = {
    1004: "The Access Secret does not fit the Access ID. Copy both again.",
    1005: "Tuya does not know this Access ID in this data center.",
    2009: "Tuya does not know this Access ID. Copy it again from the project's Overview.",
    1106: "The project may not do this yet. Open Service API in your project, and add IoT Core and Authorization.",
    28841002: "The free IoT Core trial has ended. Extend it in your project, under Service API.",
    28841105: "The project may not do this yet. Open Service API in your project, and add IoT Core and Authorization.",
}


class TuyaError(Exception):
    pass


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
        raise SystemExit("No bulb came back, so nothing was saved. If it says 0 devices: link your Smart Life account to the project "
                         "(Devices, Link App Account), and check that the project uses the same data center as your app.")  # fmt: skip
    places = at_home()
    if len(places) == len(bulbs) == 1:
        bulbs[0]["address"] = places[0]
    save(database_file().parent / "bulbs.json", bulbs)
    print("Saved on the Pi:", ", ".join(bulb["name"] or bulb["id"][-4:] for bulb in bulbs))
    print("Answers at home:", ", ".join(places) or "no device yet. Is the bulb switched on, and on the same Wi-Fi as the Pi?")


if __name__ == "__main__":
    main()
