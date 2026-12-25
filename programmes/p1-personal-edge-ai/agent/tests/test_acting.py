"""How a text is prepared for speaking. Run with: uv run python -m unittest tests.test_acting"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "mac"))
import acting  # noqa: E402
from acting import as_spoken  # noqa: E402


class ActingTest(unittest.TestCase):
    def test_nothing_is_acted(self):
        for written, said in {
            "[chuckle] Fair point. [sigh] It's late.": "Fair point. It's late.",
            "Hmmm... so, that one again?": "So, that one again?",
            "Sooo, what's left?": "So, what's left?",
            "[breath] [cheerful] Done.": "Done.",
            "[Gentle] That's a long day. [happy] Sleep.": "[gentle] That's a long day. Sleep.",
            "[sigh]": "",
        }.items():
            self.assertEqual(as_spoken(written), said)

    def test_a_voice_that_thinks_aloud(self):
        for written, said in {
            "Hmmm... so, that one again?": "Hmm, so, that one again?",
            "I'd take, ummmm, the red one.": "I'd take, umm, the red one.",
            "[gentle] Hmm, that's rough.": "[gentle] Hmm, that's rough.",
            "The humming museum hums.": "The humming museum hums.",
        }.items():
            self.assertEqual(as_spoken(written, thinks=True), said)
        self.assertEqual(as_spoken("I'd take, umm, the red one."), "I'd take, the red one.")

    def test_the_words_stay(self):
        text = "Bring 3 bags, 2 tickets and your passport to gate 14 at 18:30, and call me if anything changes. The train costs 45.50 pounds."
        self.assertEqual(as_spoken(text), text)
        self.assertEqual(as_spoken("However, I do not know. It is late."), "But I don't know. It's late.")
        self.assertEqual(as_spoken("It costs 1000 pounds, see www.bbc.com."), "It costs 1000 pounds, see www.bbc.com.")


class Reserves(unittest.TestCase):
    """Plays the pieces as the page does, and looks whether the sound ever runs out."""

    TEXT = "a" * 130  # 10 s of speech

    def play(self, reserve, speed, pieces=20):
        now, stopped, heard_at, until = [0.0], 0.0, None, 0.0

        def made():
            for _ in range(pieces):
                now[0] += 0.5 / speed
                yield 10, [0] * 5  # half a second

        for rate, sound in reserve.hold(made(), self.TEXT, clock=lambda: now[0]):
            if heard_at is None:
                heard_at = until = now[0]
            stopped += max(0.0, now[0] - until)
            until = max(until, now[0]) + len(sound) / rate
        return heard_at, stopped

    def test_a_slow_mac_begins_later_and_never_stops_in_between(self):
        reserve = acting.Reserve()
        self.assertGreater(self.play(reserve, 0.7)[1], 1)  # the first time it cannot know
        begins, stopped = self.play(reserve, 0.7)
        self.assertEqual(stopped, 0)
        self.assertLess(begins, 7)

    def test_a_quick_mac_begins_at_once_again(self):
        reserve = acting.Reserve()
        self.play(reserve, 0.7), self.play(reserve, 2), self.play(reserve, 2)
        self.assertEqual(self.play(reserve, 2), (0.5 / 2, 0))

    def test_nothing_is_lost(self):
        reserve = acting.Reserve()
        reserve.speeds = [0.5]
        for count in (0, 1, 3, 40):
            pieces = [(10, [n] * 5) for n in range(count)]
            self.assertEqual(list(reserve.hold(iter(pieces), self.TEXT)), pieces)


if __name__ == "__main__":
    unittest.main()
