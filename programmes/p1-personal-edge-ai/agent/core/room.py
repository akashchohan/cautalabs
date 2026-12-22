"""The webcam's microphone, plugged into the Pi. It is open only while something listens to it. Nothing is kept here."""

import asyncio
from array import array
from collections.abc import AsyncIterator, Awaitable, Callable

# 16,000 samples a second is what the hearing programs want. A piece is a tenth of a second.
COMMAND = ("ffmpeg", "-nostdin", "-loglevel", "error", "-f", "alsa", "-channels", "1", "-sample_rate", "48000",
           "-i", "hw:CARD=PIXY", "-ar", "16000", "-ac", "1", "-f", "s16le", "-flush_packets", "1", "-")  # fmt: skip
PIECE = 3200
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
