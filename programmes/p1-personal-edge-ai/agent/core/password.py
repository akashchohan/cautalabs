"""The owner's password. Only a scrambled fingerprint is kept; it cannot be turned back.

Set or change it, typing it yourself:  .venv/bin/python -m core.password
"""

import base64
import getpass
import hashlib
import hmac
import json
import os
import time
from pathlib import Path

SHORTEST = 8
TRIES = 5
LOCKED_SECONDS = 60


def _scramble(password: str, salt: bytes) -> bytes:
    # scrypt is slow and needs 16 MB on purpose, which makes guessing expensive.
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def save_password(file: Path, password: str) -> None:
    salt = os.urandom(16)
    kept = {"salt": salt, "hash": _scramble(password, salt)}
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fresh = file.with_suffix(".new")
    fresh.unlink(missing_ok=True)
    with open(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump({k: base64.b64encode(v).decode() for k, v in kept.items()}, out)
    fresh.replace(file)


def is_right_password(file: Path, given: str) -> bool:
    try:
        kept = {k: base64.b64decode(v) for k, v in json.loads(file.read_text()).items()}
    except FileNotFoundError:
        return False
    return hmac.compare_digest(_scramble(given, kept["salt"]), kept["hash"])


class Guard:
    """After 5 wrong tries from one device, that device has to wait a minute."""

    def __init__(self):
        self.wrong: dict[str, list[float]] = {}

    def is_locked(self, device: str) -> bool:
        recent = [t for t in self.wrong.get(device, []) if time.monotonic() - t < LOCKED_SECONDS]
        self.wrong[device] = recent
        return len(recent) >= TRIES

    def note_wrong(self, device: str) -> None:
        self.wrong.setdefault(device, []).append(time.monotonic())

    def forget(self, device: str) -> None:
        self.wrong.pop(device, None)


def main() -> None:
    from core.settings import password_file

    first = getpass.getpass("New Cauta password (nothing shows while you type): ")
    if len(first) < SHORTEST:
        raise SystemExit(f"Use at least {SHORTEST} characters. Nothing was changed.")
    if getpass.getpass("Type it again: ") != first:
        raise SystemExit("They were different. Nothing was changed.")
    save_password(password_file(), first)
    print("Saved. You can log in to Cauta with it now.")


if __name__ == "__main__":
    main()
