"""What Cauta may see and touch on the whole Mac screen. The work itself is done by the small app in mac/hands.

Everything works from what is really under the cursor: before each click the app says which program, page and
button is there, and the rules below decide. Cauta may never press the Yes on its own page.
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from browser import RISKY, NeedsYes

APP = Path("/Applications") / "Cauta Hands.app/Contents/MacOS/CautaHands"
# Other assistants, passwords, and macOS's own permission questions.
NEVER = re.compile(r"anthropic|claude|antigravity|keychain|password|bitwarden|securityagent|usernotificationcenter|tccd|loginwindow", re.IGNORECASE)
NEVER_SITES = ("claude.ai", "antigravity.google")
OWN = re.compile(r"^https?://(localhost|127\.0\.0\.1|rasp5[\w.-]*):8420", re.IGNORECASE)
# Commands and system settings can do anything, so each step there needs a yes, whoever thought of it.
CAREFUL = re.compile(r"terminal|iterm|warp|ghostty|kitty|alacritty|systempreferences|systemsettings|scripteditor|diskutility|automator", re.IGNORECASE)
CLOSES = re.compile(r"(cmd|command)\+(shift\+|alt\+|option\+)*(delete|backspace)")  # moves files to the bin
SENDS = re.compile(r"(^|[+, ])(return|enter)$")
MISSING = (
    "Cauta may not use the screen yet. Tell the user: open System Settings, Privacy & Security, and switch on "
    "“Cauta Hands” under Accessibility and under Screen & System Audio Recording."
)


class Screen:
    def __init__(self, browser):
        self.browser = browser  # Cauta's own Chrome window
        self.lock = threading.RLock()
        self.process, self.count = None, 0
        self.last = {}  # where the last picture was taken, to turn its pixels into places
        self.marks = {}

    def do(self, job: dict) -> dict:
        with self.lock:
            action = job.get("action")
            if action not in ("see", "picture", "whole_picture", "front", "move", "click", "drag", "scroll", "type", "key"):
                raise ValueError("Unknown screen action")
            if action == "see":
                return {"text": self._see(job.get("app"))}
            if action in ("picture", "whole_picture"):
                return self._picture(job, action == "whole_picture")
            if action == "front":
                self._hands("front", app=str(job.get("app") or ""), window=str(job.get("window") or ""))
            else:
                self._act(action, job)
            time.sleep(0.45)  # let the app show the result
            try:
                return {"text": f"Sent. Check below that it had the effect you wanted; if not, look again or try another way.\n{self._see()}"}
            except ValueError as problem:  # it was done, even if what is in front now may not be looked at
                return {"text": f"Sent, do not repeat it. But the new view cannot be shown: {problem}"}

    def may(self, ask: bool = False) -> dict:
        """Which permissions the owner has given. With ask, macOS shows its own questions."""
        with self.lock:
            answer = self._hands("ask" if ask else "may")
            if not (answer["accessibility"] and answer["screen"]):
                self.close()  # macOS tells a program about a new permission only when it starts again
            return answer

    # ---- Looking ----

    def _see(self, app: str | None = None) -> str:
        seen = self._hands("see", app=self._pid(app))
        self._allowed(seen)
        lines = [f"[{i}] {t['kind']}: {t['label']}" + (f" = {t['value']}" if t["value"] else "")
                 + (" (chosen)" if t.get("chosen") else "") + (" (off)" if t.get("off") else "")
                 for i, t in enumerate(seen["things"]) if t and (t["label"] or t["value"] or t["kind"] in ("box", "password box"))]  # fmt: skip
        own = self._own_pid()
        others = [f"{w['app']}{' (your own browser window: use the browser tool for it)' if w['pid'] == own else ''}: {w['title'] or 'no title'}"
                  for w in seen["windows"] if not NEVER.search(w["app"])]  # fmt: skip
        return (
            f"IN FRONT: {seen['app']} | {seen['title']}{' | ' + seen['address'] if seen['address'] else ''}\n"
            f"WINDOWS, front to back: {'; '.join(others[:14])}\n"
            f"TEXT:\n{chr(10).join(seen['text'])[:5000]}\n\nON SCREEN NOW:\n" + "\n".join(lines)
            + ("\nThere is more than this. Scroll, or take a picture." if seen["full"] else "")
            + ("" if len(lines) > 3 else "\nThis app describes itself badly, so take a picture and click by x and y.")
        )  # fmt: skip

    def _picture(self, job: dict, whole: bool) -> dict:
        if not whole:
            self._allowed(self._hands("see", app=self._pid(job.get("app"))))
        hide = ["com.apple.Passwords", "com.apple.keychainaccess", "com.anthropic.claudefordesktop", "com.1password.1password", "com.bitwarden.desktop"]
        shot = self._hands("picture", app=self._pid(job.get("app")), whole=whole, hide=hide)
        self.last = shot
        wide, high = shot["size"]
        return {"picture": shot["picture"], "text": f"A picture of {'the whole screen' if whole else 'the front window'}, {wide} by {high} pixels. "
                                                    "For x and y, use the pixels of this picture, from its top left corner."}  # fmt: skip

    # ---- Touching ----

    def _act(self, action: str, job: dict) -> None:
        if action in ("type", "key"):
            return self._keys(action, job)
        place = self._place(job)
        spot = self._hands("what", **place) if place else {}
        if place:
            self._allowed(spot)
        if action == "drag":
            goal = self._place({"number": job.get("to_number"), "x": job.get("to_x"), "y": job.get("to_y")})
            if not place or not goal:
                raise ValueError("A drag needs a start (number, or x and y) and an end (to_number, or to_x and to_y)")
            end = self._hands("what", **goal)
            self._allowed(end)
            if not job.get("yes") and (self._careful(spot) or self._careful(end) or re.search(r"trash|bin\b", end["label"], re.IGNORECASE)):
                raise NeedsYes(f"Drag “{spot['label']}” onto “{end['label'] or end['app']}”, delete or move it")
            return self._hands("drag", x=spot["x"], y=spot["y"], to_x=end["x"], to_y=end["y"])
        if action == "scroll":
            way = job.get("way") or "down"
            far = {"down": 600, "up": -600, "top": -30000, "bottom": 30000, "right": 600, "left": -600}[way]
            return self._hands("scroll", **place, far=far, across=way in ("left", "right"))
        if not place:
            raise ValueError("Say where: a number from the list, or x and y in the last picture")
        if action == "click" and not job.get("yes"):
            label = spot["label"]
            if self._careful(spot):
                raise NeedsYes(f"Click “{label or 'something without a name'}” in {spot['app']}, which can change this Mac", True)
            if spot["kind"] != "link" and RISKY.search(label) or spot["near"] and spot["kind"] == "button":
                raise NeedsYes(f"Click “{label}” in {spot['app']}{chr(10) + 'Next to it: ' + spot['near'] if spot['near'] else ''}")
        # A number is looked up again by the app, so the thing may have moved a little meanwhile.
        self._hands(action, **place, button=str(job.get("button") or "left"), times=int(job.get("times") or 1))

    def _keys(self, action: str, job: dict) -> None:
        words = str(job.get("words" if action == "type" else "keys") or "")
        if not words:
            raise ValueError("Say what to type" if action == "type" else "Say which keys, such as cmd+w")
        here = self._hands("focused")
        self._allowed(here)
        if here["secret"]:
            raise ValueError("That is a password box. Passwords, codes and card numbers are typed by the owner, never by Cauta")
        does = f"Type “{words[:300]}”" if action == "type" else f"Press {words}"
        if not job.get("yes"):
            if self._careful(here):
                raise NeedsYes(f"{does} in {here['app']}, which can change this Mac", True)
            if action == "key" and CLOSES.search(words.lower()):
                raise NeedsYes(f"{does} in {here['app']}, delete what is selected")
            if "\n" in words or action == "key" and SENDS.search(words.lower()) and here["kind"] == "box" and "search" not in here["label"].lower():
                raise NeedsYes(f"{does} and press Enter in {here['app']} ({here['title']})")
        self._hands(action, **{"words" if action == "type" else "keys": words})

    def _place(self, job: dict) -> dict:
        if job.get("number") is not None:
            return {"number": int(job["number"])}
        if job.get("x") is None or job.get("y") is None:
            return {}
        if not self.last:
            raise ValueError("Take a picture first, then give x and y in it")
        (left, top), shrink = self.last["from"], self.last["shrink"]
        return {"x": left + float(job["x"]) / shrink, "y": top + float(job["y"]) / shrink}

    # ---- Rules ----

    @staticmethod
    def _careful(spot: dict) -> bool:
        return bool(CAREFUL.search(spot.get("bundle") or ""))

    @staticmethod
    def _allowed(spot: dict) -> None:
        address = spot.get("address") or ""
        host = urlsplit(address).hostname or ""
        if NEVER.search(spot.get("bundle") or "") or any(host == s or host.endswith("." + s) for s in NEVER_SITES):
            raise ValueError(f"Cauta does not look into or touch {spot.get('app') or 'that app'}. The user does that themself")
        if OWN.search(address) or (spot.get("title") or "") == "Cauta":
            raise ValueError("That is Cauta's own page. Cauta never presses its own buttons. Bring the app you need to the front first")

    # ---- The small app ----

    def _own_pid(self) -> int:
        process = self.browser.process
        return process.pid if process and process.poll() is None else 0

    def _pid(self, app: str | None) -> str:
        """The owner's Chrome and Cauta's own have the same name, so Cauta's is found by its number."""
        return str(self._own_pid() or app) if app and "cauta" in app.lower() else str(app or "")

    def _hands(self, action: str, **details) -> dict:
        if self.process is None or self.process.poll() is not None:
            if not APP.exists():
                raise ValueError("Cauta Hands is not built yet. The user runs mac/hands/build.sh once")
            self.process = subprocess.Popen([str(APP)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.count += 1
        self.process.stdin.write(json.dumps({"id": self.count, "do": action, **details}).encode() + b"\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise ValueError("Cauta Hands stopped. Try again")
        answer = json.loads(line)
        if "PERMISSION" in str(answer.get("error")):
            self.close()  # macOS tells a program about a new permission only when it starts again
            raise ValueError(MISSING)
        if "error" in answer:
            raise ValueError(answer["error"])
        return answer

    def close(self) -> None:
        if self.process:
            self.process.terminate()
            self.process = None
