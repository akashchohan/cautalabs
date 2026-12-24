"""Ask Claude, by running the official Claude Code program and leaving it open.

Claude Code signs in by itself. Cauta never reads its login file.
"""

import asyncio
import base64
import json
import logging
import time
from collections.abc import Callable
from pathlib import Path

from core.backends import CHOOSING, HEARING, LATEST, LONGEST_SECONDS, RESEARCH, SHOWING, SPEAKING, TOOLS_HELP, Answer, BackendError, Tell, clean_environment

INSTRUCTIONS = (
    "You are answering through Cauta, a personal assistant. "
    "Use plain words, with the answer first. " + SPEAKING
    + LATEST + RESEARCH + SHOWING +
    "After a web search, end with a line "
    "'Sources:' and a list of markdown links to the pages you used. "
    + HEARING + TOOLS_HELP + CHOOSING
)
OPTIONS = [
    "-p",
    "--input-format", "stream-json",
    "--output-format", "stream-json",
    "--verbose",
    "--include-partial-messages",
    # Web search and Cauta's own camera tools. No outside servers, no settings from files.
    "--tools", "WebSearch",
    "--allowedTools", "WebSearch,mcp__cauta",
    "--strict-mcp-config",
    "--setting-sources", "",
    # Our own words take the place of Claude Code's, which are for programmers: 2,900 tokens less with every request (measured
    # 2026-12-24). And newer words count in old conversations too.
    "--system-prompt-snapshot", "off",
    # Not --disable-slash-commands: it also switches off /compact, so no conversation was ever shortened (found 2026-12-24).
    # What you say can never be such a command, because every question begins with the time in brackets.
]  # fmt: skip

# "sonnet" and "opus" alone would give the versions that were newest when this Claude Code was made (checked 2026-12-22).
NEWEST = {"sonnet": "claude-sonnet-5-6", "opus": "claude-opus-5-6"}


class CannotResume(Exception):
    """The saved conversation is gone, for example after changing account."""


class Claude:
    """session is the conversation's id. Saving it lets Claude remember after a restart."""

    def __init__(
        self,
        program: Path,
        folder: Path,
        session: str,
        save_session: Callable[[str], None],
        tools: list[str],
        instructions: str = INSTRUCTIONS,
        longest: int = 0,
        search: bool = True,
    ):
        self.instructions, self.longest = instructions, longest
        self.options = OPTIONS if search else [{"WebSearch": "", "WebSearch,mcp__cauta": "mcp__cauta"}.get(one, one) for one in OPTIONS]
        servers = {"cauta": {"command": tools[0], "args": tools[1:]}}
        self.tools = ["--mcp-config", json.dumps({"mcpServers": servers})]
        self.model = "sonnet"
        self.effort = "medium"
        self.session = session
        self.save_session = save_session
        self.program = program
        self.folder = folder  # an empty folder for it to run in
        self.process: asyncio.subprocess.Process | None = None
        self.one_at_a_time = asyncio.Lock()
        self.shortening: asyncio.Task | None = None  # at work on a long conversation just now
        self.interrupted = False

    async def start(self) -> None:
        if self.process and self.process.returncode is None:
            return
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        choices = ["--model", NEWEST.get(self.model, self.model), "--effort", self.effort]
        if self.session:
            choices += ["--resume", self.session]
        try:
            self.process = await asyncio.create_subprocess_exec(
                self.program, *self.options, "--system-prompt", self.instructions, *self.tools, *choices,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                cwd=self.folder,
                env=clean_environment(),
                limit=16 * 1024 * 1024,  # the longest single line we accept
            )  # fmt: skip
        except OSError as error:
            raise BackendError(f"Claude Code did not start: {error.strerror}") from error

    async def open(self, session: str) -> None:
        """Go on with another conversation, or a new one when session is empty."""
        async with self.one_at_a_time:
            await self.stop()
            self.session = session
            await self.start()

    async def interrupt(self) -> None:
        """Stop the answer that is being written. What was said so far stays in the conversation."""
        if self.process and self.process.returncode is None and self.one_at_a_time.locked():
            self.interrupted = True
            await self._control(subtype="interrupt")

    async def context(self) -> dict:
        """How full the conversation is: {"used": tokens, "room": tokens}."""
        async with self.one_at_a_time:
            facts = await self._answer_to("get_context_usage", 5)
        parts = facts.get("categories", [])
        used = sum(part["tokens"] for part in parts if part.get("kind") == "used")
        return {"used": used, "room": used + sum(part["tokens"] for part in parts if part.get("kind") != "used")}

    async def compact(self) -> bool:
        """Replace the older part of a long conversation with a summary. Claude Code writes it. Did it work?"""
        async with self.one_at_a_time:
            await self.start()
            keep = "/compact Keep decisions, open plans, names, numbers, files and what the user prefers."
            await self._say({"type": "user", "message": {"role": "user", "content": keep}})
            self.shortening, done = asyncio.current_task(), False
            try:
                async with asyncio.timeout(LONGEST_SECONDS):
                    async for line in self.process.stdout:
                        event = json.loads(line)
                        done = done or event.get("subtype") == "compact_boundary"
                        if event.get("type") == "result":
                            break
                if not done:
                    logging.warning("The conversation could not be made shorter: %s", str(event.get("result"))[:200])
                return done
            except TimeoutError:
                await self.stop()
                raise BackendError("Shortening the conversation took too long") from None
            except asyncio.CancelledError:
                await self.stop()  # you asked something: that comes first, and the long conversation is still there
                raise
            finally:
                self.shortening = None

    async def _answer_to(self, question: str, seconds: float) -> dict:
        if not self.process or self.process.returncode is not None:
            return {}
        await self._control(subtype=question)
        try:
            async with asyncio.timeout(seconds):
                async for line in self.process.stdout:
                    event = json.loads(line)
                    if event.get("type") == "control_response" and "categories" in event["response"].get("response", {}):
                        return event["response"]["response"]
        except TimeoutError:
            pass
        return {}

    def _use_session(self, session: str) -> None:
        if session != self.session:
            self.session = session
            self.save_session(session)

    async def ask(
        self, text: str, model: str, effort: str, tell: Tell, photo: bytes | None = None
    ) -> Answer:
        if self.shortening:
            self.shortening.cancel()
        async with self.one_at_a_time:
            try:
                async with asyncio.timeout(self.longest or LONGEST_SECONDS):
                    await self.change(model, effort)
                    await self.start()
                    try:
                        return await self._ask(text, tell, photo)
                    except CannotResume:
                        self._use_session("")
                        await self.stop()
                        await self.start()
                        return await self._ask(text, tell, photo)
            except TimeoutError:
                await self.stop()
                raise BackendError(f"Claude took longer than {self.longest or LONGEST_SECONDS} seconds") from None
            except (OSError, ValueError) as error:
                await self.stop()
                raise BackendError("Lost the connection to Claude Code") from error
            except asyncio.CancelledError:
                await self.stop()  # or the next question would get this one's answer
                raise

    async def change(self, model: str, effort: str) -> None:
        """Change model or effort in a few milliseconds, even in the middle of an answer."""
        if self.process and self.process.returncode is None:
            if effort != self.effort and "max" in (effort, self.effort):
                await self.stop()  # this level can only be chosen at the start; it opens again by itself
            else:
                if effort != self.effort:
                    await self._control(subtype="apply_flag_settings", settings={"effortLevel": effort})
                if model != self.model:
                    await self._control(subtype="set_model", model=NEWEST.get(model, model))
        self.model, self.effort = model, effort

    async def _control(self, **request) -> None:
        await self._say({"type": "control_request", "request_id": "change", "request": request})

    async def _ask(self, text: str, tell: Tell, photo: bytes | None) -> Answer:
        start = time.perf_counter()
        first_words = None
        self.interrupted = False
        said = ""  # everything it wrote, also what it said before using a tool
        model = "unknown"
        content = [{"type": "text", "text": text}]
        if photo:
            data = base64.b64encode(photo).decode()
            source = {"type": "base64", "media_type": "image/jpeg", "data": data}
            content.insert(0, {"type": "image", "source": source})
        await self._say({"type": "user", "message": {"role": "user", "content": content}})

        async for line in self.process.stdout:
            event = json.loads(line)
            kind = event.get("type")
            if kind == "system" and event.get("subtype") == "init":
                model = event.get("model", model)
                self._use_session(event.get("session_id", self.session))
            elif kind == "stream_event":
                if event["event"].get("type") == "message_start":
                    model = event["event"]["message"].get("model", model)
                block = event["event"].get("content_block", {})
                if block.get("type") == "text" and said:
                    said += "\n\n"
                    await tell({"type": "words", "text": "\n\n"})
                delta = event["event"].get("delta", {})
                if delta.get("type") == "text_delta":
                    if first_words is None:
                        first_words = (time.perf_counter() - start) * 1000
                    said += delta["text"]
                    await tell({"type": "words", "text": delta["text"]})
            elif kind == "assistant":
                for part in event["message"]["content"]:
                    if part["type"] == "tool_use" and part["name"] == "WebSearch":
                        query = part["input"].get("query", "")
                        await tell({"type": "working", "text": f"Searching the web for: {query}", "web": True})
            elif kind == "result":
                if "No conversation found" in " ".join(event.get("errors", [])):
                    raise CannotResume
                if event.get("is_error") and not self.interrupted:
                    raise BackendError(f"Claude: {event.get('result') or event.get('subtype')}")
                usage = event.get("usage", {})
                return Answer(
                    text=said.strip() or event.get("result", "") or "Stopped.",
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
        raise BackendError("Claude Code stopped before answering. Is it still signed in?")

    async def _say(self, message: dict) -> None:
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        await self.process.stdin.drain()

    async def stop(self) -> None:
        process, self.process = self.process, None
        if process and process.returncode is None:
            process.kill()
            await process.wait()


async def one_shot(program: Path, folder: Path, job: str, model: str = "haiku") -> str:
    """One job in a session of its own, without tools and without being remembered."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        process = await asyncio.create_subprocess_exec(
            program, "-p", "--output-format", "json", "--model", model, "--effort", "low", "--tools", "",
            "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
            "--no-session-persistence", "--system-prompt", "Do the job below exactly as it says. Answer with the result only.",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            cwd=folder,
            env=clean_environment(),
        )  # fmt: skip
    except OSError as error:
        raise BackendError("Claude Code did not start") from error
    try:
        output, _ = await asyncio.wait_for(process.communicate(job.encode()), LONGEST_SECONDS)
        report = json.loads(output)
    except (TimeoutError, ValueError) as error:
        raise BackendError("Claude did not finish the job") from error
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if report.get("is_error"):
        raise BackendError("Claude could not do the job")
    return report.get("result", "")
