"""Run with: uv run python -m unittest tests.test_router"""

import unittest

from core.router import route


class RouterTest(unittest.TestCase):
    def test_pi_command_goes_to_the_pi(self):
        answer = route("uptime")
        self.assertEqual((answer.node, answer.action), ("pi", "uptime"))

    def test_mac_command_goes_to_the_mac(self):
        answer = route("hello mac")
        self.assertEqual((answer.node, answer.action), ("mac", "status"))

    def test_capitals_and_spaces_do_not_matter(self):
        self.assertEqual(route("  Uptime ").node, "pi")

    def test_anything_else_is_only_a_question(self):
        for text in ["make me a sandwich", "uptime; rm -rf ~", "uptime && hello mac"]:
            with self.subTest(text=text):
                answer = route(text)
                self.assertEqual((answer.node, answer.action), ("model", ""))

    def test_blank_goes_nowhere(self):
        self.assertEqual(route("   ").node, "none")

    def test_every_decision_has_a_reason(self):
        for text in ["uptime", "hello mac", "make me a sandwich"]:
            with self.subTest(text=text):
                self.assertTrue(route(text).reason)

    def test_spoken_numbers_turn_the_camera(self):
        self.assertEqual(route("Cauta, turn the camera left by twenty degrees.").action, "left 20")

    def test_quick_mac_commands_need_no_model(self):
        for said, action in {
            "Hey Cauta, open Safari": "open safari",
            "please open the app visual studio code": "open visual studio code",
            "set the volume to 30%": "volume 30",
            "pause the music": "media play_pause",
            "Hey, Cauta. Set the volume to thirty five percent.": "volume 35",
            "volume a hundred": "volume 100",
        }.items():
            self.assertEqual((route(said).node, route(said).action), ("mac", action), said)
        self.assertEqual(route("open the letter from my bank and explain it to me in simple words").node, "model")

