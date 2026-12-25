"""A song to wake up with: it begins low and rises slowly. It starts with a song the owner played before and goes on
with their own YouTube mix, in their own Chrome, also behind a locked screen. Any word about the sound stops the rising."""

from __future__ import annotations  # the Python that comes with macOS is an older one

import json
import logging
import random
import subprocess
import threading
import time
from pathlib import Path

import player
import sound

SONGS = Path.home() / "Library/Application Support/Cauta/songs.json"  # stays on this Mac
START, LOUDEST, RISE_SECONDS, STEP_SECONDS = 30, 60, 240, 5  # below 30% the owner does not wake up
MIX = "&list=RDMM&start_radio=1"  # "My Mix" of whoever is signed in


def songs() -> list[dict]:
    try:
        return json.loads(SONGS.read_text())
    except (OSError, ValueError):
        return []


def note(address: str, title: str) -> None:
    """Remember what was played, the newest last."""
    address = address.partition("&")[0]
    kept = [one for one in songs() if one["address"] != address] + [{"address": address, "title": title}]
    SONGS.write_text(json.dumps(kept[-40:], ensure_ascii=False, indent=1))


def levels(goal: int) -> list[int]:
    """The way up: small steps, so nobody is startled."""
    many, start = RISE_SECONDS // STEP_SECONDS, min(START, goal)
    return [round(start + (goal - start) * step / many) for step in range(1, many + 1)]


def last_steps(folder: Path = Path.home() / "CautaLabs") -> list[str]:
    """What was done last in the owner's project, from its own notes in git."""
    done = subprocess.run(["git", "-C", str(folder), "log", "-3", "--format=%s"], capture_output=True, text=True, timeout=5)
    return [line[:160] for line in done.stdout.splitlines()]


class Alarm:
    def __init__(self, screen):
        self.screen, self.over, self.latest = screen, threading.Event(), ""

    def _chrome(self) -> None:
        """The owner's own Chrome, never Cauta's. It is opened if it is closed."""
        if not self.screen._chromes():
            subprocess.run(["open", "-g", "-a", "Google Chrome"], capture_output=True, timeout=10)
            time.sleep(6)

    def stop(self) -> None:
        self.over.set()

    def ring(self, words: str = "", goal: float = 45) -> str:
        """words: a song or singer, or nothing for one they played before."""
        goal = max(5, min(LOUDEST, round(goal)))
        address, title = self._choose(words)
        if sound.volume() is None:  # such as a screen's own speakers, which could only play at full strength
            sound.use("speaker", "MacBook")
        self.stop()
        before, self.over = sound.volume(), threading.Event()
        sound.volume(min(START, goal))
        subprocess.run(["osascript", "-e", "set volume without output muted"], capture_output=True, timeout=10)
        self._chrome()
        with self.screen.lock:
            self.screen.music.pause(only=True)
            if self.screen._loud_chromes():  # something played all night: never two songs at once
                self.screen.media_unseen("pause")
                time.sleep(2)
            plays = self.screen._play_unseen(address + MIX)
        if not plays:
            try:
                self.screen.music.do({"action": "play", "words": title})
            except (OSError, ValueError, subprocess.SubprocessError):
                sound.volume(before)
                raise ValueError("The song did not start")
        self.latest = address
        threading.Thread(target=self._rise, args=(goal, self.over), daemon=True).start()
        return f"“{title}” plays and rises to {goal}% in {RISE_SECONDS // 60} minutes."

    def _choose(self, words: str) -> tuple[str, str]:
        known = songs()
        if not words and known:
            one = random.choice([one for one in known if one["address"] != self.latest] or known)
            return one["address"], one["title"]
        return player.find(words or "calm morning songs")

    def _rise(self, goal: int, over: threading.Event) -> None:
        now = sound.volume()
        for level in levels(goal):
            if over.wait(STEP_SECONDS) or abs((sound.volume() or 0) - (now or 0)) > 1:  # somebody turned the knob
                logging.info("The wake-up song stopped rising at %s%%", sound.volume())
                return
            now = sound.volume(level)
