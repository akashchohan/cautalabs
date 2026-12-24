"""Music and videos inside Cauta's own computer: one Brave window, steered like Cauta's window on the Mac (mac/browser.py).
Its sound comes out of the Mac's speakers. guest.py starts this program when it is needed and passes the orders on.
"""

import json
import os
import socketserver
import time
from pathlib import Path

from browser import Browser

HOME = Path("/home/cauta")
DOOR = HOME / ".music.sock"
NOW = "(v => document.querySelector('.ytp-error')?.checkVisibility() ? `stopped by YouTube: ${document.title}` : v ? `${v.paused ? 'paused' : 'playing'}: ${document.title.replace(/ - YouTube$/, '')}` : '')(document.querySelector('video'))"
# A small picture is enough where nobody looks, and it keeps the processor cool.
brave = Browser("/usr/bin/brave-browser", HOME / ".config/cauta-music", ("--proxy-server=http://127.0.0.1:3128", "--window-size=700,560", "--window-position=20,40"))


def now() -> str:
    if not brave.process or brave.process.poll() is not None:
        return ""
    with brave.lock:
        return brave._run(NOW)


def work(job: dict) -> str | bool:
    what = job["action"]
    if what == "play":
        for _ in range(40):  # the desktop may still be starting
            if os.path.exists("/tmp/.X11-unix/X1"):
                break
            time.sleep(0.25)
        return brave.do({"action": "play", "words": job["words"]})["text"]
    if what == "media":
        return brave.media(job["wish"])
    if what == "volume":
        return brave.volume(int(job["percent"]))
    if what == "now":
        return now()
    raise ValueError("Unknown order for the music")


class Asked(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        try:
            answer = {"text": work(json.loads(self.rfile.readline()))}
        except (KeyError, OSError, ValueError) as error:
            answer = {"error": str(error)[:300] or type(error).__name__}
        self.wfile.write(json.dumps(answer).encode() + b"\n")


class Door(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


if __name__ == "__main__":
    DOOR.unlink(missing_ok=True)
    Door(str(DOOR), Asked).serve_forever()
