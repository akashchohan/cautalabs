import json
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from core.devices import glasses_battery, in_words


class DevicesTest(unittest.TestCase):
    def test_how_long_the_glasses_last(self):
        file, end = Path(tempfile.mkdtemp()) / "battery.log", datetime(2026, 12, 23, 15, 0)

        def keep(*rows):
            file.write_text("not a note\n" + "".join(f"{end - timedelta(hours=ago):%Y-%m-%d %H:%M:%S} {json.dumps({'battery': percent, 'charging': charging})}\n" for ago, percent, charging in rows))
            return glasses_battery(file, end.timestamp())

        self.assertIsNone(glasses_battery(file))
        now = keep((9, 30, False), (8, 100, True), (4, 90, False), (2, 70, False), (0, 50, False))  # 40% in 4 hours: 5 more
        self.assertEqual((now["percent"], round((now["until"] - end.timestamp()) / 3600, 1), now["old"]), (50, 5.0, False))
        self.assertEqual(in_words([{"name": "Glasses", **now}], end.timestamp()), "Glasses: 50%, lasts until about 20:00")
        self.assertNotIn("until", keep((0.3, 60, False), (0, 55, False)))  # too short to say
        self.assertNotIn("until", keep((2, 60, False), (0, 70, True)))
        self.assertTrue(keep((5, 60, False))["old"])
        self.assertIsNone(keep((30, 60, False)))
        self.assertEqual(in_words([{"name": "Mac", "about": "not connected"}], time.time()), "Mac: not connected")
