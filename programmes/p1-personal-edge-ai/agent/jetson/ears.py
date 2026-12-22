"""Cauta's ears: speech to text on a Jetson. English only. Sound is never saved and never leaves your machines.

It connects out to the Pi, like the Mac does. The page sends sound in pieces of a tenth of a second;
the words so far go back while you are still speaking, and the finished sentence when you stop.
Try it alone:  .venv/bin/python ears.py --try speech.wav     (16,000 samples a second, one channel)
"""

import base64
import json
import logging
import os
import re
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np
import sherpa_onnx

MODELS = Path(__file__).with_name("models")
RATE = 16000
WINDOW = 512  # the speech detector looks at 32 ms at a time
QUIET_SECONDS = 0.5  # this much silence means you have finished...
THINKING_SECONDS = 1.0  # ...but wait this much longer if the sentence sounds unfinished
UNFINISHED = re.compile(r"(\b(and|or|but|so|because|the|a|an|to|of|for|with|my|in|on|at|if|that|is|are|um|uh|hmm)|,)$", re.IGNORECASE)
BEFORE_SECONDS = 1.0  # sound kept from just before speech was noticed, so no first word is cut
LEAD = np.zeros(int(RATE * 0.5), dtype=np.float32)  # the model misses a word that starts at once
# It has never heard of Cauta and writes something close to it.
NAME = re.compile(r"^((?:hey|hi|ok|okay)[ ,]+)?(?:kata|cata|cauda|kauta|cowta|kowta|carta|cota|couta|kauda|cawta|kodak|coda|kota|carter|cutter|gouda)\b", re.IGNORECASE)
FLUSH = np.zeros(int(RATE * 0.8), dtype=np.float32)  # silence that pushes out the last words
PI = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2",
      "cauta@rasp5", "exec cauta/.venv/bin/python cauta/core/bridge.py "
      + os.environ.get("CAUTA_EARS_SOCKET", ".local/share/cauta/ears.sock")]  # fmt: skip


def load_words():
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(MODELS / "tokens.txt"),
        encoder=str(MODELS / "encoder.int8.onnx"),
        decoder=str(MODELS / "decoder.int8.onnx"),
        joiner=str(MODELS / "joiner.int8.onnx"),
        num_threads=4,
        provider="cpu",
    )


def load_detector():
    settings = sherpa_onnx.VadModelConfig()
    settings.silero_vad.model = str(MODELS / "silero_vad.onnx")
    settings.silero_vad.min_silence_duration = QUIET_SECONDS
    settings.sample_rate = RATE
    return sherpa_onnx.VoiceActivityDetector(settings, buffer_size_in_seconds=60)


class Listener:
    """One open microphone. hear() takes sound and returns what is worth telling the page."""

    def __init__(self, words):
        self.words, self.detector = words, load_detector()
        self.rest = np.zeros(0, dtype=np.float32)
        self.before = np.zeros(0, dtype=np.float32)
        self.stream = None  # open only while you speak
        self.told = ""
        self.quiet = 0.0  # seconds since you stopped

    def hear(self, sound: np.ndarray) -> list[dict]:
        news = []
        self.rest = np.concatenate([self.rest, sound])
        while len(self.rest) >= WINDOW:
            piece, self.rest = self.rest[:WINDOW], self.rest[WINDOW:]
            self.detector.accept_waveform(piece)
            speaking = self.detector.is_speech_detected()
            while not self.detector.empty():
                self.detector.pop()  # the detector's own copy is not needed
            if self.stream is None:
                self.before = np.concatenate([self.before, piece])[-int(RATE * BEFORE_SECONDS) :]
                if speaking:
                    self.stream = self.words.create_stream()
                    self.stream.accept_waveform(RATE, np.concatenate([LEAD, self.before]))
                    self.told, self.quiet = "", 0.0
            else:
                self.stream.accept_waveform(RATE, piece)
                self.quiet = 0.0 if speaking else self.quiet + WINDOW / RATE
                if self.quiet and self.quiet > (THINKING_SECONDS if UNFINISHED.search(self._read()) else 0):
                    news += self._finish()
        if self.stream and (text := self._read()) and text != self.told:
            self.told = text
            news.append({"partial": text})
        return news

    def _read(self) -> str:
        while self.words.is_ready(self.stream):
            self.words.decode_stream(self.stream)
        text = self.words.get_result(self.stream).strip()
        return NAME.sub(lambda m: (m[1] or "") + "Cauta", text)

    def _finish(self) -> list[dict]:
        start = time.perf_counter()
        self.stream.accept_waveform(RATE, FLUSH)
        self.stream.input_finished()
        text = self._read()
        self.stream, self.before = None, np.zeros(0, dtype=np.float32)
        logging.info("Finished a sentence in %.0f ms", (time.perf_counter() - start) * 1000)
        return [{"final": text}] if text else []


def as_sound(data: bytes) -> np.ndarray:
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768


def serve(words) -> None:
    """Stay connected to the Pi, and connect again whenever the line drops."""
    while True:
        line = subprocess.Popen(PI, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        listeners: dict[int, Listener] = {}
        try:
            for message in map(json.loads, line.stdout):
                number = message["id"]
                if "audio" not in message:
                    listeners.pop(number, None)
                    continue
                if number not in listeners:
                    listeners[number] = Listener(words)
                for news in listeners[number].hear(as_sound(base64.b64decode(message["audio"]))):
                    line.stdin.write(json.dumps({"id": number, **news}).encode() + b"\n")
                line.stdin.flush()
        except (BrokenPipeError, ValueError):
            pass
        line.kill()
        line.wait()
        time.sleep(3)


def try_file(words, name: str) -> None:
    """Play a recording in at normal speed and show when each word came out."""
    with wave.open(name) as file:
        sound = as_sound(file.readframes(file.getnframes()))
    sound = np.concatenate([sound, np.zeros(RATE, dtype=np.float32)])
    listener, busy, begin = Listener(words), 0.0, time.perf_counter()
    for at in range(0, len(sound), RATE // 10):
        time.sleep(max(0, begin + (at + RATE // 10) / RATE - time.perf_counter()))
        start = time.perf_counter()
        for news in listener.hear(sound[at : at + RATE // 10]):
            print(f"{time.perf_counter() - begin:6.2f} s  {news}", flush=True)
        busy += time.perf_counter() - start
    print(f"{len(sound) / RATE:.1f} s of sound took {busy:.1f} s of work")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    recognizer = load_words()
    if sys.argv[1:2] == ["--try"]:
        try_file(recognizer, sys.argv[2])
    else:
        logging.info("The ears are ready")
        serve(recognizer)
