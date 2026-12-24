"""The owner's own voice, kept on the Pi: what Cauta recognises them by, and recordings of what they said to it.

A sentence is saved only when it was really sent to Cauta. Nothing here goes to a cloud or into git.
"""

import json
import wave
from datetime import datetime
from pathlib import Path

RATE = 16000
KEEP_BYTES = RATE * 2 * 90  # the last 90 seconds of an open microphone, in memory only
ENOUGH = 5  # sentences needed to learn a voice

SHARE = 0.01  # how much one more sentence changes the everyday print


class Recordings:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.list = folder / "words.jsonl"
        self.print = folder / "voice-print.json"
        self.print_room = folder / "voice-print-room.json"  # the same voice through the webcam, which changes it
        self.print_worn = folder / "voice-print-worn.json"  # and through the glasses
        self.names = folder / "called.json"
        self.print_ear = folder / "voice-print-ear.json"  # and through the Cauta Ear on the Mac's cable
        self.print_used = folder / "voice-print-used.json"  # the same voice in everyday sentences, which helps most

    # ---- Recognising the owner ----

    def owner(self, room: bool = False) -> list[float] | None:
        file = self.print_room if room else self.print
        return json.loads(file.read_text())["voice"] if file.exists() else None

    def learn(self, voices: list[list[float]], room: bool = False) -> None:
        """The middle of several sentences describes a voice better than one."""
        total = [sum(numbers) for numbers in zip(*voices, strict=True)]
        size = sum(number * number for number in total) ** 0.5
        files = [self.print_room] if room else [self.print]
        if room and self.owner() is None:  # without a first print, this one also serves the other microphones
            files.append(self.print)
        for file in files:
            file.write_text(json.dumps({"voice": [round(n / size, 6) for n in total], "sentences": len(voices)}))
            file.chmod(0o600)

    def worn(self) -> list[float] | None:
        return json.loads(self.print_worn.read_text())["voice"] if self.print_worn.exists() else None

    def learn_worn(self, voice: list[float]) -> None:
        self.print_worn.write_text(json.dumps({"voice": voice}))

    def used(self) -> list[float] | None:
        return json.loads(self.print_used.read_text())["voice"] if self.print_used.exists() else None

    def ear(self) -> list[float] | None:
        return json.loads(self.print_ear.read_text())["voice"] if self.print_ear.exists() else None

    def learn_ear(self, voices: list[list[float]]) -> None:
        """From the voice test: a whole print at once, instead of sentence by sentence."""
        total = [sum(numbers) for numbers in zip(*voices, strict=True)]
        size = sum(number * number for number in total) ** 0.5
        self.print_ear.write_text(json.dumps({"voice": [round(n / size, 6) for n in total], "sentences": len(voices)}))
        self.print_ear.chmod(0o600)

    def called(self) -> list[str]:
        """How the ears write the owner's own way of saying "Hey Cauta"."""
        return json.loads(self.names.read_text()) if self.names.exists() else []

    def learn_called(self, names: list[str]) -> None:
        self.names.write_text(json.dumps(list(dict.fromkeys([*names, *self.called()]))[:12]))
        self.names.chmod(0o600)

    def learn_more(self, voice: list[float], ear: bool = False) -> None:
        """Every sentence that is surely the owner's moves this print a little. The ears decide what is sure."""
        file = self.print_ear if ear else self.print_used
        old = json.loads(file.read_text()) if file.exists() else {"voice": [0.0] * len(voice), "sentences": 0}
        share = max(1 / (old["sentences"] + 1), SHARE)
        mixed = [a * (1 - share) + b * share for a, b in zip(old["voice"], voice, strict=True)]
        size = sum(number * number for number in mixed) ** 0.5
        file.write_text(json.dumps({"voice": [round(n / size, 6) for n in mixed], "sentences": old["sentences"] + 1}))
        file.chmod(0o600)

    def forget(self) -> None:
        self.print_used.unlink(missing_ok=True)
        self.print_ear.unlink(missing_ok=True)
        self.names.unlink(missing_ok=True)
        self.print.unlink(missing_ok=True)
        self.print_room.unlink(missing_ok=True)

    # ---- What was said ----

    def save(self, sound: bytes, text: str, command_id: int) -> None:
        now = datetime.now()
        day = self.folder / now.strftime("%Y-%m-%d")
        day.mkdir(mode=0o700, exist_ok=True)
        file = day / f"{now:%H%M%S}-{command_id}.wav"
        with wave.open(str(file), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(sound)
        file.chmod(0o600)
        facts = {"file": str(file.relative_to(self.folder)), "text": text, "seconds": round(len(sound) / RATE / 2, 2)}
        with self.list.open("a") as words:
            words.write(json.dumps(facts, ensure_ascii=False) + "\n")

    def remove_last(self) -> str:
        """Take away the newest recording, and say which one it was."""
        lines = self.list.read_text().splitlines() if self.list.exists() else []
        if not lines:
            return ""
        last = json.loads(lines.pop())
        (self.folder / last["file"]).unlink(missing_ok=True)
        shorter = self.list.with_suffix(".new")
        shorter.write_text("".join(line + "\n" for line in lines))
        shorter.chmod(0o600)
        shorter.replace(self.list)
        return last["text"]

    def count(self) -> dict:
        lines = self.list.read_text().splitlines() if self.list.exists() else []
        return {"sentences": len(lines), "minutes": round(sum(json.loads(line)["seconds"] for line in lines) / 60, 1)}


class Microphone:
    """The newest sound of one open microphone, so a finished sentence can be cut out of it."""

    def __init__(self):
        self.sound = bytearray()
        self.dropped = 0  # bytes no longer kept

    def add(self, piece: bytes) -> None:
        self.sound += piece
        if (extra := len(self.sound) - KEEP_BYTES) > 0:
            del self.sound[:extra]
            self.dropped += extra

    def cut(self, first: int, last: int) -> bytes:
        """first and last are counted in samples since the microphone was opened."""
        return bytes(self.sound[max(0, first * 2 - self.dropped) : max(0, last * 2 - self.dropped)])
