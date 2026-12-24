"""Where songs and videos play: in Cauta's own computer (room/music.py), whose sound comes out of this Mac's speakers. So no
window opens here, and it works with the screen locked. If that computer cannot, Cauta's own window on this Mac does it.
"""

from __future__ import annotations

import logging
import subprocess

import room

GONE = (OSError, ValueError, subprocess.SubprocessError)  # RoomError is a ValueError


class Music:
    def __init__(self, here):
        self.here = here  # Cauta's window on this Mac, for what the owner wants to watch
        self.inside = True  # where the last one started. True at first: it may still play from before this program started
        self.latest = True  # did the last song start with Cauta, and not in the owner's own Chrome?

    def _ask(self, seconds: float = 8, **job):
        return room.guest({"do": "music", **job}, seconds)["text"]

    def do(self, job: dict) -> dict:
        """Play these words. watch: on the Mac's screen."""
        if not job.get("watch"):
            try:
                if room.state() == "not made" or (room.HOME / "closed").exists():  # closed: a file of the owner's is inside
                    raise ValueError("not possible now")
                room.start()
                self.here.pause(only=True)
                text = self._ask(50, action="play", words=job["words"])
                self.inside = self.latest = True
                return {"text": text}
            except GONE as problem:
                logging.warning("Cauta's computer did not play it: %s", problem)
        self.pause(only=True)
        done = self.here.do({"action": "play", "words": job["words"]})
        self.inside, self.latest = False, True
        return done

    def show(self) -> None:
        if not self.inside:
            self.here.show()

    def media(self, wish: str) -> str:
        """Play, pause, next, previous. Empty when there is nothing to do it with."""
        for inside in (self.inside, not self.inside):
            try:
                if done := self._ask(action="media", wish=wish) if inside else self.here.media(wish):
                    self.inside = inside
                    return done
            except GONE:
                pass  # that computer is off
            if wish != "pause":
                break  # only pause looks further, for the one that plays
        return ""

    def pause(self, only: bool = False) -> bool:
        return bool(self.media("pause" if only else "play_pause"))

    def volume(self, percent: int) -> bool:
        try:
            inside = self._ask(action="volume", percent=percent)
        except GONE:
            inside = False
        return self.here.volume(percent) or bool(inside)

    def now(self) -> str:
        """In one line, for the model."""
        try:
            what = self._ask(3, action="now")
        except GONE:
            what = ""
        return f"MUSIC from your own computer, {what}" if what else ""

    def plays(self) -> bool:
        return " playing: " in f"{self.now()}"
