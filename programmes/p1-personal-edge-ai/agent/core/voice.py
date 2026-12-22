"""Cauta's natural voice. The Mac makes the speech; the Pi asks for it and passes it to the page.

The Mac connects out to the Pi over SSH and joins this socket through core/bridge.py, so there is
no open port and no extra password. Each message is one line of JSON.
"""

import asyncio
import base64
import json
from pathlib import Path

LONGEST_SECONDS = 60
MAX_LENGTH = 600  # characters in one piece; the page sends a long answer in several pieces


class VoiceError(Exception):
    """No speech was made. The message is safe to show on the page."""


class Voice:
    def __init__(self, socket: Path):
        self.socket = socket
        self.server: asyncio.Server | None = None
        self.mac: asyncio.StreamWriter | None = None
        self.waiting: dict[int, asyncio.Future] = {}
        self.count = 0

    async def start(self) -> None:
        self.socket.unlink(missing_ok=True)
        self.server = await asyncio.start_unix_server(self._listen, self.socket, limit=32 * 1024 * 1024)
        self.socket.chmod(0o600)

    async def stop(self) -> None:
        if self.server:
            self.server.close()
        if self.mac:
            self.mac.close()

    async def say(self, text: str) -> bytes:
        """Returns the speech as a WAV file."""
        if self.mac is None:
            raise VoiceError("The natural voice is not connected. Is the Mac on?")
        self.count += 1
        number, done = self.count, asyncio.get_running_loop().create_future()
        self.waiting[number] = done
        try:
            self.mac.write(json.dumps({"id": number, "text": text}).encode() + b"\n")
            async with asyncio.timeout(LONGEST_SECONDS):
                return await done
        except (TimeoutError, ConnectionError):
            raise VoiceError("The Mac did not answer") from None
        finally:
            del self.waiting[number]
            if self.mac and done.cancelled():
                self.mac.write(json.dumps({"skip": number}).encode() + b"\n")  # nobody waits for it now

    async def _listen(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self.mac:
            self.mac.close()  # the newest connection wins
        self.mac = writer
        try:
            async for line in reader:
                message = json.loads(line)
                done = self.waiting.get(message.get("id"))
                if done is None or done.done():
                    continue
                if "audio" in message:
                    done.set_result(base64.b64decode(message["audio"]))
                else:
                    done.set_exception(VoiceError("The voice could not say this"))
        except (ConnectionError, ValueError):
            pass
        finally:
            if self.mac is writer:
                self.mac = None
                for done in self.waiting.values():
                    if not done.done():
                        done.set_exception(VoiceError("The Mac disconnected"))
            writer.close()
