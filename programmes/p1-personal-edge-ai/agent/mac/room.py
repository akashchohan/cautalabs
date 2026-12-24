"""Cauta's own computer, seen from this Mac: make it, start it, stop it, keep a copy, go back to one, and pass on what Cauta asks.

It is a Linux machine inside this Mac (room/Room.swift) with a wall around it (room/wall.py). Both go on when this helper restarts.
Use by hand: python3 room.py state|start|stop|look|run '<command>'
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

HOME = Path.home() / "Library/Application Support/Cauta/room"
CODE = Path(__file__).resolve().parent.parent / "room"
PROCESSORS, MEMORY, DISK = 6, 8, 30  # of 10 processors; GB of memory while it runs; GB of disk at most
LARGEST = 60  # GB for everything together, with the copies
SOCKETS = Path.home() / ".cauta-room"  # a short path, because a socket's name may have 103 letters at most
one_at_a_time = threading.RLock()


class RoomError(ValueError):
    """The message is safe to show."""


def _talk(name: str, words: str, seconds: float) -> str:
    with socket.socket(socket.AF_UNIX) as line:
        line.settimeout(seconds)
        try:
            line.connect(str(SOCKETS / name))
            line.sendall(words.encode())
            parts = []
            while piece := line.recv(65536):
                parts.append(piece)
        except socket.timeout:
            raise RoomError("Cauta's own computer did not answer in time") from None
        except OSError:
            raise RoomError("Cauta's own computer is off") from None
    return b"".join(parts).decode()


def control(word: str, seconds: float = 20) -> str:
    return _talk("control.sock", word, seconds)


def state() -> str:
    if not (HOME / "disk.raw").exists():
        return "not made"
    try:
        return control("state", 3)
    except RoomError:
        return "off"


def guest(job: dict, seconds: float = 90) -> dict:
    answer = _talk("guest.sock", json.dumps({**job, "now": time.time()}) + "\n", seconds)
    if not answer:
        raise RoomError("Cauta's own computer is still starting")
    answer = json.loads(answer)
    if "error" in answer:
        raise RoomError(answer["error"])
    return answer


def _clone(old: Path, new: Path) -> None:
    """A copy that takes a moment and no space, until one of the two changes (APFS)."""
    part = new.with_name(new.name + ".part")
    part.unlink(missing_ok=True)
    subprocess.run(["cp", "-c", str(old), str(part)], check=True)
    part.replace(new)


def _program() -> Path:
    """The program is built on this Mac, again whenever its code changes."""
    made, code = HOME / "Room", CODE / "Room.swift"
    if not made.exists() or made.stat().st_mtime < code.stat().st_mtime:
        subprocess.run(["xcrun", "swiftc", "-O", "-o", str(made), str(code)], check=True, capture_output=True, timeout=300)
        subprocess.run(["codesign", "-f", "-s", "-", "--entitlements", str(CODE / "room.entitlements"), str(made)], check=True, capture_output=True)
    return made


def make() -> None:
    """From Debian's disk picture in download/. Cauta's programs go in as a small second disk, read at the first start."""
    picture = HOME / "download/disk.raw"
    if not picture.exists():
        subprocess.run(["tar", "-xf", str(HOME / "download/debian-13-generic-arm64.tar.xz"), "-C", str(HOME / "download")], check=True)
    seed = HOME / "seed"
    shutil.rmtree(seed, ignore_errors=True)
    seed.mkdir()
    words, zone = (CODE / "user-data").read_text(), os.path.realpath("/etc/localtime").partition("zoneinfo/")[2] or "UTC"
    for name in ("guest.py", "web.py", "setup.sh"):
        words = words.replace(f"@{name}@", base64.b64encode((CODE / name).read_bytes().replace(b"@zone@", zone.encode())).decode())
    (seed / "user-data").write_text(words)
    (seed / "meta-data").write_text("instance-id: cauta-1\nlocal-hostname: cauta\n")
    (HOME / "seed.iso").unlink(missing_ok=True)
    subprocess.run(["hdiutil", "makehybrid", "-quiet", "-iso", "-joliet", "-default-volume-name", "cidata", "-o", str(HOME / "seed.iso"), str(seed)], check=True)
    _clone(picture, HOME / "disk.raw")
    os.truncate(HOME / "disk.raw", DISK * 1024**3)


def _renew() -> None:
    """Bring newer programs into a computer that was made before."""
    guest({"do": "ready"}, 5)
    for name in ("web.py", "guest.py"):  # the last one starts again with the new code
        data = (CODE / name).read_bytes()
        if guest({"do": "run", "command": f"sha256sum /opt/cauta/{name}"}, 20)["text"].split()[0] == hashlib.sha256(data).hexdigest():
            continue
        words = f"echo {base64.b64encode(data).decode()} | base64 -d | sudo tee /opt/cauta/{name} >/dev/null"
        guest({"do": "run", "command": words + (" && sudo systemd-run --on-active=1 systemctl restart cauta-guest" if name == "guest.py" else "")}, 30)
        if name == "guest.py":
            time.sleep(3)


def _alive(name: str) -> bool:
    try:
        with socket.socket(socket.AF_UNIX) as line:
            line.connect(str(SOCKETS / name))
        return True
    except OSError:
        return False


def start() -> str:
    with one_at_a_time:
        now = state()
        if now == "running":
            _renew()
            return "It is on."
        if now == "paused":
            control("resume")
            return "It is on."
        if now == "not made":
            make()
        if not SOCKETS.exists():
            SOCKETS.symlink_to(HOME)
        on_its_own = {"stdin": subprocess.DEVNULL, "stderr": subprocess.STDOUT, "start_new_session": True}
        with (HOME / "room.log").open("ab") as log:
            if not _alive("wall.sock"):
                subprocess.Popen([sys.executable, str(CODE / "wall.py"), str(SOCKETS)], stdout=log, **on_its_own)
            subprocess.Popen(["caffeinate", "-i", str(_program()), str(SOCKETS), str(PROCESSORS), str(MEMORY)], stdout=log, **on_its_own)
        for _ in range(720):  # the very first start waits two minutes for a network card that is not there
            time.sleep(0.25)
            try:
                if state() == "running" and (about := guest({"do": "ready"}, 3)):
                    if about.get("ready"):
                        _renew()
                    return "It is on."
            except RoomError:
                pass
        raise RoomError("Cauta's own computer did not start in three minutes")


def stop() -> str:
    with one_at_a_time:
        if state() in ("off", "not made"):
            return "It is off."
        try:
            guest({"do": "run", "command": "sudo systemctl poweroff", "seconds": 5}, 10)
        except RoomError:
            pass
        for _ in range(80):
            if state() == "off":
                return "It is off."
            time.sleep(0.25)
        control("stop")
        return "It is off."


def _size() -> float:
    return sum(file.stat().st_blocks * 512 for file in HOME.rglob("*") if file.is_file()) / 1024**3


def keep(name: str) -> str:
    """A copy of the whole computer as it is now. It stands still for a moment meanwhile."""
    if not re.fullmatch(r"[a-z0-9-]{1,30}", name):
        raise RoomError("A copy's name has small letters, digits and - only")
    with one_at_a_time:
        running = state() == "running"
        if running:
            guest({"do": "run", "command": "sync", "seconds": 30})
            control("pause")
        try:
            (HOME / "copies").mkdir(exist_ok=True)
            _clone(HOME / "disk.raw", HOME / f"copies/{name}.raw")
        finally:
            if running:
                control("resume")
        for old in sorted((HOME / "copies").glob("day-*.raw"))[:-1]:  # one daily copy is enough
            old.unlink()
        if _size() > LARGEST:  # counted twice where copies share space, so this errs on the small side
            for old in (HOME / "copies").glob("day-*.raw"):
                old.unlink()
    return f"Kept as “{name}”."


def copies() -> list[str]:
    return sorted(file.stem for file in (HOME / "copies").glob("*.raw"))


def back(name: str) -> str:
    """The whole computer as it was in that copy. What came after it is gone."""
    if name not in copies():
        raise RoomError(f"There is no copy “{name}”. There are: {', '.join(copies()) or 'none'}")
    with one_at_a_time:
        stop()
        _clone(HOME / f"copies/{name}.raw", HOME / "disk.raw")
        return start()


def do(job: dict) -> dict:
    """What the Pi asks."""
    what = job["action"]
    if what == "state":
        now = state()
        ready = {}
        if now == "running":
            try:
                ready = guest({"do": "ready"}, 5)
            except RoomError:
                ready = {"text": "It is starting", "ready": False}
        return {"text": now, "ready": bool(ready.get("ready")), "note": ready.get("text", ""), "copies": copies()}
    if what == "start":
        return {"text": start()}
    if what == "stop":
        return {"text": stop()}
    if what == "keep":
        return {"text": keep(job["name"])}
    if what == "back":
        return {"text": back(job["name"])}
    if what == "guest":
        inside = job["job"]
        return guest(inside, float(inside.get("seconds") or 60) + 45)
    raise RoomError("Unknown action")


if __name__ == "__main__":
    first, *more = sys.argv[1:] or ["state"]
    if first == "run":
        print(guest({"do": "run", "command": more[0], "seconds": 300}, 310)["text"])
    elif first == "look":
        Path(more[0] if more else "look.jpg").write_bytes(base64.b64decode(guest({"do": "look"})["picture"]))
    elif first in ("keep", "back"):
        print({"keep": keep, "back": back}[first](more[0]))
    else:
        print({"state": state, "start": start, "stop": stop, "size": _size}[first]())
