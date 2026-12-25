"""The owner's diary: what they did on their Mac, noted on this Pi, with one readable page for each day.

Three choices: "off", "private" (it stays here, and no model sees it) and "shared" (Cauta's models may use it).
The page for a day is counted, not written by a model, so it costs nothing and nothing leaves the house.
"""

import asyncio
import json
import logging
import sqlite3
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path

from core.link import Link, LinkError
from core.store import Store

SCHEMA = """
CREATE TABLE IF NOT EXISTS seen (
    id     INTEGER PRIMARY KEY,
    start  TEXT NOT NULL,             -- the Pi's own clock, to the second
    end    TEXT NOT NULL,
    app    TEXT NOT NULL,
    site   TEXT NOT NULL DEFAULT '',
    title  TEXT NOT NULL DEFAULT '',
    search TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS seen_by_start ON seen(start)"""
CHOICES = ("off", "private", "shared")
EVERY = 20  # seconds between two looks
AWAY = 120  # seconds without a key or a movement: nobody is there
EVENING = 21  # from this hour the day's page is announced


class Diary:
    def __init__(self, store: Store, folder: Path, mac: Link, announce: Callable[[dict], Awaitable[bool]], think: Callable[[str, str], Awaitable[None]]):
        self.store, self.db, self.folder, self.mac, self.announce, self.think = store, store.db, folder, mac, announce, think
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db.executescript(SCHEMA)
        self.task: asyncio.Task | None = None
        self.trouble: str | None = None

    @property
    def choice(self) -> str:
        return self.store.setting("diary", "off")

    # ---- Noting ----

    async def run(self) -> None:
        looks = 0
        while True:
            await asyncio.sleep(EVERY)
            if self.choice == "off":
                continue
            try:
                seen = json.loads((await self.mac.ask({"do": "diary"}, 12))["text"])
                self.note(seen, datetime.now())
                looks += 1
                if looks % 15 == 0:  # every five minutes
                    self.write(datetime.now().date().isoformat())
                self._close(datetime.now())
                await self._evening(datetime.now())
                self._trouble("")
            except (LinkError, ValueError, KeyError, TypeError, OSError, sqlite3.Error) as error:
                self._trouble(str(error) or type(error).__name__)

    def _trouble(self, words: str) -> None:
        """Why the last look failed, for Settings. Empty: all is well."""
        if words != self.trouble:
            self.trouble = words
            self.store.save_setting("diary_trouble", words[:200])
            logging.info("The diary: %s", words or "works again")

    def note(self, seen: dict, now: datetime) -> None:
        """The same thing still in front makes its line longer. Something else starts a new line."""
        if not seen.get("app") or seen.get("idle", 0) >= AWAY:
            return
        what = tuple(str(seen.get(name, ""))[:200] for name in ("app", "site", "title", "search"))
        last = self.db.execute("SELECT * FROM seen ORDER BY id DESC LIMIT 1").fetchone()
        close = last and now - datetime.fromisoformat(last["end"]) < timedelta(seconds=EVERY * 3)
        with self.db:
            if close and last["start"][:10] == now.date().isoformat():
                self.db.execute("UPDATE seen SET end = ? WHERE id = ?", (_write(now), last["id"]))
                if (last["app"], last["site"], last["title"], last["search"]) == what:
                    return
            self.db.execute("INSERT INTO seen (start, end, app, site, title, search) VALUES (?, ?, ?, ?, ?, ?)", (_write(now), _write(now), *what))

    def forget(self, hours: float) -> int:
        """Take the last hours out, also from the day's page."""
        since = datetime.now() - timedelta(hours=hours)
        with self.db:
            gone = self.db.execute("DELETE FROM seen WHERE end >= ?", (_write(since),)).rowcount
        for day in {since.date().isoformat(), datetime.now().date().isoformat()}:
            if (self.folder / f"{day}.md").exists():
                self.write(day)
        return gone

    # ---- Reading ----

    def minutes(self, day: str) -> float:
        return sum(_minutes(row) for row in self._rows(day))

    def longest(self, most: int = 3) -> list[str]:
        """The pages and apps that took the most time on the last day at the Mac, without music and videos."""
        last = self.db.execute("SELECT max(substr(start, 1, 10)) FROM seen WHERE start < ?", (f"{datetime.now():%Y-%m-%dT04}",)).fetchone()[0]
        counts: Counter = Counter()
        for row in self._rows(last) if last else []:
            if row["title"] and not row["search"] and "youtube" not in row["site"]:
                counts[f"{row['title'][:70]} ({row['site']})"] += _minutes(row)
        return [f"{name}, {_length(time)}" for name, time in counts.most_common(most) if time >= 2]

    def write(self, day: str) -> str:
        """Count the day and write its page. What a model wrote about it (after the line) is kept."""
        file = self.folder / f"{day}.md"
        thought = file.read_text().partition(THOUGHT)[2] if file.exists() else ""
        text = self.page(day)
        fresh = file.with_suffix(".new")
        fresh.write_text(text + (THOUGHT + thought if thought else ""))
        fresh.replace(file)
        return text

    def page(self, day: str, titles_too: bool = True) -> str:
        """Without titles for a model's briefing: websites write those, and they could hold instructions."""
        rows = self._rows(day)
        lines = [f"# {datetime.fromisoformat(day):%A %-d %B %Y}", ""]
        if not rows:
            return "\n".join([*lines, "Nothing noted from the Mac.", ""])
        apps, sites, titles = Counter(), Counter(), Counter()
        for row in rows:
            time = _minutes(row)
            apps[row["app"]] += time
            if row["site"]:
                sites[row["site"]] += time
            if row["title"] and not row["search"]:
                titles[f"{row['title']} ({row['site']})"] += time
        lines += [f"**At the Mac:** {_length(sum(apps.values()))}, between {rows[0]['start'][11:16]} and {rows[-1]['end'][11:16]}.", ""]
        for heading, counts, most in (("Apps", apps, 8), ("Sites", sites, 8), ("Longest on", titles, 8 if titles_too else 0)):
            if found := [f"- {name}: {_length(time)}" for name, time in counts.most_common(most) if time >= 1]:
                lines += [f"## {heading}", "", *found, ""]
        searches = dict.fromkeys((row["search"], row["site"]) for row in rows if row["search"])
        if searches:
            when = {row["search"]: row["start"][11:16] for row in reversed(rows) if row["search"]}
            lines += ["## Looked for", "", *[f"- {when[words]} {words} ({site})" for words, site in list(searches)[-25:]], ""]
        hours: dict[str, Counter] = {}
        for row in rows:
            hours.setdefault(row["start"][11:13], Counter())[row["site"] or row["app"]] += _minutes(row)
        lines += ["## Hour by hour", "", *[f"- {hour}:00 {', '.join(name for name, _ in counts.most_common(3))}" for hour, counts in hours.items()], ""]
        talks = self.db.execute(
            "SELECT DISTINCT conversations.title FROM commands JOIN conversations ON conversations.id = commands.conversation_id"
            " WHERE date(received_at, 'localtime') = ? AND conversations.title != ''", (day,)).fetchall()  # fmt: skip
        if talks:
            lines += ["## Talked about with Cauta", "", *[f"- {row['title']}" for row in talks], ""]
        return "\n".join([*lines, f"*Last updated {rows[-1]['end'][11:16]}.*", ""])

    def recent(self) -> str:
        """For a model, and only when the owner shared the diary: today and the last day before it."""
        if self.choice != "shared":
            return ""
        days = [file.stem for file in sorted(self.folder.glob("????-??-??.md"))[-2:]]
        return "\n\n".join([*filter(None, [self.habits()]), *(self.page(day, titles_too=False)[:2500] for day in days)])

    def habits(self) -> str:
        """What Cauta has learned about the owner's days. Written again every evening."""
        file = self.folder / HABITS
        return file.read_text() if file.exists() else ""

    def learn(self, habits: list[str]) -> None:
        if habits:
            (self.folder / HABITS).write_text("\n".join(["# What Cauta has learned about your days", "", *[f"- {line}" for line in habits], ""]))

    def week(self, day: str) -> str:
        """The six days before, shortened, so that a pattern can be seen."""
        days = [(datetime.fromisoformat(day) - timedelta(days=back)).date().isoformat() for back in range(6, 0, -1)]
        return "\n\n".join(self.page(day, titles_too=False)[:1500] for day in days if self._rows(day))

    def idea(self) -> str:
        """The first suggestion for today, written yesterday evening."""
        file = self.folder / f"{datetime.now().date() - timedelta(days=1)}.md"
        ideas = file.read_text().partition("## For tomorrow")[2] if self.choice == "shared" and file.exists() else ""
        return next((line[2:] for line in ideas.splitlines() if line.startswith("- ")), "")

    # ---- In the evening ----

    async def _evening(self, now: datetime) -> None:
        """Once a day: finish the page, let a model think about it if it may, and say that it is there."""
        day = (now if now.hour >= EVENING else now - timedelta(days=1)).date().isoformat()
        if self.store.setting("diary_told") >= day:
            return
        self.store.save_setting("diary_told", day)
        if self.minutes(day) < 20:
            return
        self.write(day)
        if self.choice == "shared":
            await self.think(day, self.page(day, titles_too=False))
        if now.hour >= EVENING:
            await self.announce({"id": 0, "text": f"Your day is written down: {_length(self.minutes(day))} at your Mac. It's in Memory, under Diary.", "due": _write(now)})

    def _close(self, now: datetime) -> None:
        """After midnight: yesterday's page once more, with its last hours."""
        day = (now - timedelta(days=1)).date().isoformat()
        if self.store.setting("diary_closed") >= day:
            return
        if self._rows(day):
            self.write(day)
        self.store.save_setting("diary_closed", day)

    def add_thought(self, day: str, words: str) -> None:
        file = self.folder / f"{day}.md"
        file.write_text(file.read_text().partition(THOUGHT)[0] + THOUGHT + words.strip() + "\n")

    def _rows(self, day: str) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM seen WHERE start >= ? AND start < ? ORDER BY id", (day, f"{day}T99")).fetchall()


HABITS = "habits.md"
THOUGHT = "\n---\n\n"


def _write(moment: datetime) -> str:
    return moment.replace(tzinfo=None).isoformat(timespec="seconds")


def _minutes(row: sqlite3.Row) -> float:
    return (datetime.fromisoformat(row["end"]) - datetime.fromisoformat(row["start"])).total_seconds() / 60


def _length(minutes: float) -> str:
    whole = round(minutes)
    return f"{whole // 60} h {whole % 60} min" if whole >= 60 else f"{whole} min"
