"""The Cauta Ear (../wear/ear) on this Mac's USB cable: its sound for the Pi, only while the Pi asks for it.

The board writes lines of text and, between them, pieces of sound: two marks, 320 numbers of 16 bits, and a check."""

from __future__ import annotations  # the Python that comes with macOS is an older one

import base64
import glob
import logging
import os
import plistlib
import re
import subprocess
import threading
import time
import tty

MARK, PIECE = b"\xf5\xaf", 640  # 20 ms of sound
FRAME = len(MARK) + PIECE + 1
ESPRESSIF = 0x303A  # who made the chip on the board
BUSY = os.path.expanduser("~/Library/Caches/Cauta/ear.busy")  # flash.sh and try_board.py need the cable for themselves


def cut(rest: bytes) -> tuple[list[bytes], bytes]:
    """The whole pieces of sound in what came, and what is left of the next one."""
    pieces = []
    while (at := rest.find(MARK)) >= 0 and len(rest) >= at + FRAME:
        sound, check = rest[at + 2 : at + 2 + PIECE], rest[at + FRAME - 1]
        good = sum(sound) & 255 == check
        if good:
            pieces.append(sound)
        rest = rest[at + (FRAME if good else 2) :]
    return pieces, rest[at:] if at >= 0 else rest[-1:]


kinds = {}  # which board is on which cable: "ear" or "pendant" (pendant.py). Learned from what it says about itself
_open, _lock = set(), threading.Lock()


def claim(port: str) -> bool:
    """Two readers of one cable would steal each other's bytes."""
    with _lock:
        if port in _open:
            return False
        _open.add(port)
        return True


def let_go(port: str) -> None:
    with _lock:
        _open.discard(port)


def ports() -> list[str]:
    """Cables that lead to a chip of this maker. No other board is opened, because some start again when that happens."""
    found = []

    def walk(part, maker=None):
        for one in part if isinstance(part, list) else [part]:
            here = one.get("idVendor", maker)
            if here == ESPRESSIF and "IOCalloutDevice" in one:
                found.append(one["IOCalloutDevice"])
            walk(one.get("IORegistryEntryChildren", []), here)

    if glob.glob("/dev/cu.usbmodem*"):
        walk(plistlib.loads(subprocess.run(["ioreg", "-a", "-r", "-c", "IOUSBHostDevice", "-l"], capture_output=True, timeout=10).stdout or b"<plist><array/></plist>"))
    for port in set(kinds) - set(found):
        kinds.pop(port, None)  # pulled out: the next board there may be another one
    return found


def mac_plays() -> bool:
    """A browser or a player on this Mac makes sound now."""
    told = subprocess.run(["pmset", "-g", "assertions"], capture_output=True, timeout=5).stdout
    return bool(re.search(rb'named: "Playing audio"|\((?:Spotify|Music|VLC)\)', told))


# The left side of the board is cleaned of noise, louder and made for a quiet room. The right side is plainer, so a song can
# be taken out of it (jetson/tune.py): 18 dB against 1 to 4 dB on the left, measured on 2026-12-24. It is also 8 times softer.
WITH_MUSIC, WITHOUT = (b"Cr\n", b"G3\n"), (b"Ca\n", b"G0\n")


def busy() -> bool:
    return os.path.exists(BUSY) and time.time() - os.path.getmtime(BUSY) < 180


class Ear:
    def __init__(self):
        self.listeners = {}  # number: where its sound goes
        self.working = threading.Lock()

    def listen(self, number: int, tell) -> None:
        self.listeners[number] = tell
        threading.Thread(target=self._work, daemon=True).start()

    def leave(self, number: int | None = None) -> None:
        """Without a number: everybody, because the line to the Pi is gone."""
        self.listeners.clear() if number is None else self.listeners.pop(number, None)

    def _work(self) -> None:
        if not self.working.acquire(blocking=False):
            return  # it is at work already
        try:
            while self.listeners:
                for port in [] if busy() else ports():
                    if kinds.get(port) == "pendant" or not claim(port):
                        continue
                    try:
                        self._hear(port)
                    except OSError as error:  # the cable was pulled out
                        logging.info("The Cauta Ear is gone: %s", error)
                    finally:
                        let_go(port)
                time.sleep(2)
        except Exception:
            logging.exception("The Cauta Ear failed")
        finally:
            self.working.release()

    def _hear(self, port: str) -> None:
        line, rest, known, asked, last, sound = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK), b"", False, 0.0, time.time(), b""
        try:
            tty.setraw(line)
            while self.listeners and not busy():
                now = time.time()
                if known and now - asked > 2:
                    os.write(line, b"U\n")  # the board falls silent 5 seconds after the last one
                    for order in WITH_MUSIC if mac_plays() else WITHOUT:
                        os.write(line, order)
                    asked = now
                try:
                    got = os.read(line, 65536)
                except BlockingIOError:
                    got = b""
                if not got:
                    if now - last > 8:
                        return  # another board, or one that hangs
                    time.sleep(0.01)
                    continue
                last, rest = now, rest + got
                if not known:  # it says who it is every 5 seconds. Until then nothing is sent to it
                    if b"v=1 pendant" in rest:
                        kinds[port] = "pendant"
                        return
                    if known := b"v=1 array=" in rest:
                        kinds[port] = "ear"
                        logging.info("The Cauta Ear is on the cable")
                    rest = rest[-4000:]
                    continue
                pieces, rest = cut(rest)
                sound += b"".join(pieces)
                while len(sound) >= 3200:  # a tenth of a second, as the webcam's
                    piece, sound = base64.b64encode(sound[:3200]).decode(), sound[3200:]
                    for tell in list(self.listeners.values()):
                        tell({"ear": piece})
        finally:
            os.close(line)
