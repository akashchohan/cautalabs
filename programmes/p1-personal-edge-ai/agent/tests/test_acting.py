"""How a text is prepared for speaking. Run with: uv run python -m unittest tests.test_acting"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "mac"))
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


if __name__ == "__main__":
    unittest.main()
