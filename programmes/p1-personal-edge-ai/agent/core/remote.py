"""The media keys of the owner's iPhone, over Bluetooth: play, pause and skip whatever plays there, in any app.

The iPhone gives them to a paired accessory (Apple Media Service). core/bluetooth.py is that accessory. It reaches as far as
Bluetooth does, about a room or two around the Pi, also while the phone is locked.
"""

import asyncio
import contextlib
import json
import logging
from pathlib import Path

PYTHON = "/usr/bin/python3"  # the Pi's own: it has D-Bus
KEYS = {"play": 0, "pause": 1, "toggle": 2, "next": 3, "previous": 4, "louder": 5, "quieter": 6}
ORDERS = (*KEYS, "now", "connect")
HOW = "On the iPhone, open Settings > Bluetooth and tap Cauta in the next 3 minutes, then Pair. You can say no to notifications."


class RemoteProblem(Exception):
    """The iPhone cannot be reached now. The message is safe to show."""


class Remote:
    def __init__(self):
        self.state = {"paired": False, "connected": False, "open": False, "playing": False, "app": "", "artist": "", "title": "", "battery": None}
        self.can: list[int] = []  # the keys that do something in the app that plays now
        self.process = self.task = None
        self.news = asyncio.Event()

    def start(self) -> None:
        if Path("/usr/bin/bluetoothctl").exists():
            self.task = asyncio.create_task(self.run())

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task

    async def run(self) -> None:
        while True:
            process = await asyncio.create_subprocess_exec(
                PYTHON, str(Path(__file__).with_name("bluetooth.py")), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            )  # fmt: skip
            self.process = process
            try:
                async for line in process.stdout:
                    self.hear(json.loads(line))
            finally:
                self.process = None
                self.state.update(connected=False, open=False)
                if process.returncode is None:
                    process.kill()
            await asyncio.sleep(30)

    def hear(self, news: dict) -> None:
        if problem := news.pop("problem", ""):
            logging.warning("The iPhone's media keys: %s", problem)
        self.can = news.pop("can", self.can)
        self.state.update({name: value for name, value in news.items() if name in self.state})
        if news.get("connected") is False:
            self.state.update(playing=False, app="", artist="", title="")
        self.news.set()

    def words(self) -> str:
        """What plays now, for people."""
        title = ", ".join(part for part in (self.state["title"], self.state["artist"]) if part) or self.state["app"]
        return f"{'' if self.state['playing'] else 'Paused: '}{title}" if title else "Nothing is playing on your iPhone."

    async def _tell(self, order: dict) -> None:
        if self.process is None:
            raise RemoteProblem("The Pi's Bluetooth is not ready")
        self.process.stdin.write(json.dumps(order).encode() + b"\n")
        await self.process.stdin.drain()

    async def press(self, order: str) -> str:
        if order == "connect":
            await self._tell({"pair": True})
            return HOW
        if not self.state["connected"]:
            raise RemoteProblem(
                "Your iPhone is too far from the Pi, or its Bluetooth is off" if self.state["paired"] else "Your iPhone is not connected yet. Say “connect my iPhone's music”"
            )
        if order == "now":
            return self.words()
        if order in ("next", "previous") and self.can and KEYS[order] not in self.can:
            raise RemoteProblem("What plays there has no next or previous")
        before = dict(self.state)
        self.news.clear()
        await self._tell({"key": KEYS[order]})
        if order in ("louder", "quieter"):
            return self.words()
        wanted = {"play": True, "pause": False, "toggle": not before["playing"]}.get(order)
        with contextlib.suppress(TimeoutError):  # the iPhone says by itself what has changed
            async with asyncio.timeout(1.5):
                while (self.state["title"] == before["title"]) if wanted is None else (self.state["playing"] is not wanted):
                    await self.news.wait()
                    self.news.clear()
        return self.words()
