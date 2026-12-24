"""The voice test: you say "Hey Cauta" ten times and read eight sentences. Two minutes, about how well you are heard.

It counts, and it learns: how your voice sounds through this microphone, and how your way of saying the name is misheard.
The recordings stay on the Pi, next to your other ones, so later changes to the hearing can be tried on your real voice.
"""

import json
import re
import wave
from datetime import datetime
from pathlib import Path

RATE = 16000
CALLS = 10
SENTENCES = (
    "What's the weather like tomorrow morning?",
    "Turn the lights down and make them a warm orange.",
    "Open my last document and read me the first page.",
    "Remind me to charge my glasses before I go to bed.",
    "Can you find a good and cheap place to eat near here?",
    "Play something calm, but not too loud.",
    "I think we should start with the easy part first.",
    "Write this down: the meeting moved from Tuesday to Friday.",
)
MOST_NAMES = 8
# Never learned as its name, because you say them for themselves.
ORDINARY = re.compile(r"(?:hey |ok(?:ay)? )?(?:yes|yeah|no|ok|okay|hello|hey|hi|stop|wait|pause|quiet|enough|cancel|thanks|thank you|good|got it|right|please|sorry|what|bye|you|it|the|a|i|so|and|now|done|go|come|look|later|nothing|water|quarter|daughter)")


def plain(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower().replace("’", "'"))


def right(asked: str, heard: str) -> float:
    """The share of the words that came out right, from 0 to 1 (one minus the word error rate)."""
    a, b = plain(asked), plain(heard)
    row = list(range(len(b) + 1))
    for i, word in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, other in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (word != other))
    return max(0.0, 1 - row[-1] / len(a))


class VoiceTest:
    def __init__(self, folder: Path, through: str):
        self.folder = folder / "tests" / f"{datetime.now():%Y-%m-%d %H.%M.%S}"
        self.through = through  # which microphone
        self.asked: tuple[str, str] | None = None  # (where, words), what you are saying now
        self.tries: list[dict] = []
        self.voices: list[list[float]] = []

    def ask(self, where: str, words: str) -> None:
        self.missed()
        self.asked = (where, words)

    def missed(self) -> None:
        """The time was over and nothing at all was heard."""
        if self.asked:
            self.tries.append({"where": self.asked[0], "asked": self.asked[1], "heard": "", "alike": None, "woke": False, "right": 0.0})
            self.asked = None

    def heard(self, found: dict, sound: bytes) -> dict | None:
        """One thing you said. None if nothing was asked just now."""
        if not self.asked:
            return None
        where, words = self.asked
        self.asked = None
        text, stranger = found.get("heard", ""), bool(found.get("stranger"))
        one = {"where": where, "asked": words, "heard": text, "alike": found.get("alike"), "stranger": stranger, "loudness": found.get("loudness"),
               "woke": where != "sentence" and not stranger and "cauta" in text.lower(), "right": round(right(words, text), 2) if where == "sentence" else None}  # fmt: skip
        self.tries.append(one)
        if where == "sentence" and found.get("voice") and one["right"] >= 0.6:  # surely you, reading what was asked
            self.voices.append(found["voice"])
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        file = self.folder / f"{len(self.tries):02}.wav"
        with wave.open(str(file), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(sound)
        file.chmod(0o600)
        return one

    def new_names(self) -> list[str]:
        """What the ears wrote when you surely said the name. Only short ones that mean nothing else."""
        found = []
        for one in self.tries:
            words = " ".join(plain(one["heard"]))
            if one["where"] != "sentence" and words and "cauta" not in words and len(words.split()) <= 3 and len(words) >= 4 and not ORDINARY.fullmatch(words):
                found.append(words)
        return list(dict.fromkeys(found))[:MOST_NAMES]

    def report(self) -> dict:
        self.missed()
        calls, sentences = ([one for one in self.tries if (one["where"] == "sentence") is kind] for kind in (False, True))
        alike = sorted(one["alike"] for one in self.tries if one.get("alike") is not None)
        facts = {
            "through": self.through,
            "calls": len(calls), "woke": sum(one["woke"] for one in calls),
            "near": [sum(one["woke"] for one in calls if one["where"] == "near"), sum(one["where"] == "near" for one in calls)],
            "far": [sum(one["woke"] for one in calls if one["where"] == "far"), sum(one["where"] == "far" for one in calls)],
            "words": round(100 * sum(one["right"] for one in sentences) / len(sentences)) if sentences else None,
            "strangers": sum(bool(one.get("stranger")) for one in self.tries),
            "alike": alike[len(alike) // 2] if alike else None,
            "learned": self.new_names(),
        }  # fmt: skip
        if self.tries:
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            file = self.folder / "result.json"
            file.write_text(json.dumps({**facts, "tries": self.tries}, indent=1, ensure_ascii=False))
            file.chmod(0o600)
        return facts
