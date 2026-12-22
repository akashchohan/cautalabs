"""Cauta's voice: Chatterbox Turbo on the Mac's graphics chip. English only, nothing sent out.

It waits for sentences from the Pi and sends the speech back. Start it with ./voice.sh.
Try it alone:  .venv/bin/python voice.py --try out.wav "Hello. [sigh] What a day."
"""

import base64
import io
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

import mlx.core as mx
import numpy as np
from mlx_audio.tts.utils import load_model

MODEL = "mlx-community/chatterbox-turbo-fp16"
PI = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2",
      "cauta@rasp5", "exec cauta/.venv/bin/python cauta/core/bridge.py "
      + os.environ.get("CAUTA_VOICE_SOCKET", ".local/share/cauta/voice.sock")]  # fmt: skip
SOUNDS = {"clear throat", "sigh", "shush", "cough", "groan", "sniff", "gasp", "chuckle", "laugh"}


def tidy(text: str) -> str:
    """Leave only what should be spoken: no symbols, and only sounds the voice knows."""
    text = re.sub(r"\[([^\]]*)\]", lambda m: m[0] if m[1].lower() in SOUNDS else m[1], text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_`#|>]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def speak(model, text: str) -> bytes:
    pieces = [np.array(part.audio) for part in model.generate(tidy(text), max_tokens=800)]
    sound = np.concatenate(pieces)
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(model.sample_rate)
        out.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
    mx.clear_cache()
    return file.getvalue()


def serve(model) -> None:
    """Stay connected to the Pi, and connect again whenever the line drops."""
    while True:
        line = subprocess.Popen(PI, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        jobs: queue.Queue = queue.Queue()
        skipped = set()

        def listen() -> None:
            for words in line.stdout:
                job = json.loads(words)
                skipped.add(job["id"]) if "skip" in job else jobs.put(job)
            jobs.put(None)

        threading.Thread(target=listen, daemon=True).start()
        while (job := jobs.get()) is not None:
            if job["id"] in skipped:
                continue
            start = time.perf_counter()
            try:
                answer = {"audio": base64.b64encode(speak(model, job["text"])).decode()}
            except Exception:
                logging.exception("Could not say a sentence")
                answer = {"error": "The voice could not say that"}
            logging.info("%d characters in %.1f s", len(job["text"]), time.perf_counter() - start)
            try:
                line.stdin.write(json.dumps({"id": job["id"], **answer}).encode() + b"\n")
                line.stdin.flush()
            except BrokenPipeError:
                break
        line.kill()
        line.wait()
        time.sleep(3)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    voice = load_model(MODEL)
    speak(voice, "Ready.")  # the first one is slow, so do it now
    if sys.argv[1:2] == ["--try"]:
        for name, words in zip(sys.argv[2::2], sys.argv[3::2]):
            begin = time.perf_counter()
            sound = speak(voice, words)
            took, length = time.perf_counter() - begin, (len(sound) - 44) / 2 / voice.sample_rate
            print(f"{name}: {length:.1f} s of speech made in {took:.1f} s, {len(words)} characters")
            open(name, "wb").write(sound)
    else:
        logging.info("The voice is ready")
        serve(voice)
