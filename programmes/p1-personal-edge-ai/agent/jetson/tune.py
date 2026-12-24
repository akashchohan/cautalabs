"""Takes the music of this Mac out of the microphone's sound, so the owner is heard over a song.

echo.py does it for Cauta's own voice, in sentences. A song goes on for minutes, so here the two clocks drift apart and that
must be corrected. Then each of 513 pitches learns by itself how the room repeats it (least squares over some seconds).
Moments that do not fit, because somebody speaks, hardly count while it learns."""

import numpy as np

RATE = 16_000
SIZE, STEP = 1024, 256  # 64 ms at a time, every 16 ms
TAPS = 20  # the room's echo: 20 steps, 0.32 s
KEEP = 0.97  # for every tenth of a second: it remembers about 3 seconds
FARTHEST = 2 * RATE  # the clocks may differ this much
EARLY = SIZE // 2
HOLD = 2400  # the microphone waits 0.15 s, because the song's sound may arrive here a little later than it is heard
HISTORY = 12 * RATE
SHAPE = np.sqrt(np.hanning(SIZE + 1)[:SIZE]).astype(np.float32)


class Tune:
    def __init__(self, taps: int = TAPS, keep: float = KEEP):
        self.taps, self.keep = taps, keep
        self.song = np.zeros(HISTORY, dtype=np.float32)
        self.end = 0  # the moment of the song's last sample, on this Mac's clock
        self.told = False  # a song was here at all
        self.gain = 0.0  # how many dB of it are taken out now
        self.again()

    def again(self) -> None:
        """Look anew for how late the room gives the song back."""
        self.heard, self.hold = np.zeros(0, dtype=np.float32), np.zeros(HOLD, dtype=np.float32)
        self.points: list[tuple[int, float]] = []  # when, and how late it was then
        self.late: tuple[float, float] | None = None  # samples late at that moment, and the drift per sample
        self.middle = self.looked = 0
        self.x = np.zeros((self.taps, SIZE // 2 + 1), dtype=np.complex64)
        self.r = np.zeros((SIZE // 2 + 1, self.taps, self.taps), dtype=np.complex64)
        self.p = np.zeros((SIZE // 2 + 1, self.taps), dtype=np.complex64)
        self.mic, self.ref = np.zeros(SIZE - STEP, dtype=np.float32), np.zeros(SIZE - STEP, dtype=np.float32)
        self.tail, self.ready = np.zeros(SIZE, dtype=np.float32), np.zeros(STEP, dtype=np.float32)
        self.room, self.fresh = np.zeros_like(self.p), 0  # what it learned, and the steps since then
        self.power = np.full(SIZE // 2 + 1, 1e-3, dtype=np.float32)

    def play(self, at: int, sound: np.ndarray) -> None:
        """at: the moment of its first sample."""
        gap = at - self.end
        if not self.told or abs(gap) > HISTORY // 2:
            self.song[:], gap = 0, 0
        self.song = np.concatenate([self.song, np.zeros(max(0, gap), dtype=np.float32), sound])[-HISTORY:]
        self.end, self.told = at + len(sound), True

    def _played(self, first: float, size: int, drift: float = 0.0) -> np.ndarray:
        """The song from that moment on, also between two samples."""
        where = first - (self.end - HISTORY) + np.arange(size) * (1 + drift)
        low = np.floor(where).astype(int)
        part = (where - low).astype(np.float32)
        good = np.clip(low, 1, HISTORY - 3)
        a, b, c, d = (self.song[good + i] for i in (-1, 0, 1, 2))
        smooth = b + 0.5 * part * (c - a + part * (2 * a - 5 * b + 4 * c - d + part * (3 * (b - c) + d - a)))
        return np.where((low >= 1) & (low < HISTORY - 3), smooth, 0).astype(np.float32)

    def _find(self, end: int) -> None:
        """Slide the last 2 seconds along the song until they fit."""
        size = len(self.heard)
        far = 1500 if self.late else FARTHEST
        guess = self._late_at(end - size // 2) if self.late else 0
        first = int(end - size - guess) - far
        played = self._played(first, size + 2 * far)
        if np.sqrt(np.mean(played**2)) < 1e-3:
            return
        n = 1 << int(np.ceil(np.log2(len(played) + size)))
        both = np.fft.rfft(played, n) * np.conj(np.fft.rfft(self.heard, n))
        fit = np.fft.irfft(both / (np.abs(both) ** 0.8 + 1e-9), n)[: 2 * far]
        best = int(np.argmax(np.abs(fit)))
        if self.late and abs(fit[best]) >= 5 * np.sqrt(np.mean(fit**2)):  # an echo may be louder than the direct way: stay near
            best = far - 40 + int(np.argmax(np.abs(fit[far - 40 : far + 40])))
        if not 0 < best < 2 * far - 1 or abs(fit[best]) < (5 if self.late else 7) * np.sqrt(np.mean(fit**2)):
            return
        l, m, r = (abs(float(fit[best + i])) for i in (-1, 0, 1))
        late = end - size - (first + best + 0.5 * (l - r) / (l - 2 * m + r - 1e-12))
        if late < 2 * EARLY - HOLD:
            return  # it would be heard before it is played
        if self.points and abs(late - self._late_at(end - size // 2)) > 40:
            return
        self.points = [*self.points[-19:], (end - size // 2, late)]
        when, lates = np.array(self.points).T
        drift = 0.0
        if len(self.points) >= 4:
            drift = float(np.polyfit(when - when[-1], lates, 1)[0])
        self.middle = when.mean()
        self.late = (float(lates.mean()), drift if abs(drift) < 3e-4 else 0.0)

    def _late_at(self, when: float) -> float:
        return self.late[0] + self.late[1] * (when - self.middle)

    def take_out(self, sound: np.ndarray, end: int) -> np.ndarray:
        """A new piece of the microphone. end: where it ends on this Mac's clock. What comes back is 0.2 s late."""
        now, waiting = sound, np.concatenate([self.hold, sound])
        sound, self.hold, end = waiting[: len(now)], waiting[len(now) :], end - HOLD
        self.heard = np.concatenate([self.heard, sound])[-2 * RATE :]
        if end - self.looked > (RATE if self.late else RATE // 2) and len(self.heard) >= 1.5 * RATE:
            self.looked = end
            self._find(end)
        if self.late is None or end - self.end > 3 * RATE:  # not found, or no song any more
            return now
        first = end - len(sound)
        song = self._played(first - self._late_at(first) + EARLY, len(sound), -self.late[1])
        self.mic, self.ref = np.concatenate([self.mic, sound]), np.concatenate([self.ref, song])
        steps = (len(self.mic) - SIZE) // STEP + 1
        if steps > 0:
            cut = np.arange(steps)[:, None] * STEP + np.arange(SIZE)
            y, x = np.fft.rfft(self.mic[cut] * SHAPE), np.fft.rfft(self.ref[cut] * SHAPE)
            self.mic, self.ref = self.mic[steps * STEP :], self.ref[steps * STEP :]
            line = np.concatenate([self.x, x])  # each step with the ones before it
            past = np.stack([line[self.taps - i : self.taps - i + steps] for i in range(self.taps)], axis=-1).transpose(1, 0, 2)  # pitch, step, tap
            self.x = line[-self.taps:]
            y = y.T
            before = y - np.einsum("fst,ft->fs", past, self.room)
            weight = 1 / (np.abs(before) ** 2 + 0.1 * self.power[:, None] + 1e-7)
            self.power = 0.9 * self.power + 0.1 * np.median(np.abs(before) ** 2, axis=1)
            held = past.conj() * weight[..., None]
            keep = self.keep ** (steps * STEP / 1600)
            self.r = self.r * keep + np.einsum("fsa,fsb->fab", held, past, optimize=True)
            self.p = self.p * keep + np.einsum("fsa,fs->fa", held, y)
            self.fresh += steps
            if self.fresh * STEP >= 1536:  # ten times a second, however small the pieces are
                self.room, self.fresh = self._room(), 0
            left = np.fft.irfft((y - np.einsum("fst,ft->fs", past, self.room)).T) * SHAPE * 0.5
            for one in left:
                self.tail += one
                self.ready = np.concatenate([self.ready, self.tail[:STEP]])
                self.tail = np.concatenate([self.tail[STEP:], np.zeros(STEP, dtype=np.float32)])
        rest, self.ready = self.ready[: len(sound)], self.ready[len(sound) :]
        rest = np.concatenate([np.zeros(len(sound) - len(rest), dtype=np.float32), rest]).astype(np.float32)
        if np.abs(song).max() > 1e-3:
            self.gain = 0.9 * self.gain + 0.1 * 10 * np.log10((np.mean(sound**2) + 1e-12) / (np.mean(rest**2) + 1e-12))
        return rest

    def _room(self) -> np.ndarray:
        size = np.trace(self.r, axis1=1, axis2=2).real[:, None, None] / self.taps
        return np.linalg.solve(self.r + (1e-3 * size + 1e-9) * np.eye(self.taps), self.p[..., None])[..., 0]
