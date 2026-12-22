"""What Cauta may see and touch on the whole Mac screen. The work itself is done by the small app in mac/hands.

Everything works from what is really under the cursor: before each click the app says which program, page and
button is there, and the rules below decide. Cauta may never press the Yes on its own page.
"""

from __future__ import annotations

import ctypes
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
# Every display with its name and its free area (without the menu bar and the Dock), counted from the top left.
DISPLAYS = """ObjC.import("AppKit"); const all = $.NSScreen.screens, high = all.objectAtIndex(0).frame.size.height, out = [];
for (let i = 0; i < all.count; i++) { const s = all.objectAtIndex(i), box = r => [r.origin.x, high - r.origin.y - r.size.height, r.size.width, r.size.height];
  out.push({ name: ObjC.unwrap(s.localizedName), box: box(s.frame), free: box(s.visibleFrame) }); } JSON.stringify(out)"""
SENDS = re.compile(r"(^|[+, ])(return|enter)$")
MISSING = (
    "Cauta may not use the screen yet. Tell the user: open System Settings, Privacy & Security, and switch on "
    "“Cauta Hands” under Accessibility and under Screen & System Audio Recording."
)


class Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


def cursor() -> tuple:
    """Where the cursor is. Asking the app to look would do too, but a new look makes the last numbers useless."""
    mac = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    mac.CGEventCreate.restype, mac.CGEventCreate.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    mac.CGEventGetLocation.restype, mac.CGEventGetLocation.argtypes = Point, [ctypes.c_void_p]
    mac.CFRelease.argtypes = [ctypes.c_void_p]
    event = mac.CGEventCreate(None)
    at = mac.CGEventGetLocation(event)
    mac.CFRelease(event)
    return at.x, at.y


class Screen:
    def __init__(self, browser):
        self.browser = browser  # Cauta's own Chrome window
        self.lock = threading.RLock()
        self.process, self.count = None, 0
        self.last = {}  # where the last picture was taken, to turn its pixels into places
        self.pictures = {}  # the same for each display, so a drag can go from one to the other
        self.marks = {}
        self.known, self.known_at = [], 0.0  # the displays, looked up again after a few seconds

    def do(self, job: dict) -> dict:
        with self.lock:
            action = job.get("action")
            if action not in ("see", "picture", "whole_picture", "front", "window", "zoom", "move", "click", "drag", "scroll", "type", "key"):
                raise ValueError("Unknown screen action")
            if action == "see":
                return {"text": self._see(job.get("app"))}
            if action in ("picture", "whole_picture"):
                return self._picture(job, action == "whole_picture")
            if action == "window":
                done = self._window(job)
                return {"text": done if job.get("brief") else f"{done}\n{self._see()}"}
            if action == "zoom":
                way = {"in": "cmd+=", "out": "cmd+-", "reset": "cmd+0"}[job.get("way") or "in"]
                self._keys("key", {**job, "keys": ", ".join([way] * max(1, min(8, int(job.get("times") or 2))))})
                if job.get("brief"):
                    return {"text": "Done."}
            elif action == "front":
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
        displays = self._displays()
        others = [f"{w['app']}{f' (display {self._on(w, displays)})' if len(displays) > 1 else ''}{' (your own browser window: use the browser tool for it)' if w['pid'] == own else ''}: {w['title'] or 'no title'}"
                  for w in seen["windows"] if not NEVER.search(w["app"])]  # fmt: skip
        return (
            f"IN FRONT: {seen['app']} | {seen['title']}{' | ' + seen['address'] if seen['address'] else ''}\n"
            f"DISPLAYS: {self._describe(displays)}\n"
            f"WINDOWS, front to back: {'; '.join(others[:14])}\n"
            f"TEXT:\n{chr(10).join(seen['text'])[:5000]}\n\nON SCREEN NOW:\n" + "\n".join(lines)
            + ("\nThere is more than this. Scroll, or take a picture." if seen["full"] else "")
            + ("" if len(lines) > 3 else "\nThis app describes itself badly, so take a picture and click by x and y.")
        )  # fmt: skip

    def _picture(self, job: dict, whole: bool) -> dict:
        if not whole:
            self._allowed(self._hands("see", app=self._pid(job.get("app"))))
        hide = ["com.apple.Passwords", "com.apple.keychainaccess", "com.anthropic.claudefordesktop", "com.1password.1password", "com.bitwarden.desktop"]
        number = int(job.get("display") or 0)
        if whole and number:  # the picture shows the display with the cursor on it
            left, top, wide, high = self._display(number)["box"]
            self._approach({"x": left + wide / 2, "y": top + high / 2})
            self._hands("move", x=left + wide / 2, y=top + high / 2)
        shot = self._hands("picture", app=self._pid(job.get("app")), whole=whole, hide=hide)
        self.last = self.pictures[number] = shot
        wide, high = shot["size"]
        return {"picture": shot["picture"], "text": f"A picture of {f'display {number}' if whole and number else 'the display with the cursor' if whole else 'the front window'}, {wide} by {high} pixels. "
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
            goal = {"number": job.get("to_number"), "x": job.get("to_x"), "y": job.get("to_y"), "display": job.get("to_display")}
            goal = self._inside(str(job["to_window"]), spot) if job.get("to_window") else self._place(goal)
            if not place or not goal:
                raise ValueError("A drag needs a start (number, or x and y) and an end (to_window, to_number, or to_x and to_y)")
            end = self._hands("what", **goal)
            self._allowed(end)
            if not self._clear((spot["x"], spot["y"]), (end["x"], end["y"])):
                raise ValueError("The two displays do not line up there, so the cursor would get stuck at the edge. "
                                 "Move one of the windows to the other's display first (action window), then drag")
            if not job.get("yes") and (self._careful(spot) or self._careful(end) or re.search(r"trash|bin\b", end["label"], re.IGNORECASE)):
                raise NeedsYes(f"Drag “{spot['label']}” onto “{end['label'] or end['app']}”, delete or move it")
            self._approach(spot)
            return self._hands("drag", x=spot["x"], y=spot["y"], to_x=end["x"], to_y=end["y"])
        if place:
            self._approach(spot)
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
        shot = self.pictures.get(int(job.get("display") or 0)) if job.get("display") else self.last
        if not shot:
            raise ValueError("Take a picture of that display first, then give x and y in it")
        (left, top), shrink = shot["from"], shot["shrink"]
        return {"x": left + float(job["x"]) / shrink, "y": top + float(job["y"]) / shrink}

    # ---- Displays and windows ----

    def _displays(self) -> list[dict]:
        if not self.known or time.monotonic() - self.known_at > 5:
            done = subprocess.run(["osascript", "-l", "JavaScript", "-e", DISPLAYS], capture_output=True, text=True, timeout=5)
            self.known, self.known_at = json.loads(done.stdout) if done.returncode == 0 else [], time.monotonic()
            for display in self.known:  # macOS does not mention the menu bar on the other displays
                (_, top, _, _), (left, free, wide, high) = display["box"], display["free"]
                lost = max(0, top + 30 - free)
                display["free"] = [left, free + lost, wide, high - lost]
        return self.known

    def _clear(self, start: tuple, end: tuple) -> bool:
        """Is there a display under the whole straight line? Between displays of different height there are gaps."""
        boxes = [d["box"] for d in self._displays()]
        points = [(start[0] + (end[0] - start[0]) * i / 80, start[1] + (end[1] - start[1]) * i / 80) for i in range(81)]
        return not boxes or all(any(x <= px < x + w and y <= py < y + h for x, y, w, h in boxes) for px, py in points)

    def _way(self, start: tuple, end: tuple) -> list[tuple]:
        """The points to pass, so the cursor never runs into a gap. The last one is the end."""
        if self._clear(start, end):
            return [end]
        _, top, _, high = next((d["box"] for d in self._displays() if d["box"][0] <= start[0] < d["box"][0] + d["box"][2]), (0, 0, 0, 0))
        for corner in [(start[0], end[1]), (end[0], start[1])] + [(start[0], top + high * part / 10) for part in range(1, 10)]:
            if self._clear(start, corner) and self._clear(corner, end):
                return [corner, end]
        return [end]

    def _approach(self, spot: dict) -> None:
        """Bring the cursor near, around a gap if there is one."""
        for x, y in self._way(cursor(), (spot["x"], spot["y"]))[:-1]:
            self._hands("move", x=x, y=y)

    def _display(self, number: int) -> dict:
        displays = self._displays()
        if not 1 <= number <= len(displays):
            raise ValueError(f"There is no display {number}. {self._describe(displays)}")
        return displays[number - 1]

    @staticmethod
    def _on(window: dict, displays: list[dict]) -> int:
        """The number of the display that shows most of this window."""
        x, y, wide, high = window["box"]
        def shown(display: dict) -> float:
            left, top, across, down = display["box"]
            return max(0, min(x + wide, left + across) - max(x, left)) * max(0, min(y + high, top + down) - max(y, top))
        return max(range(len(displays)), key=lambda i: shown(displays[i])) + 1 if displays else 1

    @staticmethod
    def _describe(displays: list[dict]) -> str:
        words = []
        for number, display in enumerate(displays, 1):
            left, top, wide, high = display["box"]
            _, _, main_wide, main_high = displays[0]["box"]
            side = "main" if number == 1 else "to the left of 1" if left + wide <= 0 else "to the right of 1" if left >= main_wide else "above 1" if top < 0 else "below 1"
            words.append(f"{number} = {display['name']}, {wide:.0f} by {high:.0f}, {side}")
        return "; ".join(words)

    def _find(self, wish: str) -> tuple[dict, list[dict]]:
        """The window that is meant: by app or title, or the one in front. Cauta's own page does not count."""
        seen = self._hands("see", app="")
        windows = [w for w in seen["windows"] if not NEVER.search(w["app"]) and w["title"] != "Cauta" and not w["title"].startswith("Cauta - ")]
        wanted = wish.lower()
        for fits in (lambda w: wanted == w["app"].lower(), lambda w: wanted in w["title"].lower(), lambda w: wanted in w["app"].lower()):
            if found := [w for w in windows if fits(w)] if wanted else windows:
                return found[0], windows
        raise ValueError(f"No open window fits “{wish}”. If the app has none, open it first" if wish else "No window is open")

    def _inside(self, wish: str, start: dict) -> dict:
        """A free spot in another window, to drop something there."""
        windows = self._find("")[1]
        fitting = [w for w in windows if wish.lower() in f"{w['app']} {w['title']}".lower()]
        for window in sorted(fitting, key=lambda w: w["title"] == start.get("title")):  # rather not the one it comes from
            x, y, wide, high = window["box"]
            for across, down in ((.6, .7), (.75, .85), (.5, .5), (.9, .6), (.4, .85), (.6, .3), (.9, .9)):
                spot = {"x": x + wide * across, "y": y + high * down}
                if self._hands("what", **spot)["pid"] == window["pid"] and self._clear((start["x"], start["y"]), (spot["x"], spot["y"])):
                    return spot
        raise ValueError(f"“{wish}” is not open, is covered, or cannot be reached in a straight line. Move it next to the other window first (action window)")

    def _window(self, job: dict) -> str:
        """Move a window to a display, or make it larger or smaller. It is dragged by its title bar, as a person would."""
        window, _ = self._find(str(job.get("window") or job.get("app") or ""))
        displays, place = self._displays(), str(job.get("place") or "")
        here = self._on(window, displays)
        wish = str(job.get("display") or here).strip()
        if wish == "other":
            goal = here % len(displays) + 1
        elif wish in ("big", "small"):
            size = [d["box"][2] * d["box"][3] for d in displays]
            goal = size.index(max(size) if wish == "big" else min(size)) + 1
        else:
            goal = int(float(wish))
        if not 1 <= goal <= len(displays):
            raise ValueError(f"There is no display {goal}. {self._describe(displays)}")
        self._hands("front", app=str(window["pid"]), window=window["title"])
        time.sleep(0.2)
        (left, top, wide, high), (x, y, w, h) = displays[goal - 1]["free"], window["box"]
        if place in ("larger", "smaller"):
            grow = 1.25 if place == "larger" else 0.8
            to_w, to_h = min(wide, w * grow), min(high, h * grow)
            to_x, to_y = min(max(left, x - (to_w - w) / 2), left + wide - to_w), min(max(top, y - (to_h - h) / 2), top + high - to_h)
        else:
            parts = {"left": (0, 0, .5, 1), "right": (.5, 0, .5, 1), "top": (0, 0, 1, .5), "bottom": (0, .5, 1, .5), "full": (0, 0, 1, 1), "center": (.15, .1, .7, .8)}
            if place and place not in parts:
                raise ValueError(f"place can be {', '.join(parts)}, larger or smaller")
            if place:
                a, b, c, d = parts[place]
                to_x, to_y, to_w, to_h = left + wide * a, top + high * b, wide * c, high * d
            else:  # only to that display, in the middle, no larger than it
                to_w, to_h = min(w, wide * .94), min(h, high * .94)
                to_x, to_y = left + (wide - to_w) / 2, top + (high - to_h) / 2
        box = displays[goal - 1]["box"]
        if to_x + w > box[0] + box[2] or to_y + h > box[1] + box[3]:  # smaller first, or its corner would be out of reach
            self._size(window, min(w, to_w), min(h, to_h))
            window = self._again(window)
        x, y, w, h = window["box"]
        if abs(to_x - x) > 4 or abs(to_y - y) > 4:
            grip = self._grip(window)
            at = (grip["x"], grip["y"])
            self._approach(grip)
            for goes in self._way(at, (at[0] + to_x - x, at[1] + to_y - y)):
                self._hands("drag", x=at[0], y=at[1], to_x=goes[0], to_y=goes[1])
                at = goes
            window = self._again(window)
        if abs(to_w - window["box"][2]) > 8 or abs(to_h - window["box"][3]) > 8:
            self._size(window, to_w, to_h)
            window = self._again(window)
        x, y, w, h = window["box"]
        close = abs(x - to_x) < 40 and abs(y - to_y) < 40
        return (f"{window['app']} is on display {self._on(window, displays)} now, {w} by {h}." if close or self._on(window, displays) == goal
                else f"{window['app']} did not end up where it should. It is on display {self._on(window, displays)}, {w} by {h}.")  # fmt: skip

    def _size(self, window: dict, wide: float, high: float) -> None:
        x, y, w, h = window["box"]
        if abs(wide - w) < 4 and abs(high - h) < 4:
            return
        left, top, across, down = self._displays()[self._on(window, self._displays()) - 1]["box"]
        corner = {"x": x + w - 2, "y": y + h - 2}
        self._approach(corner)
        self._hands("drag", **corner, to_x=min(x + wide, left + across) - 2, to_y=min(y + high, top + down) - 2)

    def _again(self, window: dict) -> dict:
        time.sleep(0.15)
        return next((w for w in self._hands("see", app="Dock")["windows"] if w["id"] == window["id"]), window)

    def _grip(self, window: dict) -> dict:
        """An empty spot in the title bar."""
        x, y, wide, _ = window["box"]
        for down in (9, 16, 26):
            for across in (.5, .4, .6, .3, .7, .85, .2, .93):
                spot = {"x": x + wide * across, "y": y + down}
                found = self._hands("what", **spot)
                if found["pid"] == window["pid"] and not found["kind"]:
                    self._allowed(found)
                    return spot
        raise ValueError("This window has no free spot in its title bar to hold it by")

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
