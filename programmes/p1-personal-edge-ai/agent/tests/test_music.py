"""Where songs play, with a pretend computer of Cauta's. Run with: uv run python -m unittest tests.test_music"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "mac"))
import room  # noqa: E402
from music import Music  # noqa: E402


class Here:
    """Cauta's window on the Mac."""

    def __init__(self):
        self.done = []

    def do(self, job):
        self.done.append(job["words"])
        return {"text": f"Here: {job['words']}"}

    def pause(self, only=False):
        self.done.append("pause")
        return True

    def media(self, wish):
        self.done.append(wish)
        return ""

    def volume(self, percent):
        return False

    def show(self):
        self.done.append("show")


class MusicTest(unittest.TestCase):
    def setUp(self):
        self.here, self.asked, self.on = Here(), [], True
        self.music = Music(self.here)
        folder = Path(self.enterContext(__import__("tempfile").TemporaryDirectory()))
        for name, new in (("HOME", folder), ("state", lambda: "running"), ("start", lambda: "It is on."), ("guest", self.guest)):
            self.enterContext(patch.object(room, name, new))
        self.folder = folder

    def guest(self, job, seconds=90):
        if not self.on:
            raise room.RoomError("Cauta's own computer is off")
        self.asked.append(job)
        return {"text": {"play": "Playing it.", "media": "Done.", "now": "playing: A song", "volume": True}[job["action"]]}

    def test_a_song_plays_in_the_own_computer(self):
        self.assertEqual(self.music.do({"words": "a song"})["text"], "Playing it.")
        self.music.show()
        self.assertEqual(self.here.done, ["pause"])  # no window on the Mac
        self.assertEqual(self.music.media("next"), "Done.")
        self.assertIn("playing: A song", self.music.now())

    def test_the_mac_plays_it_when_the_own_computer_cannot(self):
        self.on = False
        self.assertEqual(self.music.do({"words": "a song"})["text"], "Here: a song")
        self.assertEqual(self.music.now(), "")

    def test_no_music_there_while_a_file_of_the_owner_is_inside(self):
        (self.folder / "closed").touch()
        self.assertEqual(self.music.do({"words": "a song"})["text"], "Here: a song")
        self.assertNotIn("play", [job["action"] for job in self.asked])

    def test_what_they_want_to_watch_opens_on_the_mac(self):
        self.music.do({"words": "a film", "watch": True})
        self.music.show()
        self.assertEqual(self.here.done, ["a film", "show"])
        self.assertEqual(self.asked[-1]["wish"], "pause")  # the song in the own computer falls silent


if __name__ == "__main__":
    unittest.main()
