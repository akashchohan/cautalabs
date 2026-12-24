"""The Cauta Ear on the Mac's cable: cutting its sound out of the text, and the webcam as a spare."""

import asyncio
import base64
import sys
import unittest
from contextlib import aclosing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "mac"))
import ear

from core import room
from core.link import LinkError


def framed(sound: bytes) -> bytes:
    return ear.MARK + sound + bytes([sum(sound) & 255])


class Cable(unittest.TestCase):
    def test_sound_between_text(self):
        one, two = bytes(range(256)) * 2 + bytes(128), ear.MARK * 320  # the second is full of marks
        pieces, rest = ear.cut(b"v=1 array=1.0.0\r\n" + framed(one) + b"v=1\r\n" + framed(two) + framed(one)[:100])
        self.assertEqual((pieces, rest), ([one, two], framed(one)[:100]))
        pieces, rest = ear.cut(rest + framed(one)[100:])
        self.assertEqual(pieces, [one])

    def test_a_broken_piece_costs_only_itself(self):
        good = bytes(range(1, 65)) * 10
        pieces, _ = ear.cut(framed(good)[:300] + framed(good) + framed(good))
        self.assertEqual(pieces[-1], good)
        self.assertTrue(all(piece == good for piece in pieces))


class Mac:
    """Stands in for the link to the Mac."""

    def __init__(self):
        self.connected, self.answers, self.sent = True, asyncio.Queue(), []

    def open(self):
        if not self.connected:
            raise LinkError("Your Mac is not connected")
        return 1, self.answers

    def send(self, number, message):
        self.sent.append(message)

    def close(self, number):
        pass


class Webcam:
    listeners = 0

    async def listen(self):
        self.listeners += 1
        try:
            while True:
                await asyncio.sleep(0.01)
                yield b"webcam"
        finally:
            self.listeners -= 1


class Nearest(unittest.IsolatedAsyncioTestCase):
    async def test_the_ear_first_and_the_webcam_as_a_spare(self):
        mac, webcam, room.AWAY = Mac(), Webcam(), 0.1
        self.addCleanup(setattr, room, "AWAY", 1.5)
        near = {"ear": base64.b64encode(b"near").decode()}
        async with aclosing(room.nearest(mac, webcam)) as sound:
            mac.answers.put_nowait(near)
            self.assertEqual(await anext(sound), (room.EAR, b"near"))
            self.assertEqual(webcam.listeners, 0)  # not even open
            self.assertEqual(await anext(sound), (room.WEBCAM, b"webcam"))  # the cable was pulled out
            mac.answers.put_nowait(near)
            while (await anext(sound))[0] != room.EAR:
                pass
            await asyncio.sleep(0.02)
            self.assertEqual(webcam.listeners, 0)  # closed again
        await asyncio.sleep(0.01)
        self.assertEqual(mac.sent, [{"do": "ear"}, {"skip": True}])

    async def test_without_the_mac_it_is_the_webcam(self):
        mac, room.AWAY = Mac(), 0.05
        self.addCleanup(setattr, room, "AWAY", 1.5)
        mac.connected = False
        async with aclosing(room.nearest(mac, Webcam())) as sound:
            self.assertEqual(await anext(sound), (room.WEBCAM, b"webcam"))


if __name__ == "__main__":
    unittest.main()
