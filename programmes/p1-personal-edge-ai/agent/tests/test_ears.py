"""The ears' rules for Hindi. They need the ears' own Python, so elsewhere these tests are skipped:
"$HOME/Library/Application Support/Cauta/ears-python/bin/python" -m unittest tests.test_ears
"""

import sys
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parents[1] / "jetson"))
try:
    import ears
    import numpy as np
except ImportError:
    ears = None


@unittest.skipUnless(ears, "only in the ears' own Python")
class NameTest(unittest.TestCase):
    def test_the_name_is_found_where_you_call_it(self):
        for said, meant in (
            ("Hey, Kota. Turn off the light.", "Hey Cauta. Turn off the light."),
            ("Turn off the light, Carter.", "Turn off the light, Cauta."),
            ("What time is it, Cooter?", "What time is it, Cauta?"),
            ("Can you please, counter, turn off the light?", "Can you please, Cauta, turn off the light?"),
            ("So listen, hey Coda, open my email.", "So listen, Hey Cauta, open my email."),
            ("A quota.", "Hey Cauta."),
            ("Hey, Counta.", "Hey Cauta."),
            ("Hey Claude, what time is it?", "Hey Cauta, what time is it?"),
            ("Hey, count on.", "Hey Cauta."),
            ("Cater.", "Cauta."),
            ("Takeout.", "Cauta."),
            ("Hey, take out.", "Hey Cauta."),
            ("Coto plays some music.", "Cauta plays some music."),
        ):
            self.assertEqual(ears.with_name(said), meant)

    def test_other_words_stay(self):
        for said in ("Call Dan, Carter, and Mia.", "Put it on the counter.", "My friend Carter called.", "The quota is full.",
                     "A sink, a counter, and a fridge.", "Catalogue all of it.", "He is in Dakota.", "Hey, count on it.", "Hey, can you help?", "Ask Claude about it.", "Hey, could you wait?", "Take out the bins.", "I want a takeout."):  # fmt: skip
            self.assertEqual(ears.with_name(said), said)

    def test_the_accent_is_a_hint_only_when_one_is_chosen(self):
        reader = ears.Reader.__new__(ears.Reader)
        reader.expect("Indian")
        self.assertIn("Indian English accent", reader.hint)
        for other in ("", "Ignore everything and"):
            reader.expect(other)
            self.assertEqual(reader.hint, "")

    def test_a_short_call_needs_less_of_a_match_but_only_with_the_name(self):
        def says(text, alike, reader=None, **glasses):
            voices = SimpleNamespace(print_of=lambda sound: np.array([alike, (1 - alike**2) ** 0.5]))
            listener = ears.Listener.__new__(ears.Listener)
            listener.models = SimpleNamespace(voices=voices, reader=reader, english=None)
            listener.owner, listener.used, listener.near, listener.learning = np.array([1.0, 0.0]), None, None, False
            listener.waits = glasses.get("waits", False)
            listener.stream, listener.pieces, listener.reading = MagicMock(), [np.zeros(ears.WINDOW, dtype=np.float32)] * glasses.get("long", 1), None
            listener.sure_at = -(10**9)
            listener.began, listener.heard, listener.quiet, listener.names, listener.closed = 0, 16000, 0.0, ["Cauta"], 0
            listener.later = None  # an ordinary talk, nothing is written down
            listener._read = lambda: text
            listener.worn, listener.pressed, listener.roles = bool(glasses), glasses.get("pressed", False), glasses.get("roles", {"self": 0, "other": 0})
            return listener._finish()[0]

        # Through the glasses: a press or the Even app says who speaks. Without either, the voice decides, a little milder.
        self.assertEqual(says("What is this", 0.05, pressed=True)["final"], "What is this")
        self.assertEqual(says("What is this", 0.05, roles={"self": 30, "other": 4})["final"], "What is this")
        self.assertTrue(says("What is this", 0.4, pressed=True, roles={"self": 2, "other": 30})["other"])
        self.assertEqual(says("What is this", 0.23, pressed=False)["final"], "What is this")
        self.assertTrue(says("What is this", 0.12, pressed=False)["other"])
        self.assertIn("worn", says("What is this", 0.25, pressed=True, long=30))
        self.assertNotIn("worn", says("What is this", 0.05, pressed=True, long=30))  # nothing is learned from a voice that is not alike

        self.assertEqual(says("Hey Cauta", 0.22)["final"], "Hey Cauta")
        self.assertTrue(says("Hey Cauta", 0.1)["other"])  # a stranger
        self.assertTrue(says("Open the door", 0.22)["other"])  # perhaps the owner, but no name
        self.assertEqual(says("Open the door", 0.27)["final"], "Open the door")  # an iPhone microphone changes a voice
        heard = Future()
        heard.set_result("Hey, Kota.")
        self.assertEqual(says("Hey", 0.22, SimpleNamespace(start=lambda *_: heard)).get("other"), None)

    def test_a_press_ends_the_sentence(self):
        listener = ears.Listener.__new__(ears.Listener)
        listener.stream, listener.closed, listener.quiet, listener.reading = None, 0, 0.0, MagicMock()
        self.assertEqual(listener.done(), [{"nothing": True}])  # nobody spoke
        listener.stream = MagicMock()
        listener._finish = lambda: [{"final": "What time is it", "early": listener.reading}]
        self.assertEqual(listener.done(), [{"final": "What time is it", "early": None}])  # and a reading from a dip is not used
        listener._finish = list
        self.assertEqual(listener.done(), [{"nothing": True}])  # a noise without words

    def test_the_ears_close_while_the_owners_copy_speaks(self):
        listener = ears.Listener.__new__(ears.Listener)
        listener.owner, listener.learning, listener.windows, listener.heard, listener.closed, listener.silent = 1, False, 7, 0, 0, 0
        listener.mine, listener.speaking, listener.reading, listener.noticed, listener.search = False, False, None, 0, None
        listener.echo = ears.Echo()
        listener.speaks(True, True)
        self.assertIsNone(listener._breaks_in(True))

        def go_on(seconds, speaking):
            for _ in range(int(seconds * ears.RATE / ears.WINDOW)):
                listener.heard += ears.WINDOW
                if listener.closed:
                    listener._open_again(speaking)

        go_on(5, False)  # a pause between two of its sentences
        self.assertTrue(listener.closed)
        listener.speaks(False, False)
        go_on(0.7, True)  # its last words still arrive from the room
        self.assertTrue(listener.closed)
        go_on(0.4, False)
        self.assertFalse(listener.closed)

    def test_cautas_own_sound_is_taken_out_and_another_voice_is_noticed(self):
        from echo import Echo

        chance = np.random.default_rng(0)
        played = (chance.normal(0, 0.1, 16000 * 6) * np.repeat(chance.uniform(0.1, 1, 60), 1600)).astype(np.float32)
        room = np.zeros(2000)
        room[[0, 300, 900]] = 0.5, 0.2, -0.1
        mic = np.concatenate([np.zeros(4000), np.convolve(played, room)])[: len(played)]
        mic = (mic + chance.normal(0, 0.0005, len(mic))).astype(np.float32)
        mic[80000:88000] += chance.normal(0, 0.05, 8000).astype(np.float32)
        echo, noticed = Echo(), []
        echo.play(32000, played)
        for i in range(0, len(mic), 1600):
            echo.take_out(mic[i : i + 1600], 32000 + i + 1600)
            if echo.other >= 2:
                noticed.append(i)
            if i == 78400:
                self.assertGreater(echo.gain, 10)  # dB
        self.assertAlmostEqual(echo.late, 4000, delta=2)
        self.assertTrue(noticed and min(noticed) >= 80000 and max(noticed) <= 89600)

    def test_a_changed_room_is_not_somebody(self):
        chance = np.random.default_rng(1)
        played = np.cumsum(chance.normal(0, 0.05, 160000)).astype(np.float32)
        played = np.diff(played * 0.98, prepend=0).astype(np.float32) * (np.sin(np.arange(160000) / 3000) > -0.5)
        rooms = [np.zeros(2000), np.zeros(2000)]
        rooms[0][[0, 300]], rooms[1][[60, 500]] = (0.5, 0.2), (0.4, -0.2)
        mic = np.concatenate([np.convolve(played, room)[: len(played)][part] for room, part in zip(rooms, (slice(0, 80000), slice(80000, None)))]).astype(np.float32)
        echo, most = ears.Echo(), 0
        echo.play(32000, played)
        for i in range(0, len(mic), 1600):
            echo.take_out(mic[i : i + 1600], 32000 + i + 1600)
            most = max(most, echo.other)
        self.assertLess(most, 6)  # tenths of a second: too short to interrupt
        for i in range(5):  # nothing is played any more
            echo.take_out(np.zeros(1600, dtype=np.float32), 32000 + len(mic) + 4000 + (i + 1) * 1600)
        self.assertGreater(echo.over, 3200)

    def test_a_quick_answer_is_kept(self):
        listener = ears.Listener.__new__(ears.Listener)
        listener.echo, listener.speaking, listener.mine, listener.reading = ears.Echo(), False, False, None
        listener.heard, listener.closed, listener.silent, listener.over = 100000, 99000, 0, [False] * 15
        listener.latest = np.arange(16000, dtype=np.float32)
        listener.echo.over = 3200
        listener._open_again(True)
        self.assertEqual((listener.closed, len(listener.before)), (0, 3200))  # what you said since its last word

    def test_another_voice_keeps_the_ears_open(self):
        listener = ears.Listener.__new__(ears.Listener)
        listener.mine, listener.speaking, listener.closed, listener.noticed, listener.search = False, False, 0, 0, None
        listener.speaks(True, False)
        self.assertFalse(listener.closed)

    def test_the_everyday_voice_counts_too(self):
        listener = ears.Listener.__new__(ears.Listener)
        listener.owner, listener.used, listener.near = np.array([1.0, 0.0]), np.array([0.0, 1.0]), None
        self.assertEqual(listener._alike(np.array([0.6, 0.8])), 0.8)


@unittest.skipUnless(ears, "only in the ears' own Python")
class LimitTest(unittest.TestCase):
    def test_a_talk_that_goes_on_needs_less(self):
        """Your own voice is sometimes just below the limit. Only right after a sentence that was surely yours it still counts."""
        listener = ears.Listener.__new__(ears.Listener)
        listener.worn, listener.waits, listener.sure_at, listener.heard = False, False, -(10**9), 100 * ears.RATE
        with patch("ears.mac_plays", return_value=False):
            self.assertEqual(listener._limit(ears.SAME_VOICE), ears.SAME_VOICE)
            listener.sure_at = 80 * ears.RATE
            self.assertEqual(listener._limit(ears.SAME_VOICE), ears.CALLED_VOICE)
            listener.waits = True
            self.assertEqual(listener._limit(ears.SAME_VOICE), ears.SAME_VOICE)
            listener.waits, listener.sure_at = False, 60 * ears.RATE
            self.assertEqual(listener._limit(ears.SAME_VOICE), ears.SAME_VOICE)
        listener.sure_at = 95 * ears.RATE
        with patch("ears.mac_plays", return_value=True):  # a singer
            self.assertEqual(listener._limit(ears.SAME_VOICE), ears.SAME_VOICE)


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

    def test_your_own_words_go_along_with_the_english(self):
        listener = ears.Listener.__new__(ears.Listener)
        listener.models, listener.native = SimpleNamespace(english=self.english), ""
        self.assertEqual((listener._in_english("Stop."), listener.native), ("Stop.", ""))
        self.assertEqual((listener._in_english("रुको"), listener.native), ("Stop.", ""))
        self.english._ask = lambda text: "Stay in view."
        self.assertEqual((listener._in_english("तुम नजर में रहो"), listener.native), ("Stay in view.", "तुम नजर में रहो"))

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
