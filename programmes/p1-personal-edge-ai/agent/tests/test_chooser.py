import unittest

from core.chooser import EFFORTS, MODELS, USUAL_EFFORT, choose
from core.router import route


class ChooserTest(unittest.TestCase):
    def test_the_question_decides(self):
        for text, model in {
            "hello there": "haiku",
            "what is the weather tomorrow?": "sonnet",
            "Compare these two designs for my robot": "opus",
            "x" * 200: "sonnet",
            "x" * 800: "opus",
        }.items():
            with self.subTest(text=text[:40]):
                self.assertEqual(choose(text).model, model)

    def test_a_follow_up_stays_with_the_same_model(self):
        self.assertEqual(choose("why?", previous="opus").model, "opus")
        self.assertEqual(choose("why?").model, "haiku")

    def test_the_owner_overrides(self):
        choice = choose("hello", model="opus", effort="max")
        self.assertEqual((choice.model, choice.effort), ("opus", "max"))

    def test_lists_match(self):
        self.assertEqual(set(MODELS) - {"auto"}, set(USUAL_EFFORT))
        self.assertTrue(set(USUAL_EFFORT.values()) <= set(EFFORTS))

    def test_a_photo_is_sent_only_when_asked_for(self):
        self.assertEqual(route("What do you see?").action, "see")
        self.assertEqual(route("how do cameras see?").action, "")
        self.assertEqual(route("Look left").node, "camera")
