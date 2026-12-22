"""Switch the EMEET Pixy's own person tracking on and off.

EMEET documents this only through its app. These messages were worked out by several open-source
projects (emeet-pixyd, pixycamos and pixy-control, all MIT) and agree in all of them. They only
work while the camera is on. Cauta may use this channel after pi-camera.rules is installed.
"""

import os
import time
from pathlib import Path

CAMERA_ID = "0000328F:000000C0"
SET_MODE = "09 01 01 00 00 01 00 01"  # followed by 0 for normal or 1 for tracking
ASK_MODE = "09 01 01 01"
NORMAL, TRACKING = 0, 1


class TrackingError(Exception):
    """Tracking could not be changed. The message is safe to show on the page."""


def _device() -> Path:
    for folder in Path("/sys/class/hidraw").glob("*"):
        if CAMERA_ID in (folder / "device/uevent").read_text():
            return Path("/dev") / folder.name
    raise TrackingError("The camera is not plugged in")


def set_tracking(on: bool) -> bool:
    """Change the mode, then ask the camera and return what it says. Takes about half a second."""
    try:
        channel = os.open(_device(), os.O_RDWR | os.O_NONBLOCK)
    except PermissionError:
        raise TrackingError("Tracking needs one more step: install the camera rule on the Pi") from None
    try:
        _send(channel, ASK_MODE)  # the first message after opening is often ignored
        time.sleep(0.1)
        _send(channel, f"{SET_MODE} {TRACKING if on else NORMAL:02x}")
        time.sleep(0.2)
        while _read(channel):  # throw away older messages
            pass
        _send(channel, ASK_MODE)
        until = time.monotonic() + 1
        while time.monotonic() < until:
            message = _read(channel)
            if len(message) > 8 and message[1] & 0x1F == 1 and message[2:4] == b"\x01\x01":
                return message[8] == TRACKING
            time.sleep(0.02)
        raise TrackingError("The camera did not answer about tracking")
    except OSError as error:
        raise TrackingError("Lost the connection to the camera") from error
    finally:
        os.close(channel)


def _send(channel: int, words: str) -> None:
    os.write(channel, bytes.fromhex(words).ljust(32, b"\0"))


def _read(channel: int) -> bytes:
    try:
        return os.read(channel, 64)
    except BlockingIOError:
        return b""
