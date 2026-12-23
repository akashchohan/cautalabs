"""Keeps what Cauta knows safe: a copy of the database every day on this Pi, and, if the owner wants it, all readable
memory pages in the folder "Cauta" of their Google Drive (written by the Drive app on their Mac)."""

import asyncio
import json
import logging
import os
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from core.link import Link, LinkError
from core.memory import Memory, MemoryProblem
from core.store import Store

EVERY = 600  # seconds between two looks
KEPT = 14  # daily copies of the database
FOLDERS = {"": "Memory", "files": "Files", "days": "Conversations", "diary": "Diary"}  # here, and in Drive


class Backup:
    def __init__(self, store: Store, memory: Memory, mac: Link, folder: Path):
        self.store, self.memory, self.mac, self.folder = store, memory, mac, folder
        self.task: asyncio.Task | None = None

    async def run(self) -> None:
        while True:
            try:
                await asyncio.to_thread(self.copy_database, date.today().isoformat())
                await self.to_drive()
            except (OSError, sqlite3.Error, LinkError, MemoryProblem, ValueError) as error:
                logging.info("The backup waits: %s", str(error) or type(error).__name__)
            await asyncio.sleep(EVERY)

    def copy_database(self, day: str) -> bool:
        """SQLite's own copy, which is whole even while Cauta writes."""
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        file = self.folder / f"cauta-{day}.db"
        if file.exists():
            return False
        fresh = file.with_suffix(".new")
        fresh.unlink(missing_ok=True)
        os.close(os.open(fresh, os.O_CREAT | os.O_WRONLY, 0o600))
        with closing(sqlite3.connect(self.store.file)) as here, closing(sqlite3.connect(fresh)) as there:
            here.backup(there)
            if there.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("the copy of the database is not whole")
        fresh.replace(file)
        for old in sorted(self.folder.glob("cauta-????-??-??.db"))[:-KEPT]:
            old.unlink()
        return True

    async def to_drive(self) -> int:
        """Only pages that changed since they were last copied."""
        if self.store.setting("diary_drive", "no") != "yes":
            return 0
        copied, sent = json.loads(self.store.setting("drive_has", "{}")), 0
        for page in self.memory.list():
            name, changed = page["name"], round(page["changed"])
            folder = FOLDERS.get(name.rpartition("/")[0])
            if not folder or copied.get(name) == changed:
                continue
            await self.mac.ask({"do": "to_drive", "name": f"{folder}/{name.rpartition('/')[2]}", "words": self.memory.read(name)}, 30)
            copied[name] = changed
            self.store.save_setting("drive_has", json.dumps(copied))
            sent += 1
        return sent
