"""Microphones that need no page: the webcam's on the Pi, and the Cauta Ear on the Mac's cable. Open only while something
listens to them. Nothing is kept here."""

import asyncio
import base64
from array import array
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import aclosing

from core.link import Link, LinkError

# 16,000 samples a second is what the hearing programs want. A piece is a tenth of a second.
COMMAND = ("ffmpeg", "-nostdin", "-loglevel", "error", "-f", "alsa", "-channels", "1", "-sample_rate", "48000",
           "-i", "hw:CARD=PIXY", "-ar", "16000", "-ac", "1", "-f", "s16le", "-flush_packets", "1", "-")  # fmt: skip
PIECE = 3200
EAR, WEBCAM = "Cauta Ear", "Webcam"
AWAY = 1.5  # seconds without a sound from the Cauta Ear: then the webcam helps out
BEHIND = 20  # pieces a slow listener may be late; then it loses the oldest


class RoomError(Exception):
    """The microphone could not be opened. The message is safe to show on the page."""


def loudness(piece: bytes) -> float:
    """0 is silent, 1 is as loud as it gets."""
    samples = array("h", piece)
    return (sum(s * s for s in samples) / max(1, len(samples))) ** 0.5 / 32768


class RoomMicrophone:
    def __init__(self, command: tuple[str, ...] = COMMAND):
        self.command = command
        self.prepare: Callable[[], Awaitable[None]] | None = None  # done each time before it opens
        self.listeners: set[asyncio.Queue] = set()
        self.reader: asyncio.Task | None = None

    async def listen(self) -> AsyncIterator[bytes]:
        """Its sound from now on. Several may listen at once; after the last one it is closed."""
        mine: asyncio.Queue = asyncio.Queue()
        self.listeners.add(mine)
        try:
            if self.reader is None or self.reader.done():
                self.reader = asyncio.create_task(self._read())
            while (piece := await mine.get()) is not None:
                yield piece
            raise RoomError("The webcam's microphone is not plugged into the Pi, or another program uses it")
        finally:
            self.listeners.discard(mine)
            if not self.listeners and self.reader:
                self.reader.cancel()
                self.reader = None

    async def _read(self) -> None:
        process = None
        try:
            if self.prepare:
                await self.prepare()
            process = await asyncio.create_subprocess_exec(
                *self.command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
            )
            while True:
                piece = await process.stdout.readexactly(PIECE)
                for listener in self.listeners:
                    if listener.qsize() >= BEHIND:
                        listener.get_nowait()
                    listener.put_nowait(piece)
        except (OSError, asyncio.IncompleteReadError):
            for listener in self.listeners:
                listener.put_nowait(None)
        finally:
            if process and process.returncode is None:
                process.kill()


async def nearest(mac: Link, webcam: RoomMicrophone) -> AsyncIterator[tuple[str, bytes]]:
    """The Cauta Ear, because it is close to you, and the webcam while the board is not on the Mac's cable."""
    pieces: asyncio.Queue = asyncio.Queue()
    spare: asyncio.Task | None = None

    async def from_ear() -> None:
        while True:
            number = None
            try:
                number, answers = mac.open()
                mac.send(number, {"do": "ear"})
                while "ear" in (news := await answers.get()):
                    pieces.put_nowait((EAR, base64.b64decode(news["ear"])))
            except LinkError:
                pass
            finally:
                if number is not None:
                    mac.close(number)
                    if mac.connected:
                        mac.send(number, {"skip": True})
            await asyncio.sleep(3)  # the Mac sleeps, or its programs are older

    async def from_webcam() -> None:
        try:
            async with aclosing(webcam.listen()) as sound:
                async for piece in sound:
                    pieces.put_nowait((WEBCAM, piece))
        except RoomError as error:
            pieces.put_nowait((WEBCAM, error))

    ear, heard = asyncio.create_task(from_ear()), asyncio.get_running_loop().time()
    try:
        while True:
            try:
                async with asyncio.timeout(AWAY):
                    who, piece = await pieces.get()
            except TimeoutError:
                who, piece = WEBCAM, None
            now = asyncio.get_running_loop().time()
            if who == EAR:
                heard = now
                if spare:
                    spare.cancel()
                    spare = None
            elif now - heard < AWAY:
                continue  # a last piece of the webcam
            elif isinstance(piece, RoomError):
                raise piece
            elif spare is None:
                spare = asyncio.create_task(from_webcam())
            while pieces.qsize() > BEHIND:
                pieces.get_nowait()
            if piece:
                yield who, piece
    finally:
        ear.cancel()
        if spare:
            spare.cancel()
