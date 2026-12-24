"""What the owner's Even Realities G2 shows: what Cauta hears, does and answers, on whatever device they talk.

The app on the glasses (core/web/glasses) has a key of its own, made from the login token. It opens only what is under
/glasses: watching, asking, stopping, saying yes or no, the light, the music, the chats, the reminders, talks and the way.
It cannot open the pages, the live camera, the memory or the settings.
"""

import asyncio
import hashlib
import hmac
import json
import re
import time
from pathlib import Path

from aiohttp import web

SHARE = {  # the app is not a page of this server, so the browser inside it asks whether it may
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Authorization, Content-Type",
    "Access-Control-Allow-Methods": "GET, POST, PUT",
    "Access-Control-Max-Age": "86400",
}
OPEN = ("/glasses/key", "/glasses/app/")  # signing in, and the app's own files, which hold nothing private
WAIT_SECONDS = 25  # how long a question for news may stay open
NOTE = "(They read your answer on small glasses: at most three short sentences, plain words, no lists or signs.) "
EYES = {"phone": "(To see something for them now, use iphone look.) ", "room": "(To see something for them now, use look.) "}


def key(token: str) -> str:
    return hmac.new(token.encode(), b"glasses", hashlib.sha256).hexdigest()


def may_enter(request: web.Request, token: str) -> bool:
    if request.path.startswith(OPEN):
        return True
    # A browser cannot send a header with a line for sound, so the key comes as the line's second "protocol".
    given = request.headers.get("Authorization", "").removeprefix("Bearer ") or request.headers.get("Sec-WebSocket-Protocol", "").rpartition(",")[2].strip()
    return hmac.compare_digest(given.encode(), key(token).encode())


def plain(text: str) -> str:
    """Without signs for the voice, links and markdown: the glasses have one kind of letter."""
    text = re.sub(r"```(?:chart|map|quiz|steps|stats|line|bar|donut|next)\n.*?(?:```|\Z)", "", text, flags=re.S)  # pictures and suggestions are for the big screens
    text = re.sub(r"\[[a-z][a-z ,'-]*\](?!\()[ \t]*", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^[ \t|:-]+$|^```.*$|^#{1,4}[ \t]+|^[ \t]*\|[ \t]*|[ \t]*\|[ \t]*$|\*\*|__|`", "", text, flags=re.M)
    text = re.sub(r"^[ \t]*[-*•][ \t]+", "- ", text, flags=re.M)
    text = re.sub(r"[ \t]*\|[ \t]*", "  ", text)
    return re.sub(r"\n{2,}", "\n", text).strip()


NOTES = 300  # lines


def keep_note(file: Path, said: dict) -> None:
    """How a listening went, or the battery, sent by the glasses app: numbers, yes or no and a few fixed words, never what was said."""
    plain_facts = {str(name)[:12]: value if isinstance(value, (int, float)) or value is None else str(value)[:20] for name, value in list(said.items())[:16]}
    old = file.read_text().splitlines()[-NOTES + 1 :] if file.exists() else []
    file.write_text("\n".join([*old, f"{time.strftime('%Y-%m-%d %H:%M:%S')} {json.dumps(plain_facts)}"]) + "\n")


class Show:
    """The newest state. The glasses ask for it with the number they know, and get an answer when it is out of date."""

    def __init__(self):
        self.number = int(time.time())  # so it is new again after a restart
        self.mood, self.heard, self.doing, self.answer, self.note, self.ask = "rest", "", "", "", "", None
        self.talk = None  # a long talk that is written down now, and its newest line
        self.go = None  # a way to follow: the glasses know where they are, so they ask for it
        self.seen = 0.0  # when the glasses last asked
        self.changed = asyncio.Event()

    def set(self, **values) -> None:
        for name, value in values.items():
            setattr(self, name, value)
        self.number += 1
        self.changed.set()
        self.changed = asyncio.Event()

    def hears(self, words: str) -> None:
        self.set(mood="listening", heard=words, doing="", answer="", note="")

    def speaks(self, on: bool) -> None:
        if self.mood in ("answering", "speaking", "done"):
            self.set(mood="speaking" if on else "done")

    def follow(self, line: dict, question: str, sure: bool = True) -> None:
        """One line of an answer on its way. sure: the question was meant for Cauta; else wait until it answers."""
        kind = line["type"]
        if kind == "started" and sure:
            self.set(mood="thinking", heard=question, doing="", answer="", note="", ask=None)
        elif kind == "words":
            self.set(mood="answering", heard=question, doing="", answer=line["text"] if self.mood != "answering" else self.answer + line["text"])
        elif kind == "working" and (sure or self.mood == "answering"):
            self.set(mood="thinking", doing=line["text"])
        elif kind == "approve":
            self.set(ask={"id": line["id"], "text": line["text"], "detail": str(line.get("detail") or "")[:300]})
        elif kind == "approved":
            self.set(ask=None)
        elif kind == "done" and (sure or self.mood != "rest"):
            self.set(mood="speaking" if self.mood == "speaking" else "done", heard=question, doing="", answer=line["command"]["result"]["text"], ask=None)
        elif kind == "ignored":
            self.set(mood="rest", heard="", answer="", doing="")

    @property
    def worn(self) -> bool:
        return time.monotonic() - self.seen < WAIT_SECONDS + 20

    def state(self) -> dict:
        return {"number": self.number, "mood": self.mood, "heard": self.heard[-300:], "doing": self.doing, "answer": plain(self.answer)[:4000], "note": self.note, "ask": self.ask, "talk": self.talk, "go": self.go}


async def look(show: Show, known: int) -> dict:
    show.seen = time.monotonic()
    if known == show.number:
        try:
            async with asyncio.timeout(WAIT_SECONDS):
                await show.changed.wait()
            await asyncio.sleep(0.12)  # a few words together, because the glasses draw about ten times a second
        except TimeoutError:
            pass
    return show.state()
