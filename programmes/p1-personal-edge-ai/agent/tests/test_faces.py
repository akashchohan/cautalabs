"""Faces: names stay at home, strangers stay strangers. The two models are played by stand-ins."""

import stat
import tempfile
import unittest
from pathlib import Path

import numpy

from core.faces import FaceProblem, Faces, in_words


def face(x, angle, w=0.3):
    return {"x": x, "y": 0.2, "w": w, "h": 0.4, "print": numpy.array([numpy.cos(angle), numpy.sin(angle)])}


class FacesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.faces = Faces(Path(folder.name) / "faces", Path(folder.name) / "models")
        self.there = []
        self.faces._prints = lambda picture: [dict(one) for one in self.there]

    def test_knows_who_was_added_and_nobody_else(self):
        self.there = [face(0.1, 0)]
        self.assertEqual(self.faces.add("  Mina ", b""), "Mina")
        self.there = [face(0.6, 0.3), face(0.1, 1.5)]
        found = self.faces.who(b"")
        self.assertEqual([one["name"] for one in found], ["Mina", ""])
        self.assertNotIn("print", found[0])
        self.assertIn("Mina, and 1 you do not know", in_words(found))
        self.assertEqual(in_words([found[1]]), "")

    def test_one_name_is_given_only_once(self):
        self.there = [face(0.1, 0)]
        self.faces.add("Mina", b"")
        self.there = [face(0.1, 0.1), face(0.6, 0.2)]
        self.assertEqual([one["name"] for one in self.faces.who(b"")], ["Mina", ""])

    def test_refuses_unclear_pictures(self):
        for there in ([], [face(0.1, 0), face(0.5, 1)], [face(0.1, 0, w=0.05)]):
            self.there = there
            with self.assertRaises(FaceProblem):
                self.faces.add("Mina", b"")
        self.there = [face(0.1, 0)]
        with self.assertRaises(FaceProblem):
            self.faces.add("  ", b"")
        self.assertEqual(self.faces.names(), [])

    def test_keeps_the_newest_prints_privately_and_forgets(self):
        self.there = [face(0.1, 0)]
        for _ in range(9):
            self.faces.add("../Mina", b"")
        file = next(self.faces.folder.iterdir())
        self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
        self.assertEqual(len(self.faces.known()["../Mina"]), 6)
        self.assertTrue(self.faces.forget("../mina"))
        self.assertFalse(self.faces.forget("../mina"))
        self.assertEqual(self.faces.names(), [])


if __name__ == "__main__":
    unittest.main()
