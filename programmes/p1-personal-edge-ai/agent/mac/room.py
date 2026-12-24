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
OWNER = Path.home()
GIVEN = OWNER / "Cauta"  # what a job made for the owner also lies here
CLOUD = "Library/Mobile Documents/com~apple~CloudDocs"  # iCloud Drive
SECRET = re.compile(r"(?i)password|passwort|passcode|secret|credential|private.?key|recovery.?(key|code)|seed.?phrase|wallet|keychain|\.(pem|key|p12|pfx|kdbx|keychain-db|ovpn|mobileprovision|env)$|^id_(rsa|ed25519|ecdsa)")
BIGGEST = 50 * 1024 * 1024  # one file from the Mac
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


def _code(name: str) -> Path:
    """The music in there is steered by the same two files as Cauta's window on this Mac."""
    return (CODE.parent / "mac" if name in ("browser.py", "player.py") else CODE) / name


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
    for name in ("guest.py", "web.py", "setup.sh", "brave.sh", "music.py", "browser.py", "player.py"):
        words = words.replace(f"@{name}@", base64.b64encode(_code(name).read_bytes().replace(b"@zone@", zone.encode())).decode())
    (seed / "user-data").write_text(words)
    (seed / "meta-data").write_text("instance-id: cauta-1\nlocal-hostname: cauta\n")
    (HOME / "seed.iso").unlink(missing_ok=True)
    subprocess.run(["hdiutil", "makehybrid", "-quiet", "-iso", "-joliet", "-default-volume-name", "cidata", "-o", str(HOME / "seed.iso"), str(seed)], check=True)
    _clone(picture, HOME / "disk.raw")
    os.truncate(HOME / "disk.raw", DISK * 1024**3)


def _renew() -> None:
    """Bring newer programs into a computer that was made before."""
    guest({"do": "ready"}, 5)
    for name in ("web.py", "player.py", "browser.py", "music.py", "guest.py"):  # the last one starts again with the new code
        data = _code(name).read_bytes()
        if guest({"do": "run", "command": f"sha256sum /opt/cauta/{name} || true"}, 20)["text"].split()[0] == hashlib.sha256(data).hexdigest():
            continue
        words = f"echo {base64.b64encode(data).decode()} | base64 -d | sudo tee /opt/cauta/{name} >/dev/null"
        guest({"do": "run", "command": words + (" && sudo systemd-run --on-active=1 --timer-property=AccuracySec=50ms systemctl restart cauta-guest" if name == "guest.py" else "")}, 30)
        if name == "guest.py":
            began = guest({"do": "run", "command": "systemctl show -p MainPID --value cauta-guest"}, 5)["text"]
            for _ in range(40):
                time.sleep(0.25)
                try:
                    if guest({"do": "run", "command": "systemctl show -p MainPID --value cauta-guest"}, 5)["text"] != began:
                        break
                except RoomError:
                    pass  # just now it starts again


def _alive(name: str) -> bool:
    try:
        with socket.socket(socket.AF_UNIX) as line:
            line.connect(str(SOCKETS / name))
        return True
    except OSError:
        return False


# ---- The owner's files. While one of them is inside, the computer has no internet at all ----


def _wall_up() -> None:
    if (HOME / "closed").exists() or _alive("wall.sock"):
        return
    with (HOME / "room.log").open("ab") as log:
        subprocess.Popen([sys.executable, str(CODE / "wall.py"), str(SOCKETS)], stdout=log, stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT, start_new_session=True)


def close() -> str:
    """Keep a copy, then end the only way to the internet, with every connection that is open. It stays closed until open_again()."""
    with one_at_a_time:
        if (HOME / "closed").exists() and not _alive("wall.sock"):
            return "It is closed."
        keep("before-mac")
        (HOME / "closed").touch()
        subprocess.run(["pkill", "-f", f"wall.py {SOCKETS}"], capture_output=True)
        for _ in range(40):
            if not _alive("wall.sock"):
                return "It is closed."
            time.sleep(0.05)
        raise RoomError("The way to the internet did not close, so nothing from the Mac goes in")


def open_again() -> str:
    """First the whole computer goes back to the copy from before, so nothing of the owner's is left in it."""
    with one_at_a_time:
        if not (HOME / "closed").exists():
            return "It is open."
        stop()
        copy = HOME / "copies/before-mac.raw"
        _clone(copy, HOME / "disk.raw")
        copy.unlink()
        (HOME / "closed").unlink()
        return "It is open, and nothing from the Mac is left in it."


def _allowed(path: str) -> Path:
    """Only the owner's own visible files: nothing hidden, no settings of programs, nothing that looks like a key or a password."""
    file = Path(path).expanduser()
    file = (file if file.is_absolute() else OWNER / file).resolve()
    if not file.is_relative_to(OWNER):
        raise RoomError("Only files in the user's own folder")
    inside = file.relative_to(OWNER)
    rest = inside.relative_to(CLOUD) if inside.is_relative_to(CLOUD) else inside
    if not rest.parts or rest.parts[0] == "Library" or any(part.startswith(".") for part in rest.parts) or any(SECRET.search(part) for part in rest.parts):
        raise RoomError("That one stays on the Mac: it is hidden, belongs to a program, or looks like a key or a password")
    return file


def find(words: str) -> str:
    """Files by name or by what is written in them, the newest first."""
    words = " ".join(re.findall(r"[\w.+-]+", words))[:100]
    if not words:
        raise RoomError("Say what to look for")
    parts = " && ".join(f'(kMDItemFSName == "*{word}*"cd || kMDItemTextContent == "{word}*"cd)' for word in words.split()[:6])
    found = subprocess.run(["mdfind", "-0", "-onlyin", str(OWNER), parts], capture_output=True, timeout=30).stdout.decode(errors="replace").split("\0")
    files = []
    for path in found[:4000]:
        try:
            file = _allowed(path) if path else None
            if file and file.is_file():
                about = file.stat()
                files.append((all(word.lower() in file.name.lower() for word in words.split()), about.st_mtime, about.st_size, file.relative_to(OWNER)))
        except (OSError, RoomError):
            continue
    files.sort(reverse=True)  # the name counts more than the content
    return "\n".join(f"{name}  ({size / 1000:.0f} kB, {time.strftime('%d %b %Y', time.localtime(when))})" for _, when, size, name in files[:30]) or "Nothing found."


def bring(path: str) -> str:
    """One file from the Mac goes into ~/from-mac. The Mac's own file is only read."""
    file = _allowed(path)
    if file.is_dir():
        return "\n".join(sorted(f"{one.name}{'/' if one.is_dir() else ''}" for one in file.iterdir() if not one.name.startswith(".") and not SECRET.search(one.name))[:200]) or "Empty."
    if not file.is_file():
        raise RoomError("There is no such file")
    if file.stat().st_size > BIGGEST:
        raise RoomError("That file is larger than 50 MB")
    close()
    return guest({"do": "put", "name": file.name, "data": base64.b64encode(file.read_bytes()).decode()}, 120)["text"]


def give(name: str, data: bytes) -> str:
    """What a job made goes into the owner's folder Cauta. It never replaces a file, and macOS treats it as downloaded."""
    GIVEN.mkdir(exist_ok=True)
    safe = re.sub(r"[^\w .()-]", "_", Path(name).name).lstrip(".")[:80] or "file"
    file, number = GIVEN / safe, 2
    while True:
        try:
            with file.open("xb") as new:
                new.write(data)
            break
        except FileExistsError:
            file, number = GIVEN / f"{Path(safe).stem} {number}{Path(safe).suffix}", number + 1
    subprocess.run(["xattr", "-w", "com.apple.quarantine", f"0081;{int(time.time()):x};Cauta;", str(file)], capture_output=True)
    return f"~/Cauta/{file.name}"


def start() -> str:
    with one_at_a_time:
        now = state()
        if now == "running":
            _wall_up()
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
            _wall_up()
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
    return sorted(file.stem for file in (HOME / "copies").glob("*.raw") if file.stem != "before-mac")


def back(name: str) -> str:
    """The whole computer as it was in that copy. What came after it is gone."""
    if name not in copies():
        raise RoomError(f"There is no copy “{name}”. There are: {', '.join(copies()) or 'none'}")
    with one_at_a_time:
        stop()
        _clone(HOME / f"copies/{name}.raw", HOME / "disk.raw")
        return start()


def _plays() -> bool:
    try:
        return guest({"do": "music", "action": "now"}, 5)["text"].startswith("playing")
    except RoomError:
        return False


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
        if job.get("rest") and _plays():
            return {"text": "It plays music."}
        return {"text": stop()}
    if what == "keep":
        return {"text": keep(job["name"])}
    if what == "back":
        return {"text": back(job["name"])}
    if what == "close":
        return {"text": close()}
    if what == "open":
        return {"text": open_again()}
    if what in ("find", "bring"):
        close()  # already the names of files are private
        return {"text": find(job["words"]) if what == "find" else bring(job["words"])}
    if what == "give":
        return {"text": give(job["name"], base64.b64decode(job["data"]))}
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
