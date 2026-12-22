"""Run with: uv run python -m unittest tests.test_router"""

import unittest

from core.router import route


class RouterTest(unittest.TestCase):
    def test_pi_command_goes_to_the_pi(self):
        answer = route("uptime")
        self.assertEqual((answer.node, answer.action), ("pi", "uptime"))

    def test_mac_command_goes_to_the_mac(self):
        answer = route("hello mac")
        self.assertEqual((answer.node, answer.action), ("mac", "hello"))

    def test_capitals_and_spaces_do_not_matter(self):
        self.assertEqual(route("  Uptime ").node, "pi")

    def test_anything_else_is_only_a_question_for_claude(self):
        for text in ["make me a sandwich", "uptime; rm -rf ~", "uptime && hello mac"]:
            with self.subTest(text=text):
                answer = route(text)
                self.assertEqual((answer.node, answer.action), ("claude", ""))

    def test_blank_goes_nowhere(self):
        self.assertEqual(route("   ").node, "none")

    def test_every_decision_has_a_reason(self):
        for text in ["uptime", "hello mac", "make me a sandwich"]:
            with self.subTest(text=text):
                self.assertTrue(route(text).reason)
