"""Takes Cauta's own voice out of the microphone's sound, so you can be heard while it speaks.

The page sends what it plays, with the moment it is heard. The room changes that sound: later, softer, with an echo. This
finds the change by comparing both over the last seconds (a Wiener filter), makes the same echo itself, and subtracts it."""

import numpy as np

RATE = 16_000
FRAME = 8192  # half a second is compared at a time
TAPS = 5600  # how long the room's echo lasts at most: 0.35 s
EARLY = 480  # the played sound may be 30 ms earlier than thought
FARTHEST = 2 * RATE  # the two clocks may differ this much, after the first rough guess
FORGET = 0.985  # for every tenth of a second: it follows a room that changes, and lasts for some seconds
QUIET = 4e-6  # softer than this (0.002) is only the room
LOUDER = 4.0  # 6 dB more than usual is left over: that is not Cauta
ALIKE = 0.5  # what is left resembles what was played this much: the room changed (0.56 to 0.85), nobody spoke (0.03 to 0.42)
WINDOW = np.hanning(FRAME).astype(np.float32)


class Echo:
    def __init__(self):
        self.played: dict[int, np.ndarray] = {}  # tenths of a second of what was played, by their number
        self.mic = np.zeros(FRAME, dtype=np.float32)
        self.late: int | None = None  # samples from "played" to "heard"
        self.cross = np.zeros(FRAME // 2 + 1, dtype=np.complex64)
        self.power = np.zeros(FRAME // 2 + 1, dtype=np.float32)
        self.room = np.zeros(TAPS, dtype=np.float32)
        self.left = np.zeros(FRAME, dtype=np.float32)  # what stayed of the last half second
        self.past: list[np.ndarray] = []  # the microphone since it began to speak, to find how late it is
        self.gain = 0.0  # how many dB of its voice are removed at the moment
        self.leaks: list[float] = []  # what usually stays of its voice, as a share
        self.fading = 0.0  # how loud its voice was just now
        self.over = 0  # samples since its last sound reached the microphone. 0: it can still be heard, or nobody knows
        self.other = 0  # how many tenths of a second in a row held more than that: somebody else is speaking

    def play(self, at: int, sound: np.ndarray) -> None:
        """at: the moment of its first sample, on the page's clock."""
        while len(sound):
            number, start = divmod(at, 1600)
            piece = self.played.setdefault(number, np.zeros(1600, dtype=np.float32))
            some = sound[: 1600 - start]
            piece[start : start + len(some)] += some
            at, sound = at + len(some), sound[len(some) :]
        for old in [n for n in self.played if n < max(self.played) - 1200]:
            del self.played[old]

    def _was_played(self, end: int, size: int) -> np.ndarray:
        """The last samples before end, on the page's clock."""
        first, last = (end - size) // 1600, (end - 1) // 1600
        silence = np.zeros(1600, dtype=np.float32)
        whole = np.concatenate([self.played.get(n, silence) for n in range(first, last + 1)])
        return whole[end - size - first * 1600 :][:size]

    def _find(self, end: int) -> None:
        """Slide one along the other until they fit. 1.5 s of speech are enough."""
        heard = np.concatenate(self.past[-30:])
        size = len(heard)
        played = self._was_played(end + FARTHEST, size + 2 * FARTHEST)
        if np.sqrt(np.mean(played**2)) < 1e-3:
            return
        n = 1 << int(np.ceil(np.log2(len(played) + size)))
        a, b = np.fft.rfft(played, n), np.fft.rfft(heard, n)
        both = a * np.conj(b)
        fit = np.abs(np.fft.irfft(both / (np.abs(both) ** 0.7 + 1e-9), n)[: 2 * FARTHEST])
        best = int(np.argmax(fit))
        if fit[best] > 8 * np.sqrt(np.mean(fit**2)):
            self.late = FARTHEST - best

    def take_out(self, sound: np.ndarray, end: int) -> np.ndarray:
        """sound: a new piece of the microphone. end: where it ends on the page's clock, by a rough guess."""
        self.mic = np.concatenate([self.mic, sound])[-FRAME:]
        self.past = [*self.past[-40:], sound]
        if self.late is None and len(self.past) >= 15:
            self._find(end)
        if self.late is None:
            self.other = self.over = 0
            return sound
        end += EARLY - self.late
        played = self._was_played(end, FRAME)
        self.over = self.over + len(sound) if np.abs(played[-len(sound) - EARLY :]).max() < 1e-3 else 0
        if np.sqrt(np.mean(played[-len(sound) - 1600 :] ** 2)) < 1e-4:
            self.other = 0
            return sound
        x, y = np.fft.rfft(played * WINDOW), np.fft.rfft(self.mic * WINDOW)
        if self.other < 2:  # another voice would only confuse it
            self.cross = self.cross * FORGET + np.conj(x) * y
            self.power = self.power * FORGET + np.abs(x) ** 2
        self.room = np.fft.irfft(self.cross / (self.power + 1e-3 * self.power.mean() + 1e-9))[:TAPS].astype(np.float32)
        n = 16_384
        mine = np.fft.irfft(np.fft.rfft(played, n) * np.fft.rfft(self.room, n), n)[FRAME - len(sound) : FRAME]
        rest = (sound - mine).astype(np.float32)
        self.left = np.concatenate([self.left, rest])[-FRAME:]
        before, after = np.mean(sound**2) + 1e-12, np.mean(rest**2) + 1e-12
        self.gain = 0.9 * self.gain + 0.1 * 10 * np.log10(before / after)
        self._look_for_others(float(after), float(np.mean(mine**2)))
        if self.other >= 2 and self._still_cauta(played):  # a speaker or a head moved: learn the room again, quickly
            self.other = 1
            self.cross, self.power = self.cross * 0.7, self.power * 0.7
        return rest

    def _still_cauta(self, played: np.ndarray) -> bool:
        """Slide what is left along what was played. Cauta's own voice fits somewhere, another voice fits nowhere."""
        n = 2 * FRAME
        fit = np.abs(np.fft.irfft(np.fft.rfft(played, n) * np.conj(np.fft.rfft(self.left, n)), n)).max()
        return bool(fit > ALIKE * np.sqrt(np.sum(played**2) * np.sum(self.left**2) + 1e-12))

    def _look_for_others(self, left: float, mine: float) -> None:
        usual = float(np.median(self.leaks)) if len(self.leaks) >= 10 else 1.0
        self.fading = max(mine, self.fading * 0.25)  # the room goes on for a moment after each word
        if left > QUIET and left > LOUDER * usual * (self.fading + QUIET):
            self.other += 1
        else:
            self.other = 0
        if mine > QUIET and self.other < 2:
            self.leaks = [*self.leaks[-40:], left / mine]
