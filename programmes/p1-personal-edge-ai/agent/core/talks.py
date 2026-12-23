"""Long talks, such as a meeting, written down on the owner's own machines: who said what, in English, and the sound.

The device that listens keeps every second itself first and sends it when there is a network, now or tomorrow. So a talk
here only grows: the device asks "what do you have?" and goes on from there. The words are made at their own pace: live, or
a few times faster when the sound comes late, or when the Mac with the ears was away. At the end the Mac gets the folder
~/Cauta/Talks, and then the sound leaves the Pi. The text stays as a memory file.
Nothing of it goes to a cloud, unless the owner asks Cauta about it later.
"""

import asyncio
import base64
import json
import logging
import os
import re
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from core.link import Link, LinkError
from core.memory import LONGEST_FILE, Memory

SECOND = 16000 * 2  # bytes of sound
STEP = SECOND // 10  # how much the ears get at a time
SPEED = 3  # times faster than life, for sound that comes late: the ears must stay free for questions
PIECE = 768 * 1024  # bytes of sound in one message to the Mac
FORGOTTEN = 24 * 3600  # a talk without an end and without news for this long is over
LONGEST = 8 * 3600 * SECOND
NAME = re.compile(r"20\d\d-\d\d-\d\d \d\d\.\d\d\.\d\d")


class Talk:
    def __init__(self, folder: Path):
        self.folder, self.name = folder, folder.name
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.sound, self.words, self.end = folder / "sound.pcm", folder / "lines.jsonl", folder / "finished"
        self.lines = [json.loads(line) for line in self.words.read_text().splitlines()] if self.words.exists() else []
        self.size = self.sound.stat().st_size if self.sound.exists() else 0
        self.finished = self.end.exists()
        self.news = asyncio.Event()  # more sound, or the end
        self.last = time.monotonic()
        self.device: object | None = None  # the line the sound comes in on
        self.tell: Callable[[dict], None] = lambda news: None

    def hear(self, piece: bytes) -> None:
        piece = piece[: max(0, LONGEST - self.size)]
        with open(os.open(self.sound, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600), "ab") as file:
            file.write(piece)
        self.size += len(piece)
        self.last = time.monotonic()
        self.news.set()

    def finish(self) -> None:
        self.end.touch()
        self.finished = True
        self.news.set()

    def piece(self, at: int, size: int) -> bytes:
        with open(self.sound, "rb") as file:
            file.seek(at)
            return file.read(min(size, self.size - at))

    def write(self, line: dict) -> None:
        self.lines.append(line)
        with open(os.open(self.words, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600), "a") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")
        self.tell({"line": line})

    def text(self) -> str:
        began, length = datetime.strptime(self.name, "%Y-%m-%d %H.%M.%S"), self.size // SECOND
        spoken = sorted(self.lines, key=lambda line: line["at"])
        who = ", ".join(dict.fromkeys(line["who"] for line in spoken if "said" in line))
        parts = [f"# Talk on {began:%A}, {began.day} {began:%B %Y}, {began:%H:%M}", "", f"{_clock(length)} long. {who}", ""]
        for line in spoken:
            if "said" not in line:
                parts += [f"★ You marked this moment ({_clock(line['at'])})", ""]
                continue
            parts.append(f"**{line['who']}** ({_clock(line['at'])}): {line.get('english') or line['said']}")
            if line.get("english"):
                parts.append(f"> {line['language']}: {line['said']}")
            parts.append("")
        return "\n".join(parts)

    def remove(self) -> None:
        for file in (self.sound, self.words, self.end):
            file.unlink(missing_ok=True)
        self.folder.rmdir()


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 3600}:{int(seconds) // 60 % 60:02}:{int(seconds) % 60:02}"


class Talks:
    def __init__(self, folder: Path, memory: Memory, mac: Link, ears: Callable[[], Link], about: Callable[[], dict]):
        """ears: which ones to use now. about: what they should know, such as the owner's voice and the names in the memory."""
        self.folder, self.memory, self.mac, self.ears, self.about = folder, memory, mac, ears, about
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.delivered = folder / "delivered.txt"  # names, so a device that asks once more does not send it all again
        self.open: dict[str, Talk] = {}
        self.tasks: set[asyncio.Task] = set()

    def start(self) -> None:
        for folder in sorted(self.folder.iterdir()):  # from before a restart
            if folder.is_dir() and NAME.fullmatch(folder.name):
                self.get(folder.name)

    def stop(self) -> None:
        for task in self.tasks:
            task.cancel()

    def is_delivered(self, name: str) -> bool:
        return self.delivered.exists() and name in self.delivered.read_text().splitlines()

    def get(self, name: str) -> Talk:
        """The talk of that name, new or already begun. From now on somebody takes care of it."""
        if not NAME.fullmatch(name):
            raise ValueError("That is not the name of a talk")
        if name not in self.open:
            self.open[name] = talk = Talk(self.folder / name)
            task = asyncio.create_task(self._care(talk))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        return self.open[name]

    async def _care(self, talk: Talk) -> None:
        """From the first sound until the Mac has it all."""
        await self._write_along(talk)
        text = talk.text()
        if talk.lines or talk.size > 3 * SECOND:
            file = self.memory.write(f"files/Talk {talk.name}.md", text[: LONGEST_FILE - 1])
            talk.tell({"written": file, "seconds": talk.size // SECOND, "mac": self.mac.connected})
            for wait in (5, 30, *[60] * 10**6):
                try:
                    await self.to_mac(talk, text)
                    break
                except (LinkError, OSError) as error:
                    logging.info("The talk %s waits: %s", talk.name, error)
                    await asyncio.sleep(wait)
        with open(self.delivered, "a") as file:
            file.write(talk.name + "\n")
        talk.remove()
        del self.open[talk.name]
        talk.tell({"delivered": True})

    async def _write_along(self, talk: Talk) -> None:
        while not (talk.finished and not talk.size):
            at = max((round(line["to"] * SECOND / 2) * 2 for line in talk.lines if "to" in line), default=0)
            try:
                if await self._with_ears(talk, at):
                    return
            except LinkError as error:
                logging.info("Nobody writes the talk %s down now: %s", talk.name, error)
                talk.tell({"warning": "The words come later. The sound is safe."})
            await asyncio.sleep(5)

    async def _with_ears(self, talk: Talk, at: int) -> bool:
        """Give the sound from there on to the ears until the talk is over. Returns whether they heard it all."""
        ears, began = self.ears(), at / SECOND
        number, words = ears.open()
        reading = asyncio.create_task(self._take(talk, words, began))
        try:
            ears.send(number, self.about())
            ears.send(number, {"write_down": True})
            while not reading.done():
                talk.news.clear()
                if piece := talk.piece(at, STEP) if at < talk.size else b"":
                    ears.send(number, {"audio": base64.b64encode(piece).decode()})
                    at += len(piece)
                    if talk.size - at > 2 * SECOND:
                        await asyncio.sleep(len(piece) / SECOND / SPEED)
                elif talk.finished:
                    ears.send(number, {"last_words": True})
                    async with asyncio.timeout(90):
                        await reading
                elif time.monotonic() - talk.last > FORGOTTEN:
                    talk.finish()
                else:
                    try:
                        async with asyncio.timeout(60):
                            await talk.news.wait()
                    except TimeoutError:
                        pass
            return await reading
        except TimeoutError:
            raise LinkError("The ears did not finish") from None
        finally:
            reading.cancel()
            if ears.connected:
                ears.send(number, {"end": True})
            ears.close(number)

    async def _take(self, talk: Talk, words: asyncio.Queue, began: float) -> bool:
        while True:
            news = await words.get()
            if "said" in news:
                talk.write({**{name: news[name] for name in ("said", "who", "language", "english") if name in news}, "at": round(news["at"] + began, 1), "to": round(news["to"] + began, 1)})
            elif "partial" in news and next((line["language"] for line in reversed(talk.lines) if "said" in line), "English") == "English":
                # The quick words are English only; in another language they would be nonsense.
                talk.tell({"partial": news["partial"]})
            elif "error" in news:
                raise LinkError(news["error"])
            elif "over" in news:
                return True

    async def to_mac(self, talk: Talk, text: str) -> None:
        for at in range(0, talk.size, PIECE):
            sound = base64.b64encode(talk.piece(at, PIECE)).decode()
            await self.mac.ask({"do": "talk", "name": talk.name, "at": at, "sound": sound}, 60)
        await self.mac.ask({"do": "talk", "name": talk.name, "size": talk.size, "text": text}, 700)
