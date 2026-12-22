"""The webcam. It is on only while someone looks at it, and nothing is recorded.

The camera turns only while it is on, so moving it also switches it on for a few seconds.
"""

import asyncio
import logging
import re
from contextlib import asynccontextmanager

from core.gimbal import Gimbal, GimbalError

DEVICE = "/dev/video0"
SIZE = "3840x2160"  # everything the camera has, which it gives 30 times a second
# Which quarter of the full picture to cut out: how far from the left and from the top.
PARTS = {
    f"{high} {wide}".strip() or "middle": (x, y)
    for high, y in (("top", 0), ("", 0.25), ("bottom", 0.5))
    for wide, x in (("left", 0), ("", 0.25), ("right", 0.5))
}
WARM_UP_FRAMES = 10  # the first frames are dark while it adjusts to the light
STAY_ON_SECONDS = 4
# Directions are as seen in the picture: "right" brings what is at the right edge to the middle.
LIMITS = {"right": (-150, 150), "up": (-90, 90), "zoom": (100, 300)}  # the camera cannot zoom in 4K, so the pages and photos cut into the picture
START = {"right": 0, "up": 0, "zoom": 100}
# One press or one short command: which value changes, and by how much.
STEPS = {
    "left": {"right": -20},
    "right": {"right": 20},
    "up": {"up": 10},
    "down": {"up": -10},
    "in": {"zoom": 25},
    "out": {"zoom": -25},
}
DIRECTIONS = (*STEPS, "centre", "track", "untrack")
# Exposure, colour and focus by itself, everything else neutral. Another program had left it on a fixed exposure
# for a dark room and with a colour shift, and the camera remembers that. So they are set each time it switches on.
PICTURE = (
    "auto_exposure=3,white_balance_automatic=1,focus_automatic_continuous=1,brightness=128,contrast=128,"
    "saturation=128,hue=128,gamma=128,sharpness=128,backlight_compensation=1,zoom_absolute=100"
)
FASTEST = {"right": 60, "up": 45, "zoom": 90}  # degrees (or percent) a second
SPEEDS_UP = 160  # how quickly it gets going, in degrees a second, each second
SLOWS_DOWN = 450  # letting go should stop it almost at once
BEAT = 0.04  # while steered by hand, the speed is adjusted 25 times a second
HOLD_SECONDS = 0.8  # steering stops by itself when the page has been silent for this long


class CameraError(Exception):
    """The camera could not do it. The message is safe to show on the page."""


class Camera:
    def __init__(self):
        self.position = dict(START)
        self.frame = b""
        self.count = 0  # frames ever seen
        self.began = 0  # what the count was when it was last switched on
        self.problem = ""
        self.users = 0
        self.process: asyncio.subprocess.Process | None = None
        self.reader: asyncio.Task | None = None
        self.news = asyncio.Condition()
        self.starting = asyncio.Lock()
        self.gimbal = Gimbal()
        self.wanted = dict.fromkeys(FASTEST, 0.0)  # steering by hand: how fast it should go now
        self.steered = 0.0  # when the page last said so
        self.gliding: asyncio.Task | None = None
        self.arriving: asyncio.Task | None = None  # watches a turn until it is there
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
        """What the live view shows, so a zoomed picture is cut out."""
        async with self.on():
            photo = await self.next_frame(WARM_UP_FRAMES)
        return photo if self.position["zoom"] == 100 else await self._cut(photo, 1, 0, 0)

    async def closer(self, part: str) -> bytes:
        """One quarter of the picture in the camera's full 4K, for small print and far away things."""
        x, y = PARTS[part]
        async with self.on():
            photo = await self.next_frame(WARM_UP_FRAMES)
        return await self._cut(photo, 0.5, x, y)

    async def _cut(self, photo: bytes, share: float, x: float, y: float) -> bytes:
        """A share of what the zoom shows, which is the middle of the whole picture."""
        shown = 100 / self.position["zoom"]
        left, top = ((1 - shown) / 2 + shown * part for part in (x, y))
        cut = f"crop=iw*{shown * share:.4f}:ih*{shown * share:.4f}:iw*{left:.4f}:ih*{top:.4f}"
        process = await _start("ffmpeg", "-loglevel", "error", "-f", "mjpeg", "-i", "-", "-vf", cut, "-q:v", "2", "-f", "mjpeg", "-", send=True)
        picture, words = await process.communicate(photo)
        if process.returncode or not picture:
            raise CameraError("The picture could not be cut out")
        return picture

    async def move(self, direction: str, wait: bool = True) -> None:
        """One step in a direction, back to the middle, or tracking on and off."""
        if direction in ("track", "untrack"):
            await self.track(direction == "track")
        elif direction == "centre":
            await self.aim(**START, relative=False, wait=wait)
        else:
            await self.aim(**STEPS[direction], wait=wait)

    async def aim(self, right=None, up=None, zoom=None, relative: bool = True, wait: bool = True) -> None:
        """Point anywhere, in degrees. relative: count from where it points, or is turning to, now.
        wait: come back when it has arrived. Without it, the next aim takes over in mid-turn."""
        wanted = {"right": right, "up": up, "zoom": zoom}
        if self.tracking and (right, up) != (None, None):
            await self.track(False)  # or it would turn straight back to the person
        async with self.on():
            await self.next_frame()  # it is awake now
            await self._stop_steering()
            changes = {}
            for name, value in wanted.items():
                if value is not None:
                    lowest, highest = LIMITS[name]
                    value = round(value) + (self.position[name] if relative else 0)
                    changes[name] = max(lowest, min(highest, value))
            if "zoom" in changes:
                self.position["zoom"] = changes["zoom"]
            goals = {name: changes[name] for name in ("right", "up") if name in changes}
            before, self.position = self.position, {**self.position, **changes}
            if goals:
                await self._turn(goals, before, wait)

    async def _turn(self, goals: dict[str, float], start: dict[str, float], wait: bool) -> None:
        """Both motors arrive together, which looks like one movement."""
        ways = {name: abs(goal - start[name]) for name, goal in goals.items()}
        seconds = max(0.3, *(way / FASTEST[name] for name, way in ways.items()))
        speeds = {name: max(4, way / seconds) for name, way in ways.items()}
        self._forget_goal()
        await self._motors(self.gimbal.turn, goals, speeds)
        self.arriving = asyncio.create_task(self._arrive(goals, speeds, seconds + 2.5))
        if wait:
            await asyncio.wait([self.arriving])

    async def _arrive(self, goals: dict[str, float], speeds: dict[str, float], seconds: float) -> None:
        """Watch it turn, and push a motor again that stands still before its goal."""
        until, last, still = asyncio.get_running_loop().time() + seconds, None, 0
        try:
            while asyncio.get_running_loop().time() < until:
                await asyncio.sleep(0.05)
                now = await self._motors(self.gimbal.where)
                missing = {name: goal for name, goal in goals.items() if abs(now[name] - goal) >= 1}
                if not missing:
                    return
                still = still + 1 if last and all(abs(now[name] - last[name]) < 0.1 for name in missing) else 0
                if still >= 2:
                    await self._motors(self.gimbal.turn, missing, speeds)
                    still = 0
                last = now
        except CameraError as error:
            logging.warning("Turning: %s", error)

    def _forget_goal(self) -> None:
        if self.arriving:
            self.arriving.cancel()

    async def steer(self, **speeds: float) -> None:
        """Like a joystick: how fast to turn right and up and to zoom, from -1 to 1. Call it again and again while
        it is held. It speeds up and slows down gently, and stops by itself when the calls stop."""
        self.wanted = {name: FASTEST[name] * max(-1.0, min(1.0, speeds.get(name, 0))) for name in FASTEST}
        self.steered = asyncio.get_running_loop().time()
        if any(self.wanted.values()) and (self.gliding is None or self.gliding.done()):
            if self.tracking and (self.wanted["right"] or self.wanted["up"]):
                await self.track(False)
            self.gliding = asyncio.create_task(self._glide())

    async def _glide(self) -> None:
        loop, now, zoom = asyncio.get_running_loop(), dict.fromkeys(FASTEST, 0.0), float(self.position["zoom"])
        try:
            async with self.on():
                await self.next_frame()
                self._forget_goal()
                beats = 0
                while any(now.values()) or any(self.wanted.values()):
                    if loop.time() - self.steered > HOLD_SECONDS:
                        self.wanted = dict.fromkeys(FASTEST, 0.0)
                    before = dict(now)
                    for name, wish in self.wanted.items():
                        step = (SLOWS_DOWN if abs(wish) < abs(now[name]) else SPEEDS_UP) * BEAT
                        now[name] += max(-step, min(step, wish - now[name]))
                    turning = {name: speed for name, speed in now.items() if name != "zoom" and speed}
                    beats += 1
                    if any(now[name] != before[name] for name in turning) or (turning and beats % 8 == 0):
                        # The goal is the end of its reach; how fast it gets there is what is steered.
                        goals = {name: LIMITS[name][speed > 0] for name, speed in turning.items()}
                        await self._motors(self.gimbal.turn, goals, {name: abs(speed) for name, speed in turning.items()})
                    if stopped := [name for name in ("right", "up") if before[name] and not now[name]]:
                        place = await self._motors(self.gimbal.where)
                        rest = {name: place[name] for name in stopped}
                        await self._motors(self.gimbal.turn, rest, dict.fromkeys(stopped, 10))
                        self._forget_goal()
                        self.arriving = asyncio.create_task(self._arrive(rest, dict.fromkeys(stopped, 10), 1))
                    if now["zoom"]:
                        zoom = max(LIMITS["zoom"][0], min(LIMITS["zoom"][1], zoom + now["zoom"] * BEAT))
                        self.position["zoom"] = round(zoom)
                    await asyncio.sleep(BEAT)
                place = await self._motors(self.gimbal.where)
                self.position = {"right": round(place["right"]), "up": round(place["up"]), "zoom": round(zoom)}
        except CameraError as error:
            logging.warning("Steering stopped: %s", error)
            self.wanted = dict.fromkeys(FASTEST, 0.0)

    async def _stop_steering(self) -> None:
        self.wanted = dict.fromkeys(FASTEST, 0.0)
        if self.gliding and not self.gliding.done() and self.gliding is not asyncio.current_task():
            await self.gliding

    async def track(self, on: bool) -> None:
        """Follow a person. The camera must stay on for this, until it is told to stop."""
        if on == self.tracking:
            return
        await self._stop_steering()
        if on:
            self.users += 1  # keeps it on, like someone watching
        try:
            async with self.on():
                await self.next_frame()
                self._forget_goal()
                await self._set_tracking(on)
                self.tracking = on
                if not on:  # it now points wherever the person went
                    place = await self._motors(self.gimbal.where)
                    self.position |= {name: round(angle) for name, angle in place.items()}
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
                now = await self._motors(self.gimbal.follow, on)
                await self.next_frame()  # changing the mode sometimes stops the pictures
                if now == on:
                    return
            except CameraError:
                if attempt == 2:
                    raise
            async with self.starting:
                if self.reader.done():
                    await self._switch_on(restore=False)
                    await self.next_frame()
        raise CameraError("The camera did not change its tracking mode")

    async def _motors(self, do, *details):
        try:
            return await asyncio.to_thread(do, *details)
        except GimbalError as error:
            raise CameraError(str(error)) from error

    def state(self) -> dict:
        return {**self.position, "tracking": self.tracking}

    async def close(self) -> None:
        self.users, self.tracking = 0, False
        await self._stop_steering()
        self._forget_goal()
        self._switch_off_if_unused()
        if self.reader:
            await self.reader
        self.gimbal.close()

    def _switch_off_soon(self) -> None:
        if self.users == 0:
            asyncio.get_running_loop().call_later(STAY_ON_SECONDS, self._switch_off_if_unused)

    async def _switch_on(self, restore: bool = True) -> None:
        self.began, self.problem = self.count, ""
        self.process = await _start(
            "ffmpeg", "-loglevel", "error", "-f", "v4l2", "-input_format", "mjpeg",
            "-video_size", SIZE, "-framerate", "30", "-i", DEVICE,
            "-c", "copy", "-f", "mpjpeg", "-",
        )  # fmt: skip
        self.reader = asyncio.create_task(self._read(self.process))
        if not restore:
            return
        await self.next_frame()  # it takes settings only once it is awake
        await self._set(PICTURE)
        if self.tracking:  # it stopped by itself while following someone
            await self._motors(self.gimbal.follow, True)
        elif self.position != START:  # it may have gone back to the middle
            await self._turn({name: self.position[name] for name in ("right", "up")}, START, wait=True)

    def _switch_off_if_unused(self) -> None:
        if self.users == 0 and self.process and self.process.returncode is None:
            self.process.terminate()

    async def _read(self, process: asyncio.subprocess.Process) -> None:
        try:
            while True:
                heading = await process.stdout.readuntil(b"\r\n\r\n")
                size = re.search(rb"Content-length: (\d+)", heading, re.IGNORECASE)
                frame = await process.stdout.readexactly(int(size[1]))
                if not frame:  # in 4K the first four are empty. A page that gets one stays black and fills the memory
                    continue
                self.frame = frame
                self.count += 1
                async with self.news:
                    self.news.notify_all()
        except asyncio.IncompleteReadError:
            words = (await process.stderr.read()).decode(errors="replace")
            await process.wait()
            self.problem = _explain(words)
            async with self.news:
                self.news.notify_all()

    async def _set(self, controls: str) -> None:
        process = await _start("v4l2-ctl", "-d", DEVICE, f"--set-ctrl={controls}")
        _, words = await process.communicate()
        if process.returncode:
            raise CameraError(_explain(words.decode(errors="replace")))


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
