"""What the status panel shows. Everything here is looked up, never assumed."""

import asyncio
import json
import time
from pathlib import Path

from core.backends import clean_environment

HEAT = Path("/sys/class/thermal/thermal_zone0/temp")
KEEP_SECONDS = 60
_kept: dict[str, tuple[float, dict]] = {}


async def _ask(program: Path, *words: str) -> tuple[int, bytes] | None:
    """Run a program briefly. None means it is not installed or did not answer."""
    try:
        process = await asyncio.create_subprocess_exec(
            program, *words,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env=clean_environment(),
        )  # fmt: skip
    except OSError:
        return None
    try:
        output, _ = await asyncio.wait_for(process.communicate(), 10)
    except TimeoutError:
        process.kill()
        await process.wait()
        return None
    return process.returncode, output


async def claude_sign_in(program: Path) -> dict:
    """Ask Claude Code itself whether it is signed in. Its login file is never opened."""
    if "claude" in _kept and time.monotonic() - _kept["claude"][0] < KEEP_SECONDS:
        return _kept["claude"][1]
    answer = await _ask(program, "auth", "status")
    if answer is None:
        return {"state": "not installed"}
    try:
        report = json.loads(answer[1])
    except ValueError:
        return {"state": "unknown"}
    # The report also holds an email address and team name. Those are left out on purpose.
    found = {
        "state": "ready" if report.get("loggedIn") else "signed out",
        "plan": report.get("subscriptionType"),
        "ends": report.get("loginExpiresAt"),
    }
    _kept["claude"] = (time.monotonic(), found)
    return found


async def gemini_sign_in(program: Path) -> dict:
    if "gemini" in _kept and time.monotonic() - _kept["gemini"][0] < KEEP_SECONDS:
        return _kept["gemini"][1]
    answer = await _ask(program, "login", "--status")
    if answer is None:
        return {"state": "not installed"}
    found = {"state": "signed in" if answer[0] == 0 else "signed out"}
    _kept["gemini"] = (time.monotonic(), found)
    return found


def pi_heat() -> float | None:
    try:
        return round(int(HEAT.read_text()) / 1000, 1)
    except (OSError, ValueError):
        return None
