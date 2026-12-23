import unittest

from core.way import far, points


class WayTest(unittest.TestCase):
    def test_the_line_of_a_way(self):
        line = points("_izlhA~rlgdF_{geC~ywl@_kwzCn`{nI")  # the example from the format's description, in six digits
        self.assertEqual(line, [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])

    def test_metres(self):
        self.assertAlmostEqual(far((51.5, -0.12), (51.501, -0.12)), 111, delta=1)
        self.assertAlmostEqual(far((51.5, -0.12), (51.5, -0.121)), 69, delta=1)
