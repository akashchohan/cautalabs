"""The voice test: what counts, what it learns and what it never learns."""

import json
import tempfile
import unittest
from pathlib import Path

from core.recordings import Recordings
from core.voicetest import SENTENCES, VoiceTest, right


class VoiceTestTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.test = VoiceTest(self.folder, "the Ear")

    def say(self, where, words, heard, **more):
        self.test.ask(where, words)
        return self.test.heard({"heard": heard, "alike": 0.4, "voice": [1.0, 0.0], **more}, b"\0\0" * 1600)

    def test_words(self):
        self.assertEqual(right("Play something calm.", "play something, CALM"), 1)
        self.assertEqual(right("one two three four", "one two tree four"), 0.75)
        self.assertEqual(right("one two", ""), 0)
        self.assertEqual(right("one", "a b c d e"), 0)

    def test_a_whole_test(self):
        self.assertTrue(self.say("near", "Hey Cauta", "Hey Cauta.")["woke"])
        self.assertFalse(self.say("near", "Hey Cauta", "Hey Cauta.", stranger=True)["woke"])  # refused, because of the voice
        self.say("far", "Hey Cauta", "Hey Kotter.")
        self.say("far", "Hey Cauta", "Okay.")
        self.say("far", "Hey Cauta", "I told him about the car yesterday.")
        self.test.ask("far", "Hey Cauta")  # nothing came
        self.say("sentence", SENTENCES[5], SENTENCES[5])
        self.say("sentence", SENTENCES[0], "something else entirely")
        self.assertIsNone(self.test.heard({"heard": "nobody asked"}, b""))
        facts = self.test.report()
        self.assertEqual((facts["calls"], facts["woke"], facts["near"], facts["far"], facts["words"], facts["strangers"]), (6, 1, [1, 2], [0, 4], 50, 1))
        self.assertEqual(facts["learned"], ["hey kotter"])  # not "okay", and not a whole sentence
        self.assertEqual(len(self.test.voices), 1)  # only from a sentence that was really read
        saved = json.loads((self.test.folder / "result.json").read_text())
        self.assertEqual(len(saved["tries"]), 8)
        self.assertEqual(len(list(self.test.folder.glob("*.wav"))), 7)
        self.assertTrue(all(file.stat().st_mode & 0o077 == 0 for file in self.test.folder.iterdir()))

    def test_what_was_learned_is_kept_and_can_be_forgotten(self):
        recordings = Recordings(self.folder / "r")
        self.assertEqual(recordings.called(), [])
        recordings.learn_called(["hey kotter"])
        recordings.learn_called(["kotter", "hey kotter"])
        self.assertEqual(recordings.called(), ["kotter", "hey kotter"])
        recordings.learn_ear([[1.0, 0.0], [0.0, 1.0]])
        self.assertAlmostEqual(recordings.ear()[0], 0.7071, places=3)
        recordings.forget()
        self.assertEqual((recordings.called(), recordings.ear()), ([], None))


if __name__ == "__main__":
    unittest.main()
