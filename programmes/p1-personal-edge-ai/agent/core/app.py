"""The web server: checks the token, then serves the page."""

import hmac
from pathlib import Path

from aiohttp import web

HERE = Path(__file__).parent
COOKIE = "cauta_token"
THIRTY_DAYS = 30 * 24 * 60 * 60
TOKEN = web.AppKey("token", str)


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


def make_app(token: str) -> web.Application:
    app = web.Application(middlewares=[require_token])
    app[TOKEN] = token
    app.router.add_get("/login", show_login)
    app.router.add_post("/login", log_in)
    app.router.add_get("/", show_page)
    app.router.add_get("/ping", ping)
    return app
