"""Cauta's pendant: the line, the voice, and what a finger on it does."""

import array
import asyncio
import base64
import math
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiohttp import WSServerHandshakeError

sys.path.insert(0, str(Path(__file__).parent.parent / "mac"))
import ear
import pendant as cable

from core import glasses, pendant
from core.app import DESK, LIGHT, PENDANTS, REMOTE, SHOW, TOOLS, my_devices
from tests.test_core import GOOD, CoreTest


class Line(unittest.TestCase):
    def test_sound_between_text_in_any_pieces(self):
        loud, marks = bytes(range(256)) * 2 + bytes(128), pendant.MARK * 320
        whole = b"v=1 pendant battery=80\n> talk 1\n" + pendant.framed(loud) + pendant.framed(marks) + b"> talk 0\r\n"
        for size in (1, 7, 64, 5000):
            cut, found = pendant.Cutter(), []
            for at in range(0, len(whole), size):
                found += cut.add(whole[at : at + size])
            self.assertEqual(found, ["v=1 pendant battery=80", "> talk 1", loud, marks, "> talk 0"], size)

    def test_a_broken_piece_costs_only_itself(self):
        good, cut = bytes(range(1, 65)) * 10, pendant.Cutter()
        found = cut.add(pendant.framed(good)[:300] + pendant.framed(good) + pendant.framed(good) + b"> stop\n")
        self.assertEqual(found[-2:], [good, "> stop"])

    def test_one_fact_stays_one_line(self):
        self.assertEqual(pendant.line("answer", "a\nb\\n"), "answer a\\nb\\\\n")
        self.assertEqual(pendant.parts("18:00", "Call\tthe\nshop"), "18:00\tCall the shop")

    def test_whole_sentences(self):
        self.assertEqual(pendant.sentences("It is nine degrees. Take a coat"), (["It is nine degrees."], 19))
        self.assertEqual(pendant.sentences("That costs 3.5 pounds")[0], [])

    def test_thinner_keeps_pitch_and_length(self):
        for rate in (16_000, 22_050, 24_000, 48_000):
            thin, sound = pendant.Thinner(rate), array.array("h", (int(9000 * math.sin(2 * math.pi * 440 * i / rate)) for i in range(rate))).tobytes()
            out = array.array("h", b"".join(thin.add(sound[at : at + 3000]) for at in range(0, len(sound), 3000)))
            self.assertAlmostEqual(len(out), 16_000, delta=5)
            self.assertAlmostEqual(sum(a < 0 <= b for a, b in zip(out, out[1:])), 440, delta=2)


class OneCable(unittest.TestCase):
    def test_the_ear_and_the_pendant_never_share_a_port(self):
        self.assertTrue(ear.claim("/dev/x"))
        self.assertFalse(cable.claim("/dev/x"))
        ear.let_go("/dev/x")
        self.assertTrue(cable.claim("/dev/x"))
        cable.let_go("/dev/x")


async def three_tones(text):
    for _ in range(3):
        yield 48_000, bytes(9600)


class Speaking(unittest.IsolatedAsyncioTestCase):
    async def test_the_voice_does_not_run_ahead_and_stops_at_once(self):
        async def long(text):
            for _ in range(100):  # ten seconds, made in no time
                yield 48_000, bytes(9600)

        sent, show = [], glasses.Show()
        desk = pendant.Desk(show, AsyncMock(return_value={}), AsyncMock(), long, lambda: "", "")
        one = pendant.Pendant(desk, AsyncMock(side_effect=sent.append), "cable")
        aloud = asyncio.Queue()
        aloud.put_nowait("A long story.")
        one.speech = asyncio.create_task(one._speak(aloud))
        await asyncio.sleep(0.3)
        seconds = sum(len(piece) for piece in sent if isinstance(piece, bytes)) / 32_000
        self.assertTrue(1.3 < seconds < 2.1, seconds)
        await one.take("> stop")
        count = len(sent)
        await asyncio.sleep(0.1)
        self.assertEqual((sent[-1], len(sent)), ("hush", count))


class Page(CoreTest):
    """The way through the iPhone, with the whole of Cauta behind it."""

    async def open(self):
        await self.log_in()
        line = await self.client.ws_connect("/pendant", headers={"Origin": str(self.client.make_url("")).rstrip("/")})
        self.addAsyncCleanup(line.close)
        return line

    async def until(self, line, name, seconds=5):
        async with asyncio.timeout(seconds):
            while True:
                if (words := (await line.receive()).data).startswith(name + " "):
                    return words[len(name) + 1 :]

    async def test_only_with_the_password(self):
        with self.assertRaises(WSServerHandshakeError):
            await self.client.ws_connect("/pendant")

    async def test_it_gets_the_time_and_is_among_the_devices(self):
        line = await self.open()
        self.assertAlmostEqual(int((await self.until(line, "clock")).split("\t")[0]), time.time(), delta=3)
        await line.send_str("v=1 pendant battery=64 charging=1 voice=1 parts=speaker")
        await self.until(line, "devices")
        [found] = [one for one in await my_devices(self.client.app) if one["kind"] == "pendant"]
        self.assertEqual((found["percent"], found["charging"]), (64, True))
        await line.close()
        await asyncio.sleep(0.05)
        self.assertEqual(self.client.app[PENDANTS], {})

    async def test_a_finger_on_light_and_music(self):
        line, app = await self.open(), self.client.app
        with patch.object(app[LIGHT], "change", AsyncMock()) as light, patch.object(app[REMOTE], "press", AsyncMock()) as music:
            for wish in ("light 40", "light off", "music next", "music shell", "light 900", "nonsense 1"):
                await line.send_str("> " + wish)
            await self.until(line, "note")  # "music shell" is refused in words, and the line lives on
            await asyncio.sleep(0.05)
        self.assertEqual([call.args for call in light.await_args_list], [(None, 40), (False,), (None, 100)])
        self.assertEqual([call.args for call in music.await_args_list], [("next",)])

    async def test_a_question_waits_for_the_finger(self):
        line, app = await self.open(), self.client.app
        with patch.object(app[TOOLS], "answer") as answer:
            app[SHOW].set(ask={"id": 7, "text": "Delete 2 files?", "detail": "a.txt\nb.txt"})
            async with asyncio.timeout(5):
                while (words := await self.until(line, "ask")) == "":
                    pass
            self.assertEqual(words, "7\tDelete 2 files?\ta.txt, b.txt")
            answer.assert_not_called()
            await line.send_str("> yes 7")
            await asyncio.sleep(0.1)
            answer.assert_called_once_with(7, True)

    async def test_an_old_answer_is_not_shown_again(self):
        self.client.app[SHOW].set(mood="done", answer="yesterday's words")
        line = await self.open()
        found = []
        with self.assertRaises(TimeoutError):
            async with asyncio.timeout(0.6):
                while True:
                    found.append((await line.receive()).data)
        self.assertFalse([words for words in found if "yesterday" in words])


for name in [name for name in dir(CoreTest) if name.startswith("test_")]:
    setattr(Page, name, None)  # only its help is wanted here, not its tests again
del CoreTest


if __name__ == "__main__":
    unittest.main()
