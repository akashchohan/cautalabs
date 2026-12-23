"""Ask Gemini, by running Google's official Antigravity program once per question.

Antigravity signs in by itself. Cauta never reads its login file.
"""

import asyncio
import json
import time
from collections.abc import Callable
from pathlib import Path

from core.backends import HEARING, LATEST, LONGEST_SECONDS, RESEARCH, SHOWING, SPEAKING, TOOLS_HELP, Answer, BackendError, Tell, clean_environment

# Web search and Cauta's own tools are allowed. Files and programs are refused. Anything
# not named here needs a yes, and without a person to ask, Antigravity refuses it.
HOME = Path.home()
OWN = HOME / ".gemini/antigravity-cli"  # it saves each camera photo under brain/ and opens it there
PRIVATE = [
    "/etc", "/proc", "/run", "/var", HOME / "cauta", HOME / ".local", HOME / ".claude", HOME / ".claude.json",
    HOME / ".ssh", HOME / ".gemini/config", OWN / "antigravity-oauth-token-unified",
    OWN / "antigravity-oauth-token-unified-session", OWN / "conversations",
]  # fmt: skip
DENIED = ["command(*)", "write_file(*)", "execute_url(*)", "download_url(*)"]
DENIED += [f"read_file({place})" for place in PRIVATE]
SETTINGS = json.dumps(
    {"permissions": {"deny": DENIED, "allow": ["mcp(cauta/*)", f"read_file({OWN / 'brain'})"]}}
)
NAMES = {"helium": "gemini-helium", "hydrogen": "gemini-4-hydrogen"}  # from `agy models`, 2026-12-22
STYLE = (
    "(You are answering through Cauta, a personal assistant. Use plain words, with the answer "
    "first. " + SPEAKING + LATEST + RESEARCH + SHOWING + "If you searched the web, end with a line 'Sources:' and markdown links. "
    + HEARING + TOOLS_HELP + ")\n\n"
)


class Gemini:
    def __init__(self, program: Path, folder: Path, session: str, save_session: Callable[[str], None]):
        self.program = program
        self.folder = folder
        self.session = session
        self.save_session = save_session
        self.one_at_a_time = asyncio.Lock()
        self.process: asyncio.subprocess.Process | None = None
        self.interrupted = False

    async def connect_tools(self, command: list[str]) -> None:
        """Tell Antigravity about Cauta's tools. Saying it again changes nothing."""
        try:
            process = await asyncio.create_subprocess_exec(
                self.program, "mcp", "add", "cauta", "--", *command,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                env=clean_environment(),
            )  # fmt: skip
            await asyncio.wait_for(process.wait(), 20)
        except (OSError, TimeoutError):
            pass  # Gemini still answers, only without the camera

    async def open(self, session: str) -> None:
        """Go on with another conversation, or a new one when session is empty."""
        async with self.one_at_a_time:
            self.session = session

    async def interrupt(self) -> None:
        if self.process and self.process.returncode is None:
            self.interrupted = True
            self.process.terminate()

    async def ask(self, text: str, model: str, effort: str, tell: Tell) -> Answer:
        async with self.one_at_a_time:
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            effort = "xhigh" if effort == "max" else effort  # its highest level
            options = [
                "--output-format", "stream-json", "--disable-slash-commands",
                "--settings", SETTINGS, "--model", f"{NAMES[model]}-{effort}",
            ]  # fmt: skip
            if self.session:
                options += ["--conversation", self.session]
            else:
                text = STYLE + text
            try:
                process = await asyncio.create_subprocess_exec(
                    self.program, *options, f"--print={text}",
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                    cwd=self.folder,
                    env=clean_environment(),
                    limit=16 * 1024 * 1024,
                )  # fmt: skip
            except OSError as error:
                raise BackendError("Gemini's program is not installed") from error
            self.process, self.interrupted = process, False
            try:
                async with asyncio.timeout(LONGEST_SECONDS):
                    return await self._read(process, model, tell)
            except TimeoutError:
                raise BackendError(f"Gemini took longer than {LONGEST_SECONDS} seconds") from None
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()

    async def _read(self, process, model: str, tell: Tell) -> Answer:
        start = time.perf_counter()
        first_words = None
        said = ""
        async for line in process.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            step = event.get("step_update", {})
            if words := step.get("text_delta"):
                if first_words is None:
                    first_words = (time.perf_counter() - start) * 1000
                said += words
                await tell({"type": "words", "text": words})
            elif "search" in step.get("step_type", "") and step.get("state") == "ACTIVE":
                await tell({"type": "working", "text": "Gemini is searching the web", "web": True})
            if result := event.get("result"):
                if result.get("status") != "SUCCESS":
                    raise BackendError(f"Gemini: {result.get('error') or 'it could not answer'}")
                self.session = result.get("conversation_id", "")
                self.save_session(self.session)
                usage = result.get("usage", {})
                return Answer(
                    text=result.get("response", "").strip(),
                    model=NAMES[model],
                    first_words_ms=first_words,
                    total_ms=(time.perf_counter() - start) * 1000,
                    tokens_in=usage.get("input_tokens", 0),
                    tokens_out=usage.get("output_tokens", 0),
                )
        if self.interrupted:
            took = (time.perf_counter() - start) * 1000
            return Answer(said.strip() or "Stopped.", NAMES[model], first_words, took, 0, 0)
        self.session = ""  # perhaps the saved conversation is gone, so start afresh next time
        self.save_session("")
        raise BackendError("Gemini stopped before answering. Is it still signed in?")
