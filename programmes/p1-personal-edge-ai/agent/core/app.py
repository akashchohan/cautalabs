"""The web server: checks the token, serves the page, and takes in commands."""

import hmac
import logging
import time
from pathlib import Path

from aiohttp import web

from core.actions import run_on_pi
from core.backends.claude import Claude, ClaudeError
from core.router import Route, route
from core.store import Store

HERE = Path(__file__).parent
COOKIE = "cauta_token"
THIRTY_DAYS = 30 * 24 * 60 * 60
MAX_LENGTH = 2000
TOKEN = web.AppKey("token", str)
STORE = web.AppKey("store", Store)
CLAUDE = web.AppKey("claude", Claude)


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
    return web.FileResponse(HERE / "login.html")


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
    return web.FileResponse(HERE / "page.html")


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
    result = await carry_out(request.app, command_id, text, decision)
    store.add_result(command_id, decision.node, decision.reason, result)
    return web.json_response(store.get(command_id), status=201)


async def carry_out(app: web.Application, command_id: int, text: str, decision: Route) -> str:
    """Do what the router decided, note how long it took, and return what to show."""
    store = app[STORE]
    if decision.node == "pi":
        start = time.perf_counter()
        result = await run_on_pi(decision.action)
        store.add_step(command_id, "pi", decision.action, (time.perf_counter() - start) * 1000)
        return result
    if decision.node == "mac":
        return "Your Mac is not connected yet"
    if decision.node == "claude":
        try:
            answer = await app[CLAUDE].ask(text)
        except ClaudeError as error:
            return str(error)
        if answer.first_words_ms is not None:
            store.add_step(command_id, "claude", "first words", answer.first_words_ms)
        store.add_step(command_id, "claude", "whole answer", answer.total_ms)
        store.add_usage(command_id, "claude", answer.model, answer.tokens_in, answer.tokens_out)
        return answer.text
    return decision.reason


async def list_commands(request: web.Request) -> web.Response:
    return web.json_response(request.app[STORE].recent())


async def warm_up(app: web.Application) -> None:
    """Open Claude Code now, so the first question does not wait for it to start."""
    try:
        await app[CLAUDE].start()
    except ClaudeError as error:
        logging.warning("%s. Fixed commands still work.", error)


async def close_all(app: web.Application) -> None:
    await app[CLAUDE].stop()
    app[STORE].close()


def make_app(token: str, database: Path, claude: Path) -> web.Application:
    app = web.Application(middlewares=[require_token])
    app[TOKEN] = token
    app[STORE] = Store(database)
    app[CLAUDE] = Claude(claude, folder=database.parent / "claude")
    app.on_startup.append(warm_up)
    app.on_cleanup.append(close_all)
    app.router.add_get("/login", show_login)
    app.router.add_post("/login", log_in)
    app.router.add_get("/", show_page)
    app.router.add_get("/ping", ping)
    app.router.add_get("/commands", list_commands)
    app.router.add_post("/commands", add_command)
    return app
