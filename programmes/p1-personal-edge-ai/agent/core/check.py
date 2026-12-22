"""What the Mac app's setup window asks over SSH: is everything on the Pi ready? Run with: python -m core.check"""

import asyncio
import json
from pathlib import Path

from core.status import claude_sign_in, gemini_sign_in

PROGRAMS = Path.home() / ".local/bin"


async def main() -> None:
    service = await asyncio.create_subprocess_exec("systemctl", "is-active", "--quiet", "cauta")
    claude, gemini, running = await asyncio.gather(
        claude_sign_in(PROGRAMS / "claude"), gemini_sign_in(PROGRAMS / "agy"), service.wait()
    )
    cameras = [file.name for file in Path("/dev/v4l/by-id").glob("*index0")] if Path("/dev/v4l/by-id").exists() else []
    print(json.dumps({
        "service": running == 0,
        "claude": claude["state"] == "ready",
        "gemini": gemini["state"] == "signed in",
        "codex": (PROGRAMS / "codex").exists(),
        "camera": bool(cameras),
    }))  # fmt: skip


asyncio.run(main())
