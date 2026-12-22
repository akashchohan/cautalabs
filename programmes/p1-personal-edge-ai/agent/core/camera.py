"""The webcam. It is on only while someone looks at it, and nothing is recorded.

The camera turns only while it is on, so moving it also switches it on for a few seconds.
"""

import asyncio
import re
from contextlib import asynccontextmanager

from core import tracking

DEVICE = "/dev/video0"
DEGREE = 3600  # the camera counts in 3600ths of a degree
VIEW, DETAIL = "2560x1440", "3840x2160"  # the camera is 4K; the full size is used only to look closer
# Which quarter of the full picture to cut out: how far from the left and from the top.
PARTS = {
    f"{high} {wide}".strip() or "middle": (x, y)
    for high, y in (("top", 0), ("", 0.25), ("bottom", 0.5))
    for wide, x in (("left", 0), ("", 0.25), ("right", 0.5))
}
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
        self.count = 0  # frames ever seen
        self.began = 0  # what the count was when it was last switched on
        self.size = VIEW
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
        wanted = max(self.count + 1, self.began + at_least)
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

    async def closer(self, part: str) -> bytes:
        """One quarter of the picture in the camera's full 4K, for small print and far away things."""
        x, y = PARTS[part]
        async with self.on():
            try:
                await self._change_size(DETAIL)
                photo = await self.next_frame(WARM_UP_FRAMES)
            finally:
                await self._change_size(VIEW)
        cut = f"crop=iw/2:ih/2:iw*{x}:ih*{y}"
        process = await _start("ffmpeg", "-loglevel", "error", "-f", "mjpeg", "-i", "-", "-vf", cut, "-q:v", "2", "-f", "mjpeg", "-", send=True)
        picture, words = await process.communicate(photo)
        if process.returncode or not picture:
            raise CameraError("The picture could not be cut out")
        return picture

    async def _change_size(self, size: str) -> None:
        """Start the camera again in another size. A live view that is open just carries on."""
        async with self.starting:
            old, self.process, self.size = self.process, None, size
            if old and old.returncode is None:
                old.terminate()
                await old.wait()
            await self._switch_on()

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
        self.began, self.problem = self.count, ""
        self.process = await _start(
            "ffmpeg", "-loglevel", "error", "-f", "v4l2", "-input_format", "mjpeg",
            "-video_size", self.size, "-framerate", "30", "-i", DEVICE,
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
            if process is not self.process:
                return  # it was only changing its size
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


async def _start(*command: str, send: bool = False) -> asyncio.subprocess.Process:
    try:
        return await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE if send else asyncio.subprocess.DEVNULL,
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
