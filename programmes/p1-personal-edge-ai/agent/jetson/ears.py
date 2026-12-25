"""Cauta's ears: speech to text, on the Mac or on a Jetson. It writes English only; on a Mac you may also speak Hindi, or mix
the two, and mac/english.swift turns it into English. Nothing is saved here.

It connects out to the Pi. The page sends sound in pieces of a tenth of a second; the words so far go back
while you are still speaking, and the finished sentence when you stop. Four small models work together:
one hears that someone speaks, one writes the words, one judges from your tone whether you have finished,
and one tells your voice from others. On the Mac a fifth, larger one reads the sentence again during the pause:
it knows the names you use, and its text is the one that counts.
Try it alone:  python ears.py --try speech.wav     (16,000 samples a second, one channel)
"""

import base64
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
import weakref
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import onnxruntime
import sherpa_onnx
from echo import Echo
from tune import Tune

MODELS = Path(os.environ.get("CAUTA_EARS_MODELS") or Path(__file__).with_name("models"))
RATE = 16000
WINDOW = 512  # the speech detector looks at 32 ms at a time
PAUSE_SECONDS = 0.2  # a pause this long is judged: have you finished?
# How sure the judge is (0 to 1), and how much longer to wait then. If you go on after all, the page
# joins the two parts, so a wrong guess costs little.
WAITS = ((0.85, 0), (0.5, 0.1), (0.15, 0.45), (0, 1.0))
READER_SECONDS = 0.8  # longer than this nobody waits for the careful reader; the quick text is good too
ACCENTS = ("American", "Australian", "British", "Canadian", "Indian", "Irish", "New Zealand", "Singapore", "South African")
SINGS = {"Indian": " and often name Hindi and Punjabi songs, singers and films"}  # what else to expect
ENGLISH_SECONDS = 1.5  # how long to wait until Hindi has become English. After that your own words go on: Claude knows Hindi
# Words in the letters of Hindi, Punjabi or Urdu, and common ones in English letters that mean nothing in English
HINDI = re.compile(r"[\u0900-\u097f\u0a00-\u0a7f\u0600-\u06ff]+|\b(?:kar ?(?:do|de|na|ke|ega)|karo|karna|kardo|thod[ai]|mujhe|mer[ai]|tum|tumhar[ai]|nahin?|kya|kyun?|kaise|kais[ai]|"
                   r"hain?|chala ?(?:o|do)|bajao|kholo?|khol ?do|batao|dikha ?(?:o|do)|bhejo|bolo|wal[aie]|ya+r|aur|abhi|phir|accha|ruko|roko|roco|chup|gaana)\b", re.IGNORECASE)  # fmt: skip
HINDI_STOP = re.compile(r"\W*(?:ruko|roko|roco|ruk ja ?o?|chup|रुको|रुक जाओ|रोको|चुप|बस)(?: (?:karo|kar|ho jao|करो|कर|हो जाओ))?\W*", re.IGNORECASE)
OFF = re.compile(r"\bban ?d?,? ?(?=k[ae]r)", re.IGNORECASE)  # बंद, "off", as an English ear writes it
TURN_ON = re.compile(r"\b(?:on|chalu|chala|jala)\b|चालू|चला|जला|ऑन", re.IGNORECASE)
CALLED = re.compile(r"\W*(?:(hey|hi|ok|okay|हे|हैलो|ओके|अरे)[ ,.]+)?(?:cauta|कौटा|कॉटा|काउटा|कोटा|कौता|काउता|कॉउटा|कोता|कावटा|कव्टा)(?![\w\u0900-\u097f])[ ,.!?।]*", re.IGNORECASE)
UNFINISHED = re.compile(r"(\b(and|or|but|so|because|the|a|an|to|of|for|with|my|at|if|um|uh|hmm|some|open|play|call|tell|ask|send|find|about|from|then|when|i|was|like|very|please can you|can you|could you)|,)$", re.IGNORECASE)
BEFORE_SECONDS = 1.0  # sound kept from just before speech was noticed, so no first word is cut
LEAD = np.zeros(int(RATE * 0.5), dtype=np.float32)  # the model misses a word that starts at once
LONGEST_SECONDS = 60  # one sentence never keeps more sound than this
LONGEST_IN_TALK = 25  # when a long talk is written down, a line never gets longer than this
SAME_PERSON = 0.45  # this alike, two sentences of a talk come from one person
DIP, DIP_SHARE = 3, 0.12  # three windows this much quieter than the loudest one: perhaps the end
SURE_SECONDS = 1.5  # less speech than this says too little about who is speaking
CHECK_SECONDS = (0.8, SURE_SECONDS)  # when a voice is compared while it still speaks
# How alike two voices must be, for normal and for very short sentences. Measured on 2026-12-23 with 140 of the owner's own
# sentences and 24 strangers: a stranger gets in 0 to 2% of the time. With 0.4, the limit before, the owner's short
# sentences missed it in 17% of the cases, and an iPhone's microphone takes away another 0.1 to 0.2.
SAME_VOICE, MAYBE_SAME = 0.3, 0.26
# Through the glasses the owner reached only 0.28 and 0.33 in short sentences (2026-12-23). But the glasses know who speaks:
# the Even app marks sound from the wearer, and a press of the ring says that the next sentence is meant for Cauta.
WORN_VOICE, WORN_LEARNS = 0.22, 0.2
SONG_SECONDS = 4  # a singer never pauses, so the careful reader looks at the last seconds again and again
GOING_SECONDS = 30  # so long after a sentence that was surely yours, the next ones need only be about as alike as with its name.
# On 2026-12-24 your own voice went from 0.25 to 0.9, and one sentence in ten fell just below the limit
CALLED_VOICE = 0.2  # enough for a sentence that calls Cauta by name. Then a stranger must know the name as well
# While Cauta speaks, its own voice can come back through the microphone. So every 0.13 s the last 0.7 s are compared
# with the owner. Measured: Cauta alone stays below 0.25 in 95% of the looks and below 0.37 in 99%; the owner talking over
# it reaches 0.3 to 0.55 within half a second. One clear look stops Cauta, or two weaker ones in a row.
CLEARLY, BREAKS_IN, LAST_SECONDS, EVERY = 0.42, 0.3, 0.7, 4  # EVERY is in windows of 32 ms
PERHAPS = 0.24  # this may be the owner: Cauta turns its voice down, which makes the next look much clearer
# After its last word Cauta can still be heard in the room. Its ears open after this long and a short silence, or at the latest.
OVER = 9  # tenths of a second out of the last 15 that somebody must speak over Cauta to interrupt it
NOTICED_SECONDS = 2.0  # how long it looks for a "stop" after it noticed somebody
TAIL_SECONDS = 0.2  # with its own sound taken out: how long the room rings on after its last word
ECHO_SECONDS, SILENT_SECONDS, LATEST_SECONDS = 0.4, 0.3, 1.6
SURELY = 0.45  # this alike, a sentence also teaches how the owner sounds through today's microphone
STOP = re.compile(r"\b(stop|wait|pause|shut up|be quiet|quiet|enough|hold on|never ?mind|cancel)\b", re.IGNORECASE)
# Orders for the music that count whoever says them: over a singer no voice can be recognised, and they harm nobody.
LITTLE = r"(?:(?:just )?(?:a )?(?:little|bit|lot)(?: bit)? )?"
SONG = r"(?:the |this |that |my )?(?:song|music|video|track)"
ORDERS = {
    "volume down": re.compile(rf"\b(?:volume {LITTLE}(?:down|low|lower|less)|turn (?:the volume|{SONG}) {LITTLE}down|turn down (?:the volume|{SONG})|(?:lower|reduce|decrease) (?:the volume|volume|{SONG}))\b", re.IGNORECASE),
    "volume up": re.compile(rf"\b(?:volume {LITTLE}(?:up|high|higher|more|loud|louder)|turn (?:the volume|{SONG}) {LITTLE}up|turn up (?:the volume|{SONG})|(?:raise|increase) (?:the volume|volume|{SONG}))\b", re.IGNORECASE),
    "pause the song": re.compile(rf"\b(?:pause|stop) {SONG}\b", re.IGNORECASE),
    "next song": re.compile(rf"\b(?:skip {SONG}|(?:play )?(?:the )?next (?:song|track|video))\b", re.IGNORECASE),
}  # fmt: skip
NAMED_ORDERS = {  # these are also in songs, so only right behind the name
    "volume down": re.compile(rf"\bcauta\W+(?:please )?(?:(?:turn|make) it )?{LITTLE}(?:down|lower|quieter|softer)\b", re.IGNORECASE),
    "volume up": re.compile(rf"\bcauta\W+(?:please )?(?:(?:turn|make) it )?{LITTLE}(?:up|louder)\b", re.IGNORECASE),
    "pause the song": re.compile(r"\bcauta\W+(?:please )?(?:pause|stop)\b", re.IGNORECASE),
    "next song": re.compile(r"\bcauta\W+(?:please )?(?:next|skip)\b", re.IGNORECASE),
}
SHORT = re.compile(r"(hey |ok |okay )?(cauta[ ,]*)?(stop|wait|pause|quiet|enough|cancel|yes|yeah|no|cauta)( it| that| please)?\W*", re.IGNORECASE)
# It has never heard of Cauta and writes something close to it. These were collected from six voices.
# Without "hey" in front, a word that also means something else counts only if a request follows.
SOUNDS_LIKE = "cauter|couter|kauter|kouter|cowter|kaota|kata|cata|cauda|cauta|kauta|cowta|kowta|carta|cota|couta|kauda|cawta|kota|couda|cautia|gouda"
WORDS_LIKE = "take ?out|head ?quarters?|kodak|coda|carter|karter|cotter|kotta|cutter|porter|quarter|counter|culture|catcher|coucher|caution|capture|cotta"
ASKS = "what|who|where|when|why|how|look|play|open|stop|can|could|will|would|turn|show|tell|find|search|is (?:it|there|my|the)|are (?:you|there)|do (?:you|i)|does|did|please|go|set|send|read|remind|pause|let's|i"
KIN = r"[ck]h?(?:au|ou|ow|oo|ao|aw|ay|ai|a|e|o|u)[uw]?[np]?(?:tt?|d)h?(?:a|er|ah|u|o|ar|or|ia|ua)"  # Kota, Coda, Cooter, Kauter, Kayta, Counta ...
PARTS = r"(?:cut|count|cart|caught) (?:a|on|her)(?=[,.!?]|$)|take ?out|claude|cloud"  # only right after "hey"
NAME = re.compile(rf"^(?:(hey|hay|hi|ok|okay|hello)[ ,.]+(?:{SOUNDS_LIKE}|{WORDS_LIKE}|{KIN}|{PARTS})|(?:he )?(?:{SOUNDS_LIKE})|(?:{WORDS_LIKE}|{KIN})(?=[,.]? (?:{ASKS})(?:s|ed)?\b|[.,!?]*$))\b", re.IGNORECASE)
# Further on in a sentence the name counts only where you would call somebody: after "hey", or between pauses.
OTHERS = "counter|carter|quota|cola|coder|dakota|aikota|cauchy|kaua"
CALLS = re.compile(rf"(^|[.,!?] )(?:(?:hey|hay|hi|ok|okay|hello)[ ,.]+(?:{KIN}|{OTHERS})|a (?:{KIN}|{OTHERS})(?=\W*$))\b", re.IGNORECASE)
AFTER_PAUSE = re.compile(rf"([,.!?] )(?:{KIN}|{OTHERS})(?=[.!?]*$|, (?!and\b|or\b))", re.IGNORECASE)
# While it only waits for its name, a short sentence without it gets a second look with these words. From a bed, "Hey Cauta"
# otherwise became "Hey", "Good day" or "Here comes". The ordinary words are there so that it does not hear its name in them.
CALL_SECONDS, CALL_WORDS = 1.8, ["Hey Cauta", "good", "got it", "could", "hello", "count", "quarter", "Carol"]
FLUSH = np.zeros(int(RATE * 0.8), dtype=np.float32)  # silence that pushes out the last words
PI = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2",
      os.environ.get("CAUTA_PI", "cauta@rasp5"), "exec cauta/.venv/bin/python cauta/core/bridge.py "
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
    settings.silero_vad.min_silence_duration = PAUSE_SECONDS
    settings.silero_vad.min_speech_duration = 0.1  # with the usual 0.25 it missed a lone "Stop"
    settings.sample_rate = RATE
    return sherpa_onnx.VoiceActivityDetector(settings, buffer_size_in_seconds=60)


class Judge:
    """Has the speaker finished, or only paused? Smart Turn v3.2 listens to the tone of the last 8 seconds."""

    LENGTH = RATE * 8

    def __init__(self):
        settings = onnxruntime.SessionOptions()
        settings.intra_op_num_threads = 2
        self.model = onnxruntime.InferenceSession(MODELS / "turn.onnx", settings, providers=["CPUExecutionProvider"])
        self.window = np.hanning(401)[:-1]
        self.bands = self._bands()

    def finished(self, sound: np.ndarray) -> float:
        sound = np.pad(sound[-self.LENGTH :], (max(0, self.LENGTH - len(sound)), 0))
        return float(self.model.run(None, {"input_features": self._picture(sound)})[0].ravel()[0])

    def _picture(self, sound: np.ndarray) -> np.ndarray:
        """The sound as the picture Whisper models read: 80 pitch bands, 100 columns a second."""
        sound = (sound - sound.mean()) / np.sqrt(sound.var() + 1e-7)
        frames = np.lib.stride_tricks.sliding_window_view(np.pad(sound, 200, mode="reflect"), 400)[::160][:-1]
        power = np.abs(np.fft.rfft(frames * self.window)) ** 2
        bands = np.log10(np.maximum(power @ self.bands, 1e-10)).T
        return ((np.maximum(bands, bands.max() - 8) + 4) / 4).astype(np.float32)[None]

    @staticmethod
    def _bands() -> np.ndarray:
        def mel(hz):
            return np.where(hz < 1000, hz * 3 / 200, 15 + np.log(np.maximum(hz, 1) / 1000) * 27 / np.log(6.4))

        steps = np.linspace(0, mel(np.array(8000.0)), 82)
        edges = np.where(steps < 15, steps * 200 / 3, 1000 * np.exp((steps - 15) * np.log(6.4) / 27))
        tones, width = np.linspace(0, 8000, 201)[:, None], np.diff(edges)
        slopes = np.minimum((tones - edges[:-2]) / width[:-1], (edges[2:] - tones) / width[1:])
        return np.maximum(0, slopes) * 2 / (edges[2:] - edges[:-2])


class Voices:
    """Turns a voice into a short list of numbers, so two sentences can be compared. CAM++."""

    def __init__(self):
        settings = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(MODELS / "speaker.onnx"), num_threads=2)
        self.model = sherpa_onnx.SpeakerEmbeddingExtractor(settings)

    def print_of(self, sound: np.ndarray) -> np.ndarray:
        stream = self.model.create_stream()
        stream.accept_waveform(RATE, sound)
        stream.input_finished()
        numbers = np.array(self.model.compute(stream))
        return numbers / np.linalg.norm(numbers)


class Reader:
    """Qwen3-ASR: slower and more exact, and it can be told which names to expect. Only on a Mac (MLX)."""

    hint = ""  # how the owner speaks

    def __init__(self, folder: str):
        self.worker = ThreadPoolExecutor(1)  # the model stays in one thread of its own
        self.worker.submit(self._load, folder).result()

    def _load(self, folder: str) -> None:
        from mlx_audio.stt.utils import load_model

        self.model = load_model(folder)
        self._read(np.zeros(RATE, dtype=np.float32), ["Cauta"])  # the first one is slow, so do it now

    def expect(self, accent: str) -> None:
        """Measured on 2026-12-25 with 52 sentences of the author: 12.4% of the words wrong without it, 9.7% with it. The wording
        matters: only "Indian English accent." made it worse."""
        self.hint = f"The speaker is {accent} and has an {accent} English accent, talking to their voice assistant Cauta. They give short commands{SINGS.get(accent, '')}." if accent in ACCENTS else ""

    def start(self, sound: np.ndarray, names: list[str], any_language: bool = False) -> Future:
        return self.worker.submit(self._read_any if any_language else self._read, sound, names)

    def _read_any(self, sound: np.ndarray, names: list[str]) -> tuple[str, str]:
        """In the language that was spoken, and which one that is. It knows 30."""
        found = self.model.generate(sound, hotwords=names, max_tokens=600)
        language = found.language[0] if isinstance(found.language, list) else found.language
        return found.text.strip(), language or "English"

    def _read(self, sound: np.ndarray, names: list[str]) -> str:
        longest = min(400, 30 + int(len(sound) / RATE * 12))  # in noise it can go on writing for seconds, and everybody waits
        return self.model.generate(sound, language="English", hotwords=names, system_prompt=self.hint or None, max_tokens=longest).text.strip()


class English:
    """Turns Hindi, or Hindi mixed with English, into English."""

    def __init__(self, program: str):
        self.worker = ThreadPoolExecutor(1)
        self.process = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.used = time.monotonic()
        self.early: tuple[str, Future] | None = None  # begun during the pause, before the sentence is surely over
        self.start("लाइट बंद कर दो")  # the first one is slow, so do it now

    def start(self, text: str) -> Future:
        """Begin with it, if it is Hindi. The same words are not done twice."""
        called = CALLED.match(text)
        rest = OFF.sub("बंद ", text[called.end() :] if called else text)
        if self.early is None or self.early[0] != rest:
            if self.early:
                self.early[1].cancel()  # you went on speaking
            self.early = (rest, self.worker.submit(self._ask, rest))
        return self.early[1]

    def translate(self, text: str, language: str) -> str:
        return self.worker.submit(self._ask, {"text": text, "from": language}).result(timeout=20).strip()

    def warm(self) -> None:
        """macOS puts its model away after a while. Somebody begins to speak, so it is fetched before it is needed."""
        if time.monotonic() - self.used > 45:
            self.used = time.monotonic()
            self.worker.submit(self._ask, {})

    def _ask(self, text: str | dict) -> str:
        self.used = time.monotonic()
        self.process.stdin.write(json.dumps(text).encode() + b"\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())

    def __call__(self, text: str) -> str:
        """The name in front stays as it is. If it does not work, you get back what you said."""
        called = CALLED.match(text)
        rest = text[called.end() :] if called else text
        if HINDI_STOP.fullmatch(rest):
            rest = "Stop."
        elif HINDI.search(rest):
            try:
                english = self.start(rest).result(timeout=ENGLISH_SECONDS).strip()
                # Off must never become on. Then your own words are better: Claude understands Hindi too.
                turned = "बंद" in OFF.sub("बंद ", rest) and not TURN_ON.search(rest) and re.search(r"\bon\b", english)
                rest = rest if turned or not english else english
            except Exception:
                logging.exception("The Hindi could not be turned into English")
        return ((f"Hey Cauta, {rest}" if called[1] else f"Cauta, {rest}") if rest else "Hey Cauta") if called else rest


def better(careful: str, quick: str, names: list[str] = (), seconds: float = 0.0) -> str:
    """The careful text, unless it made something up: in silence that model recites the names it was given."""
    if HINDI.search(careful) and len(careful.split()) <= 6 * seconds + 2:
        return careful  # the quick model knows only English, so here it can only be wrong
    one, two = ([word.strip(".,!?").lower() for word in text.split()] for text in (careful, quick))
    alike = SequenceMatcher(None, " ".join(one), " ".join(two)).ratio()
    if careful and alike > 0.6 and len(one) <= len(two) * 1.5 + 2:
        return careful
    # Quite different. With an accent or a name the quick model is usually the one that is wrong ("Reject the" was
    # "Just reject that issue, please"). So believe the careful one if it is not a recital and fits the time.
    given = {word for name in names for word in name.lower().split()}
    own = sum(word not in given for word in one)
    return careful if two and own >= 2 and own * 2 >= len(one) and 0.7 * seconds <= len(one) <= 4.5 * seconds else quick


def with_name(text: str) -> str:
    """Write "Cauta" where a model wrote something that only sounds like it."""
    text = NAME.sub(lambda m: f"{m[1]} Cauta".replace("Hay", "Hey") if m[1] else "Cauta", text)
    return AFTER_PAUSE.sub(r"\1Cauta", CALLS.sub(r"\1Hey Cauta", text))


_playing = [0.0, False]


def mac_plays() -> bool:
    """Does a browser or a player on this Mac make sound now? Asked at most every 3 seconds."""
    if time.monotonic() - _playing[0] > 3:
        _playing[:] = time.monotonic(), False
        if shutil.which("pmset"):
            told = subprocess.run(["pmset", "-g", "assertions"], capture_output=True, text=True, errors="replace").stdout
            _playing[1] = bool(re.search(r'named: "Playing audio"|\((?:Spotify|Music|VLC)\)', told))
    return _playing[1]


class Song:
    """What the players on this Mac play just now, from the small app in mac/song. It runs only while something plays."""

    program = Path("/Applications/Cauta Song.app/Contents/MacOS/CautaSong")

    def __init__(self):
        self.places: weakref.WeakSet[Listener] = weakref.WeakSet()
        if self.program.exists():
            threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        while True:
            if self.places and mac_plays():
                self._follow()
            time.sleep(3)

    def _follow(self) -> None:
        with subprocess.Popen([self.program], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
            at, quiet = 0.0, 0
            while piece := process.stdout.read(3200):
                sound, now = as_sound(piece), time.monotonic() * RATE
                if abs(now - at) > RATE / 2:  # the first piece, or it stood still
                    at = now
                    self._tell(None, 0)
                self._tell(sound, int(at))
                at += len(sound)
                quiet = quiet + 1 if np.abs(sound).max() < 1e-4 else 0
                if quiet > 200 and not mac_plays():
                    process.terminate()

    def _tell(self, sound: np.ndarray | None, at: int) -> None:
        for place in list(self.places):
            place.songs.append((sound, at))


def order_in(text: str) -> str:
    """The last order for the music in it, in the words the Pi knows."""
    found = [(match.start(), order) for orders in (ORDERS, NAMED_ORDERS) for order, way in orders.items() for match in way.finditer(text)]
    return max(found)[1] if found else ""


def calls(text: str) -> bool:
    return re.search(r"\bcauta\b", text, re.IGNORECASE) is not None


class Models:
    def __init__(self):
        self.words, self.judge, self.voices = load_words(), Judge(), Voices()
        folder = os.environ.get("CAUTA_EARS_READER")
        self.reader = Reader(folder) if folder else None
        self.english = None
        if self.reader and (program := os.environ.get("CAUTA_ENGLISH")):
            self.english = English(program)


class Listener:
    """One open microphone. hear() takes sound and returns what is worth telling the page."""

    testing = False  # the voice test: tell everything that was heard, also what would be ignored
    song_of_mac: Song  # set when the ears start
    called: frozenset[str] = frozenset()  # how the owner's own way of saying its name is misheard, from the voice test

    def __init__(self, models: Models):
        self.models, self.detector = models, load_detector()
        self.owner = None  # the owner's voice in numbers; None: listen to everyone
        self.names = ["Cauta"]  # words the careful reader should expect
        self.reading: Future | None = None  # the careful reader, at work on the sentence so far
        self.waits = False  # Cauta waits only for its name
        self.sure_at = -(10**9)  # the sample at which the last sentence that was surely yours ended
        self.learning = False  # give back each sentence's voice instead of checking it
        self.rest = np.zeros(0, dtype=np.float32)
        self.before = np.zeros(0, dtype=np.float32)
        self.heard = 0  # samples since the microphone was opened
        self.stream = None  # open only while you speak
        self.pieces: list[np.ndarray] = []  # this sentence's sound
        self.began = 0
        self.told = self.seen = ""  # the words so far: sent to the page, and looked through for a "stop"
        self.loudest = 0.0  # the loudest 32 ms of this sentence
        self.quiet = 0.0  # seconds since you stopped
        self.wait = 0.0  # how long this pause may last before the sentence counts as finished
        self.checks = 0  # how often this sentence was compared with the owner's voice
        self.other = False  # it does not sound like the owner
        self.speaking = False  # Cauta itself is speaking just now
        self.mine = False  # and with a copy of the owner's voice, so a voice that fits proves nothing
        self.closed = 0  # the ears stay closed at least until this sample, and then until the echo is over. 0: open
        self.latest = np.zeros(0, dtype=np.float32)  # the last second and a bit, whoever it was
        self.silent = 0  # samples of quiet while the ears are closed
        self.echo, self.arrived, self.offset = Echo(), 0, None  # takes Cauta's sound out. Offset: the microphone's clock less the page's
        self.noticed = 0  # until this sample somebody else may be speaking over Cauta
        self.search: Future | None = None
        self.over: list[bool] = []  # for each tenth of the last 1.5 seconds: did somebody speak over Cauta?
        self.looked = 0  # when the careful reader last looked for a "stop" in that
        self.windows = 0
        self.hints = 0  # how many looks in a row sounded like the owner
        self.used: np.ndarray | None = None  # the owner's voice in everyday sentences, from the Pi
        self.near: np.ndarray | None = None  # the owner's voice through this microphone, learned while they talk
        self.worn = self.pressed = False  # the microphone sits in the owner's glasses; they pressed, and this is the first sentence
        self.role, self.roles = "", {"self": 0, "other": 0}  # who speaks now, says the Even app, and how much of this sentence
        self.song: Future | None = None  # the careful reader, looking for an order over a song
        self.noted = 0
        self.sung, self.named = 0, 0  # when it last looked, and how many looks in a row held the name without an order
        self.songs: deque[tuple[np.ndarray | None, int]] = deque(maxlen=100)  # what the Mac's players just played
        self.tune, self.ahead, self.useless = Tune(), None, 0  # takes that out. ahead: this Mac's clock less the microphone's
        self.later: Callable[[dict], None] | None = None  # set while a whole talk is written down, whoever speaks

    def write_down(self, later: Callable[[dict], None]) -> None:
        """From now on everybody counts, in any language. Finished lines go to later(), because translating takes a moment."""
        self.later, self.worker = later, ThreadPoolExecutor(1)
        self.known = [voice for voice in (self.owner, self.used, self.near) if voice is not None]
        self.owner, self.people = None, []

    def last_words(self) -> None:
        if self.stream is not None:
            self._finish()
        self.worker.submit(self.later, {"over": True})
        self.worker.shutdown(wait=False)

    def _line(self, quick: str, sound: np.ndarray) -> None:
        if self._speech() >= 0.35:
            reading = self.reading or (self.models.reader.start(sound, self.names, True) if self.models.reader else None)
            self.worker.submit(self._tell_line, quick, reading, self._who(sound), round(self.began / RATE, 1), round(self.heard / RATE, 1))
        self.reading = None

    def _tell_line(self, quick: str, reading: Future | None, who: str, at: float, to: float) -> None:
        text, language = quick, "English"
        try:
            if reading:
                text, language = reading.result(timeout=30)
        except Exception:
            logging.exception("The careful reader failed, so the quick text is used")
        if not re.search(r"\w", text):
            return
        line = {"said": text, "who": who, "at": at, "to": to, "language": language}
        if language != "English" and self.models.english:
            try:
                line["english"] = self.models.english.translate(text, language)
            except Exception:
                logging.exception("The translation failed")
        self.later(line)

    def _who(self, sound: np.ndarray) -> str:
        """The owner, or the same number for the same voice."""
        voice = self.models.voices.print_of(sound)
        if self.known and max(float(voice @ known) for known in self.known) >= SAME_VOICE:
            return "You"
        alike = [float(voice @ person) for person in self.people]
        best = max(range(len(alike)), key=alike.__getitem__, default=None)
        if best is None or (alike[best] < SAME_PERSON and self._speech() > SURE_SECONDS):  # a short word says too little
            self.people.append(voice)
            return f"Person {len(self.people)}"
        if alike[best] >= SAME_PERSON:
            mixed = self.people[best] * 0.8 + voice * 0.2
            self.people[best] = mixed / np.linalg.norm(mixed)
        return f"Person {best + 1}"

    def _alike(self, voice: np.ndarray) -> float:
        """How much this voice is the owner's. Another microphone changes a voice, so both prints count."""
        return max(float(voice @ known) for known in (self.owner, self.used, self.near) if known is not None)

    def _limit(self, usual: float) -> float:
        """How alike a voice must be. In a talk that is going on a little less, but not while a singer could be taken for you."""
        if self.worn:
            return WORN_VOICE
        going = not self.waits and self.heard - self.sure_at < GOING_SECONDS * RATE
        return min(usual, CALLED_VOICE) if going and not mac_plays() else usual

    def speaks(self, on: bool, mine: bool) -> None:
        """With a copy of the owner's voice the ears close: neither the voice nor the misheard words tell Cauta from the
        owner. Only "stop" and its name still count."""
        if on and mine:
            self.closed = sys.maxsize
        elif self.mine and self.closed:
            self.closed = self.heard + int(RATE * ECHO_SECONDS)
        if on != self.speaking:
            self.noticed, self.search, self.over = 0, None, []
        self.speaking, self.mine = on, mine

    def _open_again(self, speaking: bool) -> None:
        """After a short silence, so the last words from the room are over. The time they need is not always the same."""
        if not self.speaking and self.echo.over >= RATE * TAIL_SECONDS:
            # It knows when its last sound was heard, so it need not wait for silence: you may be answering already.
            keep = len(self.latest) if any(self.over[-6:]) else self.echo.over
            self.closed, self.stream, self.before = 0, None, self.latest[-keep - WINDOW : -WINDOW]
            return self._drop_reading()
        late = self.heard - self.closed
        self.silent = 0 if speaking else self.silent + WINDOW
        if late >= 0 and (self.silent > RATE * SILENT_SECONDS or late > RATE * LATEST_SECONDS):
            self.closed, self.stream, self.before = 0, None, np.zeros(0, dtype=np.float32)
            self._drop_reading()

    def plays(self, at: int, now: int, sound: np.ndarray) -> None:
        """What Cauta's page plays, and when on its clock. After a mute the two clocks have moved apart."""
        offset = self.arrived - now
        if self.offset is None or abs(offset - self.offset) > RATE:
            self.offset, self.echo.late = offset, None
        self.echo.play(at, sound)

    def _called_over_it(self) -> list[dict]:
        """Somebody speaks over Cauta: turn it down at once, and look for "stop" or its name in what is left."""
        news = []
        self.over = [*self.over[-14:], self.echo.other >= 2]
        if self.echo.other >= 2:
            news.append({"perhaps": True})
            self.noticed = self.arrived + int(RATE * NOTICED_SECONDS)
        if self.search and self.search.done():
            text, self.search = with_name(self.search.result()), None
            name = CALLED.match(text)
            if (name or STOP.search(text)) and len(text.split()) <= 8 and len(set(map(str.lower, STOP.findall(text)))) < 2:
                logging.info("Called while it spoke: %s", "its name" if name else "stop")
                self.noticed = 0
                if not name:
                    return [*news, {"final": STOP.search(text)[0], "alike": 0.0}]
            # Or a whole sentence over it: what is left is no echo, it lasts, and it has words.
            if name or (sum(self.over) >= OVER and len(text.split()) >= 3):
                self.over, self.noticed = [], 0
                self.closed, self.speaking, self.before = 0, False, self.latest  # you may go on: "Cauta, what about ..."
                self._begin()
                self.other, self.checks = False, len(CHECK_SECONDS)
                return [*news, {"interrupt": True}]
        if self.arrived < self.noticed and not self.search and self.arrived - self.looked > RATE * 0.3 and self.models.reader:
            self.looked = self.arrived
            self.search = self.models.reader.start(self.latest, ["Cauta", "stop", "pause", "wait"])
        return news

    def _wearer(self) -> bool | None:
        """Does the wearer of the glasses speak? None: nobody knows, so the voice decides."""
        mine, others = self.roles["self"], self.roles["other"]
        if mine + others > 8:  # windows of 32 ms
            return mine >= others
        return True if self.pressed else None

    def _learn_microphone(self, voice: np.ndarray, surely: bool = False) -> None:
        """Only from sentences that fit the owner's own print, so nobody else can slip in step by step."""
        if surely or float(voice @ self.owner) >= SURELY:
            mixed = voice if self.near is None else self.near * 0.8 + voice * 0.2
            self.near = mixed / np.linalg.norm(mixed)

    def hear(self, sound: np.ndarray) -> list[dict]:
        news = []
        self.arrived += len(sound)
        sound = self._without_song(sound)
        if self.offset is not None:
            sound = self.echo.take_out(sound, self.arrived - self.offset)
            if self.closed:
                news += self._called_over_it()
        self.rest = np.concatenate([self.rest, sound])
        while len(self.rest) >= WINDOW:
            piece, self.rest = self.rest[:WINDOW], self.rest[WINDOW:]
            self.heard += WINDOW
            self.detector.accept_waveform(piece)
            speaking = self.detector.is_speech_detected()
            self.latest = np.concatenate([self.latest, piece])[-int(RATE * (LAST_SECONDS + 0.3)) :]
            if self.closed:
                self._open_again(speaking)
            alike = self._breaks_in(speaking) if self.speaking else None
            if looked := alike is not None:
                self.hints = self.hints + 1 if alike > BREAKS_IN else 0
            if looked and (alike > CLEARLY or self.hints > 1):
                news.append({"interrupt": True})
                self._drop_reading()
                self.before = self.latest  # what came before was Cauta, so the sentence starts here
                self._begin()
                self.speaking, self.other, self.checks, self.hints = False, False, len(CHECK_SECONDS), 0
                continue
            if looked and alike > PERHAPS:
                news.append({"perhaps": True})
            while not self.detector.empty():
                self.detector.pop()  # the detector's own copy is not needed
            if self.stream is None:
                self.before = np.concatenate([self.before, piece])[-int(RATE * BEFORE_SECONDS) :]
                if speaking:
                    self._begin()
                continue
            self.stream.accept_waveform(RATE, piece)
            self.pieces.append(piece)
            if speaking and self.role in self.roles:
                self.roles[self.role] += 1
            if speaking:
                self.quiet = 0.0
                self._read_ahead()
                if len(self.pieces) * WINDOW > (LONGEST_IN_TALK if self.later else LONGEST_SECONDS) * RATE:
                    news += self._finish()
                continue
            if self.quiet == 0:  # a pause has just begun
                if not self.reading and not self.closed:
                    self._start_reading()
                sure = 0 if self.learning or self.closed or UNFINISHED.search(self._read()) else self.models.judge.finished(self._sound())
                self.wait = next(wait for least, wait in WAITS if sure >= least)
            self.quiet += WINDOW / RATE
            if self.quiet > self.wait:
                news += self._finish()
        if self.stream and (text := self._read()) and text != self.told:
            # Cauta's own words can surround a "stop", so look at every new word. The page checks who said it.
            stop = STOP.search(text, len(os.path.commonprefix([text, self.seen]))) if self.speaking else None
            self.seen = text
            if self.closed:
                stop = stop or CALLED.search(text)
            if stop or not (self.closed or self._is_someone_else()):
                self.told = text
                news.append({"partial": stop[0].strip() if stop else text})
            elif not self.closed and not self.speaking and not self.worn and not self.later and (order := order_in(text)):
                news += self._ordered(order)
        return news + self._over_a_song()

    def _without_song(self, sound: np.ndarray) -> np.ndarray:
        """Takes the music of this Mac out, so the owner is heard over it. A microphone in another room does not change."""
        ahead = int(time.monotonic() * RATE) - self.arrived
        if self.ahead is None or abs(ahead - self.ahead) > RATE / 2:  # the first piece, or some were lost
            self.ahead = ahead
            self.tune.again()
        while self.songs:
            song, at = self.songs.popleft()
            if song is None:
                self.tune.again()
            else:
                self.tune.play(at, song)
        if not self.tune.told:
            return sound
        rest = self.tune.take_out(sound, self.arrived + self.ahead)
        self.useless = self.useless + len(sound) if self.tune.late and self.tune.gain < 1 else 0
        if self.useless > 8 * RATE:  # it took nothing out: look again for how late the room gives it back
            self.useless = 0
            self.tune.again()
        if self.arrived - self.noted > 60 * RATE and self.tune.late and self.tune.gain > 1:
            self.noted = self.arrived
            logging.info("The song is %.0f dB softer in the microphone", self.tune.gain)
        return rest

    def _over_a_song(self) -> list[dict]:
        """While somebody sings on this Mac: did the owner say something for Cauta meanwhile?"""
        if self.stream is None or not self.other or self.closed or self.speaking or self.worn or self.later or self.learning or self.testing or not self.models.reader:
            self.song, self.named = None, 0
            return []
        if self.song and self.song.done():
            looked, self.song = self.song, None
            text = "" if looked.cancelled() or looked.exception() else with_name(looked.result())
            if order := order_in(text):
                return self._ordered(order)
            self.named = self.named + 1 if calls(text) else 0
            if self.named > 1:  # an order would have followed by now
                return self._ordered("")
        if not self.song and self.heard - self.sung > RATE and self._speech() > SURE_SECONDS and mac_plays():
            self.sung = self.heard
            self.song = self.models.reader.start(self._sound()[-SONG_SECONDS * RATE :], ["Cauta"])
        return []

    def _ordered(self, order: str) -> list[dict]:
        logging.info("Over the music: %s", order or "its name")
        self._drop_reading()
        self.song, self.named = None, 0
        self.stream, self.before = None, np.zeros(0, dtype=np.float32)
        return [{"final": f"Hey Cauta, {order}" if order else "Hey Cauta", "alike": 0.0}]

    def done(self) -> list[dict]:
        """They pressed: what was said so far is the whole sentence, because a noisy place never gets quiet."""
        if self.stream is None or self.closed:
            return [{"nothing": True}]
        if self.quiet == 0:
            self._drop_reading()  # it began in a dip, and they went on
        return self._finish() or [{"nothing": True}]

    def _begin(self) -> None:
        self.stream = self.models.words.create_stream()
        self.stream.accept_waveform(RATE, np.concatenate([LEAD, self.before]))
        self.pieces, self.began = [self.before], self.heard - len(self.before)
        self.told, self.seen, self.quiet, self.wait, self.loudest = "", "", 0.0, 0.0, 0.0
        self.roles = {"self": 0, "other": 0}
        self.checks, self.other = 0, True  # a stranger until the first check says otherwise
        if self.models.english:
            self.models.english.warm()

    def _breaks_in(self, speaking: bool) -> float | None:
        """How much it sounds like the owner talking over Cauta. Looked at every 0.13 s, and once more after a short word."""
        before, self.windows = self.windows, self.windows + 1 if speaking else 0
        if self.owner is None or self.learning or self.closed or (self.windows % EVERY if speaking else not before):
            return None  # not looked this time
        return self._alike(self.models.voices.print_of(self.latest[-int(RATE * LAST_SECONDS) :]))

    def _start_reading(self) -> None:
        self._drop_reading()
        if self.models.reader and not self.learning and (self.owner is None or not self.other):
            self.reading = self.models.reader.start(self._sound(), self.names, bool(self.later))
            if self.models.english and not self.later:
                self.reading.add_done_callback(self._begin_english)

    def _begin_english(self, reading: Future) -> None:
        if not reading.cancelled() and not reading.exception() and HINDI.search(text := reading.result()) and not HINDI_STOP.fullmatch(text):
            self.models.english.start(text)

    def _read_ahead(self) -> None:
        """Start reading as soon as it gets quiet, about 0.2 s before the detector is sure of a pause."""
        if self.closed:
            return  # the reader is needed for a "stop"
        loud = [float(np.abs(piece).mean()) for piece in self.pieces[-DIP:]]
        self.loudest = max(self.loudest, loud[-1])
        if max(loud) < self.loudest * DIP_SHARE:
            if not self.reading:
                self._start_reading()
        elif loud[-1] >= self.loudest * DIP_SHARE:
            self._drop_reading()  # you went on

    def _drop_reading(self) -> None:
        if self.reading:
            self.reading.cancel()  # does nothing if it has started; its text is then not used
            self.reading = None

    def _sound(self) -> np.ndarray:
        return np.concatenate(self.pieces)

    def _speech(self) -> float:
        """Seconds of speech so far. About 0.3 s of the sound kept from before belongs to it."""
        return (len(self.pieces) - 1) * WINDOW / RATE + 0.3 - self.quiet

    def _is_someone_else(self) -> bool:
        """Compare the voice after 0.8 and after 1.5 seconds, so a stranger's words never reach the page."""
        if self.owner is None or self.learning:
            return False
        if self.checks < len(CHECK_SECONDS) and self._speech() > CHECK_SECONDS[self.checks]:
            self.checks += 1
            wearer = self._wearer() if self.worn else None
            self.other = not wearer if wearer is not None else self._alike(self.models.voices.print_of(self._sound())) < self._limit(MAYBE_SAME)
        return self.other

    def _read(self) -> str:
        words = self.models.words
        while words.is_ready(self.stream):
            words.decode_stream(self.stream)
        return with_name(words.get_result(self.stream).strip())

    def _missed(self, sound: np.ndarray) -> str:
        """The quick model misses a lone "Stop", and Hindi. The careful one hears them, but believe only that."""
        text = ""
        if self.other and self._speech() > 3 * SONG_SECONDS:
            return ""  # a song without words. Reading all of it would keep everybody waiting
        if self.models.reader and not self.learning:
            try:
                self.reading = self.reading or self.models.reader.start(sound, self.names)
                text = self.reading.result(timeout=2)
            except Exception:
                logging.exception("The careful reader failed")
        if len(HINDI.findall(text)) > 1 and len(text.split()) <= 6 * self._speech() + 2:
            return text
        text = with_name(self._in_english(text))
        if self.worn and self.roles["self"] > 15 and self._wearer() and 1 < len(text.split()) <= 4 * self._speech() + 2:
            return text  # half a second or more of the wearer's own voice, says the Even app
        return text if SHORT.fullmatch(text) else ""

    def _name_in(self, sound: np.ndarray) -> str:
        """A second look at something short: was it only the name?"""
        if not self.waits or not self.models.reader or self.learning or self._speech() > CALL_SECONDS:
            return ""
        try:
            text = with_name(self.models.reader.start(sound, CALL_WORDS).result(timeout=READER_SECONDS))
        except Exception:  # too slow, or it failed
            return ""
        return text if calls(text) and len(text.split()) <= 3 else ""  # in noise it recites all the words

    def _is_called(self, text: str, sound: np.ndarray) -> bool:
        """Does it say "Cauta"? A short call says little about whose voice it is, so the name helps to decide."""
        if calls(text) or not self.models.reader:
            return calls(text)
        self.reading = self.reading or self.models.reader.start(sound, self.names)
        try:
            return calls(with_name(self.reading.result(timeout=READER_SECONDS)))
        except Exception:  # too slow, or it failed
            return False

    def _in_english(self, text: str) -> str:
        english = self.models.english(text) if self.models.english and HINDI.search(text) else text
        if english != text and not HINDI_STOP.fullmatch(text):
            self.native = text
        return english

    def _finish(self) -> list[dict]:
        if not self.testing or self.stream is None:
            return self._decide()
        sound, seconds, facts = self._sound(), self._speech(), {"from": self.began, "to": self.heard}
        news = (self._decide() or [{}])[0]
        if seconds < 0.25:
            return []  # a click
        voice = [round(float(n), 5) for n in self.models.voices.print_of(sound)]
        return [{"tested": {"heard": news.get("final", ""), "stranger": "other" in news, "alike": news.get("alike"), "loudness": round(float(np.sqrt(np.mean(sound**2))), 4), "voice": voice}, **facts}]

    def _own_call(self, text: str) -> bool:
        """Only this, and nothing else, was said, and in the voice test it was the name."""
        return " ".join(re.findall(r"[a-z0-9']+", text.lower())) in self.called

    def _decide(self) -> list[dict]:
        start = time.perf_counter()
        self.stream.accept_waveform(RATE, FLUSH)
        self.stream.input_finished()
        text, sound = self._read(), self._sound()
        self.native = ""  # your own words, if they were Hindi: a song's name must not be translated
        self.stream, self.before = None, np.zeros(0, dtype=np.float32)
        if self.later:
            self._line(text, sound)
            return []
        if self.closed:  # nothing is checked, learned or kept from it
            self._drop_reading()
            return [{"final": stop[0].strip(), "alike": 0.0}] if (stop := STOP.search(text) or CALLED.search(text)) else []
        quick = text
        if not text and not (text := self._missed(sound) or self._name_in(sound)):
            self.reading = None
            if self.worn or self._speech() > 1:  # else nobody can tell later whether it was deaf or the room was quiet
                logging.info("No words in %.1f s, loudness %.4f%s", len(sound) / RATE, np.sqrt(np.mean(sound**2)), f", glasses {self.roles}" if self.worn else "")
            return []
        facts = {"from": self.began, "to": self.heard}
        if self.learning:
            facts["voice"] = [round(float(n), 5) for n in self.models.voices.print_of(sound)]
        elif self.owner is not None:
            voice = self.models.voices.print_of(sound)
            facts["alike"] = round(self._alike(voice), 2)
            if self._speech() > SURE_SECONDS:
                self._learn_microphone(voice)
                if float(voice @ self.owner) >= SURELY:
                    facts["print"] = [round(float(n), 5) for n in voice]  # the Pi learns from it too
            unsure = facts["alike"] < self._limit(SAME_VOICE if self._speech() > SURE_SECONDS else MAYBE_SAME)
            if facts["alike"] >= SAME_VOICE:
                self.sure_at = self.heard
            if self.worn:
                wearer = self._wearer()
                if not quick and unsure and sum(self.roles.values()) <= 8:  # a click or a gust, not what the press was for
                    self._drop_reading()
                    logging.info("A noise through the glasses, not a sentence")
                    return []
                self.pressed = False
                unsure = not wearer if wearer is not None else unsure
                if wearer and float(voice @ self.owner) >= WORN_LEARNS and self._speech() > CHECK_SECONDS[0]:
                    self._learn_microphone(voice, True)
                    facts["worn"] = [round(float(n), 5) for n in self.near]  # the Pi keeps it for the next time
            if unsure and not (facts["alike"] >= CALLED_VOICE and (self._own_call(text) or self._is_called(text, sound) or self._name_in(sound))):
                where = f", glasses {self.roles}" if self.worn else ""
                logging.info("Someone else spoke, alike %.2f, loudness %.4f%s", facts["alike"], np.sqrt(np.mean(sound**2)), where)
                if not self.worn and self.models.reader and mac_plays():
                    try:
                        if order := order_in(with_name(self.models.reader.start(sound[-SONG_SECONDS * RATE :], ["Cauta"]).result(timeout=READER_SECONDS))):
                            return self._ordered(order)
                    except Exception:
                        pass  # too slow, or it failed
                self._drop_reading()
                return [{"other": True, "alike": facts["alike"]}]
        if self.models.reader and not self.learning:
            if not self.reading:
                self.reading = self.models.reader.start(sound, self.names)
            try:
                text = better(self.reading.result(timeout=READER_SECONDS), text, self.names, self._speech())
                text = with_name(self._in_english(text))
            except TimeoutError:
                logging.info("The careful reader was too slow, so the quick text is used")
            except Exception:
                logging.exception("The careful reader failed, so the quick text is used")
            self.reading = None
        if self.waits and not calls(text):
            text = "Hey Cauta" if self._own_call(text) or self._own_call(quick) else self._name_in(sound) or text
            if not calls(text) and len(text.split()) <= 3:
                logging.info("Short, and not its name: %s", text)  # only on this machine, to learn how the name is misheard
        took, loud = (time.perf_counter() - start) * 1000, np.sqrt(np.mean(sound**2))
        logging.info("Finished a sentence in %.0f ms, alike %s, loudness %.4f%s", took, facts.get("alike"), loud, f", glasses {self.roles}" if self.worn else "")
        if self.native:
            facts["native"] = self.native
        return [{"final": text, **facts}]


def as_sound(data: bytes) -> np.ndarray:
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768


def serve(models: Models) -> None:
    """Stay connected to the Pi, and connect again whenever the line drops."""
    while True:
        line = subprocess.Popen(PI, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        listeners: dict[int, Listener] = {}
        writing = threading.Lock()

        def tell(number: int, news: dict, line=line, writing=writing) -> None:
            with writing:
                line.stdin.write(json.dumps({"id": number, **news}).encode() + b"\n")
                line.stdin.flush()

        try:
            for message in map(json.loads, line.stdout):
                number = message["id"]
                if message.get("end"):
                    listeners.pop(number, None)
                    continue
                if number not in listeners:
                    listeners[number] = Listener(models)
                    Listener.song_of_mac.places.add(listeners[number])
                if "owner" in message:  # the Pi keeps the owner's voice and sends it for each microphone
                    listeners[number].owner = np.array(message["owner"]) if message["owner"] else None
                    listeners[number].near = np.array(message["near"]) if message.get("near") else None
                    listeners[number].used = np.array(message["used"]) if message.get("used") else None
                    listeners[number].worn = bool(message.get("worn"))
                if "accent" in message and models.reader:
                    models.reader.expect(message["accent"])
                if "waits" in message:
                    listeners[number].waits = message["waits"]
                if message.get("pressed"):
                    listeners[number].pressed = True
                if message.get("done"):
                    for news in listeners[number].done():
                        tell(number, news)
                if "role" in message:
                    listeners[number].role = message["role"]
                if message.get("write_down"):
                    listeners[number].write_down(lambda news, number=number, tell=tell: tell(number, news))
                if message.get("last_words"):
                    listeners[number].last_words()
                if "names" in message:
                    listeners[number].names = message["names"]
                if "speaking" in message:
                    listeners[number].speaks(message["speaking"], message.get("mine", False))
                if "played" in message:
                    listeners[number].plays(message["at"], message["now"], as_sound(base64.b64decode(message["played"])))
                if "testing" in message:
                    listeners[number].testing = message["testing"]
                if "called" in message:
                    listeners[number].called = frozenset(message["called"])
                if "learning" in message:
                    listeners[number].learning = message["learning"]
                if "audio" not in message:
                    continue
                for news in listeners[number].hear(as_sound(base64.b64decode(message["audio"]))):
                    tell(number, news)
        except (BrokenPipeError, ValueError):
            pass
        line.kill()
        line.wait()
        time.sleep(3)


def try_file(models: Models, name: str) -> None:
    """Play a recording in at normal speed and show when each word came out."""
    with wave.open(name) as file:
        sound = as_sound(file.readframes(file.getnframes()))
    sound = np.concatenate([sound, np.zeros(RATE, dtype=np.float32)])
    listener, busy, begin = Listener(models), 0.0, time.perf_counter()
    for at in range(0, len(sound), RATE // 10):
        time.sleep(max(0, begin + (at + RATE // 10) / RATE - time.perf_counter()))
        start = time.perf_counter()
        for news in listener.hear(sound[at : at + RATE // 10]):
            print(f"{time.perf_counter() - begin:6.2f} s  {news}", flush=True)
        busy += time.perf_counter() - start
    print(f"{len(sound) / RATE:.1f} s of sound took {busy:.1f} s of work")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    everything = Models()
    if sys.argv[1:2] == ["--try"]:
        try_file(everything, sys.argv[2])
    else:
        Listener.song_of_mac = Song()
        logging.info("The ears are ready")
        serve(everything)
