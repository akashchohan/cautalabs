"""Runs inside Cauta's own computer and does there what Cauta asks. One JSON line in, one JSON line out, over vsock port 5000.

It also gives the machine its only way to the internet: 127.0.0.1:3128 here leads through vsock port 1080 to the wall on the Mac.
"""

import base64
import json
import os
import pwd
import socket
import socketserver
import subprocess
import threading
import time
from pathlib import Path

HOME = Path("/home/cauta")
OUTBOX = HOME / "outbox"
WAY = "http://127.0.0.1:3128"
ME = {**os.environ, "HOME": str(HOME), "USER": "cauta", "LOGNAME": "cauta", "DISPLAY": ":1", "LANG": "C.UTF-8", "PATH": "/home/cauta/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
      "http_proxy": WAY, "https_proxy": WAY, "HTTP_PROXY": WAY, "HTTPS_PROXY": WAY, "no_proxy": "localhost,127.0.0.1", "NO_PROXY": "localhost,127.0.0.1"}  # fmt: skip
MOST = 20 * 1024 * 1024  # the largest file that may leave


def carry(a: socket.socket, b: socket.socket) -> None:
    try:
        while piece := a.recv(65536):
            b.sendall(piece)
    except OSError:
        pass
    try:
        b.shutdown(socket.SHUT_WR)
    except OSError:
        pass


class Outwards(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        with socket.socket(socket.AF_VSOCK, socket.SOCK_STREAM) as wall:
            try:
                wall.connect((socket.VMADDR_CID_HOST, 1080))
            except OSError:
                return
            back = threading.Thread(target=carry, args=(wall, self.request), daemon=True)
            back.start()
            carry(self.request, wall)
            back.join()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True


def as_cauta(command: list[str], seconds: float = 60, words: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(command, input=words, capture_output=True, text=True, errors="replace", timeout=seconds, env=ME, cwd=HOME, user="cauta", group="cauta", extra_groups=[pwd.getpwnam("cauta").pw_gid])


def run(job: dict) -> dict:
    """A shell command. Its whole group of programs ends after the time, but what it leaves running with & or nohup stays."""
    seconds = max(1, min(600, float(job.get("seconds") or 60)))
    out = Path(f"/tmp/run-{time.monotonic_ns()}")
    with out.open("wb") as file:
        started = subprocess.Popen(["bash", "-lc", job["command"]], stdin=subprocess.DEVNULL, stdout=file, stderr=file, env=ME, cwd=HOME, user="cauta", group="cauta", extra_groups=[pwd.getpwnam("cauta").pw_gid], start_new_session=True)
        try:
            code = started.wait(seconds)
        except subprocess.TimeoutExpired:
            os.killpg(started.pid, 9)
            started.wait()
            code = None
    text = out.read_bytes().decode(errors="replace").strip()
    out.unlink()
    short = text if len(text) <= 9000 else f"{text[:3000]}\n… {len(text) - 9000} characters left out …\n{text[-6000:]}"
    return {"text": short + (f"\nStopped after {seconds:.0f} seconds." if code is None else f"\n(exit code {code})" if code else "") or "Done."}


def look(job: dict) -> dict:
    as_cauta(["scrot", "-o", "-q", str(int(job.get("quality") or 70)), "/tmp/look.jpg"], 10)
    windows = as_cauta(["bash", "-c", "wmctrl -l | cut -d' ' -f5-"], 5).stdout.strip()
    return {"text": f"Windows: {windows or 'none'}. The screen is 1440 wide and 900 high.", "picture": base64.b64encode(Path("/tmp/look.jpg").read_bytes()).decode()}


def act(job: dict) -> dict:
    """Mouse and keys on the desktop."""
    what, to = job["what"], [str(int(job.get("x") or 0)), str(int(job.get("y") or 0))]
    if what in ("click", "double", "right"):
        button, times = ("3" if what == "right" else "1"), ("2" if what == "double" else "1")
        orders = ["mousemove", *to, "click", "--repeat", times, "--delay", "120", button]
    elif what == "scroll":
        orders = [*(["mousemove", *to] if job.get("x") else []), "click", "--repeat", "6", "4" if job.get("words") == "up" else "5"]
    elif what == "type":
        orders = ["type", "--delay", "12", "--", str(job.get("words") or "")]
    elif what == "key":
        orders = ["key", "--", *str(job.get("words") or "").split()]
    else:
        raise ValueError("what: click, double, right, scroll, type or key")
    done = as_cauta(["xdotool", *orders], 60)
    if done.returncode:
        raise ValueError(done.stderr[:200])
    time.sleep(0.7)
    return look(job)


def web(job: dict) -> dict:
    done = as_cauta(["/usr/bin/python3", "/opt/cauta/web.py"], 90, json.dumps(job))
    if done.returncode:
        raise ValueError(done.stderr.strip().splitlines()[-1][:300] if done.stderr.strip() else "The browser did not answer")
    return json.loads(done.stdout)


def music(job: dict) -> dict:
    """Orders for music.py. Only "play" starts it."""
    door = HOME / ".music.sock"
    for attempt in range(40):
        with socket.socket(socket.AF_UNIX) as line:
            try:
                line.connect(str(door))
            except OSError:
                if job["action"] != "play":
                    return {"text": ""}
                if not attempt:
                    with open("/tmp/music.log", "ab") as log:
                        subprocess.Popen(["/usr/bin/python3", "/opt/cauta/music.py"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=ME, cwd=HOME, user="cauta", group="cauta",
                                         extra_groups=[pwd.getpwnam("cauta").pw_gid], start_new_session=True)  # fmt: skip
                time.sleep(0.25)
                continue
            line.sendall(json.dumps(job).encode() + b"\n")
            return json.loads(line.makefile().readline())
    raise ValueError("The music program did not start")


def take(job: dict) -> dict:
    """The only way out for files: what lies in the outbox."""
    file = (OUTBOX / job["name"]).resolve()
    if OUTBOX.resolve() not in file.parents or not file.is_file():
        raise ValueError(f"There is no file {job['name']} in {OUTBOX}")
    if file.stat().st_size > MOST:
        raise ValueError("That file is larger than 20 MB")
    return {"text": file.name, "data": base64.b64encode(file.read_bytes()).decode()}


def put(job: dict) -> dict:
    """A file from the owner's Mac. The way to the internet is already closed then."""
    folder = HOME / "from-mac"
    folder.mkdir(exist_ok=True)
    file = folder / Path(job["name"]).name
    file.write_bytes(base64.b64decode(job["data"]))
    for one in (folder, file):
        os.chown(one, pwd.getpwnam("cauta").pw_uid, pwd.getpwnam("cauta").pw_gid)
    return {"text": f"It is now {file}"}


def ready(job: dict) -> dict:
    if (HOME / ".ready").exists():
        return {"text": "ready", "ready": True}
    log = Path("/var/log/cauta-setup.log")
    return {"text": (log.read_text(errors="replace").strip().splitlines() or [""])[-1][:200] if log.exists() else "beginning", "ready": False}


DO = {"run": run, "look": look, "act": act, "web": web, "music": music, "take": take, "put": put, "ready": ready}


class Asked(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        job = json.loads(self.rfile.readline())
        if abs(time.time() - job.get("now", time.time())) > 2:  # the Mac was asleep
            time.clock_settime(time.CLOCK_REALTIME, job["now"])
        try:
            answer = DO[job["do"]](job)
        except subprocess.TimeoutExpired:
            answer = {"error": "It took too long"}
        except (KeyError, OSError, TypeError, ValueError) as error:
            answer = {"error": str(error)[:300] or type(error).__name__}
        self.wfile.write(json.dumps(answer).encode() + b"\n")


class Doors(socketserver.ThreadingMixIn, socketserver.TCPServer):
    address_family, daemon_threads = socket.AF_VSOCK, True

    def server_bind(self) -> None:
        self.socket.bind(self.server_address)


if __name__ == "__main__":
    threading.Thread(target=Server(("127.0.0.1", 3128), Outwards).serve_forever, daemon=True).start()
    Doors((socket.VMADDR_CID_ANY, 5000), Asked).serve_forever()
