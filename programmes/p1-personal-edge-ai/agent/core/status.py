"""What the status panel shows. Everything here is looked up, never assumed."""

import asyncio
import json
import time
from pathlib import Path

HEAT = Path("/sys/class/thermal/thermal_zone0/temp")
KEEP_SECONDS = 60
_sign_in: tuple[float, dict] | None = None


async def claude_sign_in(program: Path) -> dict:
    """Ask Claude Code itself whether it is signed in. Its login file is never opened."""
    global _sign_in
    if _sign_in and time.monotonic() - _sign_in[0] < KEEP_SECONDS:
        return _sign_in[1]
    try:
        process = await asyncio.create_subprocess_exec(
            program, "auth", "status",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )  # fmt: skip
    except OSError:
        return {"state": "not installed"}
    try:
        output, _ = await asyncio.wait_for(process.communicate(), 10)
        report = json.loads(output)
    except (TimeoutError, ValueError):
        if process.returncode is None:
            process.kill()
            await process.wait()
        return {"state": "unknown"}
    # The report also holds an email address and team name. Those are left out on purpose.
    found = {
        "state": "ready" if report.get("loggedIn") else "signed out",
        "plan": report.get("subscriptionType"),
        "ends": report.get("loginExpiresAt"),
    }
    _sign_in = (time.monotonic(), found)
    return found


def pi_heat() -> float | None:
    try:
        return round(int(HEAT.read_text()) / 1000, 1)
    except (OSError, ValueError):
        return None
