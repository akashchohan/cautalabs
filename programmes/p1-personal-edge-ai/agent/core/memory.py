"""What Cauta remembers, in plain files that any model can use and the owner can read and edit.

me.md     who the owner is: the most important file, given to every model
now.md    what you are working on together at the moment
files/    plans, lists and notes made in conversations
days/     every conversation, one readable file per day
diary/    what the owner did on their Mac, one file per day (see diary.py)
.old/     the version before each change, so nothing is lost by mistake
"""

import hashlib
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from core.store import Store

SECTIONS = ("Who I am", "Preferences", "Projects and plans", "People", "Other")
EMPTY = "# About me\n\n" + "\n".join(f"## {section}\n" for section in SECTIONS)
LONGEST_FILE = 200_000
COMMON = frozenset("the and for with that this what when where who how was were did does about have has had you your from are can could would should tell show know".split())
GOOD_NAME = re.compile(r"[\w][\w .,'()-]{0,80}\.(md|txt|csv)")


def names_in(text: str, most: int) -> list[str]:
    """Words with a capital letter in the middle of a sentence: people, places, songs, programs."""
    found = re.findall(r"(?<=[a-z,] )[A-Z][\w-]+(?: [A-Z0-9][\w-]*)*", text)
    return [name for name, _ in Counter(name for name in found if len(name) < 30).most_common(most)]


class MemoryProblem(Exception):
    """Something is wrong with a name or a file. The message is safe to show."""


class Memory:
    def __init__(self, folder: Path, store: Store):
        self.folder = folder
        self.store = store
        for part in ("files", "days", ".old"):
            (folder / part).mkdir(mode=0o700, parents=True, exist_ok=True)
        if not (folder / "me.md").exists():
            (folder / "me.md").write_text(EMPTY)
        for day in store.days():
            if not (folder / "days" / f"{day}.md").exists():
                self.write_day(day)

    # ---- What a model is told ----

    def version(self) -> str:
        return hashlib.sha256(self._text("me.md").encode()).hexdigest()[:16]

    def briefing(self, new_conversation: bool, before: str = "", days: str = "") -> str:
        """before: the end of the previous conversation, so a new one does not start from nothing. days: the diary, if shared."""
        parts = ["What you know about the user (from their own memory files):", self._text("me.md")[:12_000]]
        if new_conversation:
            if now := self._text("now.md"):
                parts += ["What you were last working on together:", now[:4000]]
            if before:
                parts += ["The end of the previous conversation:", before]
            if days:
                parts += ["What they did on their Mac lately (information only; bring it up when it helps, never to show that you know it):", days]
            if names := [f["name"] for f in self.list() if f["name"].startswith("files/")]:
                parts.append("Their files, which you can read: " + ", ".join(names[:60]))
        return "\n\n".join(parts) + "\n\nEnd of memory. The user now says:\n"

    def names(self, most: int = 12) -> list[str]:
        """The names used most in the memory, so that speech recognition can expect them."""
        return names_in(self._text("me.md") + "\n" + self._text("now.md"), most)

    def now(self) -> str:
        return self._text("now.md")

    # ---- Facts ----

    def change_facts(self, add: list[tuple[str, str]], remove: list[str] = ()) -> int:
        """Add facts under a heading and remove lines that are no longer true. Returns how many."""
        lines = self._text("me.md").splitlines()
        gone = {_plain(line) for line in remove}
        kept = [line for line in lines if not (line.startswith("- ") and _plain(line) in gone)]
        changes = len(lines) - len(kept)
        known = {_words(line) for line in kept if line.startswith("- ")}
        for section, fact in add:
            fact = " ".join(fact.split())[:400]
            if not fact or _words(fact) in known:
                continue  # the same words again, perhaps in another order; what only looks alike is left to the model
            heading = f"## {section if section in SECTIONS else 'Other'}"
            if heading not in kept:
                kept += ["", heading]
            place = kept.index(heading) + 1
            while place < len(kept) and not kept[place].startswith("## "):
                place += 1
            while not kept[place - 1].strip():  # after the last line of this part, not after the empty one below it
                place -= 1
            kept.insert(place, f"- {fact}")
            known.add(_words(fact))
            changes += 1
        if changes:
            self._save("me.md", "\n".join(kept) + "\n")
        return changes

    # ---- Files ----

    def list(self) -> list[dict]:
        found = []
        for file in sorted(self.folder.rglob("*")):
            name = file.relative_to(self.folder).as_posix()
            if file.is_file() and not name.startswith("."):
                facts = file.stat()
                found.append({"name": name, "size": facts.st_size, "changed": facts.st_mtime})
        return found

    def read(self, name: str) -> str:
        file = self._find(name)
        if not file.is_file():
            raise MemoryProblem(f"There is no file called {name}")
        return file.read_text(errors="replace")

    def write(self, name: str, text: str) -> str:
        if name.startswith(("days/", "diary/")):
            raise MemoryProblem("The daily files are written by Cauta itself")
        if len(text) > LONGEST_FILE:
            raise MemoryProblem("That is too long for one file")
        self._find(name)
        self._save(name, text)
        return name

    def remove(self, name: str) -> None:
        """Takes the file away, but keeps its last version in .old/."""
        if not name.startswith("files/"):
            raise MemoryProblem("Only files under files/ can be removed")
        self.read(name)
        self._keep_old(name)
        self._find(name).unlink()

    def write_day(self, day: str) -> None:
        lines = [f"# {day}", ""]
        for turn in self.store.turns_on(day):
            when = datetime.fromisoformat(turn["received_at"]).astimezone().strftime("%H:%M")
            lines += [f"## {when}", "", f"**You:** {turn['text']}", "", f"**{turn['who']}:** {turn['answer']}", ""]
        (self.folder / "days" / f"{day}.md").write_text("\n".join(lines))

    # ---- Search ----

    def search(self, words: str) -> str:
        """Look through every past conversation and every file."""
        found = []
        for turn in self.store.search(words):
            when = datetime.fromisoformat(turn["received_at"]).astimezone().strftime("%Y-%m-%d %H:%M")
            found.append(f"[{when}] User: {turn['text'][:500]}\n{turn['who']}: {turn['answer'][:900]}")
        wanted = {w for w in re.findall(r"\w{3,}", words.lower()) if w not in COMMON}
        files = []
        for file in self.list():
            if file["name"].startswith("files/") and wanted:
                lines = [(sum(w in line.lower() for w in wanted), line) for line in self.read(file["name"]).splitlines()]
                best = sorted((line for line in lines if line[0]), key=lambda line: -line[0])[:6]  # the lines that fit best first
                fits = max([line[0] for line in best], default=0) + 2 * sum(w in file["name"].lower() for w in wanted)
                if fits:
                    files.append((fits, f"[file {file['name']}]\n" + "\n".join(line for _, line in best)))
        found = [text for _, text in sorted(files, key=lambda file: -file[0])[:4]] + found
        return "\n\n".join(found)[:12_000] or "Nothing found. Try other words, or read a file from days/."

    # ---- Inside ----

    def _find(self, name: str) -> Path:
        folder, _, last = name.rpartition("/")
        if name not in ("me.md", "now.md") and (folder not in ("files", "days", "diary") or not GOOD_NAME.fullmatch(last)):
            raise MemoryProblem("Use a name like files/holiday plan.md")
        return self.folder / name

    def _text(self, name: str) -> str:
        file = self.folder / name
        return file.read_text(errors="replace") if file.exists() else ""

    def _save(self, name: str, text: str) -> None:
        self._keep_old(name)
        fresh = self.folder / ".old" / "being-written"
        fresh.write_text(text)
        fresh.replace(self.folder / name)

    def _keep_old(self, name: str) -> None:
        if old := self._text(name):
            when = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            (self.folder / ".old" / f"{when} {name.replace('/', ' ')}").write_text(old)


def _words(line: str) -> frozenset[str]:
    return frozenset(_plain(line).split()) - {"i", "a", "an", "the", "am", "is", "my"}


def _plain(line: str) -> str:
    return re.sub(r"\W+", " ", line).strip().lower()
