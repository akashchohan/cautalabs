"""How a text is prepared for speaking. Run with: uv run python -m unittest tests.test_acting"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "mac"))
from acting import MARK, Actor  # noqa: E402


def words(text):
    return re.sub(r"\s+", " ", MARK.sub("", text)).strip()


class ActingTest(unittest.TestCase):
    def test_feelings_follow_the_words(self):
        for text, sound in {
            "Whoa, that is a weird sign on the door.": "[gasp]",
            "Haha, that is one silly cat you have.": "[laugh]",
            "Unfortunately the shop is closed today.": "[sigh]",
        }.items():
            self.assertTrue(Actor(1).prepare(text, now=100.0).startswith(sound), text)

    def test_nothing_is_funny_about_something_sad(self):
        told = Actor(1).prepare("I'm so sorry, your uncle passed away. It is funny how he loved bad jokes. He was silly.", now=100.0)
        self.assertNotRegex(told, "laugh|chuckle|gasp|amused|excited")

    def test_the_words_stay(self):
        text = "Bring 3 bags, 2 tickets and your passport to gate 14 at 18:30, and call me on the way if anything changes. The train costs 45.50 pounds."
        for seed in range(20):
            self.assertEqual(words(Actor(seed).prepare(text, now=100.0)), text)
        self.assertEqual(words(Actor(1).prepare("However, I do not know. It is late.", now=100.0)), "But I don't know. It's late.")

    def test_long_talk_breathes_but_not_everywhere(self):
        text = "We went to the market in the morning and bought some bread for the week. " * 12
        told = Actor(2).prepare(text, now=100.0)
        self.assertTrue(4 <= told.count("[breath]") <= 9, told.count("[breath]"))
        self.assertTrue(1 <= len(re.findall(r"\[(swallow|sniff|clear throat)\]", told)) <= 3)

    def test_sighs_are_rare(self):
        actor = Actor(3)
        told = [actor.prepare("[sigh] Unfortunately that one is closed. [sigh] Sadly the other one too.", now=100.0 + 20 * n) for n in range(10)]
        self.assertEqual(" ".join(told).count("[sigh]"), 1)
        self.assertIn("[sigh]", actor.prepare("Unfortunately the shop is closed today.", now=500.0))
        self.assertTrue(Actor(1).prepare("Weeell, that depends on you.", now=100.0).endswith("Welll, that depends on you."))

    def test_marks_by_the_model_stay_alone(self):
        self.assertEqual(Actor(1).prepare("[chuckle] Fair enough.", now=100.0), "[chuckle] Fair enough.")
        self.assertEqual(Actor(1).prepare("Canberra.", now=100.0), "Canberra.")


if __name__ == "__main__":
    unittest.main()
