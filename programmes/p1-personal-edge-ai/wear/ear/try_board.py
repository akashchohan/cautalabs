#!/usr/bin/env python3
"""Talk to the board over USB: how it is, and 3 seconds of what it hears as a WAV file. No phone needed.

    python3 try_board.py            speak when it says so; the file goes to ~/Desktop/ear.wav
    python3 try_board.py watch      only show what the board says, for example the six digits for pairing
"""

import atexit
import glob
import os
import re
import struct
import sys
import time
import tty
import wave

RATE, OUT = 16_000, os.path.expanduser("~/Desktop/ear.wav")


BUSY = os.path.expanduser("~/Library/Caches/Cauta/ear.busy")  # Cauta on this Mac lets go of the cable while it is there


class Board:
    def __init__(self, port: str):
        self.line, self.rest = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK), b""
        tty.setraw(self.line)

    def more(self, seconds: float) -> bool:
        end = time.time() + seconds
        while time.time() < end:
            try:
                if got := os.read(self.line, 65536):
                    self.rest += got
                    return True
            except BlockingIOError:
                pass
            time.sleep(0.01)
        return False

    def words(self, seconds: float) -> str | None:
        """The next line, or None."""
        end = time.time() + seconds
        while b"\n" not in self.rest:
            if (left := end - time.time()) <= 0 or not self.more(left):
                return None
        first, self.rest = self.rest.split(b"\n", 1)
        return first.decode(errors="replace").strip()

    def order(self, words: str) -> None:
        os.write(self.line, words.encode() + b"\n")

    def record(self) -> bytes:
        self.order("R")
        end = time.time() + 8
        while time.time() < end:
            if found := re.match(r"WAVE (\d+)", self.words(1) or ""):
                size = int(found[1])
                while len(self.rest) < size and self.more(2):
                    pass
                return self.rest[:size]
        return b""


def judge(news: dict, sound: bytes) -> list[str]:
    """What it means, in plain words."""
    rate, said = int(news.get("rate", 0)), []
    if news.get("array", "-") == "-":
        said.append("The microphone chip does not answer on I2C. Is the XIAO pushed in fully?")
    if rate < 14_000:
        return [*said, "No sound clock. The microphone chip has no power, or it has its USB program instead of the I2S one."]
    said.append(f"Clock {rate} a second: good." if abs(rate - 16_000) < 400 or abs(rate - 48_000) < 1200 else f"Clock {rate} a second: strange.")
    values = struct.unpack(f"<{len(sound) // 2}h", sound[: len(sound) // 2 * 2])
    if not values:
        return [*said, "No recording came."]
    loudest, middle = max(map(abs, values)), (sum(v * v for v in values) / len(values)) ** 0.5
    said.append(f"Loudest {loudest} of 32767, usual {middle:.0f}.")
    if loudest < 30:
        said.append("That is silence. Is the flat cable of the microphones in, contacts facing the metal side?")
    elif loudest < 2500:
        said.append("Quiet. In the app choose “How loud it hears”: 4× louder.")
    elif loudest > 32_000:
        said.append("Too loud, it clips. Choose a lower loudness.")
    else:
        said.append("A good level.")
    return said


def main() -> None:
    port = next((word for word in sys.argv[1:] if word.startswith("/dev/")), None) or next(iter(sorted(glob.glob("/dev/cu.usbmodem*"))), None)
    if not port:
        sys.exit("No board found. Connect the XIAO's own USB-C.")
    os.makedirs(os.path.dirname(BUSY), exist_ok=True)
    open(BUSY, "w").close()
    atexit.register(lambda: os.path.exists(BUSY) and os.remove(BUSY))
    time.sleep(1)
    board, news = Board(port), {}
    if "watch" in sys.argv:
        while True:
            os.utime(BUSY)
            if line := board.words(60):
                print(line, flush=True)
    end = time.time() + 8
    while time.time() < end and "rate" not in news:
        news = dict(re.findall(r"(\w+)=(\S+)", board.words(6) or ""))
    if not news:
        sys.exit("The board says nothing. Run ./flash.sh first, or press R (reset) on the XIAO.")
    print("Speak now, for 3 seconds: “The weather is lovely today, isn't it?”", flush=True)
    sound = board.record()
    if sound:
        with wave.open(OUT, "wb") as file:
            file.setparams((1, 2, RATE, 0, "NONE", ""))
            file.writeframes(sound)
    print("\n".join(judge(news, sound)))
    if sound:
        print(f"Saved as {OUT}. To hear it: afplay {OUT}")


if __name__ == "__main__":
    main()
