"""The tabs of the owner's own browsers: which are open, go to one, close one, open a new one. Done at once by macOS."""

import json
import subprocess

# Chrome counts its tabs from 1, and its windows have an active tab; Safari has a current tab.
CODE = """function run([name, pid, way, goal, address]) {
  const app = Application(Number(pid) || name), safari = name === "Safari", out = [];
  if (!pid && !app.running()) return "[]";
  const windows = app.windows().filter(w => { try { return w.tabs.length > 0 } catch { return false } });
  let count = 0;
  if (way === "new") {
    if (!windows.length) { safari ? app.Document().make() : app.Window().make(); }
    const w = windows[0] || app.windows[0], tab = app.Tab(address ? { url: address } : {});
    if (windows.length) { w.tabs.push(tab); if (safari) w.currentTab = w.tabs[w.tabs.length - 1]; else w.activeTabIndex = w.tabs.length; }
    else if (address) { (safari ? w.currentTab : w.activeTab).url = address; }
    return "[]";
  }
  windows.forEach((w, i) => {
    const titles = safari ? w.tabs.name() : w.tabs.title(), links = w.tabs.url(), now = (safari ? w.currentTab.index() : w.activeTabIndex());
    titles.forEach((title, t) => {
      count += 1;
      out.push({ number: count, title: title || "", address: links[t] || "", front: t + 1 === now, window: i + 1, name: w.name() });
      if (String(count) !== goal) return;
      if (way === "close") w.tabs[t].close();
      if (way === "switch") { if (safari) w.currentTab = w.tabs[t]; else w.activeTabIndex = t + 1; w.index = 1; }
    });
  });
  return JSON.stringify(out);
}"""
BROWSERS = ("Safari", "Google Chrome")


def ask(browser: str, pid: int = 0, way: str = "", goal: str = "", address: str = "") -> list[dict]:
    """With its process number, the owner's Chrome is never mixed up with Cauta's own."""
    done = subprocess.run(["osascript", "-l", "JavaScript", "-e", CODE, browser, str(pid or ""), way, goal, address], capture_output=True, text=True, timeout=8)
    if done.returncode:
        raise ValueError(f"{browser} did not answer: {done.stderr.strip()[-160:]}")
    return json.loads(done.stdout or "[]")


def pick(tabs: list[dict], wish: str) -> dict:
    """The tab that is meant: a number, next, previous, the one in front (empty), or words from its title or address."""
    if not tabs:
        raise ValueError("That browser has no open tab")
    wish = wish.strip().lower()
    now = next((i for i, tab in enumerate(tabs) if tab["front"]), 0)
    if wish in ("", "this", "front"):
        return tabs[now]
    if wish in ("next", "previous", "last"):
        same = [tab for tab in tabs if tab["window"] == tabs[now]["window"]]
        at = same.index(tabs[now])
        return same[-1] if wish == "last" else same[(at + (1 if wish == "next" else -1)) % len(same)]
    if wish.isdigit() and 1 <= int(wish) <= len(tabs):
        return tabs[int(wish) - 1]
    for fits in (lambda tab: wish in tab["title"].lower(), lambda tab: wish.replace(" ", "") in tab["address"].lower(),
                 lambda tab: all(word in f"{tab['title']} {tab['address']}".lower() for word in wish.split())):  # fmt: skip
        if found := [tab for tab in tabs if fits(tab)]:
            return found[0]
    raise ValueError(f"No tab fits “{wish}”")
