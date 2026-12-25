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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import alarm
import player
import tabs
from browser import RISKY, NeedsYes

APP = Path("/Applications") / "Cauta Hands.app/Contents/MacOS/CautaHands"
RING = Path.home() / "Library/Application Support/Cauta/pointer"
RING_SECONDS = 3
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
# In System Settings only these ask: they decide who may use this Mac, and what is erased.
SERIOUS = re.compile(r"privacy|security|passw|touch id|users|login|allow|firewall|filevault|sharing|remote|reset|erase|delete|transfer|accessibility|recording|full disk", re.IGNORECASE)
# These words say nothing by themselves, so what is written next to the button counts too.
VAGUE = re.compile(r"\W*(ok|okay|yes|confirm|continue|next|done|proceed|submit|got it)?\W*", re.IGNORECASE)
# Enter sends something here. In Notes or Finder it does not.
TALKS = re.compile(r"messages|mobilesms|whatsapp|slack|teams|discord|telegram|signal|mail|outlook|zoom|safari|chrome|firefox|edge|brave|arc", re.IGNORECASE)
SENDS = re.compile(r"(^|[+, ])(return|enter)$")
MISSING = (
    "Cauta may not use the screen yet. Tell the user: open System Settings, Privacy & Security, and switch on "
    "“Cauta Hands” under Accessibility and under Screen & System Audio Recording."
)


LOCKED = (
    "The Mac's screen is locked, so nobody can look at it or click there. Everything else works without unlocking: mac_play, mac_media, "
    "your browser window, files, the lamps and your own computer. Use those, and do not try the screen again."
)


def is_locked() -> bool:
    return b"CGSSessionScreenIsLocked" in subprocess.run(["ioreg", "-n", "Root", "-d1", "-a"], capture_output=True, timeout=5).stdout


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
    def __init__(self, browser, music=None):
        self.browser = browser  # Cauta's own Chrome window
        self.music = music or browser  # where songs and videos play: its Brave window, if the Mac has Brave
        self.lock = threading.RLock()
        self.process, self.count = None, 0
        self.last = {}  # where the last picture was taken, to turn its pixels into places
        self.pictures = {}  # the same for each display, so a drag can go from one to the other
        self.marks = {}
        self.ring, self.hiding = None, None  # Cauta's sign beside the cursor, and the clock that takes it away
        self.opened = -60.0  # when an app was opened last; it needs a moment to appear
        self.profile = ""  # the owner's Chrome profile, set on Cauta's page
        self.profiles = {}  # whose Chrome window each one is
        self.player = ""  # the video Cauta started last
        self.unseen = ""  # its tab, when it was started behind the locked screen
        self.since, self.rests = 0.0, ""  # when that song began, and the address to go on with after a pause
        self.known, self.known_at = [], 0.0  # the displays, looked up again after a few seconds

    def do(self, job: dict) -> dict:
        with self.lock:
            if job.get("action") not in ("see", "picture"):
                self._ring()
            action = job.get("action")
            if action not in ("see", "picture", "whole_picture", "front", "window", "zoom", "tab", "move", "click", "drag", "scroll", "type", "key"):
                raise ValueError("Unknown screen action")
            if action == "see":
                return {"text": self._see(job.get("app"))}
            if action in ("picture", "whole_picture"):
                return self._picture(job, action == "whole_picture")
            if action == "window":
                done = self._window(job)
                return {"text": done if job.get("brief") else f"{done}\n{self._see()}"}
            if action == "tab":
                done = self._tab(job)
                if job.get("brief"):
                    return {"text": done}
                time.sleep(0.6 if job.get("way") != "new" else 1.5)  # a page needs a moment
                try:
                    return {"text": f"{done}\n{self._see(str(self._their_browser({**job, 'way': ''})[1]))}"}
                except ValueError as problem:
                    return {"text": f"{done} {problem}"}
            if action == "zoom":
                way = {"in": "cmd+=", "out": "cmd+-", "reset": "cmd+0"}[job.get("way") or "in"]
                self._keys("key", {**job, "keys": ", ".join([way] * max(1, min(8, int(job.get("times") or 2))))})
                if job.get("brief"):
                    return {"text": "Done."}
            elif action == "front":
                self._hands("front", app=str(job.get("app") or ""), window=str(job.get("window") or ""))
            else:
                self._act(action, job)
                if job.get("brief"):
                    return {"text": "Done."}
            time.sleep(0.3)  # let the app show the result
            try:
                return {"text": f"Sent. Check below that it had the effect you wanted; if not, look again or try another way.\n{self._see()}"}
            except ValueError as problem:  # it was done, even if what is in front now may not be looked at
                return {"text": f"Sent, do not repeat it. But the new view cannot be shown: {problem}"}

    def now(self) -> str:
        """The window in front on each display, in one line. Only titles, and never those of apps Cauta leaves alone."""
        if not self.lock.acquire(timeout=0.2):
            return ""
        try:
            windows, displays, front = self._find("")[1], self._displays(), {}
            for window in windows:
                front.setdefault(self._on(window, displays), f"{window['app']}: {window['title'][:80] or 'no title'}")
            browser = next((w for w in windows if w["app"] in tabs.BROWSERS and w["pid"] != self._own_pid()), None)
            return ("ON THEIR SCREEN " + "; ".join(f"display {number}: {what}" for number, what in sorted(front.items()))
                    + (f"\nTHEIR {self._tabs(browser['app'], browser['pid'])}" if browser else "")).strip()  # fmt: skip
        except (ValueError, OSError, subprocess.TimeoutExpired):
            return ""
        finally:
            self.lock.release()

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
        if not app and self._is_cauta(seen):  # they talk to Cauta, but mean the window behind it
            window = self._find("")[0]
            self._hands("front", app=str(window["pid"]), window=window["title"])
            time.sleep(0.25)
            seen = self._hands("see", app=str(window["pid"]))
        try:
            self._allowed(seen)
        except ValueError as problem:  # the page may not be read, but what else is open there is useful
            raise ValueError(f"{problem}\n{self._tabs(seen['app'], seen['pid'])}".strip()) from None
        named = [(i, t) for i, t in enumerate(seen["things"]) if t and (t["label"] or t["value"] or t["kind"] in ("box", "password box"))]
        lines = [f"[{i}] {t['kind']}: {t['label']}" + (f" = {t['value']}" if t["value"] else "")
                 + (" (chosen)" if t.get("chosen") else "") + (" (off)" if t.get("off") else "")
                 for i, t in named if t["kind"] != "menu"]  # fmt: skip
        menus = [f"[{i}] {t['label']}" for i, t in named if t["kind"] == "menu"]
        own = self._own_pid()
        with ThreadPoolExecutor(1) as aside:  # macOS answers both at the same time
            open_tabs = aside.submit(self._tabs, seen["app"], seen["pid"])
            displays = self._displays()
            open_tabs = open_tabs.result()
        others = [f"{w['app']}{f' (display {self._on(w, displays)})' if len(displays) > 1 else ''}{' (your own browser window: use the browser tool for it)' if w['pid'] == own else ''}: {w['title'] or 'no title'}"
                  for w in seen["windows"] if not NEVER.search(w["app"])]  # fmt: skip
        return (  # what can be clicked comes before the long text, because a quick model overlooks it at the end
            f"IN FRONT: {seen['app']} | {seen['title']}{' | ' + seen['address'] if seen['address'] else ''}\n"
            f"DISPLAYS: {self._describe(displays)}\n"
            f"WINDOWS, front to back: {'; '.join(others[:14])}\n" + open_tabs
            + "YOU CAN CLICK:\n" + "\n".join(lines)
            + ("\nThere is more than this. Scroll, or take a picture." if seen["full"] else "")
            + ("" if len(lines) + len(menus) > 3 else "\nThis app describes itself badly, so take a picture and click by x and y.")
            + (f"\nMENUS: {'; '.join(menus)}" if menus else "")
            + f"\n\nOTHER TEXT:\n{chr(10).join(seen['text'])[:5000]}"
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

    @staticmethod
    def _is_cauta(seen: dict) -> bool:
        return seen["app"] == "Cauta" or bool(OWN.search(seen.get("address") or "")) or (seen.get("title") or "").startswith("Cauta - ")

    # ---- Touching ----

    def _act(self, action: str, job: dict) -> None:
        if action in ("type", "key"):
            return self._keys(action, job)
        place = self._spot(job)
        if action == "scroll" and not place:
            place = self._middle(job)
        spot = self._hands("what", **place) if place else {}
        if place:
            self._allowed(spot)
        if action == "drag":
            goal = {"number": job.get("to_number"), "x": job.get("to_x"), "y": job.get("to_y"), "display": job.get("to_display")}
            goal = self._inside(str(job["to_window"]), spot) if job.get("to_window") else self._spot(goal)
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
            step = int(600 * max(0.3, min(10, float(job.get("times") or 1))))
            far = {"down": step, "up": -step, "top": -60000, "bottom": 60000, "right": step, "left": -step}[way]
            return self._hands("scroll", **place, far=far, across=way in ("left", "right"))
        if not place:
            raise ValueError("Say where: a number from the list, or x and y in the last picture")
        if action == "click" and not job.get("yes"):
            label = spot["label"]
            if self._careful(spot):
                raise NeedsYes(f"Click “{label or 'something without a name'}” in {spot['app']}, which can change this Mac", True)
            near = f"\nNext to it: {spot['near']}" if spot["near"] and VAGUE.fullmatch(label) else ""
            if spot["kind"] != "link" and RISKY.search(label) or near and spot["kind"] == "button":
                raise NeedsYes(f"Click “{label or 'a button without a name'}” in {spot['app']}{near}")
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
            if TALKS.search(here.get("bundle") or "") and ("\n" in words or action == "key" and SENDS.search(words.lower()) and here["kind"] == "box" and "search" not in here["label"].lower()):
                raise NeedsYes(f"{does} and press Enter in {here['app']} ({here['title']})")
        self._hands(action, **{"words" if action == "type" else "keys": words})

    def _spot(self, job: dict) -> dict:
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
        windows = [w for w in seen["windows"] if not NEVER.search(w["app"]) and w["app"] != "Cauta" and w["title"] != "Cauta" and not w["title"].startswith("Cauta - ")]
        wanted = wish.lower()
        for fits in (lambda w: wanted == w["app"].lower(), lambda w: wanted in w["title"].lower(), lambda w: wanted in w["app"].lower()):
            if found := [w for w in windows if fits(w)] if wanted else windows:
                return found[0], windows
        raise ValueError(f"No open window fits “{wish}”. Open are: {', '.join(dict.fromkeys(w['app'] for w in windows))}. If they mean one of those, use it" if wish else "No window is open")

    def _middle(self, job: dict) -> dict:
        """Where to scroll when no place is given: the middle of the window that is meant, brought to the front."""
        window, windows = self._find(str(job.get("window") or job.get("app") or ""))
        if window["id"] != windows[0]["id"]:
            self._hands("front", app=str(window["pid"]), window=window["title"])
            time.sleep(0.25)
        x, y, wide, high = window["box"]
        for across, down in ((.5, .55), (.5, .75), (.35, .5), (.65, .5), (.5, .3)):
            spot = {"x": x + wide * across, "y": y + high * down}
            if self._hands("what", **spot)["pid"] == window["pid"]:
                return spot
        raise ValueError(f"{window['app']} is covered by another window")

    # ---- Tabs of the owner's browser ----

    def _their_browser(self, job: dict) -> tuple[str, int]:
        """The owner's Safari or Chrome and its process: the one named, else the one whose window is furthest in front.
        New pages always go to Chrome when the owner has named a profile there."""
        named, own = str(job.get("app") or "").lower(), self._own_pid()
        if not named and self.profile and job.get("way") == "new":
            named = "chrome"
        for window in self._hands("see", app="Dock")["windows"]:
            if window["app"] in tabs.BROWSERS and window["pid"] != own and named in window["app"].lower():
                return window["app"], window["pid"]
        usual = "Google Chrome" if self.profile else "Safari"
        return next((name for name in tabs.BROWSERS if named and named in name.lower()), usual), 0

    def _profile_of(self, pid: int, tab: dict) -> str:
        """Whose Chrome window this is. Its title says so: “Page - Google Chrome - Name”. It never changes, so it is
        looked up once; only a window that is not in front has to come forward for that."""
        if tab["id"] not in self.profiles:
            title = self._hands("see", app=str(pid))["title"]
            if not title.startswith(tab["name"][:40]):
                self._hands("front", app=str(pid), window=tab["name"])
                time.sleep(0.25)
                title = self._hands("see", app=str(pid))["title"]
            self.profiles[tab["id"]] = title.rpartition("Google Chrome - ")[2].strip() if "Google Chrome - " in title else ""
        return self.profiles[tab["id"]]

    def _mine(self, pid: int) -> list[dict]:
        """The tabs of the owner's own profile. If it has no window yet, one is opened through Chrome's menu."""
        for last_try in (False, True):
            all_tabs, mine = tabs.ask("Google Chrome", pid), {}
            for tab in all_tabs:
                if tab["id"] not in mine:
                    mine[tab["id"]] = not self.profile or self.profile.lower() in self._profile_of(pid, tab).lower()
                    if mine[tab["id"]]:
                        break  # the front one of them is enough
            if found := [tab for tab in all_tabs if mine.get(tab["id"], self.profile.lower() in self.profiles.get(tab["id"], "").lower())]:
                return found
            if last_try:
                raise ValueError(f"Chrome has no profile called {self.profile}")
            self._open_profile(pid)

    def _open_profile(self, pid: int) -> None:
        self._hands("front", app=str(pid), window="")
        for label in ("profiles", self.profile.lower()):
            time.sleep(0.4)
            things = self._hands("see", app=str(pid))["things"]
            spot = next((i for i, t in enumerate(things) if t and t["kind"].startswith("menu") and t["label"].lower().startswith(label)), None)
            if spot is None:
                self._hands("key", keys="escape")
                raise ValueError(f"Chrome has no profile called {self.profile}")
            self._press(spot)
        time.sleep(1.5)

    def _tabs(self, app: str, pid: int) -> str:
        if app not in tabs.BROWSERS or pid == self._own_pid():
            return ""
        try:
            return f"TABS of {app}: {self._tab_list(tabs.ask(app, pid))}\n"
        except (ValueError, subprocess.TimeoutExpired):
            return ""

    def _tab_list(self, all_tabs: list[dict]) -> str:
        """Window by window, with the display each one is on, so “the other screen” and “the third tab” are clear."""
        displays, out, window = self._displays(), [], None
        for tab in all_tabs[:50]:
            if tab["window"] != window:
                window = tab["window"]
                place = f"display {self._on(tab, displays)}" if len(displays) > 1 else ""
                about = ", ".join(part for part in ("in front" if window == 1 else "", place, self.profiles.get(tab["id"], "")) if part)
                out.append(f"\n  window {window}{f' ({about})' if about else ''}:")
            host = urlsplit(tab["address"]).hostname or ""
            private = any(host == s or host.endswith("." + s) for s in NEVER_SITES)
            what = "Cauta's own page, never touch" if OWN.search(tab["address"]) else host if private else tab["title"][:60] or host or "empty"
            out.append(f" {tab['number']}{' (showing)' if tab['front'] else ''} {what};")
        return "".join(out)

    def _tab(self, job: dict) -> str:
        (browser, pid), way = self._their_browser(job), job.get("way") or "switch"
        if way not in ("switch", "close", "new"):
            raise ValueError("way must be switch, close or new")
        if way == "new":
            address = str(job.get("words") or "").strip()
            if address and "://" not in address:
                address = f"https://{address}"
            if address and urlsplit(address).scheme not in ("http", "https"):
                raise ValueError("Only web addresses can be opened")
            return f"Opened a new tab{self._new_tab(browser, pid, address)}."
        all_tabs, words, number = tabs.ask(browser, pid) if pid else [], str(job.get("words") or ""), job.get("number")
        if job.get("display") and number is None:  # “the tab on the small screen”
            displays = self._displays()
            all_tabs = [tab for tab in all_tabs if str(self._on(tab, displays)) == str(job["display"]).strip()] or all_tabs
        try:
            if way == "close" and not words and number is None and (not all_tabs or OWN.search(tabs.pick(all_tabs, "")["address"])):
                raise ValueError(f"The tab in front is Cauta itself. Say which tab to close: {self._tab_list(all_tabs)}")
            tab = tabs.pick(all_tabs, str(int(number)) if number is not None else words or ("" if way == "close" else "next"))
        except ValueError:
            if number is not None or not self._own_pid() or way == "switch" and not words:
                raise
            # It is not in the owner's browser, so they mean the page in Cauta's own Chrome window.
            done = self.browser.do({"action": way, **({"words": words} if words else {})})["text"]
            return f"{'Closed it' if way == 'close' else 'In front now'} in your own browser window. {done[:300]}"
        if way == "close" and OWN.search(tab["address"]):
            raise ValueError("That tab is Cauta's own page. The user closes that one themself")
        if way == "switch":
            self._show_tab(browser, pid, tab)
        else:
            self._point_at(pid, tab)
            tabs.ask(browser, pid, "close", tab)
        return f"{'Closed' if way == 'close' else 'In front now'}: {tab['title'][:80] or 'the tab'}{self._place(tab)}."

    def _place(self, tab: dict) -> str:
        displays = self._displays()
        return f", on display {self._on(tab, displays)}" if len(displays) > 1 else ""

    def _new_tab(self, browser: str, pid: int, address: str) -> str:
        """In the owner's own profile. Says where it went."""
        if not pid:
            subprocess.run(["open", "-a", browser], check=True, timeout=8)
            for _ in range(20):
                time.sleep(0.25)
                pid = self._their_browser({"app": browser})[1]
                if pid:
                    break
            time.sleep(0.6)
        first = self._mine(pid)[0] if browser == "Google Chrome" and pid else None
        tabs.ask(browser, pid, "new", first, address)
        self._hands("front", app=str(pid or browser), window="")
        return self._place(first) + (f", in the profile {self.profiles[first['id']]}" if self.profiles.get(first["id"]) else "") if first else ""

    def _show_tab(self, browser: str, pid: int, tab: dict) -> None:
        self._point_at(pid, tab)
        tabs.ask(browser, pid, "switch", tab)
        self._hands("front", app=str(pid), window="")  # its window is the first one now

    def _point_at(self, pid: int, tab: dict) -> None:
        """Move the cursor to the tab first, so the owner sees which one is meant. The tab is then closed or shown by its
        number, because a click on a narrow tab can hit its neighbour."""
        title = tab["title"].strip().lower()[:30]
        try:
            things = self._hands("see", app=str(pid))["things"] if title else []
            x, y, wide, high = tab["box"]
            spot = next((t for t in things if t and t["kind"] in ("choice", "tab") and title in t["label"].lower()
                         and x <= t["at"][0] <= x + wide and y <= t["at"][1] <= y + high), None)  # fmt: skip
            if spot:
                self._approach({"x": spot["at"][0], "y": spot["at"][1]})
                self._hands("move", x=spot["at"][0], y=spot["at"][1])
        except (ValueError, KeyError):
            pass  # the tab itself still works

    # ---- Music and videos in the owner's browser ----

    def play(self, words: str) -> str:
        """The first YouTube result, in the owner's own Chrome profile, where they are signed in: YouTube stops after a
        minute in every window of Cauta's own (2026-12-24). A new video takes the tab of the old one."""
        address, title = player.find(words)
        alarm.note(address, title)
        if is_locked():
            with self.lock:
                self.music.pause(only=True)
                if self._play_unseen(address):
                    return f"Playing {title} on YouTube, in their Chrome behind the locked screen."
                return self.music.do({"action": "play", "words": words})["text"] + " YouTube stops it after about a minute there. Tell them so."
        with self.lock:
            self._ring()
            self.music.pause(only=True)
            self.music.latest, self.unseen = False, ""
            browser, pid = self._their_browser({"app": "chrome"})
            old = next(iter(self._playing(self._mine(pid))), None) if pid else None
            if old:
                tabs.ask(browser, pid, "go", old, address)
                self._hands("front", app=str(pid), window="")
                where = self._place(old)
            else:
                where = self._new_tab(browser, pid, address)
                pid = pid or self._their_browser({"app": "chrome"})[1]
            self.player = address
            for _ in range(8):  # some pages wait for a click before they play
                time.sleep(0.5)
                button = self._button(pid, "play_pause")
                if button and button[1].lower().startswith("play"):
                    self._press(button[0])
                    break
                if button:
                    break
            return f"Playing {title} on YouTube{where}."

    def _chromes(self) -> set[int]:
        found = subprocess.run(["pgrep", "-x", "Google Chrome"], capture_output=True, text=True, timeout=5).stdout
        return {int(pid) for pid in found.split()} - {self._own_pid()}

    def _loud_chromes(self) -> set[int]:
        """The owner's Chrome, if it makes a sound now. macOS lists who keeps the Mac awake by playing."""
        found = subprocess.run(["pmset", "-g", "assertions"], capture_output=True, text=True, errors="replace", timeout=5).stdout
        return {int(pid) for pid in re.findall(r'pid (\d+)\(Google Chrome\).*named: "Playing audio"', found)} - {self._own_pid()}

    # Behind a locked screen no button can be pressed, but macOS still opens addresses in a tab. So pause leaves the song's
    # page, and going on opens it again at the same second.

    def _play_unseen(self, address: str) -> bool:
        """In the tab of Cauta's last song, or in a new one. True once the Mac really hears it."""
        try:
            pid = next(iter(self._chromes()), 0)
            if not pid:
                return False
            before = tabs.ask("Google Chrome", pid)
            if old := self._unseen_tab(before):
                tabs.ask("Google Chrome", pid, "go", old, address)
            else:
                first = next((tab for tab in before if self.profile and self.profile in self.profiles.get(tab["id"], "")), before[0] if before else None)
                tabs.ask("Google Chrome", pid, "new", first, address)
                known = {tab["tab"] for tab in before}
                self.unseen = next((tab["tab"] for tab in tabs.ask("Google Chrome", pid) if tab["tab"] not in known), "")
            self.player, self.music.latest = address.partition("&")[0], False
            for _ in range(24):
                time.sleep(0.5)
                if pid in self._loud_chromes():
                    self.since, self.rests = time.time() - self._second(address), ""
                    return True
            if new := self._unseen_tab(tabs.ask("Google Chrome", pid)):  # it stays silent: do not leave it behind
                tabs.ask("Google Chrome", pid, "close", new)
        except (ValueError, OSError, subprocess.TimeoutExpired):
            pass
        self.unseen = ""
        return False

    def _unseen_tab(self, all_tabs: list[dict]) -> dict | None:
        """YouTube goes on to the next song by itself, so the tab is known by its number and not by its address."""
        return next((tab for tab in all_tabs if tab["tab"] == self.unseen or tab["address"].partition("&")[0] == self.player), None)

    @staticmethod
    def _second(address: str) -> int:
        return int(found[1]) if (found := re.search(r"[?&]t=(\d+)s", address)) else 0

    def media_unseen(self, action: str) -> str:
        """Pause and go on behind the locked screen. Empty when nothing of Cauta's is there."""
        with self.lock:
            if self.rests and action in ("play", "play_pause"):
                return "It goes on." if self._play_unseen(self.rests) else ""
            for pid in self._loud_chromes():
                there = tabs.ask("Google Chrome", pid)
                videos = self._playing(there)
                tab = self._unseen_tab(there) or (videos[0] if len(videos) == 1 else None)  # theirs, if it can only be that one
                if not tab:
                    continue
                if action == "next":
                    return "Behind the locked screen there is no next button. Ask them which song to play instead."
                if action in ("pause", "play_pause"):
                    same = tab["address"].partition("&")[0] == self.player
                    self.player = tab["address"].partition("&")[0]
                    self.rests = f"{self.player}&t={max(0, int(time.time() - self.since)) if same else 0}s"
                    tabs.ask("Google Chrome", pid, "go", tab, "https://www.youtube.com/")
                    self.unseen = tab["tab"]
                    return "Paused it."
            return ""

    def _playing(self, all_tabs: list[dict]) -> list[dict]:
        """Tabs that can play something, the likeliest first: what Cauta started, what is showing, then the rest."""
        found = [tab for tab in all_tabs if player.PLAYERS.search(tab["address"])]
        return sorted(found, key=lambda tab: (tab["address"].partition("&")[0] != self.player, not tab["front"]))

    def _press(self, number: int) -> None:
        """Click a thing from the list, also when it is on the other display."""
        self._approach(self._hands("what", number=number))
        self._hands("click", number=number, button="left", times=1)

    def _button(self, pid: int, which: str) -> tuple[int, str] | None:
        """A player's button as macOS names it, such as “Pause keyboard shortcut k”."""
        fits = {"play_pause": r"(pause|play)( |$|\()(?!all|list|next)", "next": r"next\b", "previous": r"previous\b"}[which]
        things = self._hands("see", app=str(pid))["things"]
        found = [(i, t["label"]) for i, t in enumerate(things) if t and t["kind"] == "button" and re.match(fits, t["label"], re.IGNORECASE)]
        return next((f for f in found if "shortcut" in f[1].lower() or "(" in f[1]), found[0] if found else None)

    def media(self, action: str) -> str:
        """Play, pause or skip in the owner's browser. Empty when nothing there can play. Its tab comes to the front on
        whichever display it is, and the cursor presses the button."""
        with self.lock:
            browser, pid = self._their_browser({"app": "chrome"} if self.profile else {})
            found = self._playing(tabs.ask(browser, pid) if pid else [])
            # Only pause may look further, for the one that plays. Play and skip stay with the first: skipping in another
            # tab would lose what the owner had open there.
            for tab in found[: 4 if action == "pause" else 1]:
                self._ring()
                self._show_tab(browser, pid, tab)
                time.sleep(0.4)
                button = self._button(pid, "play_pause" if action in ("play", "pause") else action)
                if not button or action in ("play", "pause") and not button[1].lower().startswith(action):
                    continue  # this one is already as wished, so another one is meant
                self._press(button[0])
                return f"Pressed {button[1].split(' keyboard')[0]} in “{tab['title'][:60]}”{self._place(tab)}."
            return ""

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
        bundle = spot.get("bundle") or ""
        if re.search(r"systempreferences|systemsettings", bundle, re.IGNORECASE):
            return bool(SERIOUS.search(f"{spot.get('label')} {spot.get('title')}"))
        return bool(CAREFUL.search(bundle))

    @staticmethod
    def _allowed(spot: dict) -> None:
        address = spot.get("address") or ""
        host = urlsplit(address).hostname or ""
        if NEVER.search(spot.get("bundle") or "") or any(host == s or host.endswith("." + s) for s in NEVER_SITES):
            what = f"The page in front in {spot.get('app')} is {host}, which" if host else spot.get("app") or "That app"
            raise ValueError(f"{what} Cauta leaves alone; the user does that themself." + (" Everything else in this browser is fine: go to another tab with action tab" if host else ""))
        if OWN.search(address) or (spot.get("title") or "") == "Cauta":
            raise ValueError("That is Cauta's own page. Cauta never presses its own buttons. Go to another tab with action tab, or bring the app you need to the front")

    # ---- The ring beside the cursor ----

    def _ring(self) -> None:
        """Show Cauta's ring beside the cursor until 3 quiet seconds have passed."""
        if not RING.exists():
            return
        try:
            if self.ring is None or self.ring.poll() is not None:
                self.ring = subprocess.Popen([str(RING)], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
            self.ring.stdin.write("show\n")
            if self.hiding:
                self.hiding.cancel()
            self.hiding = threading.Timer(RING_SECONDS, self._no_ring, [self.ring])
            self.hiding.daemon = True
            self.hiding.start()
        except OSError:
            self.ring = None  # only decoration, so never a reason to fail

    @staticmethod
    def _no_ring(ring: subprocess.Popen) -> None:
        try:
            ring.stdin.write("hide\n")
        except (OSError, ValueError):
            pass

    # ---- The small app ----

    def _own_pid(self) -> int:
        process = self.browser.process
        return process.pid if process and process.poll() is None else 0

    def _pid(self, app: str | None) -> str:
        """The owner's Chrome and Cauta's own have the same name, so Cauta's is found by its number."""
        return str(self._own_pid() or app) if app and "cauta" in app.lower() else str(app or "")

    def _hands(self, action: str, **details) -> dict:
        """One step by Cauta Hands. An app that was opened a moment ago gets a few seconds to appear."""
        while True:
            try:
                return self._hand(action, **details)
            except ValueError as problem:
                if action != "see" or "is not open" not in str(problem) or time.monotonic() - self.opened > 5:
                    raise
                time.sleep(0.3)

    def _hand(self, action: str, **details) -> dict:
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
            raise ValueError(LOCKED if "screen is locked" in str(answer["error"]) else answer["error"])
        return answer

    def close(self) -> None:
        if self.process:
            self.process.terminate()
            self.process = None
