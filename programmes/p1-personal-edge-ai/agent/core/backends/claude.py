"""Ask Claude, by running the official Claude Code program and leaving it open.

Claude Code signs in by itself. Cauta never reads its login file.
"""

import asyncio
import json
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

LONGEST_SECONDS = 120
MODELS = ("haiku", "sonnet", "opus")  # quick, everyday, hardest thinking
INSTRUCTIONS = (
    "You are answering through Cauta, a personal assistant. "
    "Reply in plain, short sentences. You cannot run commands or open files yet; "
    "if asked to, say so."
)
OPTIONS = [
    "-p",
    "--input-format", "stream-json",
    "--output-format", "stream-json",
    "--verbose",
    "--include-partial-messages",
    "--append-system-prompt", INSTRUCTIONS,
    # Answer-only: no tools, no outside servers, no settings from files.
    "--tools", "",
    "--strict-mcp-config",
    "--setting-sources", "",
    "--disable-slash-commands",
]  # fmt: skip


@dataclass(frozen=True)
class Answer:
    text: str
    model: str
    first_words_ms: float | None
    total_ms: float
    tokens_in: int
    tokens_out: int


class ClaudeError(Exception):
    """Claude could not answer. The message is safe to show on the page."""


class CannotResume(Exception):
    """The saved conversation is gone, for example after changing account."""


class Claude:
    """session is the conversation's id. Saving it lets Claude remember after a restart."""

    def __init__(
        self,
        program: Path,
        folder: Path,
        model: str,
        session: str,
        save_session: Callable[[str], None],
    ):
        self.model = model
        self.session = session
        self.save_session = save_session
        self.program = program
        self.folder = folder  # an empty folder for it to run in
        self.process: asyncio.subprocess.Process | None = None
        self.one_at_a_time = asyncio.Lock()

    async def start(self) -> None:
        if self.process and self.process.returncode is None:
            return
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Only these settings are passed on, so Claude Code never sees Cauta's token.
        passed_on = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", "USER") if k in os.environ}
        choices = ["--model", self.model]
        if self.session:
            choices += ["--resume", self.session]
        try:
            self.process = await asyncio.create_subprocess_exec(
                self.program, *OPTIONS, *choices,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                cwd=self.folder,
                env=passed_on,
                limit=16 * 1024 * 1024,  # the longest single line we accept
            )  # fmt: skip
        except OSError as error:
            raise ClaudeError(f"Claude Code did not start: {error.strerror}") from error

    async def change_model(self, model: str) -> None:
        async with self.one_at_a_time:
            self.model = model
            await self.stop()  # the next start continues the same conversation
            await self.start()

    async def new_conversation(self) -> None:
        async with self.one_at_a_time:
            self._use_session("")
            await self.stop()
            await self.start()

    def _use_session(self, session: str) -> None:
        if session != self.session:
            self.session = session
            self.save_session(session)

    async def ask(self, text: str, on_words: Callable[[str], Awaitable[None]]) -> Answer:
        async with self.one_at_a_time:
            try:
                async with asyncio.timeout(LONGEST_SECONDS):
                    await self.start()
                    try:
                        return await self._ask(text, on_words)
                    except CannotResume:
                        self._use_session("")
                        await self.stop()
                        await self.start()
                        return await self._ask(text, on_words)
            except TimeoutError:
                await self.stop()
                raise ClaudeError(f"Claude took longer than {LONGEST_SECONDS} seconds") from None
            except (OSError, ValueError) as error:
                await self.stop()
                raise ClaudeError("Lost the connection to Claude Code") from error
            except asyncio.CancelledError:
                await self.stop()  # or the next question would get this one's answer
                raise

    async def _ask(self, text: str, on_words: Callable[[str], Awaitable[None]]) -> Answer:
        start = time.perf_counter()
        first_words = None
        model = "unknown"
        message = {"type": "user", "message": {"role": "user", "content": text}}
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        await self.process.stdin.drain()

        async for line in self.process.stdout:
            event = json.loads(line)
            kind = event.get("type")
            if kind == "system" and event.get("subtype") == "init":
                model = event.get("model", model)
                self._use_session(event.get("session_id", self.session))
            elif kind == "stream_event":
                delta = event["event"].get("delta", {})
                if delta.get("type") == "text_delta":
                    if first_words is None:
                        first_words = (time.perf_counter() - start) * 1000
                    await on_words(delta["text"])
            elif kind == "result":
                if "No conversation found" in " ".join(event.get("errors", [])):
                    raise CannotResume
                if event.get("is_error"):
                    raise ClaudeError(f"Claude: {event.get('result') or event.get('subtype')}")
                usage = event.get("usage", {})
                return Answer(
                    text=event.get("result", ""),
                    model=model,
                    first_words_ms=first_words,
                    total_ms=(time.perf_counter() - start) * 1000,
                    # Text Claude has already seen is counted separately; add it all up.
                    tokens_in=usage.get("input_tokens", 0)
                    + usage.get("cache_creation_input_tokens", 0)
                    + usage.get("cache_read_input_tokens", 0),
                    tokens_out=usage.get("output_tokens", 0),
                )
        await self.stop()
        if self.session and model == "unknown":
            raise CannotResume
        raise ClaudeError("Claude Code stopped before answering. Is it still signed in?")

    async def stop(self) -> None:
        process, self.process = self.process, None
        if process and process.returncode is None:
            process.kill()
            await process.wait()
