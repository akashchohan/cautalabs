"""Prepares a text for speaking, the way an actor marks a script: breaths, small sounds, feelings and spoken words.

A model writes few such marks, so rules add them. They look only at the words, take no time, and never change facts.
"""

import random
import re
import time

SOUND = r"\[(?:breath|sigh|chuckle|laugh|gasp|clear throat|sniff|cough|groan|shush|sneeze|swallow|yawn)\]"
MARK = re.compile(r"\[[a-z ]+\]", re.IGNORECASE)
SAD = re.compile(r"\b(i'm (so |really )?sorry|sorry to hear|passed away|died|dead|killed|funeral|grief|heartbr\w+|cancer|victims?|tragic\w*|injured)\b", re.IGNORECASE)
# (what is said, the sound before it, the feeling). The first that fits counts.
FEELINGS = [
    (re.compile(r"\b(haha\w*|hilarious|funny|silly|joke|joking|ridiculous|lol)\b", re.IGNORECASE), "[laugh]", "[amused]"),
    (re.compile(r"\b(weird|strange|odd|bizarre|whoa|wow|no way|unbelievable|unexpected\w*|shocking|suspicious|creepy)\b", re.IGNORECASE), "[gasp]", "[surprised]"),
    (re.compile(r"\b(unfortunately|sadly|such a shame|what a pity|out of luck)\b", re.IGNORECASE), "[sigh]", ""),
    (re.compile(r"\b(congrat\w*|well done|it works|it worked|finally|brilliant|fantastic|amazing|awesome|great news|nailed|proud|yay|woo\w*|let's go)\b", re.IGNORECASE), "", "[excited]"),
    (re.compile(r"\b(tired|sleepy|late at night|go to bed|get some sleep|boring)\b", re.IGNORECASE), "[yawn]", ""),
]  # fmt: skip
SPOKEN = [(re.compile(rf"\b{a}" + (r"\b" if a[-1].isalpha() else "")), b) for a, b in {
    "However,": "But", "Therefore,": "So", "Additionally,": "Also,", "Furthermore,": "And", "In addition,": "Also,",
    "I am": "I'm", "I have (?=\\w+ed\\b|been|got|found)": "I've ", "I will": "I'll", "[Ii]t is(?= \\w)": "it's", "[Tt]hat is(?= \\w)": "that's",
    "[Tt]here is(?= \\w)": "there's", "[Yy]ou are(?= \\w)": "you're", "[Tt]hey are(?= \\w)": "they're", "[Ww]e are(?= \\w)": "we're",
    "do not": "don't", "does not": "doesn't", "did not": "didn't", "is not": "isn't", "are not": "aren't", "cannot": "can't",
    "could not": "couldn't", "would not": "wouldn't", "will not": "won't", "was not": "wasn't", "have not": "haven't",
}.items()]  # fmt: skip
SIGHS = 300.0  # seconds between two sighs, also those a model writes. More of them sound tired, not human
NEW_ANSWER = 4.0  # seconds of quiet, then the next words begin a new answer
LONG = 130  # characters: nobody says more in one breath


def as_spoken(text: str) -> str:
    text = re.sub(r"\b([Ww])e{2,}l+\b", r"\1elll", text)  # “Weeell” would be read as “wheel”
    for written, said in SPOKEN:
        text = written.sub(lambda m, said=said: said[0].upper() + said[1:] if m[0][0].isupper() else said, text)
    return text


def in_breaths(sentence: str) -> list[str]:
    """A long sentence in two parts, at the comma nearest its middle."""
    if len(sentence) < LONG:
        return [sentence]
    places = [m.end() for m in re.finditer(r"[,;:]\s|\s[–—-]\s", sentence) if 35 < m.end() < len(sentence) - 35]
    if not places:
        return [sentence]
    cut = min(places, key=lambda place: abs(place - len(sentence) / 2))
    return [sentence[:cut].strip(), *in_breaths(sentence[cut:].strip())]


class Actor:
    def __init__(self, seed: int | None = None):
        self.chance = random.Random(seed)
        self.last = 0.0  # when it was asked last
        self.said = 0  # characters since the last breath
        self.since = 0  # sentences since the last other sound
        self.sad = False
        self.sighed = -SIGHS

    def _sighs(self, text: str, now: float) -> str:
        """One sigh at most now and then. The others become a breath in, or nothing in the middle of a text."""
        def one(found: re.Match) -> str:
            if now - self.sighed >= SIGHS:
                self.sighed = now
                return found[0]
            return "[breath]" if not found.start() else ""
        return re.sub(r" {2,}", " ", re.sub(r"\[sigh\]", one, text, flags=re.IGNORECASE))

    def prepare(self, text: str, now: float | None = None) -> str:
        now = time.monotonic() if now is None else now
        first = now - self.last > NEW_ANSWER
        if first:
            self.said, self.since, self.sad = LONG if self.chance.random() < 0.7 else 0, 2, False
        self.last = now + len(text) / 40  # it is asked again while this is being made
        self.sad = self.sad or bool(SAD.search(text))
        out = []
        for sentence in re.split(r"(?<=[.!?…])\s+(?=[\[\"'A-Z0-9])", as_spoken(text.strip())):
            if sentence:
                out.append(self._sentence(sentence, len(text)))
        return self._sighs(" ".join(out), now)

    def _sentence(self, sentence: str, whole: int) -> str:
        words = MARK.sub("", sentence).strip()
        marked, before = MARK.findall(sentence), ""
        if re.search(SOUND, sentence, re.IGNORECASE):
            self.since = 0
        elif len(words) > 3:
            self.since += 1
            sound = feeling = ""
            if self.sad:
                sound = "[sigh]" if self.since > 2 and SAD.search(words) else ""
            else:
                sound, feeling = next(((s, f) for fits, s, f in FEELINGS if fits.search(words)), ("", ""))
            if self.since < 2:  # not one after the other
                sound = ""
            if not sound and self.since > 4 and whole > 60:  # what a body does now and then while it talks
                sound = self.chance.choice(["[swallow]", "[swallow]", "[sniff]", "[clear throat]"])
            if sound:
                self.since = 0
                before = sound + " "
            if feeling and not marked:
                before += feeling + " "
        parts = in_breaths(sentence)
        if not before.startswith("[") and not re.match(SOUND, sentence, re.IGNORECASE) and len(words) > 24 and self.said + len(words) > LONG:
            before, self.said = "[breath] " + before, 0
        self.said += len(words)
        if len(parts) > 1:
            self.said = len(parts[-1])
        return before + " [breath] ".join(parts)
