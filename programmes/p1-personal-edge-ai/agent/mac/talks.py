"""Recorded talks on this Mac: ~/Cauta/Talks/2026-12-23 14.05.33/ with the text and the sound."""

import base64
import re
import subprocess
import wave
from pathlib import Path

HOME = Path.home() / "Cauta" / "Talks"
RATE = 16000


def keep(job: dict) -> str:
    """The Pi sends the sound in pieces, each with its place, so a broken line does no harm. The text comes last."""
    name = str(job["name"])
    if not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d", name):
        raise ValueError("That is not a talk")
    folder = HOME / name
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    raw = folder / "being-copied.pcm"
    if "sound" in job:
        with open(raw, "r+b" if raw.exists() else "wb") as file:
            file.seek(int(job["at"]))
            file.write(base64.b64decode(job["sound"]))
        return "Kept."
    size = int(job["size"])
    if size and not list(folder.glob("Sound.*")):
        if not raw.exists() or raw.stat().st_size != size:
            raise ValueError("The sound is not whole yet")
        _pack(raw, folder)
    (folder / "Talk.md").write_text(str(job["text"]))
    raw.unlink(missing_ok=True)
    return str(folder)


def _pack(raw: Path, folder: Path) -> None:
    """As .m4a, about 15 MB an hour. If macOS cannot do that, the .wav stays."""
    whole, small = folder / "Sound.wav", folder / "Sound.m4a"
    with wave.open(str(whole), "wb") as file, open(raw, "rb") as sound:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        while piece := sound.read(1 << 20):
            file.writeframes(piece)
    done = subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "32000", str(whole), str(small)], capture_output=True, timeout=600)
    if done.returncode == 0 and small.stat().st_size > raw.stat().st_size / 100:
        whole.unlink()
    else:
        small.unlink(missing_ok=True)
