"""Cauta's voices, made on the Mac's graphics chip. English only, nothing sent out.

  turbo    Chatterbox Turbo: quick and natural. The usual one. About 3 GB of memory.
  vox      VoxCPM2: studio sound at 48 kHz, two speakers.
  orpheus  Orpheus 3B: made for human speech with laughs and sighs, four speakers.
  drama    Fish Audio Drama 3: many moods, three speakers. About 25 GB.

It waits for sentences from the Pi and sends the speech back piece by piece, so it plays while the rest
is still being made. Start it with ./voice.sh.
Try it alone:  .venv/bin/python voice.py --try drama out.wav "Hello. What a day."
"""

import base64
import contextlib
import gc
import io
import itertools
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

from acting import Reserve, as_spoken

PI = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2",
      os.environ.get("CAUTA_PI", "cauta@rasp5"), "exec cauta/.venv/bin/python cauta/core/bridge.py "
      + os.environ.get("CAUTA_VOICE_SOCKET", ".local/share/cauta/voice.sock")]  # fmt: skip
SPEAKERS = Path(os.environ.get("CAUTA_SPEAKERS") or Path.home() / "Library/Application Support/Cauta/voices")
OWNER = "me"  # the owner's own voice, from their recordings. It stays on this Mac, and only the owner may put it there
USUAL = "relaxed, warm, talking to a friend"
REST = 0.26  # seconds of quiet between two sentences
LONGEST = 0.6  # a pause longer than this sounds as if it had forgotten what to say
LEAVES = 60 * 60  # seconds without use, then the voice leaves the memory. Loading it again takes 3 to 6 seconds
AWAKE_SECONDS = 40  # until then: macOS puts a model's memory to sleep after a few quiet minutes


def tidy(text: str) -> str:
    """Leave only what should be spoken."""
    text = re.sub(r"https?://\S+|\[[^\]]*\]|[*_`#|>]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def sentences(text: str, least: int = 60, cut: bool = True) -> list[str]:
    """For voices that make a whole sentence at a time: the first one alone, so it is heard soon, then longer pieces."""
    pieces: list[str] = []
    for part in re.split(r"(?<=[.!?…])\s+", text):
        joins = len(pieces) > 1 and len(pieces[-1]) < least or pieces and len(pieces[-1]) < 12
        if joins:
            pieces[-1] += " " + part
        elif part:
            pieces.append(part)
    if cut and pieces and len(pieces[0]) > 45 and (few := re.match(r".{7,70}?[,;:]\s", pieces[0])):
        pieces[:1] = [few[0].strip(), pieces[0][few.end() :]]  # begin with the first few words, so it is heard sooner
    return pieces


class Turbo:
    MODEL = "mlx-community/chatterbox-turbo-fp16"
    # Whose recording it speaks like; without one it has its own voice. Turbo repeats words of the recording when it has to
    # say something similar, so the recordings are about something Cauta never talks about: a walrus in a bakery.
    LIKE = {"5": "vox-3", "6": "vox-4"}

    def __init__(self):
        self.model = load_model(self.MODEL)
        self.who = {"1": self.model._conds}

    def pieces(self, text: str, speaker: str) -> Iterator[tuple[int, np.ndarray]]:
        clip = SPEAKERS / f"{self.LIKE.get(speaker)}.wav"
        if speaker not in self.who and clip.exists():
            self.model.prepare_conditionals(str(clip))
            self.who[speaker] = self.model._conds
        self.model._conds = self.who.get(speaker, self.who["1"])
        for number, sentence in enumerate(sentences(tidy(text), cut=False)):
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
        "3": "A man in his forties with a very deep, low baritone voice, calm and relaxed, talking casually with an old friend, natural everyday speech, not acting",
        "4": "A man around thirty with a deep, warm, slightly husky voice, easygoing and confident, chatting with a buddy at work, natural everyday speech, not acting",
        "5": "A young Indian woman from Delhi, natural Indian English accent, warm and soft voice, chatting with a close friend, thinking while she speaks, slight smile, natural everyday speech, not acting",
    }  # fmt: skip
    THINKS = "5"  # says "hmm" and "umm", because its recording does
    CLIP = "Oh, hey! Yeah, I was just thinking about that, actually. Hmm... it's one of those things, you know? Anyway, tell me."
    STORY = (
        "So the walrus walks into the bakery, right, and he just stands there, looking at the bread. Nobody says a word. "
        "And then he goes, yeah, I'll take the big one, the one at the back. Honestly, best thing I've seen all week."
    )

    THINKING = STORY.replace("So the", "Hmm, so the").replace("there, looking", "there, umm, looking")

    # The same speaker in other feelings: how to say it, and a story told that way. It then goes on in the manner of that
    # recording, so the feeling is in the voice itself, not a sound put in front.
    MOODS = {
        "happy": ("happy, smiling, light", "So the walrus walks out of the bakery with the biggest loaf they had, and he's so proud of it. Honestly, he made my whole day. You should have seen his face."),
        "gentle": ("gentle, soft and quiet, caring", "The old walrus sat down by the window, and nobody rushed him. It had been a long day at the bakery. Someone brought him a warm roll, and that was enough."),
        "serious": ("serious, calm and firm", "Listen, the bakery has one rule about walruses. The oven is hot, and the floor is wet. So he waits at the door, every single time."),
        "surprised": ("surprised, voice going up", "Wait, the walrus did what? He bought the whole bakery? I turn around for five minutes, and now he owns the place. That's unbelievable."),
    }  # fmt: skip

    def __init__(self):
        self.model = load_model(self.MODEL)
        self.heard: dict[str, mx.array] = {}  # each speaker's recording, as the model reads it
        self.read: dict[int, mx.array] = {}  # the same after the first, slow step

    def clip(self, speaker: str, mood: str = "") -> tuple[mx.array, str]:
        """Its own short recording of each speaker, made once, so the voice stays the same person. No real person."""
        usual, name = SPEAKERS / f"vox-{speaker}.wav", f"{speaker}-{mood}" if mood else speaker
        file, words = SPEAKERS / f"vox-{name}.wav", self.CLIP if speaker in "12" else self.THINKING if speaker in self.THINKS else self.STORY
        how, like = self.WHO.get(speaker, ""), {}
        if speaker == OWNER:  # a real recording, with the words that were said in it
            words = usual.with_suffix(".txt").read_text().strip()
            if mood and file.exists():
                # It hears the real recording first and then the feeling. With the feeling alone it sounded less like them.
                if name not in self.heard:
                    self.heard[name] = mx.concatenate([self.clip(speaker)[0], self.model._encode_wav(str(file), padding_mode="left")])
                return self.heard[name], f"{words} {self.MOODS[mood][1]} "
            mood, name, file = "", speaker, usual
        if mood:
            how, words = self.MOODS[mood]
            like = {"ref_audio": str(usual)}
        if not file.exists():
            SPEAKERS.mkdir(parents=True, exist_ok=True)
            sound = np.array(next(self.model.generate(words, instruct=how, inference_timesteps=20, **like)).audio).reshape(-1)
            save(file, self.model.sample_rate, as_bytes(sound * 0.08 / np.sqrt(np.mean(sound**2))))
        if name not in self.heard:
            self.heard[name] = self.model._encode_wav(str(file), padding_mode="left")
        return self.heard[name], words + " "

    def known(self, speaker: str) -> str:
        return speaker if speaker in self.WHO or speaker == OWNER and has_owner() else "3"

    def moods(self, speaker: str) -> list[str]:
        """The feelings that are recorded already. Making one takes 10 to 25 s, so never while you wait: --moods makes them."""
        return [mood for mood in self.MOODS if speaker not in "12" and (SPEAKERS / f"vox-{speaker}-{mood}.wav").exists()]

    def learn(self, speaker: str) -> bool:
        """Read one more feeling of this speaker, so that its first sentence is not late. False: nothing is left to read."""
        speaker = self.known(speaker)
        left = [mood for mood in self.moods(speaker) if f"{speaker}-{mood}" not in self.heard]
        if left:
            mx.eval(self.clip(speaker, left[0])[0])
        return bool(left)

    def pieces(self, text: str, speaker: str) -> Iterator[tuple[int, np.ndarray]]:
        mood = said[1].lower() if (said := re.match(r"\s*\[(\w+)\]", text)) else ""
        speaker = self.known(speaker)
        recording, words = self.clip(speaker, mood if mood in self.moods(speaker) else "")
        for number, sentence in enumerate(sentences(tidy(text), 100, cut=False)):
            if number:
                yield self.model.sample_rate, np.zeros(int(self.model.sample_rate * REST / 2), dtype=np.float32)
            for sound in short_rests(self._speak(words + sentence, recording), self.model.sample_rate):
                yield self.model.sample_rate, sound
        mx.clear_cache()

    PIECES = (3, 3, 4, 6, 9, 12)  # steps in each piece of sound: small ones first, so that the next one is there before the last one was heard
    BEFORE = 4  # steps decoded again before each piece, so that the joins cannot be heard
    STEPS = 8  # how carefully each step is drawn

    def _speak(self, text: str, recording: mx.array) -> Iterator[np.ndarray]:
        """The library gives the sound only when a sentence is finished. This is its loop, but heard while it is made."""
        m = self.model
        words = mx.array([m._tokenize(text) + [m.audio_start_token]])
        scale = m.args.lm_config.scale_emb if m.args.lm_config.use_mup else 1.0
        told = m.base_lm.embed_tokens(words) * scale
        kind, cond = told.dtype, recording[None, -1]
        if id(recording) not in self.read:  # the slow part of reading a recording is done once: 0.07 to 0.1 s less for every sentence
            self.read[id(recording)] = m.enc_to_lm_proj(m.feat_encoder(recording[None].astype(kind)))
            mx.eval(self.read[id(recording)])
        sound = self.read[id(recording)]
        heard = mx.concatenate([mx.zeros((1, words.shape[1], sound.shape[-1]), dtype=sound.dtype), sound], axis=1)
        is_sound = (mx.arange(heard.shape[1]) >= words.shape[1])[None, :, None].astype(kind)
        out, cache = m.base_lm(mx.concatenate([told, heard[:, words.shape[1] :]], axis=1))
        out = m.fsq_layer(out) * is_sound + out * (1 - is_sound)
        rest, rest_cache = m.residual_lm(m.fusion_concat_proj(mx.concatenate([out, heard], axis=-1)))
        now, more = out[:, -1], rest[:, -1]
        steps, given, piece = [recording[None, i] for i in range(-self.BEFORE, 0)], self.BEFORE, 0
        for n in range(40 + 3 * len(text)):
            drawn = m.feat_decoder.sample(
                mu=mx.concatenate([m.lm_to_dit_proj(now), m.res_to_dit_proj(more)], axis=-1), n_timesteps=self.STEPS,
                patch_size=m.patch_size, cond=cond.transpose(0, 2, 1), cfg_value=2.0,
            ).transpose(0, 2, 1)  # fmt: skip
            steps.append(drawn)
            last = n > 2 and mx.argmax(m.stop_head(nn.silu(m.stop_proj(now))), axis=-1).item() == 1
            if last or len(steps) - given >= self.PIECES[piece]:
                sound = m.audio_vae.decode(mx.concatenate(steps[given - self.BEFORE :], axis=1)).flatten()
                yield np.array(sound[self.BEFORE * m.patch_size * m.audio_vae.decode_chunk_size :])
                given, piece = len(steps), min(piece + 1, len(self.PIECES) - 1)
            if last:
                return
            heard = m.enc_to_lm_proj(m.feat_encoder(drawn[:, None].astype(kind)))
            out, cache = m.base_lm(inputs_embeds=heard, cache=cache)
            now, cond = m.fsq_layer(out[:, -1]), drawn
            rest, rest_cache = m.residual_lm(inputs_embeds=m.fusion_concat_proj(mx.concatenate([now[:, None], heard], axis=-1)), cache=rest_cache)
            more = rest[:, -1]


class Orpheus:
    MODEL = "mlx-community/orpheus-3b-0.1-ft-8bit"
    WHO = {"1": "tara", "2": "leah", "3": "leo", "4": "dan"}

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
        for sentence in sentences(tidy(text), 120):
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
        for part in self.model.generate(f"[{USUAL}] {tidy(text)}", stream=True, first_chunk_frames=6, streaming_interval=0.65, **extra):
            if part.audio.size:
                yield self.model.sample_rate, np.array(part.audio)


KINDS = {"turbo": Turbo, "vox": Vox, "orpheus": Orpheus, "drama": Drama}
LEVEL = {"turbo": 3.1, "turbo-2": 4.1, "turbo-3": 3.9, "turbo-4": 4.1, "vox": 2.25, "vox-2": 2.8, "vox-3": 1.6, "vox-4": 1.6, "vox-5": 1.9, "vox-me": 1.6, "orpheus": 1.5, "orpheus-1": 2.6, "orpheus-2": 2.8, "orpheus-4": 1.7, "drama": 2.15}  # measured: brings each to -16 LUFS, as loud as music and videos


class Voices:
    """Loads a voice when it is needed. Only one is ever in memory: the old one leaves before the next one comes."""

    def __init__(self):
        self.name, self.voice, self.speaker = "", None, "1"
        mx.set_cache_limit(512 * 1024 * 1024)  # MLX would otherwise keep several GB of used memory for later

    def get(self, name: str, speaker: str = "1"):
        self.speaker = speaker  # the one you chose is the one that is kept ready
        if name != self.name:
            self.rest()
            start = time.perf_counter()
            self.voice = KINDS[name]()
            self.name = name
            for _ in range(2):  # the first ones are slow, so do them now
                list(self.voice.pieces("I am ready when you are.", speaker))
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
            next(self.voice.pieces("Mm.", self.speaker), None)

    def learn(self) -> bool:
        return isinstance(self.voice, Vox) and self.voice.learn(self.speaker)


def has_owner() -> bool:
    return all((SPEAKERS / f"vox-{OWNER}.{kind}").exists() for kind in ("wav", "txt"))


def is_here(name: str) -> bool:
    """Was this voice downloaded, all of it? Nothing is ever downloaded by itself."""
    hub = Path.home() / f".cache/huggingface/hub/models--{KINDS[name].MODEL.replace('/', '--')}"
    return any(hub.glob("snapshots/*/*.safetensors")) and not any(hub.glob("blobs/*.incomplete"))


def short_rests(sounds: Iterator[np.ndarray], rate: int) -> Iterator[np.ndarray]:
    """The same speech, but no pause is longer than LONGEST. The studio voice sometimes stops for more than a second."""
    step, quiet = rate // 50, 0
    for sound in sounds:
        kept = []
        for part in (sound[at : at + step] for at in range(0, len(sound), step)):
            quiet = quiet + len(part) if np.sqrt(np.mean(part**2)) < 0.003 else 0
            if quiet <= LONGEST * rate:
                kept.append(part)
        if kept:
            yield np.concatenate(kept)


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
        used, reserve = time.monotonic(), Reserve()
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
                    voices.get(job["voice"], job.get("speaker") or "1")
                voices.stay_awake()
                send(job["id"], end=True)
                while jobs.empty() and voices.learn():
                    pass
                continue
            number, name = job["id"], job.get("voice") or usual
            if job.get("which"):  # the voices that can be chosen
                send(number, voices=[kind for kind in KINDS if is_here(kind)] + ["owner"] * (has_owner() and is_here("vox")), end=True)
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
                speaker = job.get("speaker") or "1"
                voice = voices.get(name, speaker)
                words = as_spoken(job["text"], thinks(name, speaker))
                wanted = itertools.takewhile(lambda _, number=number: number not in skipped, voice.pieces(words, speaker))
                for rate, sound in reserve.hold(wanted, words):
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
                         f"{name}-{speaker}", len(job["text"]), first, seconds, time.perf_counter() - start)  # fmt: skip
        line.kill()
        line.wait()
        time.sleep(3)


def thinks(voice: str, speaker: str) -> bool:
    return voice == "vox" and speaker in Vox.THINKS


def level(voice: str, speaker: str | None) -> float:
    return LEVEL.get(f"{voice}-{speaker}", LEVEL[voice])


def try_it(voice, file: str, words: str, speaker: str = "1", level: float = 1.0) -> None:
    start, first, sounds, rate = time.perf_counter(), 0.0, [], 1
    for rate, sound in voice.pieces(as_spoken(words, isinstance(voice, Vox) and speaker in Vox.THINKS), speaker):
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
    if sys.argv[1:2] == ["--moods"]:  # record every feeling of a speaker that is still missing
        for mood in Vox.MOODS:
            everyone.get("vox").clip(sys.argv[2], mood)
    elif sys.argv[1:2] == ["--try"]:
        for name, words in zip(sys.argv[3::2], sys.argv[4::2]):
            kind, _, who = sys.argv[2].partition("-")
            try_it(everyone.get(kind), name, words, who or "1", level(kind, who))
    else:
        logging.info("The voice is ready, and loads when you start to talk")
        serve(everyone, best)
