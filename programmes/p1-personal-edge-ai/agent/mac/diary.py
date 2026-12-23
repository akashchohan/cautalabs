"""For the owner's own diary: what is in front on this Mac right now. Only the app's name, and for a tab in Chrome its
title, its site and the words searched for. Never the whole address, and nothing at all from private windows."""

import ctypes
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SEARCHES = {"google": "q", "bing": "q", "duckduckgo": "q", "ecosia": "q", "youtube": "search_query", "wikipedia": "search", "amazon": "k", "github": "q"}
# Of these only "Chrome" is noted: money, health, signing in, mail and messages.
SECRET = re.compile(r"bank|paypal|stripe|revolut|monzo|starling|wise\.com|barclays|hsbc|lloyds|natwest|santander|klarna|coinbase|binance|\bnhs\b|health|clinic|therap|porn|xxx|dating|tinder"
                    r"|accounts\.|login|signin|sign-in|oauth|\bauth|password|vault|\bmail\.|outlook\.|web\.whatsapp|messenger|telegram|messages\.", re.I)  # fmt: skip
TAB = """function run([pid]) {
  const app = Application(Number(pid)), w = app.windows[0];
  if (w.mode() === "incognito") return JSON.stringify({ hidden: true });
  const tab = w.activeTab;
  return JSON.stringify({ title: tab.title() || "", address: tab.url() || "" });
}"""


def idle() -> float:
    """Seconds since the last key, click or movement."""
    events = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    events.CGEventSourceSecondsSinceLastEventType.restype = ctypes.c_double
    return events.CGEventSourceSecondsSinceLastEventType(ctypes.c_int32(1), ctypes.c_uint32(0xFFFFFFFF))


def page(title: str, address: str) -> dict:
    """What may be noted of a web page."""
    parts = urlsplit(address)
    site = (parts.hostname or "").removeprefix("www.")
    if parts.scheme not in ("http", "https") or SECRET.search(f"{site}{parts.path}") or SECRET.search(title):
        return {}
    if site == "localhost" or re.fullmatch(r"[\d.]+", site):
        return {"site": "this Mac"}
    key = next((key for name, key in SEARCHES.items() if name in site.split(".")), None)
    words = " ".join(parse_qs(parts.query).get(key, [""])[0].split())[:120] if key else ""
    title = re.sub(r"^\(\d+\+?\) ", "", " ".join(title.split()))  # "(3) YouTube": the number only counts messages
    title = re.sub(r" [-|–—] (Google Search|YouTube|Google Chrome)$", "", title)
    return {"site": site, "title": title[:140], **({"search": words} if words else {})}


def look() -> dict:
    found = subprocess.run(["sh", "-c", 'lsappinfo info -only name,pid "$(lsappinfo front)"'], capture_output=True, text=True, timeout=5).stdout
    app, pid = re.search(r'^"([^"]*)" ASN', found, re.M), re.search(r"\bpid = (\d+)", found)
    seen = {"idle": round(idle()), "app": app[1] if app else ""}
    if seen["app"] == "Google Chrome" and pid and seen["idle"] < 120:
        done = subprocess.run(["osascript", "-l", "JavaScript", "-e", TAB, pid[1]], capture_output=True, text=True, timeout=5)
        tab = json.loads(done.stdout) if done.returncode == 0 and done.stdout.strip() else {"hidden": True}
        if not tab.get("hidden"):
            seen |= page(tab["title"], tab["address"])
    return seen


def to_drive(name: str, text: str) -> str:
    """One readable page in the folder "Cauta" of the owner's Google Drive, where the Drive app keeps it on this Mac."""
    if not re.fullmatch(r"(Memory|Files|Conversations|Diary)/\w[\w .,'()-]{0,80}\.(md|txt|csv)", name):
        raise ValueError("That is not a page of Cauta's")
    drive = next(iter(sorted(Path.home().glob("Library/CloudStorage/GoogleDrive-*/My Drive"))), None)
    if not drive:
        raise ValueError("Google Drive is not set up on this Mac")
    file = drive / "Cauta" / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    return "Saved."
