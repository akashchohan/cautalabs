"""Cauta's own Chrome window on this Mac: open pages, search, read, scroll, click and type.

It uses a separate Chrome profile, so your normal Chrome, its logins and its history are not touched.
Sign in once inside this window to any site Cauta should use. Chrome is steered through a private pipe
(its own DevTools protocol), with no open port. Anything that sends, buys, posts or deletes needs a yes.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

import player

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PROFILE = Path.home() / "Library/Application Support/Cauta/Chrome"
# Music and videos play in Brave, which leaves the adverts out. Also with a profile of its own, apart from the owner's Brave.
BRAVE = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
MUSIC = PROFILE.with_name("Brave")
RISKY = re.compile(
    r"\b(send|post|publish|share|reply|comment|tweet|delete|remove|erase|discard|buy|pay|order|purchase|checkout|"
    r"check out|subscribe|unsubscribe|donate|transfer|confirm|submit|book|reserve|accept|agree|allow|authori[sz]e|"
    r"sign up|create account|register|log ?out|sign out|deactivate|cancel|apply|save changes|follow|invite)\b",
    re.IGNORECASE,
)
FORBIDDEN = ("claude.ai", "antigravity.google")  # models may not steer other assistants by clicking

# Runs in a world of its own inside the page, so the page cannot change what Cauta sees or counts.
LOOK = r"""(() => {
  const wanted = 'a[href],button,input,textarea,select,summary,[role=button],[role=link],[role=tab],[role=menuitem],[role=option],[role=checkbox],[role=switch],[role=textbox],[role=searchbox],[role=combobox],[contenteditable=""],[contenteditable=true]';
  const short = text => (text || '').replace(/\s+/g, ' ').trim().slice(0, 90);
  const found = [], shown = [];
  for (const e of document.querySelectorAll(wanted)) {
    const r = e.getBoundingClientRect();
    if (r.width < 4 || r.height < 4 || r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) continue;
    if (!e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) || e.disabled || e.type === 'hidden') continue;
    const label = short(e.getAttribute('aria-label') || (e.labels && e.labels[0] && e.labels[0].innerText) || e.innerText || e.placeholder || e.title || (e.type === 'submit' && e.value) || (e.querySelector('img') || {}).alt || e.name);
    const kind = e.matches('input,textarea,[contenteditable],[role=textbox],[role=searchbox],[role=combobox]') && !['submit', 'button', 'checkbox', 'radio', 'image'].includes(e.type) ? 'box' : e.matches('a[href]') ? 'link' : e.tagName === 'SELECT' ? 'list' : 'button';
    if (kind === 'link' && !label) continue;
    found.push(e); shown.push({ kind, label });
    if (found.length === 70) break;
  }
  window.cautaFound = found;
  const main = document.querySelector('main, article, [role=main]');
  const whole = document.body ? document.body.innerText : '';
  const text = main && main.innerText.length > 400 ? main.innerText : whole;
  const tall = document.documentElement.scrollHeight;
  return { title: document.title, address: location.href, text: text.replace(/\n{3,}/g, '\n\n'), shown,
           at: Math.round(100 * Math.min(1, (scrollY + innerHeight) / Math.max(1, tall))) };
})()"""
# What element number N is, just before touching it.
CHECK = r"""(n => {
  const e = (window.cautaFound || [])[n];
  if (!e || !e.isConnected) return null;
  e.scrollIntoView({ block: 'center', behavior: 'instant' });
  const r = e.getBoundingClientRect(), form = e.closest('form');
  const words = [e.getAttribute('aria-label'), e.innerText, e.title, e.value && e.type === 'submit' ? e.value : '', e.placeholder].filter(Boolean).join(' ').replace(/\s+/g, ' ').slice(0, 200);
  const hints = [e.type, e.name, e.id, e.autocomplete, e.placeholder, e.getAttribute('aria-label')].join(' ').toLowerCase();
  const search = e.type === 'search' || /searchbox/.test(e.getAttribute('role') || '') || /\bsearch\b/.test(hints) || ['q', 'query', 'search_query'].includes(e.name) || !!(form && form.getAttribute('role') === 'search');
  const around = e.closest('[role=dialog],[role=alertdialog],dialog,form');
  const near = around ? around.innerText.replace(/\s+/g, ' ').trim().slice(0, 240) : '';
  return { x: r.x + r.width / 2, y: r.y + r.height / 2, words, search, near, link: e.matches('a[href]') ? e.href : '',
           sends: (e.type === 'submit' || (e.tagName === 'BUTTON' && !!form && e.type !== 'button')) && !(form && (form.getAttribute('role') === 'search' || form.querySelector('[type=search],[name=q],[name=search_query]'))),
           secret: e.type === 'password' || /passw|one-time|otp|cc-|card ?num|cvc|cvv|iban|sort.?code|account.?num|passport|ssn/.test(hints) };
})"""

# Press "Reject all" if YouTube asks about cookies. True when a video is playing.
PLAYING = "[...document.querySelectorAll('video,audio')].some(v => !v.paused && !v.muted && v.currentTime > 0)"
SILENCE = "document.querySelectorAll('video,audio').forEach(v => v.pause())"
START = r"""(() => {
  const no = [...document.querySelectorAll('button')].find(b => /^reject( all|\b.*cookies)/i.test((b.innerText || b.getAttribute('aria-label') || '').trim()) && b.checkVisibility());
  if (no) { no.click(); return false; }
  const video = document.querySelector('video');
  if (!video) return false;
  if (video.paused) { video.play().catch(() => {}); return false; }
  return video.currentTime > 0;
})()"""
ADVERT = "!!document.querySelector('.ad-showing')"
# The next one, or past an advert once YouTube offers it. "Previous" begins the same one again.
SKIP = r"""(next => {
  const video = document.querySelector('video'), seen = b => b && b.checkVisibility();
  if (!video) return null;
  if (!next) { video.currentTime = 0; return { done: 'From the beginning' }; }
  const advert = !!document.querySelector('.ad-showing');
  const button = advert ? [...document.querySelectorAll('button')].find(b => /^skip( ads?)?$/i.test((b.innerText || '').trim()) && seen(b)) : document.querySelector('.ytp-next-button');
  if (!button) return advert ? { done: 'YouTube does not let this advert be skipped yet. The song comes right after it' } : null;
  const r = button.getBoundingClientRect();
  if (!r.width) { button.click(); return { done: 'Next one' }; }
  return { done: advert ? 'Skipped the advert' : 'Next one', x: r.x + r.width / 2, y: r.y + r.height / 2 };
})"""


# Roughly how much there is on the page. A clock or a counter on it does not matter.
STILL = r"""(() => {
  if (document.readyState === 'loading' || !document.body) return null;
  const text = document.body.innerText.length;
  return { much: text > 200, text: Math.round(text / 150), things: Math.round(document.querySelectorAll('a,button,input').length / 5), address: location.href };
})()"""


# Everything on the whole page that can be pressed and fits these words best: “the news about smartphones”.
FIND = r"""(words => {
  const plain = text => (text || '').toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').split(' ').filter(w => w && !['the', 'a', 'an', 'of', 'to', 'in', 'on', 'for', 'and', 'that', 'this', 'news', 'link', 'button', 'story', 'article', 'one'].includes(w));
  const same = (a, b) => a === b || (a.length > 3 && b.length > 3 && (a.startsWith(b) || b.startsWith(a)));
  const wish = plain(words), found = [];
  for (const e of document.querySelectorAll('a[href],button,summary,[role=button],[role=link],[role=tab],[role=menuitem],[role=option],[role=checkbox]')) {
    const text = (e.getAttribute('aria-label') || '') + ' ' + (e.innerText || '') + ' ' + (e.title || '');
    const has = plain(text), r = e.getBoundingClientRect();
    if (!has.length || r.width < 4 || r.height < 4 || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    const hits = wish.filter(w => has.some(h => same(w, h))).length;
    if (hits) found.push({ e, score: hits / wish.length + 0.15 * Math.min(1, hits / has.length), text: text.replace(/\s+/g, ' ').trim().slice(0, 110) });
  }
  found.sort((a, b) => b.score - a.score);
  window.cautaFound = window.cautaFound || [];
  return found.slice(0, 6).map(({ e, score, text }) => ({ number: window.cautaFound.push(e) - 1, score, text, link: e.href || '' }));
})"""


class NeedsYes(Exception):
    """The owner must agree first. The message says what would happen. always: whoever thought of it."""

    def __init__(self, question: str, always: bool = False):
        super().__init__(question)
        self.always = always


class Browser:
    def __init__(self, program: str = CHROME, profile: Path = PROFILE, more: tuple = ()):
        self.program, self.profile, self.more = program, profile, more
        self.lock = threading.RLock()
        self.process = None
        self.session = self.tab = ""
        self.world = None
        self.order: list[str] = []
        self.player = ""  # the tab that played something last
        self.latest = False  # did the last song start here, and not in the owner's own Chrome?
        self.front = None  # brings a program to the front, by its number

    # ---- What Cauta can do ----

    def do(self, job: dict) -> dict:
        with self.lock:
            action = job.get("action")
            if action not in ("open", "search", "read", "scroll", "click", "type", "back", "play", "picture", "tabs", "switch", "close"):
                raise ValueError("Unknown browser action")
            self._start()
            return getattr(self, f"_{action}")(job)

    def _open(self, job: dict) -> dict:
        address = job["address"]
        if "://" not in address:
            address = "https://" + address
        page = urlsplit(address)
        if page.scheme not in ("http", "https") or not page.hostname:
            raise ValueError("That is not a web address")
        self._allowed(address)
        self._make_room(job)
        self._go(address)
        self._show()
        return self._read(job)

    def _search(self, job: dict) -> dict:
        self._make_room(job)
        self._go("https://www.google.com/search?q=" + quote_plus(job["words"]))
        return self._read(job)

    def _back(self, job: dict) -> dict:
        self._run("history.back()")
        self._settle()
        return self._read(job)

    def _scroll(self, job: dict) -> dict:
        way = {"down": 0.85, "up": -0.85, "top": -1e6, "bottom": 1e6}[job.get("way") or "down"]
        self._run(f"scrollBy({{top: innerHeight * {way}, behavior: 'smooth'}})")
        time.sleep(0.6)
        return self._read(job)

    def _read(self, job: dict) -> dict:
        page = self._run(LOOK)
        start = 9000 * max(0, int(job.get("part") or 1) - 1)
        items = "\n".join(f"[{i}] {item['kind']}: {item['label']}" for i, item in enumerate(page["shown"]))
        more = " There is more text: read the next part." if len(page["text"]) > start + 9000 else ""
        return {"text": f"PAGE {page['title']} | {page['address']} | seen to {page['at']}%.{more}\n{self._tab_list()}\n"
                        f"TEXT:\n{page['text'][start:start + 9000]}\n\nON SCREEN NOW:\n{items}"}  # fmt: skip

    def _tabs(self, job: dict) -> dict:
        return {"text": self._tab_list()}

    def _switch(self, job: dict) -> dict:
        self._attach(self._which(job))
        self._show()
        return self._read(job)

    def _close(self, job: dict) -> dict:
        """Close one tab, by its number or by words from its title."""
        tab = self._which(job)
        left = [other["targetId"] for other in self._titles() if other["targetId"] != tab and other["url"] != "about:blank"]
        if not left:  # the last one: close the whole window, so no blank page stays behind
            self.stop()
            return {"text": "Closed it. That was the last tab, so the window is gone too."}
        self._call("Target.closeTarget", session="", targetId=tab)
        if tab == self.tab:
            self._attach(left[0])
        time.sleep(0.15)
        return {"text": f"Closed it.\n{self._tab_list()}"}

    def _click(self, job: dict) -> dict:
        if job.get("number") is None and job.get("words"):
            job = {**job, "number": self._by_words(str(job["words"]))}
        thing = self._find(job)
        self._allowed(thing["link"] or "https://ok")
        label = thing["words"]
        if thing["secret"]:
            raise ValueError("Passwords, codes and card numbers are typed by the owner, never by Cauta")
        # A plain link only moves to another page. A button may act, so its words decide.
        acts = not thing["link"] or thing["link"].startswith("javascript:")
        if not job.get("yes") and (RISKY.search(label) and (acts or len(label.split()) < 4) or acts and thing["sends"]):
            raise NeedsYes(f"Press “{label or 'a button without a name'}” on {self._where()}{self._near(thing)}")
        before = self._pages()
        self._press(thing)
        self._settle()
        if new := [tab for tab in self._pages() if tab not in before]:
            self._attach(new[0])
            self._settle()
        return self._read(job)

    def _type(self, job: dict) -> dict:
        thing, words = self._find(job), str(job["words"])
        if thing["secret"]:
            raise ValueError("Passwords, codes and card numbers are typed by the owner, never by Cauta")
        enter = bool(job.get("enter"))
        if enter and not thing["search"] and not job.get("yes"):
            raise NeedsYes(f"Type “{words[:300]}” and press Enter on {self._where()}{self._near(thing)}")
        self._press(thing)
        self._run("document.execCommand('selectAll')")
        self._call("Input.insertText", text=words)
        if enter:
            for kind in ("keyDown", "keyUp"):
                self._call("Input.dispatchKeyEvent", type=kind, key="Enter", code="Enter", windowsVirtualKeyCode=13, text="\r" if kind == "keyDown" else "")
            self._settle()
        else:
            time.sleep(0.3)
        return self._read(job)

    def _play(self, job: dict) -> dict:
        """The first YouTube result for these words. Only one thing plays at a time: the new one takes the old one's tab.
        It needs no screen, so it also works while the Mac is locked."""
        address, title = player.find(job["words"])
        self._one_player(bool(job.get("new_tab")))
        if not any(cookie["name"] == "SOCS" for cookie in self._call("Network.getCookies", urls=[address])["cookies"]):
            # Its cookie question comes seconds later and pauses the song, so "no optional ones" is said before
            self._call("Network.setCookie", name="SOCS", value="CAI", domain=".youtube.com", path="/", secure=True, expires=time.time() + 180 * 86400)
        self._call("Page.navigate", url=address)
        self.world, self.player, self.latest = None, self.tab, True
        playing, end = 0, time.monotonic() + 20
        while playing < 3:  # answer the cookie question, start it if needed, and wait until it really plays
            if time.monotonic() > end:
                raise ValueError(f"YouTube opened {title}, but it did not start to play")
            time.sleep(0.25)
            try:
                playing = playing + 1 if self._run(START) else 0
            except ValueError:  # the page is still changing
                playing = 0
        return {"text": f"Playing {title} on YouTube.{' An advert comes first.' if self._run(ADVERT) else ''}"}

    def _picture(self, job: dict) -> dict:
        shot = self._call("Page.captureScreenshot", format="jpeg", quality=60)
        return {"text": f"This is {self._where()}.", "picture": shot["data"]}

    def pause(self, only: bool = False) -> bool:
        """Pause or go on with a video in this window (only: never go on). False if there is none."""
        with self.lock:
            if not self.process or self.process.poll() is not None:
                return False
            return self._run(f"(v => v ? (v.paused ? {'0' if only else 'v.play()'} : v.pause(), true) : false)(document.querySelector('video'))")

    def media(self, action: str) -> str:
        """Play, pause or skip what this window plays. Empty when there is nothing here. Needs no screen."""
        with self.lock:
            if not self.process or self.process.poll() is not None:
                return ""
            if self.player in self._pages() and self.tab != self.player:
                self._attach(self.player)
            if action in ("next", "previous"):
                found = self._run(f"{SKIP}({'true' if action == 'next' else 'false'})") or {}
                if "x" in found:
                    self._press(found)
                return f"{found['done']}." if found else ""
            wish = {"play": "v.play()", "pause": "v.pause()"}.get(action, "v.paused ? v.play() : v.pause()")
            may = "v && !v.paused" if action == "pause" else "v"  # nothing to pause here: then something else is meant
            return "Done in the music window." if self._run(f"(v => {may} ? ({wish}, true) : false)(document.querySelector('video'))") else ""

    def volume(self, percent: int) -> bool:
        """How loud a video in this window plays. False if there is none."""
        with self.lock:
            if not self.process or self.process.poll() is not None:
                return False
            return self._run(f"(v => v ? (v.volume = {percent / 100}, v.muted = false, true) : false)(document.querySelector('video'))")

    def now(self) -> str:
        """Its tabs in one line, for a model that has to know what “that page” means. Never starts Chrome."""
        if not self.lock.acquire(timeout=0.3):
            return ""
        try:
            return self._tab_list() if self.process and self.process.poll() is None else ""
        except ValueError:
            return ""
        finally:
            self.lock.release()

    # ---- Inside ----

    def _titles(self) -> list[dict]:
        """Always in the order they were opened, so a tab keeps its place while others come and go."""
        tabs = {tab["targetId"]: tab for tab in self._call("Target.getTargets", session="")["targetInfos"] if tab["type"] == "page"}
        self.order = [name for name in self.order if name in tabs] + [name for name in tabs if name not in self.order]
        return [tabs[name] for name in self.order]

    def _tab_list(self) -> str:
        tabs = self._titles()
        names = [f"{i}{' (in front)' if tab['targetId'] == self.tab else ''}{' (your video)' if tab['targetId'] == self.player else ''}: {tab['title'][:70]} | {tab['url'][:90]}" for i, tab in enumerate(tabs, 1)]
        return "TABS " + "; ".join(names)

    def _which(self, job: dict) -> str:
        tabs = self._titles()
        if job.get("number") is not None:
            number = int(job["number"])
            if not 1 <= number <= len(tabs):
                raise ValueError(f"There is no tab {number}. {self._tab_list()}")
            return tabs[number - 1]["targetId"]
        words = re.findall(r"\w+", str(job.get("words") or "").lower())
        if not words:
            return self.tab
        wish = [word for word in words if len(word) > 2] or words  # "of" and "to" are in every title
        scores = [sum(word in f"{tab['title']} {tab['url']}".lower() for word in wish) for tab in tabs]
        if max(scores, default=0) < len(wish) / 2:
            raise ValueError(f"No tab fits those words. {self._tab_list()}")
        return tabs[scores.index(max(scores))]["targetId"]

    def _by_words(self, words: str) -> int:
        """The thing on the page that fits these words, if one clearly does."""
        found = self._run(f"{FIND}({json.dumps(words)})") or []
        if not found or found[0]["score"] < 0.5:
            nearest = "; ".join(f["text"] for f in found[:4])
            raise ValueError(f"Nothing on this page fits those words.{' Nearest: ' + nearest if nearest else ''}")
        rival = next((f for f in found[1:] if f["link"] != found[0]["link"] or not f["link"]), None)
        if rival and found[0]["score"] - rival["score"] < 0.02 and rival["text"] != found[0]["text"]:
            choices = "\n".join(f"[{f['number']}] {f['text']}" for f in found)
            raise ValueError(f"Several things fit. Click the right one by its number:\n{choices}")
        return found[0]["number"]

    def _make_room(self, job: dict) -> None:
        """A new tab when asked for, or when this one is playing something. Otherwise this one is used again."""
        if self._run("location.href") == "about:blank":
            return  # an empty page is used first, so none stays behind
        if job.get("new_tab") or self._run(PLAYING):
            self._attach(self._call("Target.createTarget", session="", url="about:blank")["targetId"])

    def _one_player(self, keep: bool) -> None:
        """Go to the tab that played last and use it again. keep: leave that page open, but silent. Others fall silent."""
        here = self.tab
        for tab in self._pages():
            self._attach(tab)
            self._run(SILENCE)
            if self._run("location.hostname.endsWith('youtube.com') && !!document.querySelector('video')"):
                here = tab
        self._attach(here)
        if keep:
            self._attach(self._call("Target.createTarget", session="", url="about:blank")["targetId"])

    def show(self) -> None:
        with self.lock:
            self._show()

    def _show(self) -> None:
        """Bring the window in front of the other apps, so you see what it does."""
        self._call("Page.bringToFront")
        if self.front:
            self.front(self.process.pid)


    @staticmethod
    def _near(thing: dict) -> str:
        """What the button belongs to, so “Confirm” under “Delete this file?” is understood."""
        return f"\nNext to it: {thing['near']}" if thing.get("near") else ""

    def _find(self, job: dict) -> dict:
        thing = self._run(f"{CHECK}({int(job['number'])})")
        if not thing:
            raise ValueError("The page has changed. Read it again and use the new numbers")
        return thing

    def _where(self) -> str:
        return self._run("location.hostname") or "this page"

    def _allowed(self, address: str) -> None:
        host = urlsplit(address).hostname or ""
        if any(host == name or host.endswith("." + name) for name in FORBIDDEN):
            raise ValueError("Cauta does not steer that site")

    def _go(self, address: str) -> None:
        self._allowed(address)
        self._call("Page.navigate", url=address)
        self._settle()

    def _press(self, thing: dict) -> None:
        for kind in ("mousePressed", "mouseReleased"):
            self._call("Input.dispatchMouseEvent", type=kind, x=thing["x"], y=thing["y"], button="left", clickCount=1)

    def _settle(self) -> None:
        """Wait until the page has filled and stands still, at most 6 seconds. Many pages are empty at first
        and get their text a moment later."""
        time.sleep(0.15)  # a click needs a moment before the page moves on
        self.world, end, last, still = None, time.monotonic() + 6, None, 0
        while time.monotonic() < end:
            try:
                now = self._run(STILL)
            except ValueError:
                self.world = now = None
            still = still + 1 if now and now == last else 0
            if still >= (2 if now and now["much"] else 8):  # an almost empty page may still be loading
                return
            last = now
            time.sleep(0.08)

    def _run(self, words: str):
        for last_try in (False, True):
            if self.world is None:
                frame = self._call("Page.getFrameTree")["frameTree"]["frame"]["id"]
                self.world = self._call("Page.createIsolatedWorld", frameId=frame, worldName="cauta")["executionContextId"]
            try:
                answer = self._call("Runtime.evaluate", expression=words, contextId=self.world, returnByValue=True)
                return answer["result"].get("value")
            except ValueError:
                self.world = None  # the page moved on by itself, so look at the new one
                if last_try:
                    raise

    def _pages(self) -> list[str]:
        tabs = self._call("Target.getTargets", session="")["targetInfos"]
        return [tab["targetId"] for tab in tabs if tab["type"] == "page"]

    def _attach(self, tab: str) -> None:
        self.tab, self.world = tab, None
        self.session = self._call("Target.attachToTarget", session="", targetId=tab, flatten=True)["sessionId"]
        self._call("Page.enable")
        self._call("Target.activateTarget", session="", targetId=tab)

    def _start(self) -> None:
        if self.process and self.process.poll() is None:
            pages = self._pages()
            if self.tab not in pages:  # the owner closed it
                self._attach(pages[0] if pages else self._call("Target.createTarget", session="", url="about:blank")["targetId"])
            return
        if not Path(self.program).exists():
            raise ValueError("Google Chrome is not installed on the Mac")
        self.profile.mkdir(mode=0o700, parents=True, exist_ok=True)
        to_chrome, self.writing = os.pipe()
        self.reading, from_chrome = os.pipe()
        for end in (to_chrome, from_chrome):
            os.set_inheritable(end, True)
        # Chrome listens on 3 and answers on 4.
        self.process = subprocess.Popen(
            ["/bin/bash", "-c", f'exec "$0" "$@" 3<&{to_chrome} 4>&{from_chrome}', self.program,
             "--remote-debugging-pipe", f"--user-data-dir={self.profile}", "--no-first-run", "--no-default-browser-check",
             "--autoplay-policy=no-user-gesture-required", "--window-size=1280,900",
             # YouTube loads nothing in a window it takes for hidden, and behind a locked screen each one is
             "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", *self.more, "about:blank"],
            pass_fds=(to_chrome, from_chrome), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        os.close(to_chrome)
        os.close(from_chrome)
        self.count, self.answers, self.arrived = 0, {}, threading.Condition()
        threading.Thread(target=self._listen, args=(self.reading,), daemon=True).start()
        for _ in range(50):
            if pages := self._pages():
                break
            time.sleep(0.1)
        self._attach(pages[0] if pages else self._call("Target.createTarget", session="", url="about:blank")["targetId"])

    def stop(self) -> None:
        """Close the whole window. The next page opens a new one."""
        if self.process and self.process.poll() is None:
            try:
                self._call("Browser.close", session="")
            except (OSError, ValueError):
                pass  # it was quicker than its answer
            try:
                self.process.wait(5)
            except subprocess.TimeoutExpired:
                self.process.terminate()
        self.process, self.order, self.player, self.latest = None, [], "", False

    def _listen(self, reading: int) -> None:
        half = b""
        while data := os.read(reading, 1 << 16):
            *whole, half = (half + data).split(b"\0")
            for message in map(json.loads, whole):
                if "id" in message:
                    with self.arrived:
                        self.answers[message["id"]] = message
                        self.arrived.notify_all()
        os.close(reading)

    def _call(self, method: str, session: str | None = None, **details):
        self.count += 1
        number, session = self.count, self.session if session is None else session
        message = {"id": number, "method": method, "params": details, **({"sessionId": session} if session else {})}
        os.write(self.writing, json.dumps(message).encode() + b"\0")
        with self.arrived:
            if not self.arrived.wait_for(lambda: number in self.answers, 20):
                raise ValueError("The browser did not answer")
            answer = self.answers.pop(number)
        if "error" in answer:
            raise ValueError(f"Browser: {answer['error'].get('message', '')[:150]}")
        return answer["result"]
