"""The webcam: one photo when asked, and moving it. Nothing is recorded or streamed."""

import asyncio

DEVICE = "/dev/video0"
DEGREE = 3600  # the camera counts in 3600ths of a degree
# move: (which control, how far, lowest, highest). None means "back to the start".
MOVES = {
    "left": ("pan_absolute", -20 * DEGREE, -150 * DEGREE, 150 * DEGREE),
    "right": ("pan_absolute", 20 * DEGREE, -150 * DEGREE, 150 * DEGREE),
    "up": ("tilt_absolute", 10 * DEGREE, -90 * DEGREE, 90 * DEGREE),
    "down": ("tilt_absolute", -10 * DEGREE, -90 * DEGREE, 90 * DEGREE),
    "in": ("zoom_absolute", 10, 100, 150),
    "out": ("zoom_absolute", -10, 100, 150),
    "centre": None,
}
_one_at_a_time = asyncio.Lock()


class CameraError(Exception):
    """The camera could not do it. The message is safe to show on the page."""


async def _run(*command: str) -> bytes:
    try:
        process = await asyncio.create_subprocess_exec(
            *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
    except OSError as error:
        raise CameraError(f"{command[0]} is not installed") from error
    try:
        output, problem = await asyncio.wait_for(process.communicate(), 10)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise CameraError("The camera did not answer") from None
    if process.returncode:
        words = problem.decode(errors="replace").strip()
        if "denied" in words:
            raise CameraError("Cauta is not allowed to use the camera yet")
        if "busy" in words:
            raise CameraError("Another program is using the camera")
        raise CameraError("The camera is not plugged in or did not work")
    return output


async def photo() -> bytes:
    """One JPEG. The first frames are skipped while the camera adjusts to the light."""
    async with _one_at_a_time:
        return await _run(
            "ffmpeg", "-loglevel", "error", "-f", "v4l2", "-input_format", "mjpeg",
            "-video_size", "1280x720", "-i", DEVICE, "-vf", "select=gte(n\\,10)",
            "-frames:v", "1", "-q:v", "4", "-f", "mjpeg", "-",
        )  # fmt: skip


async def move(direction: str) -> None:
    async with _one_at_a_time:
        if MOVES[direction] is None:
            await _run("v4l2-ctl", "-d", DEVICE, "--set-ctrl=pan_absolute=0,tilt_absolute=0,zoom_absolute=100")
        else:
            control, amount, lowest, highest = MOVES[direction]
            now = int((await _run("v4l2-ctl", "-d", DEVICE, f"--get-ctrl={control}")).split(b":")[1])
            target = max(lowest, min(highest, now + amount))
            await _run("v4l2-ctl", "-d", DEVICE, f"--set-ctrl={control}={target}")
        await asyncio.sleep(0.8)  # let it finish turning
