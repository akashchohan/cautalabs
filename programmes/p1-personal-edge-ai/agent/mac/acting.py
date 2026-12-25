"""Prepares a text for speaking: nothing in brackets but the tone of voice, no stretched words, and "I'm" instead of "I am".

Until 2026-12-23 it also put in breaths, sighs and laughs. They sounded acted, so the voice now only speaks."""

import re
import time

SPOKEN = [(re.compile(rf"\b{a}" + (r"\b" if a[-1].isalpha() else "")), b) for a, b in {
    "However,": "But", "Therefore,": "So", "Additionally,": "Also,", "Furthermore,": "And", "In addition,": "Also,",
    "I am": "I'm", "I have (?=\\w+ed\\b|been|got|found)": "I've ", "I will": "I'll", "[Ii]t is(?= \\w)": "it's", "[Tt]hat is(?= \\w)": "that's",
    "[Tt]here is(?= \\w)": "there's", "[Yy]ou are(?= \\w)": "you're", "[Tt]hey are(?= \\w)": "they're", "[Ww]e are(?= \\w)": "we're",
    "do not": "don't", "does not": "doesn't", "did not": "didn't", "is not": "isn't", "are not": "aren't", "cannot": "can't",
    "could not": "couldn't", "would not": "wouldn't", "will not": "won't", "was not": "wasn't", "have not": "haven't",
}.items()]  # fmt: skip


def as_spoken(text: str, thinks: bool = False) -> str:
    """`thinks`: this voice was made with "hmm" and "umm" in its recording, so it says them like a person."""
    mood = re.match(r"\s*\[(?:happy|gentle|serious|surprised)\]", text, re.IGNORECASE)  # only a tone of voice, for voices that have it
    text = re.sub(r"\[[^\]]*\]", "", text)
    text = re.sub(r"(?<!\w)(?!www)(\w*?([A-Za-z]))\2{2,}", r"\1", text)  # "sooo" is read as "so"
    if thinks:
        text = re.sub(r"\b(?:(h)m+|(u)m+)\b(?:\.{2,}|…)?,?", lambda m: ("Hmm," if m[1] == "H" else "hmm," if m[1] else "Umm," if m[2] == "U" else "umm,"), text, flags=re.IGNORECASE)
    else:
        text = re.sub(r"\b(?:h+m+|u+m+)\b[\s.,…]*", "", text, flags=re.IGNORECASE)  # a voice reads it like a word
    for written, said in SPOKEN:
        text = written.sub(lambda m, said=said: said[0].upper() + said[1:] if m[0][0].isupper() else said, text)
    text = re.sub(r"\s+", " ", text).strip()
    return (mood[0].strip().lower() + " " if mood and text else "") + text[:1].upper() + text[1:]


class Reserve:
    """Speech is heard while it is still being made. When the Mac is busy, making it takes longer than saying it, and the voice
    stopped in the middle of a sentence. So the beginning is held back just long enough that the rest arrives in time."""

    LETTERS = 13  # spoken in a second
    LONGEST = 5  # seconds of speech, more is never held back

    def __init__(self):
        self.speeds = [1.3]  # seconds of speech made in one second, for the last sentences

    def needed(self, text: str) -> float:
        """Seconds of speech to have before the first one is heard."""
        speed = min(self.speeds) * 0.9  # a little less than it was, because it goes up and down
        least = 0.6 if speed < 1.6 else 0.0  # the first piece alone is over before the second one is made
        return min(self.LONGEST, max(least, len(text) / self.LETTERS * (1 - speed)))

    def learn(self, speech: float, took: float) -> None:
        if speech > 1.5 and took > 0:  # short ones say little about it
            self.speeds = [*self.speeds[-1:], speech / took]

    def hold(self, sounds, text: str, clock=time.perf_counter):
        """The same pieces (rate, sound), the first ones together once there are enough."""
        needed, kept, ready, start, made = self.needed(text), [], 0.0, None, 0.0
        for rate, sound in sounds:
            if start is None:
                start = clock()  # the time before the first sound says nothing about the speed
            else:
                made += len(sound) / rate
                now = clock()
            ready += len(sound) / rate
            if kept is not None:
                kept.append((rate, sound))
                if ready < needed:
                    continue
                yield from kept
                kept = None
            else:
                yield rate, sound
        yield from kept or ()
        if made:
            self.learn(made, now - start)
