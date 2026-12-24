"""The store: every command is written down before anything acts on it."""

import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS commands (
    id          INTEGER PRIMARY KEY,
    text        TEXT NOT NULL,
    received_at TEXT NOT NULL  -- clock time in UTC, for people to read
);
-- One conversation has its own thread with each model. state holds the models' session numbers and
-- what each of them has already been told.
CREATE TABLE IF NOT EXISTS conversations (
    id         INTEGER PRIMARY KEY,
    title      TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    touched_at TEXT NOT NULL,
    hidden     INTEGER NOT NULL DEFAULT 0,
    state      TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS steps (
    id         INTEGER PRIMARY KEY,
    command_id INTEGER NOT NULL REFERENCES commands(id),
    node       TEXT NOT NULL,  -- who did the work: pi, mac or claude
    name       TEXT NOT NULL,
    ms         REAL NOT NULL   -- how long it took, by that machine's stopwatch
);
CREATE TABLE IF NOT EXISTS results (
    command_id INTEGER PRIMARY KEY REFERENCES commands(id),
    node       TEXT NOT NULL,  -- pi, mac, camera, claude, gemini or none
    reason     TEXT NOT NULL,  -- why it went there
    text       TEXT NOT NULL   -- what came back
);
CREATE TABLE IF NOT EXISTS usage (
    command_id INTEGER PRIMARY KEY REFERENCES commands(id),
    backend    TEXT NOT NULL,  -- claude, gemini, later a local model
    model      TEXT NOT NULL,
    tokens_in  INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    name  TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS steps_by_command ON steps(command_id);
-- A word index over everything said, so old conversations can be found again.
CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(question, answer, tokenize = 'porter unicode61');
"""


TURN = (
    "SELECT commands.text, received_at, results.text AS answer,"
    " COALESCE(usage.model, results.node) AS who, conversation_id FROM commands"
    " JOIN results ON results.command_id = commands.id"
    " LEFT JOIN usage ON usage.command_id = commands.id"
)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.file = path
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode = WAL")
        # FULL: a save only counts once it is on the disk, so it survives a power cut.
        self.db.execute("PRAGMA synchronous = FULL")
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        self._add_conversations()
        with self.db:  # add anything that is not in the word index yet
            self.db.execute(
                "INSERT INTO words (rowid, question, answer) SELECT commands.id, commands.text, results.text"
                " FROM results JOIN commands ON commands.id = results.command_id"
                " WHERE commands.id NOT IN (SELECT rowid FROM words)"
            )

    def add_command(self, text: str) -> int:
        received_at = _now()
        conversation = self.conversation()
        with self.db:  # commits at the end, or undoes everything if something fails
            # The ? marks keep the text as data. It can never become part of the SQL.
            row = self.db.execute(
                "INSERT INTO commands (text, received_at, conversation_id) VALUES (?, ?, ?)",
                (text, received_at, conversation),
            )
            self.db.execute("UPDATE conversations SET touched_at = ? WHERE id = ?", (received_at, conversation))
        return row.lastrowid

    def newest(self) -> int:
        """The number of the last message in this conversation, 0 if there is none."""
        row = self.db.execute("SELECT MAX(id) FROM commands WHERE conversation_id = ?", (self.conversation(),)).fetchone()
        return row[0] or 0

    def forget(self, command_id: int) -> None:
        """Take back something that was not meant for Cauta: its words and everything noted about it."""
        with self.db:
            for table, column in (("steps", "command_id"), ("results", "command_id"), ("usage", "command_id"), ("words", "rowid"), ("commands", "id")):
                self.db.execute(f"DELETE FROM {table} WHERE {column} = ?", (command_id,))

    def add_step(self, command_id: int, node: str, name: str, ms: float) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO steps (command_id, node, name, ms) VALUES (?, ?, ?, ?)",
                (command_id, node, name, ms),
            )

    def add_result(self, command_id: int, node: str, reason: str, text: str) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO results (command_id, node, reason, text) VALUES (?, ?, ?, ?)",
                (command_id, node, reason, text),
            )
            self.db.execute(
                "INSERT INTO words (rowid, question, answer) SELECT id, text, ? FROM commands WHERE id = ?",
                (text, command_id),
            )

    def add_usage(
        self, command_id: int, backend: str, model: str, tokens_in: int, tokens_out: int
    ) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO usage (command_id, backend, model, tokens_in, tokens_out)"
                " VALUES (?, ?, ?, ?, ?)",
                (command_id, backend, model, tokens_in, tokens_out),
            )

    def setting(self, name: str, default: str = "") -> str:
        row = self.db.execute("SELECT value FROM settings WHERE name = ?", (name,)).fetchone()
        return row["value"] if row else default

    def save_setting(self, name: str, value: str) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (name, value))

    def last_id(self) -> int:
        return self.db.execute("SELECT COALESCE(MAX(id), 0) FROM commands").fetchone()[0]

    def used_today(self) -> list[dict]:
        """Questions and tokens per backend since midnight, by this machine's clock."""
        rows = self.db.execute(
            "SELECT backend, COUNT(*) AS questions, SUM(tokens_in) AS tokens_in,"
            " SUM(tokens_out) AS tokens_out"
            " FROM usage JOIN commands ON commands.id = usage.command_id"
            " WHERE date(received_at, 'localtime') = date('now', 'localtime')"
            " GROUP BY backend ORDER BY questions DESC"
        )
        return [dict(row) for row in rows]

    def turns_after(self, command_id: int, limit: int = 6, conversation: int = 0) -> list[tuple[str, str]]:
        """The latest questions a model answered after this one, oldest first."""
        rows = self.db.execute(
            "SELECT commands.text, results.text FROM usage"
            " JOIN commands ON commands.id = usage.command_id"
            " JOIN results ON results.command_id = usage.command_id"
            " WHERE commands.id > ? AND conversation_id = ? ORDER BY commands.id DESC LIMIT ?",
            (command_id, conversation or self.conversation(), limit),
        )
        return [tuple(row) for row in rows][::-1]

    def next_turns(self, command_id: int, limit: int) -> list[tuple[int, str, str, int]]:
        """The first questions a model answered after this one: number, question, answer, conversation."""
        return self.db.execute(
            "SELECT commands.id, commands.text, results.text, conversation_id FROM usage"
            " JOIN commands ON commands.id = usage.command_id"
            " JOIN results ON results.command_id = usage.command_id"
            " WHERE commands.id > ? ORDER BY commands.id LIMIT ?",
            (command_id, limit),
        ).fetchall()

    def search(self, words: str, limit: int = 8) -> list[dict]:
        """The past turns that fit these words best."""
        wanted = " OR ".join(f'"{word}"' for word in re.findall(r"\w+", words)[:12])
        if not wanted:
            return []
        rows = self.db.execute(
            f"{TURN} JOIN words ON words.rowid = commands.id WHERE words MATCH ? ORDER BY bm25(words) LIMIT ?",
            (wanted, limit),
        )
        return [dict(row) for row in rows]

    # ---- Conversations ----

    def conversation(self) -> int:
        """The open one."""
        return int(self.setting("conversation", "0")) or self.start_conversation()

    def start_conversation(self) -> int:
        with self.db:
            row = self.db.execute("INSERT INTO conversations (started_at, touched_at) VALUES (?, ?)", (_now(), _now()))
        self.save_setting("conversation", str(row.lastrowid))
        return row.lastrowid

    def conversations(self, words: str = "") -> list[dict]:
        """Newest first. With words, only those where they were said."""
        rows = self.db.execute(
            "SELECT conversations.id, title, touched_at, state, count(commands.id) AS turns, min(commands.id) AS first"
            " FROM conversations JOIN commands ON conversation_id = conversations.id"
            " WHERE NOT hidden GROUP BY conversations.id ORDER BY touched_at DESC LIMIT 200"
        ).fetchall()
        if words:
            fitting = {row["conversation_id"] for row in self.search(words, 60)}
            rows = [row for row in rows if row["id"] in fitting or words.lower() in row["title"].lower()]
        found = []
        for row in rows:
            title = row["title"] or self.db.execute("SELECT text FROM commands WHERE id = ?", (row["first"],)).fetchone()[0]
            found.append({"id": row["id"], "title": title.removeprefix("(From my own computer) ")[:80], "touched_at": row["touched_at"], "turns": row["turns"], "summary": json.loads(row["state"]).get("summary", "")})
        return found

    def is_conversation(self, number: int) -> bool:
        return bool(self.db.execute("SELECT 1 FROM conversations WHERE id = ? AND NOT hidden", (number,)).fetchone())

    def change_conversation(self, number: int, **values) -> None:
        """title or hidden."""
        for name in values:
            assert name in ("title", "hidden")
        with self.db:
            for name, value in values.items():
                self.db.execute(f"UPDATE conversations SET {name} = ? WHERE id = ?", (value, number))

    def fact(self, name: str, default: str = "", conversation: int = 0) -> str:
        """Something kept for one conversation, such as Claude's session number."""
        return self._facts(conversation or self.conversation()).get(name, default)

    def save_fact(self, name: str, value: str, conversation: int = 0) -> None:
        number = conversation or self.conversation()
        facts = {**self._facts(number), name: value}
        with self.db:
            self.db.execute("UPDATE conversations SET state = ? WHERE id = ?", (json.dumps(facts), number))

    def _facts(self, number: int) -> dict:
        row = self.db.execute("SELECT state FROM conversations WHERE id = ?", (number,)).fetchone()
        return json.loads(row["state"]) if row else {}

    def _add_conversations(self) -> None:
        """Older databases had one thread, cut by "New conversation". Turn that into conversations."""
        if "conversation_id" in [row["name"] for row in self.db.execute("PRAGMA table_info(commands)")]:
            with self.db:  # written while an older version of Cauta was running
                self.db.execute(
                    "UPDATE commands SET conversation_id = ? WHERE conversation_id IS NULL", (self.conversation(),)
                )
            return
        with self.db:
            self.db.execute("ALTER TABLE commands ADD COLUMN conversation_id INTEGER REFERENCES conversations(id)")
            self.db.execute("CREATE INDEX commands_by_conversation ON commands(conversation_id)")
        cut = int(self.setting("conversation_after", "0"))
        for title, first, last in (("Earlier messages", 0, cut), ("", cut, 1 << 60)):
            if self.db.execute("SELECT 1 FROM commands WHERE id > ? AND id <= ?", (first, last)).fetchone():
                number = self.start_conversation()
                self.change_conversation(number, title=title)
                with self.db:
                    self.db.execute(
                        "UPDATE commands SET conversation_id = ? WHERE id > ? AND id <= ?", (number, first, last)
                    )
                    self.db.execute(
                        "UPDATE conversations SET (started_at, touched_at) ="
                        " (SELECT min(received_at), max(received_at) FROM commands WHERE conversation_id = ?) WHERE id = ?",
                        (number, number),
                    )
        for who, name in (("claude", "session"), ("gemini", "gemini_session")):
            self.save_fact(f"{who}_session", self.setting(name))
            self.save_fact(f"{who}_knows_until", self.setting(f"{who}_knows_until", "0"))

    def days(self) -> list[str]:
        rows = self.db.execute("SELECT DISTINCT date(received_at, 'localtime') FROM commands")
        return [row[0] for row in rows]

    def turns_on(self, day: str) -> list[dict]:
        rows = self.db.execute(
            f"{TURN} WHERE date(received_at, 'localtime') = ? ORDER BY commands.id", (day,)
        )
        return [dict(row) for row in rows]

    def recent(self, limit: int = 50) -> list[dict]:
        """The open conversation, newest first, each with its steps in the order they happened."""
        commands = self.db.execute(
            "SELECT * FROM commands WHERE conversation_id = ? ORDER BY id DESC LIMIT ?", (self.conversation(), limit)
        )
        return [self._with_steps(row) for row in commands.fetchall()]

    def get(self, command_id: int) -> dict:
        row = self.db.execute("SELECT * FROM commands WHERE id = ?", (command_id,)).fetchone()
        return self._with_steps(row)

    def _with_steps(self, command: sqlite3.Row) -> dict:
        steps = self.db.execute(
            "SELECT node, name, ms FROM steps WHERE command_id = ? ORDER BY id", (command["id"],)
        )
        result = self.db.execute(
            "SELECT node, reason, text FROM results WHERE command_id = ?", (command["id"],)
        ).fetchone()
        usage = self.db.execute(
            "SELECT backend, model, tokens_in, tokens_out FROM usage WHERE command_id = ?",
            (command["id"],),
        ).fetchone()
        return {
            **command,
            "steps": [dict(step) for step in steps],
            "result": dict(result) if result else None,
            "usage": dict(usage) if usage else None,
        }

    def close(self) -> None:
        self.db.close()
