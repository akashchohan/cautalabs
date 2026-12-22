"""Cauta's voices, made on the Mac's graphics chip. English only, nothing sent out.

  turbo    Chatterbox Turbo: quick and natural. The usual one. About 3 GB of memory.
  vox      VoxCPM2: studio sound at 48 kHz, two speakers.
  orpheus  Orpheus 3B: made for human speech with laughs and sighs, four speakers.
  drama    Fish Audio Drama 3: many moods, three speakers. About 25 GB.

It waits for sentences from the Pi and sends the speech back piece by piece, so it plays while the rest
is still being made. Start it with ./voice.sh.
Try it alone:  .venv/bin/python voice.py --try drama out.wav "Hello. [sigh] What a day."
"""

import base64
import contextlib
import gc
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
from collections.abc import Iterator
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import numpy as np
from mlx.utils import tree_map_with_path
from mlx_audio.lm.models.cache import KVCache
from mlx_audio.tts.models.chatterbox_turbo.chatterbox_turbo import S3GEN_SIL, punc_norm
from mlx_audio.tts.utils import load_model

from acting import Actor

PI = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2",
      os.environ.get("CAUTA_PI", "cauta@rasp5"), "exec cauta/.venv/bin/python cauta/core/bridge.py "
      + os.environ.get("CAUTA_VOICE_SOCKET", ".local/share/cauta/voice.sock")]  # fmt: skip
SPEAKERS = Path(os.environ.get("CAUTA_SPEAKERS") or Path.home() / "Library/Application Support/Cauta/voices")
# The models write these sounds. Each voice has its own words for them.
SOUNDS = {
    "breath": "breath", "pause": "pause",
    "sigh": "sighs", "chuckle": "chuckles", "laugh": "laughs", "gasp": "gasps", "clear throat": "clears throat",
    "sniff": "sniffs", "cough": "coughs", "groan": "groans", "shush": "shushes", "sneeze": "sneezes",
    "swallow": "swallows", "yawn": "yawns",
}  # fmt: skip


# And these moods, which last until the end of the piece. Without one it speaks the usual way.
MOODS = {
    "cheerful": "cheerful, smiling", "amused": "amused, holding back a laugh", "curious": "curious, leaning in",
    "gentle": "gentle, quiet, close", "serious": "serious, calm", "excited": "excited, talking a little faster",
    "surprised": "surprised, voice going up", "sad": "sad, slow and quiet", "whispering": "whispering", "sarcastic": "sarcastic, dry",
    "angry": "angry", "scared": "scared, breathing fast", "dramatic": "dramatic, like a film trailer",
}  # fmt: skip
USUAL = "relaxed, warm, talking to a friend"
REST = 0.26  # seconds of quiet between two sentences
LEAVES = 5 * 60  # seconds without use, then the voice leaves the memory. The next talk loads it again
AWAKE_SECONDS = 40  # until then: macOS puts a model's memory to sleep after a few quiet minutes


def tidy(text: str, sounds: dict[str, str]) -> str:
    """Leave only what should be spoken: no symbols, and only sounds this voice knows."""
    text = re.sub(r"\[([^\]]*)\]", lambda m: f"[{sounds[m[1].lower()]}]" if m[1].lower() in sounds else "", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_`#|>]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def load_sound(file: Path) -> np.ndarray:
    with wave.open(str(file)) as sound:
        return np.frombuffer(sound.readframes(sound.getnframes()), dtype="<i2").astype(np.float32) / 32768


def sentences(text: str, least: int = 60, cut: bool = True) -> list[str]:
    """For voices that make a whole sentence at a time: the first one alone, so it is heard soon, then longer pieces."""
    pieces: list[str] = []
    for part in re.split(r"(?<=[.!?…])\s+", text):
        joins = len(pieces) > 1 and len(pieces[-1]) < least or pieces and len(pieces[-1]) < 12
        if joins and not part.startswith("["):  # Turbo can swallow the words after a sound in the middle of a piece
            pieces[-1] += " " + part
        elif part:
            pieces.append(part)
    if cut and pieces and len(pieces[0]) > 45 and (few := re.match(r".{7,70}?[,;:]\s", pieces[0])):
        pieces[:1] = [few[0].strip(), pieces[0][few.end() :]]  # begin with the first few words, so it is heard sooner
    return pieces


class Turbo:
    MODEL = "mlx-community/chatterbox-turbo-fp16"
    KNOWS = {"sigh", "chuckle", "laugh", "gasp", "clear throat", "sniff", "cough", "groan", "shush"}

    # The feelings it can put in a voice. Measured: "happy" speaks a quarter higher and louder, "whispering" flat and soft.
    FEELS = {"cheerful": "happy", "excited": "happy", "amused": "happy", "surprised": "surprised", "whispering": "whispering",
             "sarcastic": "sarcastic", "angry": "angry", "scared": "fear", "dramatic": "dramatic"}  # fmt: skip

    # These speak like Drama's three speakers. Drama recorded their clips, about a walrus in a bakery: Turbo repeats words
    # of its clip when it has to say something similar, so the clip must be about something Cauta never talks about.
    LIKE = {"2": "quick-1", "3": "quick-2", "4": "quick-3"}

    def __init__(self):
        self.model = load_model(self.MODEL)
        self.who = {"1": self.model._conds}

    def pieces(self, text: str, speaker: str) -> Iterator[tuple[int, np.ndarray]]:
        clip = SPEAKERS / f"{self.LIKE.get(speaker)}.wav"
        if speaker not in self.who and clip.exists():
            self.model.prepare_conditionals(str(clip))
            self.who[speaker] = self.model._conds
        self.model._conds = self.who.get(speaker, self.who["1"])
        text = re.sub(r"\[pause\]", "...", text, flags=re.IGNORECASE)
        text = re.sub(r"\[sneeze\]", "[gasp] Ah-choo!", text, flags=re.IGNORECASE)
        for number, sentence in enumerate(sentences(tidy(text, {name: name for name in self.KNOWS} | self.FEELS), cut=False)):
            if number:
                yield self.model.sample_rate, np.zeros(int(self.model.sample_rate * REST), dtype=np.float32)
            for sound in self._speak(sentence):
                yield self.model.sample_rate, sound
        mx.clear_cache()

    # Speech is made in small steps, 25 a second. The first sound is made from the first few, the next ones from more
    # and more: small pieces are heard sooner, but each one costs the work of all the steps before it again.
    STEPS = (18, 46, 120, 300)
    JOIN = 480  # 20 ms where one piece fades into the next, so no join can be heard

    def _speak(self, sentence: str) -> Iterator[np.ndarray]:
        who = self.model._conds
        words = mx.array(self.model.tokenizer(punc_norm(sentence), return_tensors="np").input_ids)
        steps: list[int] = []
        goals, goal, given, tail = iter(self.STEPS), 0, 0, None
        goal = next(goals)
        for some, last in self.model.t3.inference_turbo_stream(t3_cond=who.t3, text_tokens=words, chunk_size=2, max_gen_len=800):
            steps += [n for n in np.array(some)[0].tolist() if n < 6561]  # the numbers above are marks, not sounds
            if not steps or not last and len(steps) < goal:
                continue
            goal = next(goals, 10_000)
            sound = self._sound(steps + [S3GEN_SIL] * 5 if last else steps, last)
            piece = sound[given:].copy()
            if tail is not None and len(piece) >= self.JOIN:
                fade = np.linspace(0, 1, self.JOIN, dtype=np.float32)
                piece[: self.JOIN] = piece[: self.JOIN] * fade + tail * (1 - fade)
            if not last:
                if len(piece) <= self.JOIN:
                    continue
                piece, tail = piece[: -self.JOIN], piece[-self.JOIN :]
                given = len(sound) - self.JOIN
            yield piece

    def _sound(self, steps: list[int], last: bool) -> np.ndarray:
        with contextlib.redirect_stdout(io.StringIO()):  # it prints a line for every piece
            wave, _ = self.model.s3gen.inference_stream(
                speech_tokens=mx.array([steps], dtype=mx.int32), ref_dict=self.model._conds.gen, n_cfm_timesteps=2, is_final=last
            )
        return np.array(wave).reshape(-1)


class Vox:
    MODEL = "mlx-community/VoxCPM2-8bit"
    WHO = {
        "1": "A young woman, warm and relaxed, chatting with a close friend, natural pauses, slight smile",
        "2": "A man in his thirties, warm low voice, relaxed and friendly, chatting with a close friend, natural pauses",
    }
    CLIP = "Oh, hey! Yeah, I was just thinking about that, actually. Hmm... it's one of those things, you know? Anyway, tell me."

    def __init__(self):
        self.model = load_model(self.MODEL)

    def clip(self, speaker: str) -> Path:
        """Its own short recording of each speaker, made once, so the voice stays the same person."""
        file = SPEAKERS / f"vox-{speaker}.wav"
        if not file.exists():
            SPEAKERS.mkdir(parents=True, exist_ok=True)
            save(file, self.model.sample_rate, as_bytes(np.array(next(self.model.generate(self.CLIP, instruct=self.WHO[speaker])).audio)))
        return file

    def pieces(self, text: str, speaker: str) -> Iterator[tuple[int, np.ndarray]]:
        clip = str(self.clip(speaker if speaker in self.WHO else "1"))
        for sentence in sentences(tidy(text, {})):  # it makes its own breaths and pauses
            yield self.model.sample_rate, np.array(next(self.model.generate(sentence, prompt_audio=clip, prompt_text=self.CLIP, inference_timesteps=6)).audio)


class Orpheus:
    MODEL = "mlx-community/orpheus-3b-0.1-ft-8bit"
    WHO = {"1": "tara", "2": "leah", "3": "leo", "4": "dan"}
    KNOWS = {"sigh": "sigh", "chuckle": "chuckle", "laugh": "laugh", "gasp": "gasp", "sniff": "sniffle", "cough": "cough", "groan": "groan"}

    AUDIO, END = 128266, 128258  # where its sound codes begin, and the mark for "finished speaking"
    BEGIN = [128261, 128257]  # "now start speaking"

    def __init__(self):
        self.model = load_model(self.MODEL, tokenizer_name=self.MODEL)  # else it looks for a second download
        from mlx_audio.tts.models.llama.llama import decode_audio_stream  # loading it also loads its sound decoder

        self.decode = decode_audio_stream
        self.model.update_modules(tree_map_with_path(half_size, self.model.leaf_modules(), is_leaf=nn.Module.is_module))
        # Only the last 28,000 of its 157,000 words are sounds. Scoring the others would take time for nothing.
        words = self.model.model.embed_tokens
        self.sounds = [part[self.END :] for part in (words.weight, words.scales, words.biases)]
        self.bits = {"group_size": words.group_size, "bits": words.bits}

    def _next(self, tokens: mx.array, cache: list) -> mx.array:
        hidden = self.model.model(tokens, cache=cache)[:, -1]
        return mx.quantized_matmul(hidden, *self.sounds, transpose=True, **self.bits)[0]

    def pieces(self, text: str, speaker: str) -> Iterator[tuple[int, np.ndarray]]:
        text = re.sub(r"\[([a-z ]+)\]", r"<\1>", tidy(text, self.KNOWS))
        for sentence in sentences(text, 120):
            codes, done = [], 0
            for code in self._codes(sentence, self.WHO.get(speaker, "tara")):
                codes.append(code)
                ready = len(codes) // 7 - 2  # it hears two frames ahead, so the joins do not click
                if ready - done >= (3 if done == 0 else 12):
                    yield self.model.sample_rate, np.array(self.decode(codes, done, ready))[0]
                    done = ready
            if len(codes) // 7 > done:
                yield self.model.sample_rate, np.array(self.decode(codes, done, len(codes) // 7))[0]

    def _codes(self, sentence: str, who: str) -> Iterator[int]:
        """The library's own loop goes over everything again at each step and is half as fast. Seven codes make
        one frame, each from its own range of 4096, so only that range is looked at."""
        cache = [KVCache() for _ in self.model.layers]
        latest = mx.zeros((20,), mx.int32)  # do not repeat these
        prompt = self.model.prepare_input_ids(sentence, who)
        logits = self._next(mx.concatenate([prompt, mx.array([self.BEGIN], prompt.dtype)], axis=1), cache)
        for n in range(84 * (4 + len(sentence) // 8)):  # 84 codes a second. Now and then it would never stop
            low = self.AUDIO - self.END + n % 7 * 4096  # counted from END, the first word that is scored
            choice = mx.concatenate([logits[low : low + 4096], logits[:1]]).astype(mx.float32)
            if n % 7:
                choice[4096] = -mx.inf  # it can only stop between two frames
            seen = mx.where((latest >= low) & (latest < low + 4096), latest - low, 4096)
            worse = choice[seen]
            choice[seen] = mx.where(seen == 4096, worse, mx.where(worse < 0, worse * 1.3, worse / 1.3))
            order = mx.argsort(-choice)
            chance = mx.softmax(choice[order] / 0.6)
            kept = mx.where(mx.cumsum(chance) - chance < 0.8, mx.log(chance), -mx.inf)
            token = order[mx.random.categorical(kept)] + low
            latest = mx.concatenate([latest[1:], token[None].astype(mx.int32)])
            logits = self._next(token.reshape(1, 1) + self.END, cache)
            mx.async_eval(token, logits)  # the next step is under way while this one is read
            if (code := token.item() - low) == 4096:
                return
            yield code + n % 7 * 4096


def half_size(_, layer):
    """From 8 bits a number to 4: half the memory and faster, without another download."""
    if not isinstance(layer, nn.QuantizedLinear) or layer.bits != 8:
        return layer
    full = mx.dequantize(layer.weight, layer.scales, layer.biases, layer.group_size, layer.bits)
    small = nn.QuantizedLinear(full.shape[1], full.shape[0], bias=False, group_size=64, bits=4)
    small.weight, small.scales, small.biases = mx.quantize(full, 64, 4)
    mx.eval(small.parameters())
    return small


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
        for part in self.model.generate(text, stream=True, first_chunk_frames=6, streaming_interval=0.65, **extra):
            if part.audio.size:
                yield self.model.sample_rate, np.array(part.audio)


KINDS = {"turbo": Turbo, "vox": Vox, "orpheus": Orpheus, "drama": Drama}
LEVEL = {"turbo": 3.1, "turbo-2": 4.1, "turbo-3": 3.9, "turbo-4": 4.1, "vox": 2.25, "vox-2": 2.8, "orpheus": 1.5, "orpheus-1": 2.6, "orpheus-2": 2.8, "orpheus-4": 1.7, "drama": 2.15}  # measured: brings each to -16 LUFS, as loud as music and videos


class Voices:
    """Loads a voice when it is needed. Only one is ever in memory: the old one leaves before the next one comes."""

    def __init__(self):
        self.name, self.voice = "", None
        mx.set_cache_limit(512 * 1024 * 1024)  # MLX would otherwise keep several GB of used memory for later

    def get(self, name: str):
        if name != self.name:
            self.rest()
            start = time.perf_counter()
            self.voice = KINDS[name]()
            self.name = name
            for _ in range(2):  # the first ones are slow, so do them now
                list(self.voice.pieces("I am ready when you are.", "1"))
            logging.info("%s is ready after %.0f s, %.1f GB", name, time.perf_counter() - start, mx.get_active_memory() / 1e9)
        return self.voice

    def rest(self) -> None:
        """Give all the memory back."""
        if self.voice:
            logging.info("%s leaves the memory", self.name)
            self.name, self.voice = "", None
            gc.collect()
            mx.clear_cache()

    def stay_awake(self) -> None:
        if self.voice:
            next(self.voice.pieces("Mm.", "1"), None)


class Sounds:
    """Breaths, coughs, laughs: real recordings, cut from what the models performed, all equally loud. A model asked for a
    sound may whisper it or leave it out; a recording is always there. The simple voice performed most of them itself."""

    def __init__(self, folder: Path = Path(__file__).with_name("sounds")):
        self.takes: dict[str, list[np.ndarray]] = {}
        for file in sorted(folder.rglob("*-*.wav")):
            self.takes.setdefault(file.stem.rsplit("-", 1)[0].replace("-", " "), []).append(load_sound(file))
        self.turn: dict[str, int] = {}

    def get(self, name: str, rate: int) -> np.ndarray | None:
        """The next take, so the same one is not heard twice in a row."""
        if not (takes := self.takes.get(name)):
            return None
        self.turn[name] = turn = self.turn.get(name, -1) + 1
        sound = np.pad(takes[turn % len(takes)], (0, int(24_000 * 0.12)))
        if rate == 24_000:
            return sound
        return np.interp(np.arange(0, len(sound), 24_000 / rate), np.arange(len(sound)), sound).astype(np.float32)


# These perform the sounds themselves, in the voice of their speaker. The rest comes from the recordings.
PERFORMS = {"orpheus": set(Orpheus.KNOWS), "drama": set(SOUNDS) - {"breath", "swallow"}}  # those two it only whispers


STRETCHED = re.compile(r"^((?:so{2,}|hm{2,}|oh{2,}|o{2,}h|wel{3,}|a+h{2,}|mm+|um{2,}))\b[\s.,…]*(?=\S)", re.IGNORECASE)  # “Sooo...” at the start
LONGER, LONGEST = 1.5, 0.95  # times as long, but not over this many seconds


def longer(sound: np.ndarray, times: float, rate: int) -> np.ndarray:
    """The same pitch, only slower: short pieces laid over each other where the waves fit best."""
    size, look = int(rate * 0.04), int(rate * 0.012)
    half, fade = size // 2, np.hanning(size).astype(np.float32)
    sound = np.pad(sound, (0, size + look))
    out, weight, place = np.zeros(int(len(sound) * times) + size, np.float32), np.zeros(int(len(sound) * times) + size, np.float32), 0
    for at in range(0, int((len(sound) - size - look) * times), half):
        want = int(at / times)
        if at:  # shift a little, so that it carries on the wave of the piece before
            goes_on = sound[place + half : place + half + size]
            shifts = range(max(0, want - look), min(len(sound) - size, want + look), 6)
            place = max(shifts, key=lambda s: float(sound[s : s + len(goes_on)] @ goes_on), default=want)
        out[at : at + size] += sound[place : place + size] * fade
        weight[at : at + size] += fade
    return (out / np.maximum(weight, 0.3))[: int((len(sound) - size - look) * times)]


def drawn_out(voice, word: str, speaker: str) -> np.ndarray:
    """One word such as “Sooo”, spoken alone and really stretched, then a small pause."""
    said = np.concatenate([part.reshape(-1) for _, part in voice.pieces(f"{word}...", speaker)])
    loud = np.flatnonzero(np.abs(said) > 0.02 * np.abs(said).max())
    said, rate = said[loud[0] : loud[-1] + 1], voice.model.sample_rate
    return np.pad(longer(said, max(1.0, min(LONGER, LONGEST * rate / len(said))), rate), (0, int(rate * 0.22)))


def perform(voice, name: str, text: str, speaker: str, sounds: Sounds) -> Iterator[tuple[int, np.ndarray]]:
    """Speak a prepared text: words by the voice, sounds from the recordings in between."""
    rate, part = voice.model.sample_rate, ""
    if name == "turbo" and (first := STRETCHED.match(re.sub(r"^(\s*\[(?!breath)[a-z ]+\])+\s*", "", text, flags=re.IGNORECASE))):
        yield rate, drawn_out(voice, first[1], speaker)
        before, _, rest = text.partition(first[0])
        text = before + rest[:1].upper() + rest[1:]
    for piece in re.split(r"(\[[a-z ]+\])", text, flags=re.IGNORECASE):
        wish = piece[1:-1].lower() if piece.startswith("[") else ""
        sound = sounds.get(wish, rate) if wish in SOUNDS and wish not in PERFORMS.get(name, ()) else None
        if sound is None:
            part += piece
            continue
        if re.search(r"\w", re.sub(r"\[[^\]]*\]", "", part)):
            yield from voice.pieces(part.strip(), speaker)
            part = ""
        yield rate, sound * LEVEL["turbo"] / level(name, speaker)
    if re.search(r"\w", part):
        yield from voice.pieces(part.strip(), speaker)


def is_here(name: str) -> bool:
    """Was this voice downloaded, all of it? Nothing is ever downloaded by itself."""
    hub = Path.home() / f".cache/huggingface/hub/models--{KINDS[name].MODEL.replace('/', '--')}"
    return any(hub.glob("snapshots/*/*.safetensors")) and not any(hub.glob("blobs/*.incomplete"))


def as_bytes(sound: np.ndarray, level: float = 1.0) -> bytes:
    """Louder without harsh edges: what would be too loud is bent, not cut."""
    wave = sound.reshape(-1).astype(np.float32) * level
    high = np.abs(wave) > 0.7
    wave[high] = np.sign(wave[high]) * (0.7 + 0.28 * np.tanh((np.abs(wave[high]) - 0.7) / 0.28))
    return (np.clip(wave, -1, 1) * 32767).astype("<i2").tobytes()


def save(file, rate: int, data: bytes) -> None:
    with wave.open(str(file), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(data)


def serve(voices: Voices, usual: str) -> None:
    """Stay connected to the Pi, and connect again whenever the line drops."""
    actor, sounds = Actor(), Sounds()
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
            except queue.Empty:  # a tiny word nobody hears keeps it awake, until it leaves
                voices.rest() if time.monotonic() - used > LEAVES else voices.stay_awake()
                continue
            if job is None:
                break
            used = time.monotonic()
            if job.get("wake"):  # you started to talk, so an answer is coming soon
                if job.get("voice") in KINDS and is_here(job["voice"]):
                    voices.get(job["voice"])
                voices.stay_awake()
                send(job["id"], end=True)
                continue
            number, name = job["id"], job.get("voice") or usual
            if job.get("which"):  # the voices that can be chosen
                send(number, voices=[kind for kind in KINDS if is_here(kind)], end=True)
                continue
            if name not in KINDS or not is_here(name):
                send(number, error="That voice is not on this Mac")
                continue
            if number in skipped:
                continue
            if job.get("later") and voices.name not in ("", name):  # small phrases never bring an old voice back
                send(number, end=True)
                continue
            start, first, seconds = time.perf_counter(), 0.0, 0.0
            try:
                voice, speaker = voices.get(name), job.get("speaker") or "1"
                script = job["text"] if job.get("later") else actor.prepare(job["text"])
                for rate, sound in perform(voice, name, script, speaker, sounds):
                    if number in skipped:
                        break  # you interrupted
                    first = first or time.perf_counter() - start
                    seconds += sound.size / rate
                    send(number, audio=base64.b64encode(as_bytes(sound, level(name, job.get("speaker")))).decode(), rate=rate)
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


def level(voice: str, speaker: str | None) -> float:
    return LEVEL.get(f"{voice}-{speaker}", LEVEL[voice])


def try_it(voice, file: str, words: str, speaker: str = "1", level: float = 1.0) -> None:
    start, first, sounds, rate = time.perf_counter(), 0.0, [], 1
    name = next(name for name, kind in KINDS.items() if isinstance(voice, kind))
    for rate, sound in perform(voice, name, Actor().prepare(words), speaker, Sounds()):
        first = first or time.perf_counter() - start
        sounds.append(as_bytes(sound, level))
    took, data = time.perf_counter() - start, b"".join(sounds)
    save(file, rate, data)
    length = len(data) / 2 / rate
    print(f"{file}: first sound {first:.2f} s, {length:.1f} s of speech in {took:.1f} s ({length / took:.2f} times real time)", flush=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    everyone, best = Voices(), "turbo"  # the author liked it better than drama, and it is quicker (2026-12-22)
    if sys.argv[1:2] == ["--try"]:
        for name, words in zip(sys.argv[3::2], sys.argv[4::2]):
            kind, _, who = sys.argv[2].partition("-")
            try_it(everyone.get(kind), name, words, who or "1", level(kind, who))
    else:
        logging.info("The voice is ready, and loads when you start to talk")
        serve(everyone, best)
