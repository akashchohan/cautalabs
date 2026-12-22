"""The webcam. It is on only while someone looks at it, and nothing is recorded.

The camera turns only while it is on, so moving it also switches it on for a few seconds.
"""

import asyncio
import re
from contextlib import asynccontextmanager

DEVICE = "/dev/video0"
DEGREE = 3600  # the camera counts in 3600ths of a degree
WARM_UP_FRAMES = 10  # the first frames are dark while it adjusts to the light
TURN_SECONDS = 2  # measured on the EMEET Pixy
STAY_ON_SECONDS = 4
# move: (which control, how far, lowest, highest)
MOVES = {
    "left": ("pan_absolute", -20 * DEGREE, -150 * DEGREE, 150 * DEGREE),
    "right": ("pan_absolute", 20 * DEGREE, -150 * DEGREE, 150 * DEGREE),
    "up": ("tilt_absolute", 10 * DEGREE, -90 * DEGREE, 90 * DEGREE),
    "down": ("tilt_absolute", -10 * DEGREE, -90 * DEGREE, 90 * DEGREE),
    "in": ("zoom_absolute", 10, 100, 150),
    "out": ("zoom_absolute", -10, 100, 150),
}
START = {"pan_absolute": 0, "tilt_absolute": 0, "zoom_absolute": 100}
DIRECTIONS = (*MOVES, "centre")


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
            if self.users == 0:
                asyncio.get_running_loop().call_later(STAY_ON_SECONDS, self._switch_off_if_unused)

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
        async with self.on(), self.moving:
            await self.next_frame()  # it is awake now
            if direction == "centre":
                changes = dict(START)
            else:
                control, amount, lowest, highest = MOVES[direction]
                changes = {control: max(lowest, min(highest, self.position[control] + amount))}
            await self._set(changes)
            self.position.update(changes)

    async def look(self, direction: str) -> bytes:
        """Move, wait until it has turned, and take a photo."""
        async with self.on():
            await self.move(direction)
            await asyncio.sleep(TURN_SECONDS)
            return await self.photo()

    async def close(self) -> None:
        self.users = 0
        self._switch_off_if_unused()
        if self.reader:
            await self.reader

    async def _switch_on(self) -> None:
        self.count, self.problem = 0, ""
        self.process = await _start(
            "ffmpeg", "-loglevel", "error", "-f", "v4l2", "-input_format", "mjpeg",
            "-video_size", "1280x720", "-framerate", "30", "-i", DEVICE,
            "-c", "copy", "-f", "mpjpeg", "-",
        )  # fmt: skip
        self.reader = asyncio.create_task(self._read(self.process))
        if self.position != START:  # it may have gone back to the middle while it was off
            await self.next_frame()
            await self._set(self.position)
            await asyncio.sleep(TURN_SECONDS)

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
        values = ",".join(f"{name}={value}" for name, value in changes.items())
        process = await _start("v4l2-ctl", "-d", DEVICE, f"--set-ctrl={values}")
        _, words = await process.communicate()
        if process.returncode:
            raise CameraError(_explain(words.decode(errors="replace")))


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
