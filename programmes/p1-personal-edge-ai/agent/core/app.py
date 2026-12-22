"""The web server: checks the token, serves the page, and takes in commands."""

import hmac
import time
from pathlib import Path

from aiohttp import web

from core.actions import run_on_pi
from core.router import Route, route
from core.store import Store

HERE = Path(__file__).parent
COOKIE = "cauta_token"
THIRTY_DAYS = 30 * 24 * 60 * 60
MAX_LENGTH = 2000
TOKEN = web.AppKey("token", str)
STORE = web.AppKey("store", Store)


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
    start = time.perf_counter()
    result = await carry_out(decision)
    if decision.node == "pi":
        store.add_step(command_id, "pi", decision.action, (time.perf_counter() - start) * 1000)
    store.add_result(command_id, decision.node, decision.reason, result)
    return web.json_response(store.get(command_id), status=201)


async def carry_out(decision: Route) -> str:
    if decision.node == "pi":
        return await run_on_pi(decision.action)
    if decision.node == "mac":
        return "Your Mac is not connected yet"
    return decision.reason


async def list_commands(request: web.Request) -> web.Response:
    return web.json_response(request.app[STORE].recent())


async def close_store(app: web.Application) -> None:
    app[STORE].close()


def make_app(token: str, database: Path) -> web.Application:
    app = web.Application(middlewares=[require_token])
    app[TOKEN] = token
    app[STORE] = Store(database)
    app.on_cleanup.append(close_store)
    app.router.add_get("/login", show_login)
    app.router.add_post("/login", log_in)
    app.router.add_get("/", show_page)
    app.router.add_get("/ping", ping)
    app.router.add_get("/commands", list_commands)
    app.router.add_post("/commands", add_command)
    return app
