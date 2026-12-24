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

    def test_the_pi_tells_the_time_itself(self):
        for said, action in {"What's the time?": "time", "Hey Cauta, what time is it now?": "time", "What's the date today?": "date", "Tell me what day it is": "date"}.items():
            self.assertEqual((route(said).node, route(said).action), ("pi", action), said)
        for said in ("What time is it in Delhi?", "What's the time difference to Delhi?", "What day is my exam?"):
            self.assertEqual(route(said).node, "model", said)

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

    def test_the_model_can_be_chosen_by_voice(self):
        for said, model in {"Change your model to Sonnet.": "sonnet", "Cauta, use Opus from now on": "opus", "go back to automatic mode": "auto"}.items():
            self.assertEqual((route(said).node, route(said).action), ("choice", model), said)
        for said in ("use opus to write the letter", "what is sonnet 18 about", "change the model of the car"):
            self.assertEqual(route(said).node, "model", said)

    def test_small_words_before_a_command(self):
        self.assertEqual(route("Okay, change the color to red.").action, "colour red")
        self.assertEqual(route("Okay, ah, turn off the light").action, "off")

    def test_small_orders_need_no_model(self):
        """As they were really said on 2026-12-24. Each took Claude 4 to 12 seconds."""
        for said, action in {
            "Scroll": "scroll down|1", "Scroll more.": "scroll down|1", "Hmm. Scroll.": "scroll down|1", "Yeah, a little bit scroll only.": "scroll down|0.5",
            "scroll up a little bit": "scroll up|0.5", "I guess volume up a little bit.": "media louder", "Again, play the previous song.": "media previous",
            "Volume to thirty to forty percent, and next song.": "volume 35 ; media next", "Can you pause the music": "media play_pause",
        }.items():
            with self.subTest(said):
                self.assertEqual((route(said).node, route(said).action), ("mac", action))
        for said in ("scroll until you see the price", "turn off the light, and next week", "volume to 30 percent, and tell me the news", "next question"):
            with self.subTest(said):
                self.assertNotEqual(route(said).node, "mac")

    def test_scrolling_and_tabs(self):
        for said, wanted in {
            "Scroll down": "scroll down|1", "scroll down a lot": "scroll down|3", "Cauta, scroll to the top": "scroll top|1",
            "scroll to the bottom of the page": "scroll bottom|1", "Next tab": "tab switch|next", "go to the previous tab": "tab switch|previous",
            "go to the BBC News tab": "tab switch|bbc news", "close this tab": "tab close|", "close the BBC tab": "tab close|bbc",
            "open a new tab": "tab new|",
        }.items():  # fmt: skip
            self.assertEqual((route(said).node, route(said).action), ("mac", wanted), said)
        for said in ("scroll down until you find the prices", "what is on this tab", "close it", "find the tab with the prices and read it"):
            self.assertEqual(route(said).node, "model", said)

    def test_windows_and_displays(self):
        for said, action in {
            "Cauta, move the Finder to the other screen": "window other||finder",
            "drag this window to the second display": "window 2||",
            "move finder window to the small screen": "window small||finder",
            "put Safari on the left half": "window |left|safari",
            "make this window bigger": "window |larger|",
            "make it full screen": "window |full|",
            "make the text bigger": "zoom in",
            "zoom out on this page": "zoom out",
        }.items():
            with self.subTest(said=said):
                self.assertEqual((route(said).node, route(said).action), ("mac", action))
        for said in ("move the meeting to the right", "make the logo smaller", "put milk on the list", "put the kettle on the left", "make this better", "send this to the other team"):
            with self.subTest(said=said):
                self.assertEqual(route(said).node, "model")
        self.assertEqual(route("zoom in").node, "camera")

    def test_quick_mac_commands_need_no_model(self):
        for said, action in {
            "Hey Cauta, open Safari": "open safari",
            "open spotify for me please": "open spotify",
            "please open the app visual studio code": "open visual studio code",
            "set the volume to 30%": "volume 30",
            "pause the music": "media play_pause",
            "Hey, Cauta. Set the volume to thirty five percent.": "volume 35",
            "volume a hundred": "volume 100",
            "Hey Cauta, volume down.": "media quieter",
            "volume a little low": "media quieter",
            "Turn it down a little.": "media quieter",
            "turn up the music": "media louder",
            "make it a bit louder please": "media louder",
        }.items():
            self.assertEqual((route(said).node, route(said).action), ("mac", action), said)
        self.assertEqual(route("open the letter from my bank and explain it to me in simple words").node, "model")

