"""The things the Pi itself can do. Each one is a fixed command written here."""

import asyncio
from datetime import datetime

# Lists, not sentences: no terminal reads them, so typed text can never add to them.
PI_ACTIONS = {"uptime": ["uptime", "-p"]}
LONGEST_SECONDS = 10


def clock(action: str, now: datetime) -> str:
    return f"It's {now:%-I:%M %p}." if action == "time" else f"It's {now:%A}, {now.day} {now:%B}."


async def run_on_pi(action: str) -> str:
    if action in ("time", "date"):
        return clock(action, datetime.now())
    try:
        process = await asyncio.create_subprocess_exec(
            *PI_ACTIONS[action],
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except OSError as error:
        return f"Could not start: {error}"
    try:
        output, _ = await asyncio.wait_for(process.communicate(), LONGEST_SECONDS)
    except TimeoutError:
        process.kill()
        await process.wait()
        return f"Stopped: it took longer than {LONGEST_SECONDS} seconds"
    text = output.decode(errors="replace").strip()
    return text if process.returncode == 0 else f"Failed: {text}"
