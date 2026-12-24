#!/usr/bin/env python3
"""Find the pendant on a cable and try its parts. Needs nothing but macOS.

    python3 try_board.py find     the port of the pendant, or of a new board that could be it
    python3 try_board.py wait     the same, but waits until one is plugged in. The Cauta Ear keeps working meanwhile
    python3 try_board.py          every part, in plain words
    python3 try_board.py watch    what the board says
"""

import array
import contextlib
import os
import re
import sys
import time
import tty
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "agent" / "mac"))
from ear import ports  # noqa: E402

BUSY = Path.home() / "Library/Caches/Cauta/ear.busy"  # Cauta on this Mac lets go of the cables while it is there
MARK, PIECE = b"\xf5\xaf", 640
PARTS = {
    "power": "The battery chip (AXP2101)", "screen": "The screen", "touch": "The touch glass (CST9217)", "clock": "The clock chip",
    "microphones": "The two microphones", "speaker": "The sound chip for a loudspeaker",
}  # fmt: skip


class Board:
    def __init__(self, port: str):
        self.line, self.rest = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK), b""
        tty.setraw(self.line)

    def close(self) -> None:
        os.close(self.line)

    def read(self) -> bool:
        with contextlib.suppress(BlockingIOError):
            if got := os.read(self.line, 65536):
                self.rest += got
                return True
        time.sleep(0.01)
        return False

    def order(self, words: str) -> None:
        os.write(self.line, words.encode() + b"\n")

    def says(self, what: str, seconds: float) -> str:
        """The next line with this in it, or nothing."""
        end = time.time() + seconds
        while time.time() < end:
            while b"\n" in self.rest:
                first, self.rest = self.rest.split(b"\n", 1)
                if what in (words := first.decode(errors="replace").strip()):
                    return words
            self.read()
        return ""

    def news(self, seconds: float = 8) -> dict[str, str]:
        return dict(re.findall(r"(\w+)=(\S+)", self.says("v=1 pendant", seconds)))

    def hears(self, seconds: float) -> array.array:
        self.rest, end = b"", time.time() + seconds
        while time.time() < end:
            self.read()
        found, at = b"", 0
        while (at := self.rest.find(MARK, at)) >= 0 and at + PIECE + 3 <= len(self.rest):
            sound = self.rest[at + 2 : at + 2 + PIECE]
            good = sum(sound) & 255 == self.rest[at + 2 + PIECE]
            found += sound if good else b""
            at += PIECE + 3 if good else 2
        return array.array("h", found)


def wait() -> str:
    """Looks at a cable only when a new one appears."""
    seen: set[str] = set()
    while True:
        now = set(ports())
        if now - seen:
            time.sleep(2)  # it is still starting
            if port := find():
                return port
            BUSY.unlink(missing_ok=True)
        seen = now
        time.sleep(1.5)


def find() -> str:
    """The Cauta Ear tells that it is the Ear, and is left alone. A new board says something else, or nothing."""
    BUSY.parent.mkdir(parents=True, exist_ok=True)
    BUSY.touch()
    time.sleep(1)
    maybe = []
    for port in ports():
        try:
            board = Board(port)
        except OSError:
            continue
        try:
            end, heard = time.time() + 7, b""
            while time.time() < end and b"v=1 " not in heard:
                board.read()
                heard = board.rest
            time.sleep(0.05)
            board.read()
            if b"v=1 pendant" in board.rest:
                return port
            if b"v=1 array=" not in board.rest:
                maybe.append(port)
        except OSError:
            continue
        finally:
            board.close()
    if len(maybe) > 1:
        print("More than one new board is connected. Leave only the pendant on the cable.", file=sys.stderr)
        return ""
    return maybe[0] if maybe else ""


def loudness(sound: array.array) -> float:
    middle = sum(sound) / max(1, len(sound))
    return (sum((v - middle) ** 2 for v in sound) / max(1, len(sound))) ** 0.5


def check(port: str) -> bool:
    fine = True

    def say(good: bool, words: str) -> None:
        nonlocal fine
        fine = fine and good
        print(("  OK    " if good else "  LOOK  ") + words, flush=True)

    board = Board(port)
    try:
        news = board.news(25)
        if not news:
            say(False, "The pendant says nothing. Pull the cable out, put it in again and start this once more.")
            return False
        there = news.get("parts", "").split(",")
        if there == ["no-memory"]:
            say(False, "Its large memory does not answer. Please show this line to Claude.")
            return False
        for part, name in PARTS.items():
            say(part in there, f"{name} {'answers' if part in there else 'does not answer'}")
        battery = int(news.get("battery", -1))
        print(f"        Battery: {f'{battery}%' + (', charging' if news.get('charging') == '1' else '') if battery >= 0 else 'none connected (it runs from the cable)'}")
        card = int(news.get("card", -1))
        print(f"        Card: {f'{card / 1000:.1f} GB free' if card >= 0 else 'none, or it is not FAT32. Only recording needs it'}")

        if "microphones" in there:
            print("\n  Say something for three seconds…", flush=True)
            board.order("!listen")
            sound = board.hears(3.2)
            board.order("!quiet")
            loud = loudness(sound)
            say(len(sound) > 40_000, f"{len(sound) / 16_000:.1f} seconds of sound arrived")
            say(loud > 25, f"The microphones hear {'you' if loud > 25 else 'nothing'} (strength {loud:.0f})")
        if "speaker" in there:
            board.order("!tone")
            print("        A tone plays now, if a loudspeaker is in the SPK plug")
        if "touch" in there:
            print("\n  Now tap the screen a few times (20 seconds)…", flush=True)
            before, end = int((board.news() or news).get("touches", 0)), time.time() + 20
            after = before
            while time.time() < end and after == before:
                after = int(board.news().get("touches", before))
            say(after > before, "The glass feels your finger" if after > before else "No touch came")
        news = board.news() or news
        print(f"\n        One picture: {news.get('picture')} ms (drawn/sent). Pieces of sound lost: {news.get('lost')}. Memory free: {news.get('memory')} KB")
        return fine
    except OSError as error:
        say(False, f"The cable broke off ({error})")
        return False
    finally:
        board.close()


if __name__ == "__main__":
    wish = sys.argv[1] if len(sys.argv) > 1 else ""
    port = wait() if wish == "wait" else find()
    if wish in ("find", "wait"):
        print(port)
        sys.exit(not port)
    if not port:
        BUSY.unlink(missing_ok=True)
        sys.exit("No pendant on a cable")
    try:
        if wish == "watch":
            board = Board(port)
            while True:
                BUSY.touch()
                print(board.says("", 60))
        sys.exit(not check(port))
    except KeyboardInterrupt:
        pass
    finally:
        BUSY.unlink(missing_ok=True)
