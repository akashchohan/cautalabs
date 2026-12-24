"""Cauta's pendant (../wear/pendant): a small round screen with microphones that is only a face. What it shows, hears and
is asked goes through here, whichever way it is connected: the Mac's cable (mac/pendant.py) or Cauta on the iPhone.

To the pendant: one fact a line, "name words", with \\n for a new line and tabs between parts, and pieces of sound.
From it: lines that begin with "> " are wishes ("> talk 1", "> light 60"), "v=1 pendant …" is how it is, and sound."""

import asyncio
import base64
import contextlib
import json
import logging
import re
import time
from array import array
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

import aiohttp

from core import glasses
from core.link import Link, LinkError

MARK, PIECE = b"\xf5\xaf", 640  # on the cable: two marks, 20 ms of sound, a check. Text never holds the first mark
FRAME = len(MARK) + PIECE + 1
FACTS_SECONDS = 10  # also the sign of life: without it the pendant says that it looks for Cauta
AHEAD = 1.5  # seconds of the voice that may wait in the pendant
LAST_WORDS = 6  # seconds after the finger is lifted
LONGEST_SENTENCE = 380
NOTE = "(They read your answer on a round screen as small as a watch and may hear it too: at most three short sentences, plain words, no lists or signs.) "


def framed(sound: bytes) -> bytes:
    return MARK + sound + bytes([sum(sound) & 255])


class Cutter:
    """The bytes of the cable, cut into lines of text and pieces of sound."""

    def __init__(self):
        self.rest = b""

    def add(self, more: bytes) -> list[str | bytes]:
        self.rest += more
        found: list[str | bytes] = []
        while self.rest:
            mark, end = self.rest.find(MARK), self.rest.find(b"\n")
            if mark == 0:
                if len(self.rest) < FRAME:
                    break
                sound = self.rest[2 : 2 + PIECE]
                good = sum(sound) & 255 == self.rest[FRAME - 1]
                if good:
                    found.append(sound)
                self.rest = self.rest[FRAME if good else 2 :]
            elif end >= 0 and (mark < 0 or end < mark):
                if words := self.rest[:end].decode(errors="replace").strip("\r\n "):
                    found.append(words)
                self.rest = self.rest[end + 1 :]
            elif mark > 0:
                self.rest = self.rest[mark:]  # half a line, cut off by sound
            else:
                self.rest = self.rest[-4000:]
                break
        return found


def line(name: str, words: object = "") -> str:
    return f"{name} {str(words)}".replace("\\", "\\\\").replace("\r", "").replace("\n", "\\n")


def parts(*words: object) -> str:
    return "\t".join(" ".join(str(word).split()) for word in words)


class Thinner:
    """Any number of samples a second to 16,000, with what lies between two of them averaged, so that it does not whistle."""

    def __init__(self, rate: int):
        self.step, self.at, self.rest = rate / 16_000, 0.0, array("h")

    def add(self, sound: bytes) -> bytes:
        self.rest.frombytes(sound[: len(sound) // 2 * 2])
        out, wide = array("h"), max(1, round(self.step))
        while int(self.at) + wide + 1 <= len(self.rest):
            here = int(self.at)
            out.append(sum(self.rest[here : here + wide]) // wide)
            self.at += self.step
        gone = min(int(self.at), len(self.rest))
        del self.rest[:gone]
        self.at -= gone
        return out.tobytes()


def sentences(text: str) -> tuple[list[str], int]:
    """The whole sentences at the beginning of an answer that still grows, and where the rest begins."""
    found, at = [], 0
    for end in re.finditer(r"[.!?…:]['\"”’)]*(?=\s)|\n+", text):
        if end.end() - at > 12:
            found.append(text[at : end.end()].strip())
            at = end.end()
    return [one for one in found if one], at


@dataclass
class Desk:
    """What the pendant may use of Cauta. app.py fills it in."""

    show: glasses.Show
    facts: Callable[[], Awaitable[dict[str, str]]]
    do: Callable[[str, str], Awaitable[None]]  # light, music, yes, no, stop
    voice: Callable[[str], AsyncIterator[tuple[int, bytes]]]
    here: Callable[[], str]  # Cauta's own address
    key: str  # the same narrow key as the glasses app has: it opens only what is under /glasses


class Pendant:
    """One pendant on one line. send: takes lines of text or pieces of sound of 20 ms."""

    def __init__(self, desk: Desk, send: Callable[[str | bytes], Awaitable[None]], way: str):
        self.desk, self.send, self.page = desk, send, f"pendant-{way}"
        self.state: dict[str, str] = {}
        self.at = 0.0  # when it last said how it is
        self.known: dict[str, str] = {}
        self.sound: asyncio.Queue[bytes | None] = asyncio.Queue()
        self.talk: asyncio.Task | None = None
        self.speech: asyncio.Task | None = None
        self.look = asyncio.Event()
        self.jobs: set[asyncio.Task] = set()

    async def run(self) -> None:
        """Until it is cancelled or the line breaks."""
        async with asyncio.TaskGroup() as group:
            group.create_task(self._watch())
            group.create_task(self._facts())

    async def end(self) -> None:
        for task in [self.talk, self.speech, *self.jobs]:
            if task:
                task.cancel()

    async def _tell(self, name: str, words: str) -> None:
        if self.known.get(name) != words:
            self.known[name] = words
            await self.send(line(name, words))

    async def _watch(self) -> None:
        show, number = self.desk.show, -1
        if show.state()["mood"] in ("rest", "done"):  # the last answer is old news on a pendant that was just connected
            self.known |= {"heard": show.state()["heard"], "answer": show.state()["answer"][:3000]}
        while True:
            if number == show.number:
                await show.changed.wait()
                await asyncio.sleep(0.08)  # a few words together
            number, now = show.number, show.state()
            await self._tell("heard", now["heard"])
            await self._tell("doing", " ".join(now["doing"].split())[:120])
            await self._tell("answer", now["answer"][:3000])
            await self._tell("mood", now["mood"])
            await self._tell("ask", parts(now["ask"]["id"], now["ask"]["text"], now["ask"]["detail"].strip().replace("\n", ", ")) if now["ask"] else "")
            await self._tell("note", " ".join(now["note"].split())[:300])

    async def _facts(self) -> None:
        while True:
            self.look.clear()
            away = datetime.now().astimezone().utcoffset()
            await self.send(line("clock", parts(int(time.time())) + f"\t{int(away.total_seconds())}"))
            for name, words in (await self.desk.facts()).items():
                await self._tell(name, words)
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(FACTS_SECONDS):
                    await self.look.wait()

    async def take(self, what: str | bytes) -> None:
        """Something came from the pendant."""
        if isinstance(what, bytes):
            if self.talk and not self.talk.done():
                self.sound.put_nowait(what)
        elif what.startswith("v=1 pendant"):
            self.state, self.at = dict(re.findall(r"(\w+)=(\S+)", what)), time.time()
        elif what.startswith("> "):
            wish, _, about = what[2:].partition(" ")
            if wish == "talk" and about == "1":
                await self.hush()
                if self.talk:
                    self.talk.cancel()
                self.sound = asyncio.Queue()
                self.talk = asyncio.create_task(self._talk())
            elif wish == "talk":
                self.sound.put_nowait(None)
            elif wish == "seen":
                self.known["note"] = ""
                self.desk.show.set(note="")
            elif wish == "voice":
                self.state["voice"] = "1" if about == "on" else "0"
                if about == "off":
                    await self.hush()
            elif wish in ("light", "music", "yes", "no", "stop"):
                if wish == "stop":
                    await self.hush()
                job = asyncio.create_task(self._do(wish, about))
                self.jobs.add(job)
                job.add_done_callback(self.jobs.discard)

    async def _do(self, wish: str, about: str) -> None:
        try:
            await self.desk.do(wish, about)
        except Exception as problem:  # a lamp that is away must not end the line
            logging.info("The pendant asked for %s: %s", wish, problem)
            self.desk.show.set(note=str(problem)[:200] or "That did not work")
        self.known.pop(wish, None)  # it has already drawn what it wished for; now tell it how it is
        await asyncio.sleep(0.6)
        self.look.set()

    async def hush(self) -> None:
        if self.speech and not self.speech.done():
            self.speech.cancel()
        self.speech = None
        await self.send("hush")

    # ---- Talking: in through the same door as the glasses ----
    async def _talk(self) -> None:
        show, words = self.desk.show, ""
        self.known["mood"] = "listening"  # the pendant shows that by itself
        try:
            async with aiohttp.ClientSession() as web:
                words = await self._hear(web)
                if words:
                    await self._ask(web, words)
                else:
                    show.set(mood="rest", heard="", note="I heard no words. Hold the screen while you speak.")
        except (aiohttp.ClientError, TimeoutError, OSError) as problem:
            logging.info("The pendant's talk broke: %s", problem)
            show.set(mood="rest", heard="", note="That did not reach me. Please say it again.")

    async def _hear(self, web: aiohttp.ClientSession) -> str:
        """What was said while the finger was on the screen. The ears may cut it into several sentences."""
        said, half, sound, pressed = [], "", self.sound, asyncio.Event()
        async with web.ws_connect(f"{self.desk.here()}/glasses/listen?page={self.page}&phone=1&mic=pendant", protocols=("cauta", self.desk.key), timeout=aiohttp.ClientWSTimeout(ws_close=2)) as ears:
            await ears.send_str("mine")
            await ears.send_str("pressed")

            async def pass_on() -> None:
                piece = b""
                while (more := await sound.get()) is not None:
                    piece += more
                    if len(piece) >= 3200:
                        await ears.send_bytes(piece)
                        piece = b""
                await ears.send_bytes(piece + bytes(3200))
                await ears.send_str("done")
                pressed.set()

            passing = asyncio.create_task(pass_on())
            try:
                while True:
                    try:
                        async with asyncio.timeout(0.25 if not pressed.is_set() else LAST_WORDS):
                            message = await ears.receive()
                    except TimeoutError:
                        if pressed.is_set():
                            break
                        continue
                    if message.type != aiohttp.WSMsgType.TEXT:
                        break
                    news = json.loads(message.data)
                    if "error" in news:
                        self.desk.show.set(note=news["error"])
                        break
                    if "partial" in news:
                        half = news["partial"]
                        self.desk.show.hears(" ".join([*said, half]))
                    elif "final" in news:
                        half = ""
                        said.append(news["final"].strip())
                    if pressed.is_set() and ("final" in news or "nothing" in news or "other" in news):
                        break
            finally:
                passing.cancel()
        return " ".join([*said, half]).strip()

    async def _ask(self, web: aiohttp.ClientSession, words: str) -> None:
        text, spoken = "", 0
        aloud: asyncio.Queue[str | None] = asyncio.Queue()
        if self.state.get("voice") == "1" and "speaker" in self.state.get("parts", ""):
            self.speech = asyncio.create_task(self._speak(aloud))
        question = {"text": words, "page": self.page, "spoken": True}
        async with web.post(f"{self.desk.here()}/glasses/ask", json=question, headers={"Authorization": f"Bearer {self.desk.key}"}, timeout=aiohttp.ClientTimeout(total=None, sock_connect=5)) as reply:
            reply.raise_for_status()
            async for one in reply.content:
                news = json.loads(one)
                if news["type"] == "words":
                    text += news["text"]
                    ready, at = sentences(text[spoken:])
                    spoken += at
                    for sentence in ready:
                        aloud.put_nowait(sentence)
                elif news["type"] == "ignored":  # another device heard the same and answers
                    self.desk.show.set(mood="rest", heard="")
                elif news["type"] == "done":
                    text = text or news["command"]["result"]["text"]
        aloud.put_nowait(text[spoken:])
        aloud.put_nowait(None)

    async def _speak(self, aloud: asyncio.Queue) -> None:
        """Every sentence as soon as it is written, not faster than it is heard."""
        ends = 0.0
        try:
            while (words := await aloud.get()) is not None:
                for piece in re.findall(rf".{{1,{LONGEST_SENTENCE}}}(?:\s|$)", glasses.plain(words).replace("\n", " ")):
                    thin, rest = None, b""
                    async with contextlib.aclosing(self.desk.voice(piece.strip())) as sounds:
                        async for rate, sound in sounds:
                            thin = thin or Thinner(rate)
                            rest += thin.add(sound)
                            self.desk.show.speaks(True)
                            while len(rest) >= PIECE:
                                now = time.monotonic()
                                ends = max(ends, now) + PIECE / 32_000
                                await self.send(rest[:PIECE])
                                rest = rest[PIECE:]
                                if ends - now > AHEAD:
                                    await asyncio.sleep(ends - now - AHEAD)
            await asyncio.sleep(max(0, ends - time.monotonic()))
        except LinkError as problem:
            logging.info("The pendant stays silent: %s", problem)
        finally:
            self.desk.show.speaks(False)

    def about(self) -> dict | None:
        """For the list of your devices."""
        if not self.state or time.time() - self.at > 120:
            return None
        battery = int(self.state.get("battery", -1))
        return {"percent": battery if battery >= 0 else None, "charging": self.state.get("charging") == "1", "at": self.at}


async def on_the_cable(mac: Link, desk: Desk, there: dict[str, Pendant]) -> None:
    """The pendant on the Mac's cable, as long as Cauta runs. The Mac only passes bytes on."""
    while True:
        number, pendant, work = None, None, None
        try:
            number, answers = mac.open()
            mac.send(number, {"do": "pendant"})
            cut = Cutter()
            while "pendant" in (news := await answers.get()):
                if not news["pendant"]:  # the cable was pulled out
                    if pendant:
                        work.cancel()
                        await pendant.end()
                        pendant = there.pop("cable", None) and None
                    continue
                if pendant is None:
                    cut, line_ = Cutter(), number

                    async def send(what: str | bytes, line_=line_) -> None:
                        mac.send(line_, {"to_pendant": base64.b64encode(framed(what) if isinstance(what, bytes) else what.encode() + b"\n").decode()})

                    pendant = there["cable"] = Pendant(desk, send, "cable")
                    work = asyncio.create_task(pendant.run())
                    logging.info("The pendant is on the Mac's cable")
                for what in cut.add(base64.b64decode(news["pendant"])):
                    await pendant.take(what)
        except LinkError:
            pass
        except Exception:
            logging.exception("The pendant's line failed")
        finally:
            there.pop("cable", None)
            if work:
                work.cancel()
            if pendant:
                await pendant.end()
            if number is not None:
                mac.close(number)
                if mac.connected:
                    with contextlib.suppress(LinkError):
                        mac.send(number, {"skip": True})
        await asyncio.sleep(3)  # the Mac sleeps, or its programs are older
