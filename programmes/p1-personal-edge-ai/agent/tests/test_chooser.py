import unittest

from core.chooser import EFFORTS, MODELS, USUAL_EFFORT, choose
from core.router import route


class ChooserTest(unittest.TestCase):
    def test_length_and_keywords_do_not_decide(self):
        for text in ("hello there", "Should I quit my PhD?", "x" * 800, "compare these two designs"):
            choice = choose(text)
            self.assertEqual((choice.model, choice.may_hand_over), ("sonnet", True), text[:40])

    def test_gemini_by_name(self):
        self.assertEqual((choose("ask Gemini about Mars").model, choose("ask Gemini").may_hand_over), ("helium", False))

    def test_the_owner_overrides(self):
        choice = choose("hello", model="opus", effort="max")
        self.assertEqual((choice.model, choice.effort, choice.may_hand_over), ("opus", "max", False))

    def test_lists_match(self):
        self.assertEqual(set(MODELS) - {"auto"}, set(USUAL_EFFORT))
        self.assertTrue(set(USUAL_EFFORT.values()) <= set(EFFORTS))

    def test_a_photo_is_sent_only_when_asked_for(self):
        self.assertEqual(route("What do you see?").action, "see")
        self.assertEqual(route("how do cameras see?").action, "")
        self.assertEqual(route("Look left").node, "camera")
