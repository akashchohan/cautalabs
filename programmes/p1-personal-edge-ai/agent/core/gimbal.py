"""The EMEET Pixy's own channel: turn at a chosen speed, ask where it points, follow a person, and how far it hears.

EMEET documents this only through its app. The messages were worked out by open-source projects (emeet-pixyd,
pixycamos and pixy-control, MIT; Aperio's notes, Apache 2.0) and checked on this camera. Only position, speed,
following, the microphone's mode and reading are used: other messages can change its firmware. It works only while the camera is on,
and Cauta may use it once pi-camera.rules is installed.
"""

import os
import struct
import threading
import time
from pathlib import Path

CAMERA_ID = "0000328F:000000C0"
MOTORS = {"right": (1, -1), "up": (2, 1)}  # the motor's number, and which way it counts
TURN_TO, WHERE, SPEED = (0x63, 1, 0), (0x63, 1, 1), (0x63, 1, 2)
SET_MODE, ASK_MODE = "09 01 01 00 00 01 00 01", "09 01 01 01"  # SET_MODE is followed by 0: normal, 1: following
SET_HEARING, ASK_HEARING = "09 05 00 03 00 01 00 01", "09 05 00 04"
HEARING = {"near": 1, "live": 2, "room": 3}  # noise cancelling, live, and the plain sound of the whole room
SLOWEST = 1.0  # degrees a second


class GimbalError(Exception):
    """The motors did not answer. The message is safe to show on the page."""


class Gimbal:
    """All calls are short (under 0.05 s, following 0.5 s) and may come from any thread."""

    def __init__(self):
        self.channel: int | None = None
        self.lock = threading.Lock()

    def turn(self, goals: dict[str, float], speeds: dict[str, float]) -> None:
        """Turn to these angles, at these degrees a second. A newer call simply takes over, without a stop."""
        with self.lock:
            for name, angle in goals.items():
                motor, way = MOTORS[name]
                self._send(SPEED, struct.pack("<Bf", motor, max(SLOWEST, speeds[name])))
                self._send(TURN_TO, struct.pack("<Bf", motor, angle * way))

    def where(self) -> dict[str, float]:
        """Where it really points now, also in the middle of a turn."""
        with self.lock:
            return {name: self._ask_angle(motor) * way for name, (motor, way) in MOTORS.items()}

    def follow(self, on: bool) -> bool:
        """Change the mode, then ask the camera and return what it says."""
        with self.lock:
            self._write(bytes.fromhex(ASK_MODE))  # the first message after opening is often ignored
            time.sleep(0.1)
            self._write(bytes.fromhex(f"{SET_MODE} {on:02x}"))
            time.sleep(0.2)
            answer = self._answer_to(bytes.fromhex(ASK_MODE), lambda m: m[1] & 0x1F == 1 and m[2:4] == b"\x01\x01")
            return answer[8] == 1

    def hear(self, mode: str) -> None:
        """How far the microphone hears. The camera remembers it; this works while its picture is off, too."""
        ask = bytes.fromhex(ASK_HEARING)
        with self.lock:
            for _ in range(3):
                self._write(bytes.fromhex(f"{SET_HEARING} {HEARING[mode]:02x}"))
                time.sleep(0.2)
                try:
                    answer = self._answer_to(ask, lambda m: m[1] & 0x1F == 5 and m[2:4] == ask[2:4], 0.5)
                except GimbalError:
                    continue
                if answer[8] == HEARING[mode]:
                    return
        raise GimbalError("The webcam's microphone did not change its mode")

    def close(self) -> None:
        with self.lock:
            self._close()

    def _ask_angle(self, motor: int) -> float:
        head = bytes([9, *WHERE])
        for _ in range(3):  # now and then a question gets lost
            try:
                message = self._answer_to(head + bytes([0, 1, 0, 1, motor]), lambda m: m[:4] == head and m[8] == motor, 0.15)
                return struct.unpack("<f", message[13:17])[0]
            except GimbalError as error:
                problem = error
        raise problem

    def _send(self, command: tuple[int, int, int], data: bytes) -> None:
        """Without waiting for the confirmation, which takes 0.03 s. Now and then a command gets lost, so whoever
        needs to arrive looks where it points and sends it again (Camera._arrive)."""
        self._write(bytes([9, *command, 0, len(data), 0, len(data)]) + data)

    def _answer_to(self, question: bytes, fits, seconds: float = 1.0) -> bytes:
        while self._read():  # throw away older messages
            pass
        self._write(question)
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            message = self._read()
            if len(message) > 16 and fits(message):
                return message
            time.sleep(0.002)
        raise GimbalError("The camera's motors did not answer")

    def _write(self, words: bytes) -> None:
        for attempt in (1, 2):
            try:
                if self.channel is None:
                    self.channel = os.open(_device(), os.O_RDWR | os.O_NONBLOCK)
                os.write(self.channel, words.ljust(32, b"\0"))
                return
            except PermissionError:
                raise GimbalError("Turning needs one more step: install the camera rule on the Pi") from None
            except OSError as error:  # it was unplugged and plugged in again
                self._close()
                if attempt == 2:
                    raise GimbalError("Lost the connection to the camera") from error

    def _read(self) -> bytes:
        try:
            return os.read(self.channel, 64) if self.channel is not None else b""
        except BlockingIOError:
            return b""
        except OSError as error:
            self._close()
            raise GimbalError("Lost the connection to the camera") from error

    def _close(self) -> None:
        if self.channel is not None:
            os.close(self.channel)
            self.channel = None


def _device() -> Path:
    for folder in Path("/sys/class/hidraw").glob("*"):
        if CAMERA_ID in (folder / "device/uevent").read_text():
            return Path("/dev") / folder.name
    raise GimbalError("The camera is not plugged in")
