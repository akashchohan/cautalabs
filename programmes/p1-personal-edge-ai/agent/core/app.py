"""The web server: checks the token, serves the page, and takes in commands."""

import base64
import hmac
import json
import logging
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from aiohttp import web

from core import camera
from core.actions import run_on_pi
from core.backends.claude import Claude, ClaudeError
from core.chooser import EFFORTS, MODELS, choose
from core.router import Route, route
from core.status import claude_sign_in, gemini_sign_in, pi_heat
from core.store import Store

WEB = Path(__file__).parent / "web"
COOKIE = "cauta_token"
THIRTY_DAYS = 30 * 24 * 60 * 60
MAX_LENGTH = 2000
TOKEN = web.AppKey("token", str)
STORE = web.AppKey("store", Store)
CLAUDE = web.AppKey("claude", Claude)
GEMINI = web.AppKey("gemini", Path)
Send = Callable[[dict], Awaitable[None]]


def is_right_token(app: web.Application, given: str) -> bool:
    # compare_digest takes the same time however much of the guess is right,
    # so the reply time gives nothing away.
    return hmac.compare_digest(given.encode(), app[TOKEN].encode())


@web.middleware
async def require_token(request: web.Request, handler):
    """Runs before every page. Only the login page is open without a token."""
    if request.path == "/login" or is_right_token(request.app, request.cookies.get(COOKIE, "")):
        return await handler(request)
    if request.path == "/":
        raise web.HTTPFound("/login")
    raise web.HTTPUnauthorized(text="Token needed")


async def show_login(request: web.Request) -> web.FileResponse:
    return web.FileResponse(WEB / "login.html")


async def log_in(request: web.Request):
    form = await request.post()
    given = str(form.get("token", "")).strip()
    if not is_right_token(request.app, given):
        raise web.HTTPUnauthorized(text="Wrong token. Go back and try again.")
    response = web.HTTPSeeOther("/")
    # httponly: scripts on the page cannot read it.
    # samesite=Strict: other websites cannot make the browser send it.
    response.set_cookie(COOKIE, given, max_age=THIRTY_DAYS, httponly=True, samesite="Strict")
    raise response  # aiohttp sends redirects by raising them


async def show_page(request: web.Request) -> web.FileResponse:
    return web.FileResponse(WEB / "index.html")


async def ping(request: web.Request) -> web.Response:
    """Answers at once, so the browser can time the trip there and back."""
    return web.Response(text="pong")


async def add_command(request: web.Request) -> web.Response:
    """Save the command first. Nothing may act on a command that is not saved."""
    if request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType(text="Send JSON")
    try:
        text = (await request.json())["text"].strip()
    except (ValueError, KeyError, TypeError, AttributeError):
        raise web.HTTPBadRequest(text='Send {"text": "your command"}')
    if not 1 <= len(text) <= MAX_LENGTH:
        raise web.HTTPBadRequest(text=f"A command needs 1 to {MAX_LENGTH} characters")

    store = request.app[STORE]
    start = time.perf_counter()  # a stopwatch: unlike the clock, it never jumps
    command_id = store.add_command(text)
    store.add_step(command_id, "pi", "save", (time.perf_counter() - start) * 1000)

    decision = route(text)

    # The answer goes out as lines of JSON: words as they arrive, then the finished record.
    reply = web.StreamResponse(headers={"Content-Type": "application/x-ndjson"})
    await reply.prepare(request)

    async def send(line: dict) -> None:
        try:
            await reply.write(json.dumps(line).encode() + b"\n")
        except ConnectionError:
            pass  # the page was closed; finish anyway, so the answer is still saved

    await send({"type": "started", "id": command_id, "node": decision.node})
    result = await carry_out(request.app, command_id, text, decision, send)
    store.add_result(command_id, decision.node, decision.reason, result)
    await send({"type": "done", "command": store.get(command_id)})
    return reply


async def carry_out(
    app: web.Application, command_id: int, text: str, decision: Route, send: Send
) -> str:
    """Do what the router decided, note how long it took, and return what to show."""
    store = app[STORE]
    if decision.node == "pi":
        start = time.perf_counter()
        result = await run_on_pi(decision.action)
        store.add_step(command_id, "pi", decision.action, (time.perf_counter() - start) * 1000)
        return result
    if decision.node == "mac":
        return "Your Mac is not connected yet"
    try:
        if decision.node == "camera":
            return await use_camera(decision.action, send)
        if decision.node == "claude":
            return await ask_claude(app, command_id, text, decision.action == "see", send)
    except (ClaudeError, camera.CameraError) as error:
        return str(error)
    return decision.reason


async def use_camera(action: str, send: Send) -> str:
    if action != "photo":
        await camera.move(action)
    await send_photo(await camera.photo(), send)
    return "Here is the photo. It is not saved." if action == "photo" else "Done. This is the view now."


async def send_photo(photo: bytes, send: Send) -> None:
    await send({"type": "photo", "data": base64.b64encode(photo).decode()})


async def ask_claude(
    app: web.Application, command_id: int, text: str, with_photo: bool, send: Send
) -> str:
    store = app[STORE]
    photo = None
    if with_photo:
        start = time.perf_counter()
        photo = await camera.photo()
        store.add_step(command_id, "pi", "photo", (time.perf_counter() - start) * 1000)
        await send_photo(photo, send)
    choice = choose(
        text,
        store.setting("model", "auto"),
        store.setting("effort", "auto"),
        store.setting("last_model"),
    )
    await send({"type": "choice", "model": choice.model, "reason": choice.reason})
    answer = await app[CLAUDE].ask(text, choice.model, choice.effort, send, photo)
    if answer.first_words_ms is not None:
        store.add_step(command_id, "claude", "first words", answer.first_words_ms)
    store.add_step(command_id, "claude", "whole answer", answer.total_ms)
    model = f"{answer.model}, {choice.effort} effort ({choice.reason})"
    store.add_usage(command_id, "claude", model, answer.tokens_in, answer.tokens_out)
    store.save_setting("last_model", choice.model)
    return answer.text


async def list_commands(request: web.Request) -> web.Response:
    return web.json_response(request.app[STORE].recent())


async def show_status(request: web.Request) -> web.Response:
    store, claude = request.app[STORE], request.app[CLAUDE]
    return web.json_response(
        {
            "claude": await claude_sign_in(claude.program),
            "gemini": await gemini_sign_in(request.app[GEMINI]),
            "model": store.setting("model", "auto"),
            "models": MODELS,
            "effort": store.setting("effort", "auto"),
            "efforts": EFFORTS,
            "conversation_after": int(store.setting("conversation_after", "0")),
            "used_today": store.used_today(),
            "pi_heat": pi_heat(),
        }
    )


async def save_choice(request: web.Request) -> web.Response:
    """Save the owner's model or effort. "auto" lets Cauta decide for each question."""
    name, value = request.match_info["name"], request.match_info["value"]
    if value not in {"model": MODELS, "effort": EFFORTS}.get(name, ()):
        raise web.HTTPBadRequest(text="Unknown choice")
    request.app[STORE].save_setting(name, value)
    return web.json_response({name: value})


async def camera_photo(request: web.Request) -> web.Response:
    try:
        if direction := request.query.get("move"):
            if direction not in camera.MOVES:
                raise web.HTTPBadRequest(text="Unknown direction")
            await camera.move(direction)
        photo = await camera.photo()
    except camera.CameraError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.Response(body=photo, content_type="image/jpeg", headers={"Cache-Control": "no-store"})


async def new_conversation(request: web.Request) -> web.Response:
    """Claude forgets; the saved messages stay."""
    store = request.app[STORE]
    store.save_setting("conversation_after", str(store.last_id()))
    try:
        await request.app[CLAUDE].new_conversation()
    except ClaudeError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.json_response({"conversation_after": store.last_id()})


async def warm_up(app: web.Application) -> None:
    """Open Claude Code now, so the first question does not wait for it to start."""
    try:
        await app[CLAUDE].start()
    except ClaudeError as error:
        logging.warning("%s. Fixed commands still work.", error)


async def close_all(app: web.Application) -> None:
    await app[CLAUDE].stop()
    app[STORE].close()


def make_app(token: str, database: Path, claude: Path, gemini: Path) -> web.Application:
    app = web.Application(middlewares=[require_token])
    app[TOKEN] = token
    app[STORE] = Store(database)
    app[GEMINI] = gemini
    app[CLAUDE] = Claude(
        claude,
        folder=database.parent / "claude",
        session=app[STORE].setting("session"),
        save_session=lambda session: app[STORE].save_setting("session", session),
    )
    app.on_startup.append(warm_up)
    app.on_cleanup.append(close_all)
    app.router.add_get("/login", show_login)
    app.router.add_post("/login", log_in)
    app.router.add_get("/", show_page)
    app.router.add_get("/ping", ping)
    app.router.add_get("/commands", list_commands)
    app.router.add_post("/commands", add_command)
    app.router.add_get("/status", show_status)
    app.router.add_put("/choice/{name}/{value}", save_choice)
    app.router.add_post("/camera", camera_photo)
    app.router.add_post("/new-conversation", new_conversation)
    app.router.add_static("/web", WEB)
    return app
