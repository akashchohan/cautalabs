"""Cauta's hands on this Mac. It connects out to the Pi and does what Cauta asks. No libraries needed.

Risky actions (Shortcuts, AppleScript) arrive here only after a Yes on Cauta's page.
While it runs, Cauta is also at http://localhost:8420 on this Mac, where the browser allows the microphone.
"""

from __future__ import annotations  # the Python that comes with macOS is an older one

import base64
import json
import logging
import os
import re
import socket
import subprocess
import threading
import time

import alarm
import diary
import displays
import room
import sound
import talks
import webcam
from browser import BRAVE, MUSIC, Browser, NeedsYes
from ear import Ear
from music import Music
from pendant import Cable
from screen import Screen, is_locked

PI, PORT = os.environ.get("CAUTA_PI", "cauta@rasp5"), 8420
BRIDGE = "exec cauta/.venv/bin/python cauta/core/bridge.py .local/share/cauta/mac.sock"


chrome = Browser()
window = Browser(BRAVE, MUSIC) if os.path.exists(BRAVE) else chrome
music = Music(window)
screen = Screen(chrome, music)
waker = alarm.Alarm(screen)


def to_front(pid: int) -> None:
    """macOS lets a background program do this only through its own scripting."""
    subprocess.run(["osascript", "-l", "JavaScript", "-e",
                    f"ObjC.import('AppKit'); $.NSRunningApplication.runningApplicationWithProcessIdentifier({pid}).activateWithOptions(3)"],
                   capture_output=True, timeout=5)  # fmt: skip


chrome.front = window.front = to_front


def run(*command: str, text: str | None = None, seconds: int = 50) -> str:
    done = subprocess.run(command, input=text, capture_output=True, text=True, timeout=seconds)
    if done.returncode:
        raise ValueError(done.stderr.strip()[:300] or "It did not work")
    return done.stdout.strip()


def script(words: str) -> str:
    return run("osascript", "-", text=words)


def open_it(target: str) -> str:
    if re.match(r"https?://", target):
        if screen.profile:  # in the owner's own Chrome profile, not wherever macOS would open it
            return screen.do({"action": "tab", "way": "new", "words": target, "brief": True})["text"]
        run("open", target)
    elif re.fullmatch(r"[\w .&+'()-]{1,60}", target) and not target.startswith("-"):
        run("open", "-a", target)
        screen.opened = time.monotonic()
    else:
        raise ValueError("That is not an app's name or a web address")
    return f"Opened {target}."


def is_open(app: str) -> bool:
    return subprocess.run(["pgrep", "-x", app], capture_output=True).returncode == 0


def loudness() -> int | None:
    """None when the Mac cannot change this speaker, as with many screens."""
    return sound.volume()


asked = 60  # the last volume asked for, to go back to after a mute in the players


def in_players(level: int) -> str:
    """Change the players themselves, for a speaker the Mac cannot change."""
    done = []
    for app in ("Spotify", "Music"):
        if is_open(app):
            script(f'tell application "{app}" to set sound volume to {level}')
            done.append(app)
    if any([one.volume(level) for one in {chrome, music}]):
        done.append("Cauta's browser")
    if not done:
        raise ValueError("The Mac cannot change the volume of this speaker, and no player is open. Use the speaker's own buttons")
    return f"The Mac cannot change this speaker, so {' and '.join(done)} now plays at {level}%."


def media(action: str, percent: float | None = None, words: str = "") -> str:
    global asked
    waker.stop()  # a wake-up song does not go on rising once you have said something about the sound
    if action == "volume":
        asked = max(0, min(100, round(float(percent))))
        now = sound.volume(asked)
        return in_players(asked) if now is None else f"Volume is {now}%."
    if action in ("louder", "quieter"):
        level = asked if (now := loudness()) is None else now
        return media("volume", level + (15 if action == "louder" else -15))
    if action in ("mute", "unmute"):
        if loudness() is None:
            return in_players(0 if action == "mute" else asked)
        script(f"set volume output muted {'true' if action == 'mute' else 'false'}")
        return "Muted." if action == "mute" else "Sound is on."
    if action in ("microphone", "speaker"):
        return f"The Mac now uses {sound.use(action, words)} as its {action}." if words else f"It uses {sound.current(action)}. There are: {', '.join(sound.devices(action))}."
    words = {"play_pause": "playpause", "play": "play", "pause": "pause", "next": "next track", "previous": "previous track"}[action]
    playing = [app for app in ("Spotify", "Music") if is_open(app) and script(f'tell application "{app}" to player state as string') == "playing"]
    if not playing:
        locked = is_locked()
        if (locked or screen.rests and action in ("play", "play_pause")) and (done := screen.media_unseen(action)):
            return done
        if (music.latest or locked) and (done := music.media(action)):
            return done
        if not locked and (done := screen.media(action)):
            return done
    for app in playing or ("Spotify", "Music"):
        if is_open(app):
            script(f'tell application "{app}" to {words}')
            return f"Done in {app}."
    if action in ("play_pause", "pause") and any([one.pause(only=action == "pause") for one in {chrome, music}]):
        return "Done in Cauta's browser."
    if action in ("next", "previous"):
        return f"What is open has no {action} one. Play something like it instead, by the same singer or close to what they had on."
    if is_locked():
        return "Cauta plays nothing now. Something the user opened in their own Chrome can only be paused with the screen unlocked, but its volume can be changed."
    return "Nothing is open that plays music or a video."


def status() -> str:
    locked = is_locked()
    front = run("sh", "-c", 'lsappinfo info -only name "$(lsappinfo front)"').partition("=")[2].strip().strip('"') or "unknown"
    apps = re.findall(r'^\s*\d+\) "([^"]+)"', run("lsappinfo", "list"), re.MULTILINE)
    battery = re.search(r"\d+%; [\w ]+", run("pmset", "-g", "batt"))
    level = loudness()
    shortcuts = run("shortcuts", "list").splitlines()
    return (
        f"{'The screen is locked. ' if locked else f'Front app: {front}. '}Battery: {battery[0] if battery else 'none'}. "
        f"Microphone: {sound.current('microphone')}. Speaker: {sound.current('speaker')}. Volume: {'set on the speaker itself, the Mac cannot read or change it' if level is None else f'{level}%'}.\n"
        f"Open: {', '.join(sorted(set(apps))[:40])}\nShortcuts: {', '.join(shortcuts[:80]) or 'none'}"
    )


def notify(text: str) -> str:
    """A notification from Cauta. The words are passed as data, never as part of the script."""
    run("osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Cauta" sound name "Glass"', "-e", "end run", text[:200])
    return "Shown."


def keep(text: str) -> str:
    """Something sent here from another device: on the clipboard, with a note. A web address opens."""
    if re.fullmatch(r"https?://\S+", text.strip()):
        return open_it(text.strip())
    run("pbcopy", text=text)
    notify("On your clipboard: " + " ".join(text.split())[:120])
    return "It is on your Mac's clipboard."


def screens(job: dict) -> str:
    """On, off, or how bright. Unlocking stays with the owner: no password is kept here or typed."""
    percent, by = job.get("percent"), float(job.get("by") or 0)
    if job["way"] == "off":
        return displays.off()
    if job["way"] == "bright":
        return displays.brightness(None if percent is None else float(percent), by)
    said = displays.on(None if percent is None else float(percent))
    run("open", "-a", "Cauta")  # its start page has the weather, the day and where you left off. Behind the lock it waits there
    if is_locked():
        return said + " The Mac is still locked, only the user can unlock it."
    return said


def shortcut(name: str, input: str = "") -> str:
    if name not in run("shortcuts", "list").splitlines():
        raise ValueError(f"There is no Shortcut called {name}")
    return run("shortcuts", "run", name, *(["--input-path", "-"] if input else []), text=input) or "Done."


lender, ear, cable = webcam.Lender(), Ear(), Cable()
ACTIONS = {
    "open": lambda job: open_it(job["target"]),
    "media": lambda job: media(job["action"], job.get("percent"), str(job.get("words") or "")),
    "play": lambda job: screen.play(job["words"]),
    "status": lambda job: status(),
    "screens": screens,
    "last_steps": lambda job: json.dumps(alarm.last_steps()),
    "wake_song": lambda job: waker.ring(str(job.get("words") or ""), float(job.get("percent") or 45)),
    "shortcut": lambda job: shortcut(job["name"], job.get("input", "")),
    "applescript": lambda job: script(job["script"]) or "Done.",
    "notify": lambda job: notify(job["text"]),
    "keep": lambda job: keep(str(job["text"])),
    "wants": lambda job: lender.wants(bool(job.get("known")), bool(job.get("lend"))),
    "call": lambda job: webcam.call(bool(job.get("app"))),  # which app you are in a call with
    "diary": lambda job: json.dumps(diary.look()),
    "to_drive": lambda job: diary.to_drive(str(job["name"]), str(job["words"])),
    "room": room.do,  # Cauta's own computer
    "talk": talks.keep,  # a recorded talk, piece by piece
    "browser": chrome.do,  # gives text, and sometimes a picture
    "screen": screen.do,  # the same, for every other app
    "may": lambda job: {"text": json.dumps(screen.may(bool(job.get("ask"))))},
    "now": lambda job: "\n".join(part for part in (screen.now(), chrome.now(), music.now()) if part),  # what “that page” means
}


def main() -> None:
    while True:
        try:
            address = socket.gethostbyname(PI.rpartition("@")[2])  # the Pi's Tailscale address
        except OSError:
            time.sleep(5)
            continue
        tunnel = ["-L", f"127.0.0.1:{PORT}:{address}:{PORT}"]
        options = ["-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2"]
        line = subprocess.Popen(
            ["ssh", "-T", *options, *tunnel, PI, BRIDGE], stdin=subprocess.PIPE, stdout=subprocess.PIPE
        )
        writing = threading.Lock()

        def tell(number: int, answer: dict, line=line, writing=writing) -> None:
            try:
                with writing:
                    line.stdin.write(json.dumps({"id": number, **answer}).encode() + b"\n")
                    line.stdin.flush()
            except (OSError, ValueError):  # the line to the Pi is gone
                ear.leave(number)
                cable.leave(number)

        def work(job: dict) -> None:
            start = time.perf_counter()
            screen.profile = str(job.get("profile", screen.profile))
            try:
                result = ACTIONS[job["do"]](job)
                answer = result if isinstance(result, dict) else {"text": result}
            except NeedsYes as question:
                answer = {"needs_yes": str(question), "always": question.always}
            except subprocess.TimeoutExpired:
                answer = {"error": "The Mac took too long"}
            except subprocess.CalledProcessError as error:
                answer = {"error": f"{str(error.cmd[0])[:40]} did not work on the Mac"}
            except (KeyError, TypeError, ValueError, OSError) as error:
                answer = {"error": str(error) or "It did not work"}
            if job.get("do") not in ("call", "now", "may", "wants", "diary", "to_drive", "talk", "room", "last_steps"):  # asked all the time
                logging.info("%s: %.0f ms", job.get("do"), (time.perf_counter() - start) * 1000)
            tell(job["id"], answer)

        for words in line.stdout:
            job = json.loads(words)
            if "room" in job:  # the webcam's microphone, for the app that wants it
                lender.play(base64.b64decode(job["room"]))
            elif job.get("do") == "ear":  # the reSpeaker on this Mac's cable, until "skip"
                ear.listen(job["id"], lambda news, number=job["id"], tell=tell: tell(number, news))
            elif job.get("do") == "pendant":  # the pendant on this Mac's cable, until "skip"
                cable.listen(job["id"], lambda news, number=job["id"], tell=tell: tell(number, news))
            elif "to_pendant" in job:
                cable.write(base64.b64decode(job["to_pendant"]))
            elif job.get("skip"):
                ear.leave(job["id"])
                cable.leave(job["id"])
            elif "do" in job:
                threading.Thread(target=work, args=(job,), daemon=True).start()
        lender.stop()
        ear.leave()
        cable.leave()
        line.wait()
        time.sleep(3)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    main()
