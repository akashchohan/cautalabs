"""The store: every command is written down before anything acts on it."""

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
    node       TEXT NOT NULL,  -- the machine that did the work: pi or mac
    name       TEXT NOT NULL,
    ms         REAL NOT NULL   -- how long it took, by that machine's stopwatch
);
CREATE INDEX IF NOT EXISTS steps_by_command ON steps(command_id);
"""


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
        return {**command, "steps": [dict(step) for step in steps]}

    def close(self) -> None:
        self.db.close()
