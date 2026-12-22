"""Lend the webcam, whose cable is in the Pi, to the other apps on this Mac, and only while one of them uses it.

Microphone: when an app records from BlackHole (a free sound cable that shows up as a microphone), the Pi sends the
webcam's sound and it is played into BlackHole. Camera: when an app opens "OBS Virtual Camera", OBS is started hidden,
shows Cauta's picture page, switches its camera on (camera.lua), and is closed after the call. Looking at who uses what needs no permission.
"""

import ctypes
import logging
import os
import signal
import struct
import subprocess
import threading
import time

import calls
import sound

CABLE, CAMERA = "BlackHole", "OBS Virtual Camera"
OBS, HIDDEN = "/Applications/OBS.app", "--minimize-to-tray"
QUIET = 90  # seconds without a call before OBS is closed again
AGAIN = 600  # somebody uses the camera without a call: how long until the next look
RATE, PIECE = 16000, 3200  # what the Pi sends: 0.1 s in 3200 bytes
LATE = 6  # pieces that may wait. More would make the voice lag behind the picture


# ---- Who uses what ----

def number(data: bytes) -> int:
    return struct.unpack("=I", data)[0] if len(data) == 4 else 0


def cable_used() -> bool:
    """Is an app recording from BlackHole now?"""
    cables = {device for label, device in sound.devices("microphone").items() if label.startswith(CABLE)}
    for (program,) in struct.iter_unpack("=I", sound.read(sound.SYSTEM, "prs#")):
        if number(sound.read(program, "piri")):
            if cables & {device for (device,) in struct.iter_unpack("=I", sound.read(program, "pdv#", "inpt"))}:
                return True
    return False


_cameras = ctypes.CDLL("/System/Library/Frameworks/CoreMediaIO.framework/CoreMediaIO")
_size, _where = ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(sound.Address)
_cameras.CMIOObjectGetPropertyDataSize.argtypes = [ctypes.c_uint32, _where, ctypes.c_uint32, ctypes.c_void_p, _size]
_cameras.CMIOObjectGetPropertyData.argtypes = [
    ctypes.c_uint32, _where, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, _size, ctypes.c_void_p,
]  # fmt: skip


def _read_camera(thing: int, what: str) -> bytes:
    at, size, used = sound.Address(sound.code(what), sound.code("glob"), 0), ctypes.c_uint32(), ctypes.c_uint32()
    if _cameras.CMIOObjectGetPropertyDataSize(thing, ctypes.byref(at), 0, None, ctypes.byref(size)) or not size.value:
        return b""
    data = ctypes.create_string_buffer(size.value)
    failed = _cameras.CMIOObjectGetPropertyData(thing, ctypes.byref(at), 0, None, size.value, ctypes.byref(used), data)
    return b"" if failed else data.raw[: used.value]


def camera_used() -> bool:
    """Is the virtual camera on? OBS itself switches it on too, so this tells something only while OBS is closed."""
    for (camera,) in struct.iter_unpack("=I", _read_camera(1, "dev#")):
        if sound.text(_read_camera(camera, "lnam")) == CAMERA:
            return bool(number(_read_camera(camera, "gone")))
    return False


# ---- The sound ----

class _Format(ctypes.Structure):
    _fields_ = [("rate", ctypes.c_double)] + [
        (name, ctypes.c_uint32) for name in ("kind", "flags", "packet", "frames", "frame", "channels", "bits", "rest")
    ]


class _Buffer(ctypes.Structure):
    _fields_ = [("room", ctypes.c_uint32), ("data", ctypes.c_void_p), ("used", ctypes.c_uint32)]


_queues = ctypes.CDLL("/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox")
_Done = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_Buffer))
_queues.AudioQueueNewOutput.argtypes = [
    ctypes.POINTER(_Format), _Done, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p),
]  # fmt: skip
_queues.AudioQueueSetProperty.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
_queues.AudioQueueAllocateBuffer.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.POINTER(_Buffer))]
_queues.AudioQueueEnqueueBuffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Buffer), ctypes.c_uint32, ctypes.c_void_p]
_queues.AudioQueueStart.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_queues.AudioQueueDispose.argtypes = [ctypes.c_void_p, ctypes.c_ubyte]


class Cable:
    """Plays pieces of sound into BlackHole. It opens with the first piece and closes with close()."""

    def __init__(self):
        self.queue = None
        self.free: list = []
        self.played = 0
        self.lock = threading.Lock()
        self.done = _Done(lambda _, queue, buffer: self.free.append(buffer))  # held here, or Python clears it away

    def _open(self) -> None:
        device = next((device for label, device in sound.devices("speaker").items() if label.startswith(CABLE)), None)
        if device is None:
            raise ValueError("BlackHole is not installed on this Mac")
        shape = _Format(RATE, sound.code("lpcm"), 4 | 8, 2, 1, 2, 1, 16, 0)  # whole numbers, packed, one channel
        queue = ctypes.c_void_p()
        if _queues.AudioQueueNewOutput(ctypes.byref(shape), self.done, None, None, None, 0, ctypes.byref(queue)):
            raise ValueError("The Mac could not open BlackHole")
        name = ctypes.c_void_p.from_buffer_copy(sound.read(device, "uid "))
        failed = _queues.AudioQueueSetProperty(queue, sound.code("aqcd"), ctypes.byref(name), ctypes.sizeof(name))
        sound.words.CFRelease(name)
        if failed:  # never into the real speaker by mistake
            _queues.AudioQueueDispose(queue, 1)
            raise ValueError("The Mac did not accept BlackHole")
        self.free = []
        for _ in range(LATE):
            buffer = ctypes.POINTER(_Buffer)()
            _queues.AudioQueueAllocateBuffer(queue, PIECE, ctypes.byref(buffer))
            self.free.append(buffer)
        self.queue, self.played = queue, 0

    def play(self, piece: bytes) -> None:
        with self.lock:
            if self.queue is None:
                self._open()
            if not self.free or not piece:
                return  # it lags behind: leave this piece out
            buffer = self.free.pop()
            size = min(len(piece), PIECE)
            ctypes.memmove(buffer.contents.data, piece, size)
            buffer.contents.used = size
            _queues.AudioQueueEnqueueBuffer(self.queue, buffer, 0, None)
            self.played += 1
            if self.played == 2:  # a fifth of a second in hand, so it runs smoothly
                _queues.AudioQueueStart(self.queue, None)

    def close(self) -> None:
        with self.lock:
            if self.queue is not None:
                _queues.AudioQueueDispose(self.queue, 1)
            self.queue = None


# ---- The camera ----

def obs() -> list[int]:
    found = subprocess.run(["pgrep", "-x", "OBS"], capture_output=True, text=True).stdout.split()
    return [int(one) for one in found]


def started_here(one: int) -> bool:
    """Cauta starts it with a word the owner never uses, so it is known again after Cauta itself was restarted."""
    return HIDDEN in subprocess.run(["ps", "-o", "command=", "-p", str(one)], capture_output=True, text=True).stdout


class Picture:
    """Starts OBS when an app opens its camera, and closes it after the call. An OBS that the owner opened is left alone."""

    def __init__(self):
        self.mine: list[int] = []
        self.known: set[int] = set()  # looked at once already
        self.needed = 0.0  # when a call was last seen
        self.look_after = QUIET

    def look(self, now: float) -> None:
        open_ones = obs()
        self.mine = [one for one in self.mine if one in open_ones]
        for one in set(open_ones) - self.known:
            if one not in self.mine and started_here(one):
                self.mine.append(one)
                self.needed = now
        self.known = set(open_ones)
        if not open_ones:
            if camera_used():
                logging.info("webcam: an app opened the camera, so OBS starts")
                start = ["open", "-g", "-j", "-a", OBS, "--args", HIDDEN, "--disable-updater"]
                subprocess.run(start, capture_output=True, timeout=10)
                for _ in range(20):
                    self.mine = obs()
                    if self.mine:
                        break
                    time.sleep(0.25)
                self.needed = now
        elif self.mine:
            if calls.call() or cable_used():
                self.needed, self.look_after = now, QUIET
            elif now - self.needed > self.look_after:
                self.close()
                # Without a call only closing shows whether an app still uses the camera. If so, it starts again, and the
                # next look is much later.
                self.look_after = AGAIN if camera_used() else QUIET

    def close(self) -> None:
        for one in self.mine:
            logging.info("webcam: nobody uses the camera, so OBS is closed")
            os.kill(one, signal.SIGTERM)
        for _ in range(24):
            if not set(self.mine) & set(obs()):
                break
            time.sleep(0.25)
        time.sleep(1)  # the camera's sign goes off a moment later
        self.mine = []


# ---- Together ----

class Lender:
    def __init__(self):
        self.cable, self.picture = Cable(), Picture()
        self.asked = 0.0
        self.camera = False
        self.on = False  # an app records from BlackHole
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self) -> None:
        while True:
            time.sleep(1)
            now = time.monotonic()
            if self.camera and now - self.asked < 60:  # the Pi asks all the time while this is switched on
                try:
                    self.picture.look(now)
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    logging.info("webcam: %s", error)
            elif self.picture.mine:
                self.picture.close()

    def wants(self, known: bool, lend: bool, seconds: float = 20) -> dict:
        """Does an app want the microphone? Answers when that changes, or after a while."""
        self.asked, self.camera = time.monotonic(), lend and os.path.isdir(OBS)
        until = self.asked + seconds
        wanted = known and lend
        while lend and time.monotonic() < until:
            wanted = cable_used()
            if wanted != known:
                break
            time.sleep(0.5)
        self.on = wanted
        if not wanted:
            self.cable.close()
        return {"microphone": wanted}

    def play(self, piece: bytes) -> None:
        if self.on:  # a late piece must not open it again
            try:
                self.cable.play(piece)
            except ValueError as error:
                self.on = False
                logging.info("webcam: %s", error)

    def stop(self) -> None:
        """The line to the Pi is lost."""
        self.on = False
        self.cable.close()
