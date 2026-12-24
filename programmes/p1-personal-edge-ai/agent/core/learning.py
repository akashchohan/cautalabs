"""What you are learning. The questions at the end of a lesson are kept as cards and come back at the right moment.

Testing yourself, with growing pauses in between, keeps more than reading again. It costs no tokens: a lesson brings its
questions along (the drawing "quiz", see SHOWING in core/backends), and everything here is counting days.
"""

import json
import re
import sqlite3
from datetime import datetime, timedelta

PAUSES = (1, 3, 7, 16, 35, 90)  # days until a card comes back, after each time you knew it
KNOWN = 3  # known so many times in a row: it counts as learned
QUIZ = re.compile(r"```(?:chart|quiz)[ \t]*\n(\{.*?\})\s*```", re.DOTALL)
SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
    id       INTEGER PRIMARY KEY,
    question TEXT NOT NULL UNIQUE,
    answer   TEXT NOT NULL,
    topic    TEXT NOT NULL,
    due      TEXT NOT NULL,               -- local time
    step     INTEGER NOT NULL DEFAULT 0,  -- how often in a row you knew it
    seen     INTEGER NOT NULL DEFAULT 0
)"""


class Learning:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.execute(SCHEMA)

    def keep(self, answer: str, asked: str, now: datetime | None = None) -> int:
        """Take the questions out of an answer. The first repeat is tomorrow. Returns how many are new."""
        due, new = _day(now, PAUSES[0]), 0
        for block in QUIZ.findall(answer):
            try:
                quiz = json.loads(block)
                if quiz.get("kind") != "quiz":
                    continue
                topic = " ".join(str(quiz.get("title") or asked).split())[:80]
                cards = [(str(item["name"]).strip()[:300], str(item["text"]).strip()[:800]) for item in quiz["items"][:8]]
            except (ValueError, KeyError, TypeError, AttributeError):
                continue  # a drawing that is not whole
            with self.db:
                for question, reply in cards:
                    if question and reply:
                        new += self.db.execute(
                            "INSERT OR IGNORE INTO cards (question, answer, topic, due) VALUES (?, ?, ?, ?)", (question, reply, topic, due)
                        ).rowcount
        return new

    def now(self, now: datetime | None = None) -> dict:
        """The cards to look at now, and how far you are with each subject."""
        time = f"{now or datetime.now():%Y-%m-%dT%H:%M}"
        cards = [dict(row) for row in self.db.execute("SELECT * FROM cards ORDER BY due, id")]
        topics: dict[str, dict] = {}
        for card in cards:
            topic = topics.setdefault(card["topic"], {"name": card["topic"], "cards": 0, "known": 0, "newest": 0})
            topic["cards"] += 1
            topic["known"] += card["step"] >= KNOWN
            topic["newest"] = max(topic["newest"], card["id"])
        return {
            "due": [{name: card[name] for name in ("id", "question", "answer", "topic")} for card in cards if card["due"] <= time][:30],
            "next": next((card["due"] for card in cards if card["due"] > time), None),
            "topics": sorted(topics.values(), key=lambda topic: -topic["newest"])[:40],
        }

    def answered(self, number: int, knew: bool, now: datetime | None = None) -> bool:
        row = self.db.execute("SELECT step FROM cards WHERE id = ?", (number,)).fetchone()
        if row is None:
            return False
        step = row["step"] + 1 if knew else 0
        with self.db:
            self.db.execute("UPDATE cards SET step = ?, seen = seen + 1, due = ? WHERE id = ?", (step, _day(now, PAUSES[min(step, len(PAUSES)) - 1] if knew else 1), number))
        return True

    def forget(self, topic: str) -> int:
        with self.db:
            return self.db.execute("DELETE FROM cards WHERE topic = ?", (topic,)).rowcount


def _day(now: datetime | None, days: int) -> str:
    """Early in the morning of that day, so everything for a day is there at breakfast."""
    return f"{(now or datetime.now()) - timedelta(hours=4) + timedelta(days=days):%Y-%m-%d}T04:00"
