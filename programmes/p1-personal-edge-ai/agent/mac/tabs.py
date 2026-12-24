"""The tabs of the owner's own browsers: which are open and in which window, go to one, close one, open a new one.
Done at once by macOS."""

from __future__ import annotations

import json
import re
import subprocess
from difflib import SequenceMatcher

# Chrome counts its tabs from 1, and its windows have an active tab; Safari has a current tab. A window is named by its
# id, because the order of the windows changes whenever one comes to the front.
CODE = """function run([name, pid, way, id, at, address]) {
  const app = Application(Number(pid) || name), safari = name === "Safari", out = [];
  if (!pid && !app.running()) return "[]";
  const windows = app.windows().filter(w => { try { return w.tabs.length > 0 } catch { return false } });
  const w = windows.find(w => String(w.id()) === id) || windows[0], t = Number(at) - 1;
  const show = n => { if (safari) w.currentTab = w.tabs[n]; else w.activeTabIndex = n + 1; w.index = 1; };
  if (way === "new") {
    if (!w) {
      safari ? app.Document().make() : app.Window().make();
      if (address) { const first = app.windows[0]; (safari ? first.currentTab : first.activeTab).url = address; }
      return "[]";
    }
    w.tabs.push(app.Tab(address ? { url: address } : {}));
    show(w.tabs.length - 1);
    return "[]";
  }
  if (way === "close") { w.tabs[t].close(); return "[]"; }
  if (way === "switch") { show(t); return "[]"; }
  if (way === "go") { w.tabs[t].url = address; show(t); return "[]"; }
  windows.forEach((w, i) => {
    const titles = safari ? w.tabs.name() : w.tabs.title(), links = w.tabs.url(), now = safari ? w.currentTab.index() : w.activeTabIndex(), b = w.bounds(), ids = w.tabs.id();
    titles.forEach((title, t) => out.push({ number: out.length + 1, title: title || "", address: links[t] || "", front: t + 1 === now,
      window: i + 1, id: String(w.id()), tab: String(ids[t]), at: t + 1, name: w.name(), box: [b.x, b.y, b.width, b.height] }));
  });
  return JSON.stringify(out);
}"""
BROWSERS = ("Safari", "Google Chrome")
PLACES = {word: i for i, words in enumerate(("first 1st", "second 2nd", "third 3rd", "fourth 4th", "fifth 5th", "sixth 6th", "seventh 7th", "eighth 8th")) for word in words.split()}
EMPTY = {"the", "tab", "page", "one", "my", "that", "this", "of", "to", "in", "a", "video", "song"}  # they fit any tab or none


def ask(browser: str, pid: int = 0, way: str = "", tab: dict | None = None, address: str = "") -> list[dict]:
    """With its process number, the owner's Chrome is never mixed up with Cauta's own. tab: one from the list."""
    where = [str(tab["id"]), str(tab["at"])] if tab else ["", ""]
    done = subprocess.run(["osascript", "-l", "JavaScript", "-e", CODE, browser, str(pid or ""), way, *where, address], capture_output=True, text=True, timeout=8)
    if done.returncode:
        raise ValueError(f"{browser} did not answer: {done.stderr.strip()[-160:]}")
    return json.loads(done.stdout or "[]")


def pick(tabs: list[dict], wish: str) -> dict:
    """The tab that is meant: a number of the list, third, next, previous, last, the one in front (empty), or words from
    its title or address."""
    if not tabs:
        raise ValueError("That browser has no open tab")
    wish = wish.strip().lower()
    now = next((tab for tab in tabs if tab["front"]), tabs[0])
    same = [tab for tab in tabs if tab["window"] == now["window"]]
    if wish in ("", "this", "front"):
        return now
    if wish in ("next", "previous", "last"):
        return same[-1] if wish == "last" else same[(same.index(now) + (1 if wish == "next" else -1)) % len(same)]
    place = PLACES.get(wish.removeprefix("the ").removesuffix(" tab").strip())
    if place is not None:  # counted in the window they look at, as a person counts
        if place < len(same):
            return same[place]
        raise ValueError(f"The window in front has only {len(same)} tabs")
    if wish.isdigit() and 1 <= int(wish) <= len(tabs):
        return tabs[int(wish) - 1]
    for fits in (lambda tab: wish in tab["title"].lower(), lambda tab: wish.replace(" ", "") in tab["address"].lower()):
        if found := [tab for tab in tabs if fits(tab)]:
            return found[0]
    words = [word for word in re.findall(r"\w+", wish) if word not in EMPTY]
    scores = [sum(word in f"{tab['title']} {tab['address']}".lower() for word in words) for tab in tabs]
    if words and max(scores) > len(words) / 2:
        return tabs[scores.index(max(scores))]
    # Misheard by a letter: "argus" is Argos.
    alike = [max((SequenceMatcher(None, wish, word).ratio() for word in re.findall(r"\w{4,}", f"{tab['title']} {tab['address']}".lower())), default=0) for tab in tabs]
    if len(words) == 1 and len(wish) > 3 and max(alike) >= 0.8:
        return tabs[alike.index(max(alike))]
    raise ValueError(f"No tab fits “{wish}”")
