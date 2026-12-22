"""The webcam. It is on only while someone looks at it, and nothing is recorded.

The camera turns only while it is on, so moving it also switches it on for a few seconds.
"""

import asyncio
import re
from contextlib import asynccontextmanager

from core import tracking

DEVICE = "/dev/video0"
DEGREE = 3600  # the camera counts in 3600ths of a degree
WARM_UP_FRAMES = 10  # the first frames are dark while it adjusts to the light
STAY_ON_SECONDS = 4
# Directions are as seen in the picture: "right" brings what is at the right edge to the middle.
LIMITS = {"right": (-150, 150), "up": (-90, 90), "zoom": (100, 150)}
START = {"right": 0, "up": 0, "zoom": 100}
# One press or one short command: which value changes, and by how much.
STEPS = {
    "left": {"right": -20},
    "right": {"right": 20},
    "up": {"up": 10},
    "down": {"up": -10},
    "in": {"zoom": 10},
    "out": {"zoom": -10},
}
DIRECTIONS = (*STEPS, "centre", "track", "untrack")


class CameraError(Exception):
    """The camera could not do it. The message is safe to show on the page."""


class Camera:
    def __init__(self):
        self.position = dict(START)
        self.frame = b""
        self.count = 0  # frames since it was switched on
        self.problem = ""
        self.users = 0
        self.process: asyncio.subprocess.Process | None = None
        self.reader: asyncio.Task | None = None
        self.news = asyncio.Condition()
        self.starting = asyncio.Lock()
        self.moving = asyncio.Lock()
        self.tracking = False  # following a person, with the camera's own tracking

    @asynccontextmanager
    async def on(self):
        """Keep the camera on inside this block. It goes off a little after the last user."""
        self.users += 1
        try:
            async with self.starting:
                if self.reader is None or self.reader.done():
                    await self._switch_on()
            yield
        finally:
            self.users -= 1
            self._switch_off_soon()

    async def next_frame(self, at_least: int = 1) -> bytes:
        """Wait for a frame newer than now, and at least this many after switching on."""
        wanted = max(self.count + 1, at_least)
        try:
            async with self.news, asyncio.timeout(8):
                await self.news.wait_for(lambda: self.problem or self.count >= wanted)
        except TimeoutError:
            raise CameraError("The camera did not answer") from None
        if self.problem:
            raise CameraError(self.problem)
        return self.frame

    async def photo(self) -> bytes:
        async with self.on():
            return await self.next_frame(WARM_UP_FRAMES)

    async def move(self, direction: str) -> None:
        """One step in a direction, back to the middle, or tracking on and off."""
        if direction in ("track", "untrack"):
            await self.track(direction == "track")
        elif direction == "centre":
            await self.aim(**START, relative=False)
        else:
            await self.aim(**STEPS[direction])

    async def aim(self, right=None, up=None, zoom=None, relative: bool = True) -> None:
        """Point anywhere, in degrees. relative: count from where it points now."""
        wanted = {"right": right, "up": up, "zoom": zoom}
        if self.tracking:
            await self.track(False)  # or it would turn straight back to the person
        async with self.on(), self.moving:
            await self.next_frame()  # it is awake now
            changes = {}
            for name, value in wanted.items():
                if value is not None:
                    lowest, highest = LIMITS[name]
                    value = round(value) + (self.position[name] if relative else 0)
                    changes[name] = max(lowest, min(highest, value))
            if not changes:
                return
            furthest = max(abs(changes[n] - self.position[n]) for n in changes)
            await self._set(changes)
            self.position.update(changes)
            await asyncio.sleep(turn_seconds(furthest))

    async def track(self, on: bool) -> None:
        """Follow a person. The camera must stay on for this, until it is told to stop."""
        if on == self.tracking:
            return
        if on:
            self.users += 1  # keeps it on, like someone watching
        try:
            async with self.on(), self.moving:
                await self.next_frame()
                await self._set_tracking(on)
                self.tracking = on
        except BaseException:
            if on:
                self.users -= 1
            raise
        if not on:
            self.users -= 1
            self._switch_off_soon()

    async def _set_tracking(self, on: bool) -> None:
        for attempt in (1, 2):
            try:
                now = await asyncio.to_thread(tracking.set_tracking, on)
                await self.next_frame()  # changing the mode sometimes stops the pictures
                if now == on:
                    return
            except tracking.TrackingError as error:
                raise CameraError(str(error)) from error
            except CameraError:
                if attempt == 2:
                    raise
            async with self.starting:
                if self.reader.done():
                    await self._switch_on(restore=False)
                    await self.next_frame()
        raise CameraError("The camera did not change its tracking mode")

    def state(self) -> dict:
        return {**self.position, "tracking": self.tracking}

    async def close(self) -> None:
        self.users, self.tracking = 0, False
        self._switch_off_if_unused()
        if self.reader:
            await self.reader

    def _switch_off_soon(self) -> None:
        if self.users == 0:
            asyncio.get_running_loop().call_later(STAY_ON_SECONDS, self._switch_off_if_unused)

    async def _switch_on(self, restore: bool = True) -> None:
        self.count, self.problem = 0, ""
        self.process = await _start(
            "ffmpeg", "-loglevel", "error", "-f", "v4l2", "-input_format", "mjpeg",
            "-video_size", "1280x720", "-framerate", "30", "-i", DEVICE,
            "-c", "copy", "-f", "mpjpeg", "-",
        )  # fmt: skip
        self.reader = asyncio.create_task(self._read(self.process))
        if restore and self.tracking:  # it stopped by itself while following someone
            await self.next_frame()
            await asyncio.to_thread(tracking.set_tracking, True)
        elif restore and self.position != START:  # it may have gone back to the middle
            await self.next_frame()
            await self._set(self.position)
            await asyncio.sleep(turn_seconds(20))

    def _switch_off_if_unused(self) -> None:
        if self.users == 0 and self.process and self.process.returncode is None:
            self.process.terminate()

    async def _read(self, process: asyncio.subprocess.Process) -> None:
        try:
            while True:
                heading = await process.stdout.readuntil(b"\r\n\r\n")
                size = re.search(rb"Content-length: (\d+)", heading, re.IGNORECASE)
                self.frame = await process.stdout.readexactly(int(size[1]))
                self.count += 1
                async with self.news:
                    self.news.notify_all()
        except asyncio.IncompleteReadError:
            words = (await process.stderr.read()).decode(errors="replace")
            await process.wait()
            self.problem = _explain(words)
            async with self.news:
                self.news.notify_all()

    async def _set(self, changes: dict[str, int]) -> None:
        # The camera's own "pan" counts the other way round.
        names = {"right": ("pan", -DEGREE), "up": ("tilt", DEGREE), "zoom": ("zoom", 1)}
        values = ",".join(f"{names[n][0]}_absolute={v * names[n][1]}" for n, v in changes.items())
        process = await _start("v4l2-ctl", "-d", DEVICE, f"--set-ctrl={values}")
        _, words = await process.communicate()
        if process.returncode:
            raise CameraError(_explain(words.decode(errors="replace")))


def turn_seconds(degrees: float) -> float:
    return 1.5 + degrees / 60


async def _start(*command: str) -> asyncio.subprocess.Process:
    try:
        return await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as error:
        raise CameraError(f"{command[0]} is not installed") from error


def _explain(words: str) -> str:
    if "denied" in words:
        return "Cauta is not allowed to use the camera yet"
    if "busy" in words:
        return "Another program is using the camera"
    return "The camera is not plugged in or has stopped"
