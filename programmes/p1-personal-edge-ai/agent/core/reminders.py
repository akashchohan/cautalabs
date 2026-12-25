"""Reminders and timers. They are kept on disk, so they survive a restart and a power cut.

A due reminder goes to every open page and, as a notification, to the Mac. If neither is there,
it waits and is shown when a page opens.
"""

import asyncio
import re
import sqlite3
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS reminders (
    id     INTEGER PRIMARY KEY,
    text   TEXT NOT NULL,
    due    TEXT NOT NULL,             -- the Pi's own clock, to the second
    repeat TEXT NOT NULL DEFAULT '',  -- '', daily, weekdays or weekly
    state  TEXT NOT NULL DEFAULT 'waiting',  -- waiting, due (nobody has seen it yet) or done
    does   TEXT NOT NULL DEFAULT ''   -- JSON, such as {"bright": 60, "song": "", "loud": 45}: the Mac wakes up then (good_morning in app.py)
)"""
REPEATS = ("", "daily", "weekdays", "weekly")
NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
           "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "sixty": 60, "half an": 0.5}  # fmt: skip
AMOUNT = r"(\d+(?:\.\d+)?|" + "|".join(sorted(NUMBERS, key=len, reverse=True)) + r")[ -]?(second|minute|hour)s?"
TIMER = re.compile(rf"(?:please )?(?:(?:set|start) (?:a |an |the )?(?:timer (?:for |of )?{AMOUNT}|{AMOUNT} timer)|timer {AMOUNT})")
IN = re.compile(rf"(?:please )?remind me (?:in {AMOUNT} (?:to |that |about )?(.+)|(?:to |that |about )(.+) in {AMOUNT})")


class Reminders:
    def __init__(self, db: sqlite3.Connection, announce: Callable[[dict], Awaitable[bool]]):
        self.db, self.announce = db, announce  # announce says whether someone was there
        self.db.execute(SCHEMA)
        if "does" not in [row[1] for row in self.db.execute("PRAGMA table_info(reminders)")]:  # made before 2026-12-25
            self.db.execute("ALTER TABLE reminders ADD COLUMN does TEXT NOT NULL DEFAULT ''")
        self.changed = asyncio.Event()
        self.task: asyncio.Task | None = None

    def add(self, text: str, due: datetime, repeat: str = "", does: str = "") -> int:
        if repeat not in REPEATS:
            raise ValueError("repeat must be daily, weekdays or weekly")
        if due < datetime.now() - timedelta(minutes=1):
            raise ValueError(f"That time has passed. Now it is {datetime.now():%Y-%m-%d %H:%M}")
        with self.db:
            row = self.db.execute(
                "INSERT INTO reminders (text, due, repeat, does) VALUES (?, ?, ?, ?)", (text[:300], _write(due), repeat, does)
            )
        self.changed.set()
        return row.lastrowid

    def coming(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM reminders WHERE state = 'waiting' ORDER BY due LIMIT 50")
        return [dict(row) for row in rows]

    def remove(self, number: int) -> bool:
        with self.db:
            changed = self.db.execute("UPDATE reminders SET state = 'done' WHERE id = ? AND state != 'done'", (number,))
        self.changed.set()
        return changed.rowcount == 1

    def missed(self) -> list[dict]:
        """Due while nobody was there. They count as seen after this."""
        with self.db:
            rows = self.db.execute("SELECT * FROM reminders WHERE state = 'due' ORDER BY due").fetchall()
            self.db.execute("UPDATE reminders SET state = 'done' WHERE state = 'due'")
        return [dict(row) for row in rows]

    async def run(self) -> None:
        """Sleep until the next one is due, or until the list changes."""
        while True:
            self.changed.clear()
            coming = self.coming()
            seconds = (datetime.fromisoformat(coming[0]["due"]) - datetime.now()).total_seconds() if coming else 3600
            if seconds <= 0:
                await self._ring(coming[0])
                continue
            try:
                async with asyncio.timeout(min(seconds, 3600)):  # look again hourly, in case the clock was set
                    await self.changed.wait()
            except TimeoutError:
                pass

    async def _ring(self, reminder: dict) -> None:
        due = datetime.fromisoformat(reminder["due"])
        seen = await self.announce(reminder)
        with self.db:
            if not reminder["repeat"]:
                self.db.execute("UPDATE reminders SET state = ? WHERE id = ?", ("done" if seen else "due", reminder["id"]))
                return
            if not seen:
                self.db.execute(
                    "INSERT INTO reminders (text, due, state) VALUES (?, ?, 'due')", (reminder["text"], reminder["due"])
                )
            while due <= datetime.now() or (reminder["repeat"] == "weekdays" and due.weekday() > 4):
                due += timedelta(days=7 if reminder["repeat"] == "weekly" else 1)
            self.db.execute("UPDATE reminders SET due = ? WHERE id = ?", (_write(due), reminder["id"]))


def _write(due: datetime) -> str:
    return due.replace(tzinfo=None).isoformat(timespec="seconds")


def quick(text: str) -> tuple[str, float] | None:
    """What to say and in how many seconds, for "set a timer for 5 minutes" and "remind me in an hour to …"."""
    tidy = text.strip().rstrip(".!?")
    if found := TIMER.fullmatch(tidy.lower()):
        amount, unit = [part for part in found.groups() if part]
        return f"Your timer for {amount} {unit}{'' if amount in ('1', 'one', 'a', 'an') else 's'} is done", _seconds(amount, unit)
    if found := IN.fullmatch(tidy.lower()):
        words = found[3] or found[4]
        amount, unit = (found[1], found[2]) if found[1] else (found[5], found[6])
        at = tidy.lower().index(words)
        return tidy[at : at + len(words)], _seconds(amount, unit)
    return None


def _seconds(amount: str, unit: str) -> float:
    number = NUMBERS[amount] if amount in NUMBERS else float(amount)
    return number * {"second": 1, "minute": 60, "hour": 3600}[unit]
