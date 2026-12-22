"""Cauta's voices, made on the Mac's graphics chip. English only, nothing sent out.

  drama   Fish Audio Drama 3: the liveliest one, with three speakers. About 25 GB of memory.
  turbo   Chatterbox Turbo: small and flatter. About 3 GB.

It waits for sentences from the Pi and sends the speech back piece by piece, so it plays while the rest
is still being made. Start it with ./voice.sh.
Try it alone:  .venv/bin/python voice.py --try drama out.wav "Hello. [sigh] What a day."
"""

import base64
import gc
import json
import logging
import os
import queue
import re
import subprocess
import sys
import threading
import time
import wave
from collections.abc import Iterator
from pathlib import Path

import mlx.core as mx
import numpy as np
from mlx_audio.tts.utils import load_model

PI = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2",
      "cauta@rasp5", "exec cauta/.venv/bin/python cauta/core/bridge.py "
      + os.environ.get("CAUTA_VOICE_SOCKET", ".local/share/cauta/voice.sock")]  # fmt: skip
SPEAKERS = Path(os.environ.get("CAUTA_SPEAKERS") or Path.home() / "Library/Application Support/Cauta/voices")
# The models write these sounds. Each voice has its own words for them.
SOUNDS = {
    "breath": "breath", "pause": "pause",
    "sigh": "sighs", "chuckle": "chuckles", "laugh": "laughs", "gasp": "gasps", "clear throat": "clears throat",
    "sniff": "sniffs", "cough": "coughs", "groan": "groans", "shush": "shushes",
}  # fmt: skip


# And these moods, which last until the end of the piece. Without one it speaks the usual way.
MOODS = {
    "cheerful": "cheerful, smiling", "amused": "amused, holding back a laugh", "curious": "curious, leaning in",
    "gentle": "gentle, quiet, close", "serious": "serious, calm", "excited": "excited, talking a little faster",
}  # fmt: skip
USUAL = "relaxed, warm, talking to a friend"
AWAKE_SECONDS, STAYS_AWAKE = 40, 60 * 60  # macOS puts a model's memory to sleep after a few quiet minutes


def tidy(text: str, sounds: dict[str, str]) -> str:
    """Leave only what should be spoken: no symbols, and only sounds this voice knows."""
    text = re.sub(r"\[([^\]]*)\]", lambda m: f"[{sounds[m[1].lower()]}]" if m[1].lower() in sounds else "", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_`#|>]", "", text)
    return re.sub(r"\s+", " ", text).strip()


class Turbo:
    MODEL = "mlx-community/chatterbox-turbo-fp16"

    def __init__(self):
        self.model = load_model(self.MODEL)

    def pieces(self, text: str, speaker: str) -> Iterator[tuple[int, np.ndarray]]:
        for part in self.model.generate(tidy(text, {name: name for name in SOUNDS}), max_tokens=800):
            yield self.model.sample_rate, np.array(part.audio)
        mx.clear_cache()


class Drama:
    MODEL = "mlx-community/fish-audio-drama-3-4bit"

    def __init__(self):
        self.model = load_model(self.MODEL)

    def pieces(self, text: str, speaker: str) -> Iterator[tuple[int, np.ndarray]]:
        """speaker names a short clip that sets the voice. All clips were made by the model itself: no real person."""
        clip, extra = SPEAKERS / f"{speaker}.wav", {}
        if clip.exists():
            # The voice copies how the clip speaks. A flat clip gave a flat voice, so these breathe, hum and laugh.
            extra = {"ref_audio": str(clip), "ref_text": clip.with_suffix(".txt").read_text().strip()}
        text = tidy(text, SOUNDS | MOODS)
        if not text.startswith(tuple(f"[{mood}]" for mood in MOODS.values())):
            text = f"[{USUAL}] {text}"
        for part in self.model.generate(text, stream=True, first_chunk_frames=6, **extra):
            if part.audio.size:
                yield self.model.sample_rate, np.array(part.audio)


class Voices:
    """Loads a voice when it is needed, and keeps only that one: the big one takes 24 GB of memory."""

    def __init__(self):
        self.loaded = {}

    def get(self, name: str):
        kind = {"drama": Drama, "turbo": Turbo}[name]
        if name not in self.loaded:
            start = time.perf_counter()
            self.loaded.clear()
            gc.collect()
            mx.clear_cache()
            self.loaded[name] = kind()
            for _ in range(2):  # the first ones are slow, so do them now
                list(self.loaded[name].pieces("I am ready when you are.", "1"))
            logging.info("%s is ready after %.0f s", name, time.perf_counter() - start)
        return self.loaded[name]


    def stay_awake(self) -> None:
        for voice in self.loaded.values():
            next(voice.pieces("Mm.", "1"), None)


def has_drama() -> bool:
    hub = Path.home() / ".cache/huggingface/hub/models--mlx-community--fish-audio-drama-3-4bit"
    return len(list(hub.glob("snapshots/*/*.safetensors"))) == 7


def as_bytes(sound: np.ndarray) -> bytes:
    return (np.clip(sound.reshape(-1), -1, 1) * 32767).astype("<i2").tobytes()


def serve(voices: Voices, usual: str) -> None:
    """Stay connected to the Pi, and connect again whenever the line drops."""
    while True:
        line = subprocess.Popen(PI, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        jobs: queue.PriorityQueue = queue.PriorityQueue()  # what you wait for goes before what is made in advance
        skipped = set()

        def listen() -> None:
            for words in line.stdout:
                job = json.loads(words)
                skipped.add(job["id"]) if "skip" in job else jobs.put((bool(job.get("later")), job["id"], job))
            jobs.put((-1, 0, None))

        def send(number: int, **facts) -> None:
            line.stdin.write(json.dumps({"id": number, **facts}).encode() + b"\n")
            line.stdin.flush()

        threading.Thread(target=listen, daemon=True).start()
        used = time.monotonic()
        while True:
            try:
                *_, job = jobs.get(timeout=AWAKE_SECONDS)
            except queue.Empty:  # a tiny word nobody hears keeps it awake for an hour after you last used it
                if time.monotonic() - used < STAYS_AWAKE:
                    voices.stay_awake()
                continue
            if job is None:
                break
            used = time.monotonic()
            if job.get("wake"):  # you turned the microphone on, so an answer is coming soon
                voices.stay_awake()
                send(job["id"], end=True)
                continue
            number, name = job["id"], job.get("voice") or usual
            if number in skipped:
                continue
            start, first, seconds = time.perf_counter(), 0.0, 0.0
            try:
                for rate, sound in voices.get(name if name != "drama" or has_drama() else "turbo").pieces(job["text"], job.get("speaker") or "1"):
                    if number in skipped:
                        break  # you interrupted
                    first = first or time.perf_counter() - start
                    seconds += sound.size / rate
                    send(number, audio=base64.b64encode(as_bytes(sound)).decode(), rate=rate)
                send(number, end=True)
            except BrokenPipeError:
                break
            except Exception:
                logging.exception("Could not say a sentence")
                send(number, error="The voice could not say that")
            logging.info("%s: %d characters, first sound after %.2f s, %.1f s of speech in %.1f s",
                         name, len(job["text"]), first, seconds, time.perf_counter() - start)  # fmt: skip
        line.kill()
        line.wait()
        time.sleep(3)


def try_it(voice, file: str, words: str, speaker: str = "1") -> None:
    start, first, sounds, rate = time.perf_counter(), 0.0, [], 1
    for rate, sound in voice.pieces(words, speaker):
        first = first or time.perf_counter() - start
        sounds.append(as_bytes(sound))
    took, data = time.perf_counter() - start, b"".join(sounds)
    with wave.open(file, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(data)
    length = len(data) / 2 / rate
    print(f"{file}: first sound {first:.2f} s, {length:.1f} s of speech in {took:.1f} s ({length / took:.2f} times real time)", flush=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    everyone, best = Voices(), "drama" if has_drama() else "turbo"
    if sys.argv[1:2] == ["--try"]:
        for name, words in zip(sys.argv[3::2], sys.argv[4::2]):
            try_it(everyone.get(sys.argv[2]), name, words)
    else:
        everyone.get(best)
        logging.info("The voice is ready")
        serve(everyone, best)
