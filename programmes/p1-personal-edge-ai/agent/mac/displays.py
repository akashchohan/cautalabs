"""The screens of this Mac: switch them on or off, and change how bright they are.

An outside screen is asked over its own cable (DDC, the language of its own menu buttons). One that does not answer
(the HP here never does, on or off) goes through the BetterDisplay app, if it runs: that steers it, but nobody can check it. This never unlocks the Mac: only the owner does that.
"""

from __future__ import annotations  # the Python that comes with macOS is an older one

import ctypes
import os
import subprocess
import threading
import time

BETTER = "/Applications/BetterDisplay.app/Contents/MacOS/BetterDisplay"
SCREEN, HOST, BRIGHTNESS = 0x37, 0x51, 0x10
ON_SECONDS, PATIENCE = 900, 8  # a locked Mac darkens again by itself; a screen needs some seconds to wake
P, U = ctypes.c_void_p, ctypes.c_uint32

kit = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
base = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
graphics = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
own = ctypes.CDLL("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices")  # the MacBook's own screen
kit.IOServiceMatching.restype, kit.IOServiceMatching.argtypes = P, [ctypes.c_char_p]
kit.IOServiceGetMatchingServices.argtypes = [U, P, ctypes.POINTER(U)]
kit.IOAVServiceCreateWithService.restype, kit.IOAVServiceCreateWithService.argtypes = P, [P, U]
kit.IOAVServiceWriteI2C.argtypes = kit.IOAVServiceReadI2C.argtypes = [P, U, U, P, U]
kit.IOAVServiceCopyEDID.argtypes = [P, ctypes.POINTER(P)]
base.CFDataGetBytePtr.restype, base.CFDataGetBytePtr.argtypes, base.CFDataGetLength.argtypes, base.CFRelease.argtypes = P, [P], [P], [P]
own.DisplayServicesSetBrightness.argtypes = [U, ctypes.c_float]

busy = threading.Lock()  # one conversation with the screens at a time


def packet(*words: int) -> bytes:
    """What goes over the cable, with the check at the end that screens insist on."""
    whole = bytes([0x80 | len(words), *words])
    check = SCREEN << 1 ^ HOST
    for byte in whole:
        check ^= byte
    return whole + bytes([check])


def level_in(answer: bytes) -> tuple[int, int] | None:
    """How bright it is and how bright it can be, from the screen's answer. None when it says nothing useful."""
    if len(answer) < 10 or answer[1] != 0x88 or answer[2] != 0x02 or answer[4] != BRIGHTNESS:
        return None
    most, now = int.from_bytes(answer[6:8], "big"), int.from_bytes(answer[8:10], "big")
    return (now, most) if most else None


def name_in(edid: bytes) -> str:
    at = edid.find(b"\x00\x00\x00\xfc\x00")
    return edid[at + 5 : at + 18].decode("latin1").strip() if at >= 0 else ""


class Cable:
    def __init__(self, line: int, name: str):
        self.line, self.name = line, name

    def _send(self, *words: int) -> None:
        data = packet(*words)
        kit.IOAVServiceWriteI2C(self.line, SCREEN, HOST, data, len(data))
        time.sleep(0.05)

    def read(self) -> tuple[int, int] | None:
        self._send(0x01, BRIGHTNESS)
        answer = ctypes.create_string_buffer(12)
        return None if kit.IOAVServiceReadI2C(self.line, SCREEN, HOST, answer, 12) else level_in(answer.raw)

    def write(self, value: int) -> None:
        self._send(0x03, BRIGHTNESS, value >> 8, value & 0xFF)


def outside() -> list[Cable]:
    """The screens on a cable. A name can be missing while a screen still sleeps."""
    found, each = [], U()
    kit.IOServiceGetMatchingServices(0, kit.IOServiceMatching(b"DCPAVServiceProxy"), ctypes.byref(each))
    while service := kit.IOIteratorNext(each):
        line, card = kit.IOAVServiceCreateWithService(None, service), P()
        kit.IOObjectRelease(service)
        if not line:
            continue
        if kit.IOAVServiceCopyEDID(line, ctypes.byref(card)) or not card.value:
            base.CFRelease(line)
            continue
        edid = ctypes.string_at(base.CFDataGetBytePtr(card), base.CFDataGetLength(card))
        base.CFRelease(card)
        found.append(Cable(line, name_in(edid)))
    kit.IOObjectRelease(each)
    return found


def better(name: str, new: float | None = None) -> float | None:
    """The brightness as BetterDisplay knows it, 0 to 1, or None. Its program only passes a word on to the app and ends."""
    if not name or not os.path.exists(BETTER) or subprocess.run(["pgrep", "-x", "BetterDisplay"], capture_output=True).returncode:
        return None
    try:
        for what in ([] if new is None else [["set", f"--name={name}", f"--hardwareBrightness={new:.2f}"]]) + [["get", f"--name={name}", "--hardwareBrightness"]]:
            said = subprocess.run([BETTER, *what], capture_output=True, text=True, timeout=5).stdout
        return float(said)
    except (subprocess.TimeoutExpired, ValueError):
        return None


def wanted(now: float, percent: float | None, by: float) -> int:
    return max(0, min(100, round(now + by if percent is None else percent)))


def brightness(percent: float | None = None, by: float = 0, patience: float = 1) -> str:
    """Make every screen so bright, or a step brighter or darker, or only tell how bright they are."""
    change, said, unsure, silent = percent is not None or bool(by), {}, {}, []
    with busy:
        screens = outside()
        for screen, seen in zip(screens, _ask(screens, patience)):
            if seen and change:
                seen = _set(screen, wanted(seen[0] * 100 / seen[1], percent, by), seen[1])
            base.CFRelease(screen.line)
            if seen:
                said[screen.name] = round(seen[0] * 100 / seen[1])
            elif (now := better(screen.name)) is not None and (not change or (now := better(screen.name, wanted(now * 100, percent, by) / 100)) is not None):
                unsure[screen.name] = round(now * 100)
            else:
                silent.append(screen.name or "One screen")
        for level in _built_in(percent, by, change):
            said["The MacBook's own screen"] = level
    if not said and not unsure and not silent:
        raise ValueError("No screen answers. They may be asleep")
    return " ".join([f"{name}: {level}%." for name, level in said.items()] + [f"{name}: {level}%, if it is switched on." for name, level in unsure.items()] + [f"{name} does not answer, it may be switched off." for name in silent])


def _ask(screens: list[Cable], patience: float) -> list[tuple[int, int] | None]:
    """How bright each one is. When one has answered, the others get only one second more: a switched-off one never does."""
    until, seen, found = time.monotonic() + patience, [None] * len(screens), False
    while True:
        seen = [now or screen.read() for screen, now in zip(screens, seen)]
        if any(seen) and not found:
            until, found = min(until, time.monotonic() + 1), True
        if all(seen) or time.monotonic() >= until:
            return seen
        time.sleep(0.2)


def _set(screen: Cable, level: int, most: int) -> tuple[int, int] | None:
    """A screen that just woke up can miss it, so it is asked whether it heard."""
    value = round(level * most / 100)
    for _ in range(3):
        screen.write(value)
        time.sleep(0.05)
        if (now := screen.read()) and now[0] == value:
            return now
    return None


def _built_in(percent: float | None, by: float, change: bool) -> list[int]:
    ids, many, now = (U * 8)(), U(), ctypes.c_float()
    graphics.CGGetOnlineDisplayList(8, ids, ctypes.byref(many))
    levels = []
    for one in ids[: many.value]:
        if graphics.CGDisplayIsBuiltin(one) and not own.DisplayServicesGetBrightness(one, ctypes.byref(now)):
            level = wanted(now.value * 100, percent, by) if change else round(now.value * 100)
            if not change or not own.DisplayServicesSetBrightness(one, level / 100):
                levels.append(level)
    return levels


awake: subprocess.Popen | None = None


def on(percent: float | None = None) -> str:
    """The screens come on and stay on for a while, also when the Mac is locked."""
    global awake
    if awake and awake.poll() is None:
        awake.terminate()
    awake = subprocess.Popen(["caffeinate", "-u", "-d", "-t", str(ON_SECONDS)])
    if percent is None:
        return "The screens are on."
    time.sleep(1)
    try:
        return f"The screens are on. {brightness(percent, patience=PATIENCE)}"
    except ValueError:
        return "The screens are on, but I could not change how bright they are."


def off() -> str:
    if awake and awake.poll() is None:
        awake.terminate()
    subprocess.run(["pmset", "displaysleepnow"], capture_output=True, timeout=10)
    return "The screens are off."
