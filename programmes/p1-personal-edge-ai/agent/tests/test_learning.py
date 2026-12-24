"""The cards you learn with. Run with: uv run python -m unittest tests.test_learning"""

import sqlite3
import unittest
from datetime import datetime

from core.learning import Learning

LESSON = """A battery is a water tank.
---
```chart
{"kind":"quiz","title":"Batteries","items":[{"name":"What moves inside?","text":"Lithium ions."},{"name":"What is mAh?","text":"The size of the tank."}]}
```"""


class LearningTests(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        self.learning, self.monday = Learning(db), datetime(2026, 12, 21, 20, 0)

    def day(self, number, hour=9):
        return datetime(2026, 12, 21 + number, hour, 0)

    def test_a_lesson_leaves_cards(self):
        self.assertEqual(self.learning.keep(LESSON, "How does a battery work?", self.monday), 2)
        self.assertEqual(self.learning.keep(LESSON, "Again", self.monday), 0)  # the same question only once
        self.assertEqual(self.learning.now(self.monday)["due"], [])  # not on the same evening
        due = self.learning.now(self.day(1))["due"]
        self.assertEqual([card["question"] for card in due], ["What moves inside?", "What is mAh?"])

    def test_the_pauses_grow_and_start_again(self):
        self.learning.keep(LESSON, "", self.monday)
        self.learning.answered(1, True, self.day(1))
        self.assertEqual([card["id"] for card in self.learning.now(self.day(1, 23))["due"]], [2])
        self.assertNotIn(1, [card["id"] for card in self.learning.now(self.day(1, 23))["due"]])
        self.assertIn(1, [card["id"] for card in self.learning.now(self.day(2))["due"]])
        self.learning.answered(1, True, self.day(2))
        self.assertNotIn(1, [card["id"] for card in self.learning.now(self.day(4))["due"]])
        self.assertIn(1, [card["id"] for card in self.learning.now(self.day(5))["due"]])
        self.learning.answered(1, True, self.day(5))
        self.assertEqual(self.learning.now(self.day(5))["topics"][0]["known"], 1)
        self.learning.answered(1, False, self.day(5))  # forgotten: back to the start, tomorrow
        self.assertIn(1, [card["id"] for card in self.learning.now(self.day(6))["due"]])
        self.assertEqual(self.learning.now(self.day(6))["topics"][0]["known"], 0)
        self.assertFalse(self.learning.answered(99, True))

    def test_broken_or_other_drawings_leave_nothing(self):
        for text in ('```chart\n{"kind":"quiz","items":[{"name":"x"}]}\n```', "```chart\n{broken}\n```", '```chart\n{"kind":"bar","x":["a"],"series":[]}\n```', "no drawing"):
            self.assertEqual(self.learning.keep(text, "x"), 0)

    def test_a_subject_can_go(self):
        self.learning.keep(LESSON, "", self.monday)
        self.assertEqual(self.learning.forget("Batteries"), 2)
        self.assertEqual(self.learning.now(self.day(3))["topics"], [])


if __name__ == "__main__":
    unittest.main()
