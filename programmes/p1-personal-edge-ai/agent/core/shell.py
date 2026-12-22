"""Run a command on the Pi for a model, in a closed room (bubblewrap).

It can use the Pi's programs, the internet and its own work folder (the owner's files). It cannot see
Cauta's database, password, logins, keys or running programs, and it cannot use sudo.
"""

import asyncio
from pathlib import Path

LONGEST = 60  # seconds
ROOM = [
    "bwrap", "--ro-bind", "/", "/", "--tmpfs", "/home", "--tmpfs", "/root", "--tmpfs", "/run", "--tmpfs", "/tmp",
    "--tmpfs", "/var/tmp", "--tmpfs", "/etc/cauta", "--ro-bind-try", "/run/systemd/resolve", "/run/systemd/resolve",
    "--proc", "/proc", "--dev", "/dev", "--unshare-pid", "--unshare-ipc", "--unshare-uts", "--new-session",
    "--die-with-parent", "--clearenv", "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin",
    "--setenv", "HOME", "/home/work", "--setenv", "LANG", "C.UTF-8",
]  # fmt: skip


async def run_in_room(command: str, work: Path, internet: bool = True) -> str:
    wall = [] if internet else ["--unshare-net"]
    try:
        process = await asyncio.create_subprocess_exec(
            *ROOM, *wall, "--bind", str(work), "/home/work", "--chdir", "/home/work", "bash", "-c", command,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )  # fmt: skip
    except OSError:
        return "The closed room for commands (bubblewrap) is not installed here."
    try:
        output, _ = await asyncio.wait_for(process.communicate(), LONGEST)
    except TimeoutError:
        return f"Stopped after {LONGEST} seconds."
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    text = output.decode(errors="replace").strip()
    return (text[-8000:] or "Done.") + (f"\n(exit code {process.returncode})" if process.returncode else "")
