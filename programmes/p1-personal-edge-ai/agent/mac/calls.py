"""Which apps are using a microphone of this Mac right now. Needs no permission: it hears nothing.

macOS 14.2 and newer keep a list of programs that use sound (Core Audio "process objects").
"""

from __future__ import annotations

import ctypes
from ctypes import POINTER, Structure, byref, c_int32, c_uint32, c_void_p

CALLS = {  # apps in which a running microphone means that you are talking to someone else
    "us.zoom": "Zoom", "com.microsoft.teams": "Teams", "com.cisco.webex": "Webex", "com.apple.FaceTime": "FaceTime",
    "com.apple.TelephonyUtilities": "a phone call", "com.apple.avconferenced": "FaceTime", "com.apple.mobilephone": "a phone call",
    "net.whatsapp": "WhatsApp", "com.hnc.Discord": "Discord", "com.tinyspeck": "Slack",
    "com.skype": "Skype", "ru.keepcoder.Telegram": "Telegram", "org.telegram": "Telegram", "org.whispersystems": "Signal",
}  # fmt: skip
BROWSERS = ("com.google.Chrome", "com.apple.WebKit", "com.apple.Safari", "org.mozilla", "com.microsoft.edgemac", "company.thebrowser")
SYSTEM = 1


class Address(Structure):
    _fields_ = [("name", c_uint32), ("scope", c_uint32), ("element", c_uint32)]


def code(letters: str) -> int:
    return int.from_bytes(letters.encode(), "big")


sound = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
texts = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
sound.AudioObjectGetPropertyDataSize.argtypes = [c_uint32, POINTER(Address), c_uint32, c_void_p, POINTER(c_uint32)]
sound.AudioObjectGetPropertyData.argtypes = [c_uint32, POINTER(Address), c_uint32, c_void_p, POINTER(c_uint32), c_void_p]
texts.CFStringGetCString.argtypes = [c_void_p, ctypes.c_char_p, ctypes.c_long, c_uint32]
texts.CFRelease.argtypes = [c_void_p]


def read(thing: int, name: str, answer) -> bool:
    size = c_uint32(ctypes.sizeof(answer))
    return sound.AudioObjectGetPropertyData(thing, byref(Address(code(name), code("glob"), 0)), 0, None, byref(size), byref(answer)) == 0


system = ctypes.CDLL(None)
system.responsibility_get_pid_responsible_for_pid.argtypes = [c_int32]


def belongs_to_cauta(process: int) -> bool:
    """Cauta's own window shows a web page, so its sound comes from a helper of the web engine, as in Safari."""
    path = ctypes.create_string_buffer(4096)
    system.proc_pidpath(c_int32(system.responsibility_get_pid_responsible_for_pid(process)), path, c_uint32(4096))
    return path.value.endswith(b"/Cauta.app/Contents/MacOS/Cauta")


def using_the_microphone() -> list[str]:
    """The bundle names of all programs that are recording, except Cauta itself."""
    size, where = c_uint32(0), Address(code("prs#"), code("glob"), 0)
    if sound.AudioObjectGetPropertyDataSize(SYSTEM, byref(where), 0, None, byref(size)) != 0:
        return []
    programs = (c_uint32 * (size.value // 4))()
    if not programs or not read(SYSTEM, "prs#", programs):
        return []
    found = []
    for program in programs:
        recording, process, text = c_int32(0), c_int32(0), c_void_p()
        if not (program and read(program, "piri", recording) and recording.value):
            continue
        if read(program, "ppid", process) and belongs_to_cauta(process.value):
            continue
        if read(program, "pbid", text) and text.value:
            words = ctypes.create_string_buffer(300)
            if texts.CFStringGetCString(text, words, 300, 0x08000100):
                found.append(words.value.decode())
            texts.CFRelease(text)
    return found


def call() -> str:
    """The app you are in a call with, or nothing."""
    for bundle in using_the_microphone():
        for start, name in CALLS.items():
            if bundle.lower().startswith(start.lower()):
                return name
    return ""


def in_a_browser() -> bool:
    """A page is recording: perhaps a call in WhatsApp Web or Meet, perhaps Cauta's page in a tab."""
    return any(bundle.startswith(BROWSERS) for bundle in using_the_microphone())


if __name__ == "__main__":
    print("Using the microphone:", using_the_microphone() or "nobody", "| call:", call() or "none")
