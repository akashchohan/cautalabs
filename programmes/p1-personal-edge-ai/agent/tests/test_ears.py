"""The ears' rules for Hindi. They need the ears' own Python, so elsewhere these tests are skipped:
"$HOME/Library/Application Support/Cauta/ears-python/bin/python" -m unittest tests.test_ears
"""

import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "jetson"))
try:
    import ears
except ImportError:
    ears = None


@unittest.skipUnless(ears, "only in the ears' own Python")
class HindiTest(unittest.TestCase):
    def setUp(self):
        self.english = ears.English.__new__(ears.English)
        self.english.worker, self.english.early, self.asked = ThreadPoolExecutor(1), None, []
        self.english._ask = lambda text: self.asked.append(text) or "Turn off the light."

    def test_hindi_becomes_english_and_the_name_stays(self):
        for said in ("लाइट बंद कर दो", "Light, ban kardo.", "Light बंद करो please"):
            self.assertEqual(self.english(said), "Turn off the light.")
        self.assertEqual(self.english("हे काउटा, लाइट बंद कर दो"), "Hey Cauta, Turn off the light.")
        self.assertEqual(self.asked[-1], "लाइट बंद कर दो")

    def test_off_never_becomes_on(self):
        self.english._ask = lambda text: self.asked.append(text) or "Turn on the light."
        self.assertEqual(self.english("Light, ban kardo."), "Light, ban kardo.")
        self.assertEqual(self.asked, ["Light, बंद kardo."])
        self.assertEqual(self.english("Light on kardo"), "Turn on the light.")

    def test_it_begins_during_the_pause_and_does_not_do_it_twice(self):
        self.english.start("हे काउटा, लाइट बंद कर दो")
        self.assertEqual(self.english("हे काउटा, लाइट बंद कर दो"), "Hey Cauta, Turn off the light.")
        self.assertEqual(self.asked, ["लाइट बंद कर दो"])

    def test_stop_needs_no_translation(self):
        for said in ("रुको", "Roko.", "चुप हो जाओ"):
            self.assertEqual(self.english(said), "Stop.")
        self.assertEqual(self.asked, [])

    def test_english_is_left_alone(self):
        for said in ("Turn on the light", "Ban him from the band", "This is a mere test, do it", "Come to the main room"):
            self.assertEqual(self.english(said), said)

    def test_without_a_translation_your_own_words_stay(self):
        self.english._ask = lambda text: 1 / 0
        with self.assertLogs(level="ERROR"):
            self.assertEqual(self.english("लाइट बंद कर दो"), "लाइट बंद कर दो")

    def test_the_careful_reader_is_believed_about_hindi(self):
        self.assertEqual(ears.better("लाइट बंद कर दो", "Light bun cur though", [], 1.5), "लाइट बंद कर दो")
        self.assertEqual(ears.better("कल " * 40, "yes", [], 1.0), "yes")  # far too many words for one second


if __name__ == "__main__":
    unittest.main()
