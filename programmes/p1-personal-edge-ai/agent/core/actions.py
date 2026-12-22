"""The things the Pi itself can do. Each one is a fixed command written here."""

import asyncio

# Lists, not sentences: no terminal reads them, so typed text can never add to them.
PI_ACTIONS = {"uptime": ["uptime", "-p"]}
LONGEST_SECONDS = 10


async def run_on_pi(action: str) -> str:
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
