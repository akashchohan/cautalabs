"""The Mac's microphones and speakers: which there are, and which one is used. Asked from macOS directly."""

import ctypes
import re
import struct

core = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
words = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
words.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
words.CFRelease.argtypes = [ctypes.c_void_p]
SYSTEM, WAYS = 1, {"microphone": ("dIn ", "inpt"), "speaker": ("dOut", "outp")}


class Address(ctypes.Structure):
    _fields_ = [("what", ctypes.c_uint32), ("side", ctypes.c_uint32), ("part", ctypes.c_uint32)]


def code(four: str) -> int:
    return struct.unpack(">I", four.encode())[0]


def read(thing: int, what: str, side: str = "glob") -> bytes:
    at, size = Address(code(what), code(side), 0), ctypes.c_uint32()
    if core.AudioObjectGetPropertyDataSize(thing, ctypes.byref(at), 0, None, ctypes.byref(size)) or not size.value:
        return b""
    data = ctypes.create_string_buffer(size.value)
    return b"" if core.AudioObjectGetPropertyData(thing, ctypes.byref(at), 0, None, ctypes.byref(size), data) else data.raw[: size.value]


def text(data: bytes) -> str:
    """macOS gives a name as a pointer to its own kind of text."""
    pointer = ctypes.c_void_p.from_buffer_copy(data or bytes(8))
    if not pointer.value:
        return ""
    out = ctypes.create_string_buffer(256)
    words.CFStringGetCString(pointer, out, 256, 0x08000100)
    words.CFRelease(pointer)
    return out.value.decode()


def name(device: int) -> str:
    return text(read(device, "lnam"))


def devices(kind: str) -> dict[str, int]:
    found = [number for (number,) in struct.iter_unpack("=I", read(SYSTEM, "dev#"))]
    return {name(device): device for device in found if read(device, "stm#", WAYS[kind][1])}


def current(kind: str) -> str:
    data = read(SYSTEM, WAYS[kind][0])
    return name(struct.unpack("=I", data)[0]) if data else ""


def use(kind: str, wish: str) -> str:
    """Take the microphone or speaker whose name fits these words best."""
    found, parts = devices(kind), re.findall(r"\w+", wish.lower())
    score = {label: sum(part.rstrip("s") in label.lower() for part in parts) for label in found}
    best = max(score, key=score.get, default="")
    if not best or not score[best]:
        raise ValueError(f"There is no {kind} called “{wish}” connected now. There are: {', '.join(found) or 'none'}")
    device = ctypes.c_uint32(found[best])
    at = Address(code(WAYS[kind][0]), code("glob"), 0)
    if core.AudioObjectSetPropertyData(SYSTEM, ctypes.byref(at), 0, None, 4, ctypes.byref(device)):
        raise ValueError(f"The Mac did not accept {best}")
    return best
