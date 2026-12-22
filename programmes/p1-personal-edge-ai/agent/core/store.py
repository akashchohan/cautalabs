"""The store: every command is written down before anything acts on it."""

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
    " COALESCE(usage.model, results.node) AS who FROM commands"
    " JOIN results ON results.command_id = commands.id"
    " LEFT JOIN usage ON usage.command_id = commands.id"
)


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode = WAL")
        # FULL: a save only counts once it is on the disk, so it survives a power cut.
        self.db.execute("PRAGMA synchronous = FULL")
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        with self.db:  # add anything that is not in the word index yet
            self.db.execute(
                "INSERT INTO words (rowid, question, answer) SELECT commands.id, commands.text, results.text"
                " FROM results JOIN commands ON commands.id = results.command_id"
                " WHERE commands.id NOT IN (SELECT rowid FROM words)"
            )

    def add_command(self, text: str) -> int:
        received_at = datetime.now(UTC).isoformat(timespec="milliseconds")
        with self.db:  # commits at the end, or undoes everything if something fails
            # The ? marks keep the text as data. It can never become part of the SQL.
            row = self.db.execute(
                "INSERT INTO commands (text, received_at) VALUES (?, ?)", (text, received_at)
            )
        return row.lastrowid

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

    def turns_after(self, command_id: int, limit: int = 6) -> list[tuple[str, str]]:
        """The latest questions a model answered after this one, oldest first."""
        rows = self.db.execute(
            "SELECT commands.text, results.text FROM usage"
            " JOIN commands ON commands.id = usage.command_id"
            " JOIN results ON results.command_id = usage.command_id"
            " WHERE commands.id > ? ORDER BY commands.id DESC LIMIT ?",
            (command_id, limit),
        )
        return [tuple(row) for row in rows][::-1]

    def next_turns(self, command_id: int, limit: int) -> list[tuple[int, str, str]]:
        """The first questions a model answered after this one, with their numbers."""
        return self.db.execute(
            "SELECT commands.id, commands.text, results.text FROM usage"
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

    def days(self) -> list[str]:
        rows = self.db.execute("SELECT DISTINCT date(received_at, 'localtime') FROM commands")
        return [row[0] for row in rows]

    def turns_on(self, day: str) -> list[dict]:
        rows = self.db.execute(
            f"{TURN} WHERE date(received_at, 'localtime') = ? ORDER BY commands.id", (day,)
        )
        return [dict(row) for row in rows]

    def recent(self, limit: int = 50) -> list[dict]:
        """The newest commands first, each with its steps in the order they happened."""
        commands = self.db.execute("SELECT * FROM commands ORDER BY id DESC LIMIT ?", (limit,))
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
