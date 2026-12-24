"""A line to a helper on another machine: the Mac, or a Jetson.

The helper connects out to the Pi over SSH and joins a private socket here through core/bridge.py,
so there is no open port and no extra password. Each message is one line of JSON with a number.
"""

import asyncio
import json
import time
from pathlib import Path


class LinkError(Exception):
    """The helper could not do it. The message is safe to show on the page."""


class Link:
    def __init__(self, socket: Path, name: str):
        self.socket = socket
        self.name = name  # for messages, such as "Your Mac"
        self.server: asyncio.Server | None = None
        self.helper: asyncio.StreamWriter | None = None
        self.waiting: dict[int, asyncio.Queue] = {}
        self.count = 0
        self.left = time.monotonic()  # when it was last here. A helper comes back by itself within seconds
        self.always = {}  # goes along with every message, such as the owner's Chrome profile

    @property
    def connected(self) -> bool:
        return self.helper is not None

    async def start(self) -> None:
        self.socket.unlink(missing_ok=True)
        self.server = await asyncio.start_unix_server(self._listen, self.socket, limit=32 * 1024 * 1024)
        self.socket.chmod(0o600)

    async def stop(self) -> None:
        if self.server:
            self.server.close()
        if self.helper:
            self.helper.close()

    async def ask(self, message: dict, seconds: float = 30) -> dict:
        """Send one message and wait for its answer."""
        number, answers = self.open()
        try:
            self.send(number, message)
            async with asyncio.timeout(seconds):
                answer = await answers.get()
        except TimeoutError:
            raise LinkError(f"{self.name} did not answer") from None
        except asyncio.CancelledError:
            if self.connected:
                self.send(number, {"skip": True})  # nobody waits for it now
            raise
        finally:
            self.close(number)
        if "error" in answer:
            raise LinkError(str(answer["error"])[:300])
        return answer

    def open(self) -> tuple[int, asyncio.Queue]:
        """Start a longer exchange. Its answers arrive in the queue, until close()."""
        if not self.connected:
            raise LinkError(f"{self.name} is not connected")
        self.count += 1
        self.waiting[self.count] = asyncio.Queue()
        return self.count, self.waiting[self.count]

    def send(self, number: int, message: dict) -> None:
        if not self.connected:
            raise LinkError(f"{self.name} disconnected")
        self.helper.write(json.dumps({"id": number, **self.always, **message}).encode() + b"\n")

    def close(self, number: int) -> None:
        self.waiting.pop(number, None)

    async def _listen(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self.helper:
            self.helper.close()  # the newest connection wins
        self.helper = writer
        try:
            async for line in reader:
                message = json.loads(line)
                if answers := self.waiting.get(message.get("id")):
                    answers.put_nowait(message)
        except (ConnectionError, ValueError):
            pass
        finally:
            if self.helper is writer:
                self.helper, self.left = None, time.monotonic()
                for answers in self.waiting.values():
                    answers.put_nowait({"error": f"{self.name} disconnected"})
            writer.close()
