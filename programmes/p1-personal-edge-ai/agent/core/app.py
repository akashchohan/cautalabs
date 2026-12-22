"""The web server: checks the token, serves the page, and takes in commands."""

import asyncio
import base64
import hmac
import json
import logging
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from aiohttp import web

from core.actions import run_on_pi
from core.backends import BackendError
from core.backends.claude import Claude
from core.backends.gemini import Gemini
from core.camera import DIRECTIONS, Camera, CameraError
from core.chooser import EFFORTS, MODELS, choose
from core.password import SHORTEST, Guard, is_right_password, save_password
from core.router import Route, route
from core.status import claude_sign_in, gemini_sign_in, pi_heat
from core.store import Store
from core.tools import Tools
from core.voice import MAX_LENGTH as LONGEST_PIECE
from core.voice import Voice, VoiceError

WEB = Path(__file__).parent / "web"
COOKIE = "cauta_token"
THIRTY_DAYS = 30 * 24 * 60 * 60
MAX_LENGTH = 2000
TOKEN = web.AppKey("token", str)
STORE = web.AppKey("store", Store)
CLAUDE = web.AppKey("claude", Claude)
GEMINI = web.AppKey("gemini", Gemini)
CAMERA = web.AppKey("camera", Camera)
TOOLS = web.AppKey("tools", Tools)
VOICE = web.AppKey("voice", Voice)
GUARD = web.AppKey("guard", Guard)
PASSWORD = web.AppKey("password", Path)
LIVE_SECONDS = 0.08  # about 12 pictures a second
Send = Callable[[dict], Awaitable[None]]


def is_right_token(app: web.Application, given: str) -> bool:
    # compare_digest takes the same time however much of the guess is right,
    # so the reply time gives nothing away.
    return hmac.compare_digest(given.encode(), app[TOKEN].encode())


@web.middleware
async def require_token(request: web.Request, handler):
    """Runs before every page. Only the login page is open without a token."""
    if request.path in ("/login", "/first-password") or is_right_token(request.app, request.cookies.get(COOKIE, "")):
        return await handler(request)
    if request.path == "/":
        raise web.HTTPFound("/login")
    raise web.HTTPUnauthorized(text="Token needed")


def login_page(message: str = "", status: int = 200) -> web.Response:
    page = (WEB / "login.html").read_text().replace("<!--message-->", message)
    return web.Response(text=page, status=status, content_type="text/html")


NOT_SET = "No password has been chosen yet. Open Cauta on the Pi's own screen to choose one."
AGAIN = """<div class="field">
        <input id="again" name="again" type="password" autocomplete="new-password" placeholder=" " required>
        <label for="again">Type it again</label>
      </div>"""


def first_password_page(message: str = "", status: int = 200) -> web.Response:
    """The login page, changed to ask for a new password twice."""
    page = login_page(message or f"Use at least {SHORTEST} characters.", status)
    for old, new in (
        ("Welcome to Cauta", "Choose your password"),
        ('action="/login"', 'action="/first-password"'),
        ("current-password", "new-password"),
        ("<!--again-->", AGAIN),
        ("<button>Log in", "<button>Save and open Cauta"),
    ):
        page.text = page.text.replace(old, new)
    return page


def is_on_the_pi(request: web.Request) -> bool:
    """True when the browser runs on the Pi itself, so it calls from the Pi's own address."""
    address, port = request.transport.get_extra_info("sockname")[:2]
    return request.remote == address and request.host == f"{address}:{port}"


async def show_login(request: web.Request) -> web.Response:
    if request.app[PASSWORD].exists():
        return login_page()
    return first_password_page() if is_on_the_pi(request) else login_page(NOT_SET)


async def choose_first_password(request: web.Request):
    """Works once, and only on the Pi's own screen. Later changes need the command."""
    file = request.app[PASSWORD]
    # The Origin check stops another website from sending this form behind the owner's back.
    from_our_page = request.headers.get("Origin") == f"http://{request.host}"
    if file.exists() or not is_on_the_pi(request) or not from_our_page:
        raise web.HTTPForbidden(text="The first password can only be chosen on the Pi's own screen")
    form = await request.post()
    first, again = str(form.get("password", "")), str(form.get("again", ""))
    if len(first) < SHORTEST:
        return first_password_page(f"That is too short. Use at least {SHORTEST} characters.", 400)
    if first != again:
        return first_password_page("The two were different. Try again.", 400)
    await asyncio.to_thread(save_password, file, first)
    raise logged_in(request.app)


async def log_in(request: web.Request):
    """Accepts the owner's password, or the long token as a spare key."""
    app, device = request.app, request.remote or ""
    if app[GUARD].is_locked(device):
        return login_page("Too many tries. Wait a minute, then try again.", 429)
    given = str((await request.post()).get("password", ""))
    right = is_right_token(app, given.strip()) or await asyncio.to_thread(
        is_right_password, app[PASSWORD], given
    )
    if not right:
        app[GUARD].note_wrong(device)
        message = "That password isn't right." if app[PASSWORD].exists() else NOT_SET
        return login_page(message, 401)
    app[GUARD].forget(device)
    raise logged_in(app)


def logged_in(app: web.Application) -> web.HTTPSeeOther:
    """Go to the main page. aiohttp sends redirects by raising them."""
    response = web.HTTPSeeOther("/")
    # The browser keeps the long random token, never the password.
    # httponly: scripts on the page cannot read it.
    # samesite=Strict: other websites cannot make the browser send it.
    response.set_cookie(COOKIE, app[TOKEN], max_age=THIRTY_DAYS, httponly=True, samesite="Strict")
    return response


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
    who, result = await carry_out(request.app, command_id, text, decision, send)
    store.add_result(command_id, who, decision.reason, result)
    camera = request.app[CAMERA].state()
    await send({"type": "done", "command": store.get(command_id), "camera": camera})
    return reply


async def carry_out(
    app: web.Application, command_id: int, text: str, decision: Route, send: Send
) -> tuple[str, str]:
    """Do what the router decided. Returns who did it and what to show."""
    if decision.node == "pi":
        start = time.perf_counter()
        result = await run_on_pi(decision.action)
        app[STORE].add_step(command_id, "pi", decision.action, (time.perf_counter() - start) * 1000)
        return "pi", result
    if decision.node == "mac":
        return "mac", "Your Mac is not connected yet"
    if decision.node == "camera":
        try:
            return "camera", await use_camera(app[CAMERA], decision.action, send)
        except CameraError as error:
            return "camera", str(error)
    if decision.node == "model":
        return await ask_model(app, command_id, text, decision.action == "see", send)
    return "none", decision.reason


async def use_camera(camera: Camera, action: str, send: Send) -> str:
    if action == "photo":
        await send_photo(await camera.photo(), send)
        return "Here is the photo. It is not saved."
    if action in ("track", "untrack"):
        await camera.move(action)
        return "I'm following you now. The camera stays on." if action == "track" else "I stopped following you."
    direction, _, degrees = action.partition(" ")
    if degrees:  # "up 35"
        name, amount = {"left": ("right", -1), "right": ("right", 1), "up": ("up", 1), "down": ("up", -1)}[direction]
        await camera.aim(**{name: amount * int(degrees)})
    else:
        await camera.move(direction)
    await send_photo(await camera.photo(), send)
    return "Done. This is the view now."


async def send_photo(photo: bytes, send: Send) -> None:
    await send({"type": "photo", "data": base64.b64encode(photo).decode()})


async def ask_model(
    app: web.Application, command_id: int, text: str, with_photo: bool, send: Send
) -> tuple[str, str]:
    store = app[STORE]
    choice = choose(
        text,
        store.setting("model", "auto"),
        store.setting("effort", "auto"),
        store.setting("last_model"),
    )
    who = choice.backend
    try:
        extra = {}
        if with_photo and who == "claude":  # quicker than letting it use its tool; Gemini uses the tool
            start = time.perf_counter()
            extra["photo"] = await app[CAMERA].photo()
            store.add_step(command_id, "pi", "photo", (time.perf_counter() - start) * 1000)
            await send_photo(extra["photo"], send)
        await send({"type": "choice", "backend": who, "model": choice.model, "reason": choice.reason})
        question = catch_up(store, who) + text
        backend = app[CLAUDE] if who == "claude" else app[GEMINI]
        app[TOOLS].tell = send  # its tools work only during this question
        answer = await backend.ask(question, choice.model, choice.effort, send, **extra)
    except (BackendError, CameraError) as error:
        return who, str(error)
    finally:
        app[TOOLS].tell = None
    if answer.first_words_ms is not None:
        store.add_step(command_id, who, "first words", answer.first_words_ms)
    store.add_step(command_id, who, "whole answer", answer.total_ms)
    model = f"{answer.model}, {choice.effort} effort ({choice.reason})"
    store.add_usage(command_id, who, model, answer.tokens_in, answer.tokens_out)
    store.save_setting("last_model", choice.model)
    store.save_setting(f"{who}_knows_until", str(command_id))
    return who, answer.text


def catch_up(store: Store, who: str) -> str:
    """What the other model was asked since this one last answered, so a switch keeps the thread."""
    since = max(
        int(store.setting(f"{who}_knows_until", "0")), int(store.setting("conversation_after", "0"))
    )
    missed = store.turns_after(since)
    if not missed:
        return ""
    lines = [f"User: {q[:1000]}\nAssistant: {a[:1500]}" for q, a in missed]
    return "Earlier in this conversation, with another assistant:\n" + "\n".join(lines) + "\n\nNow: "


async def list_commands(request: web.Request) -> web.Response:
    return web.json_response(request.app[STORE].recent())


async def show_status(request: web.Request) -> web.Response:
    store, claude = request.app[STORE], request.app[CLAUDE]
    return web.json_response(
        {
            "claude": await claude_sign_in(claude.program),
            "gemini": await gemini_sign_in(request.app[GEMINI].program),
            "model": store.setting("model", "auto"),
            "models": MODELS,
            "effort": store.setting("effort", "auto"),
            "efforts": EFFORTS,
            "conversation_after": int(store.setting("conversation_after", "0")),
            "used_today": store.used_today(),
            "pi_heat": pi_heat(),
            "camera": request.app[CAMERA].state(),
            "voice": request.app[VOICE].mac is not None,
        }
    )


async def save_choice(request: web.Request) -> web.Response:
    """Save the owner's model or effort. "auto" lets Cauta decide for each question."""
    name, value = request.match_info["name"], request.match_info["value"]
    if value not in {"model": MODELS, "effort": EFFORTS}.get(name, ()):
        raise web.HTTPBadRequest(text="Unknown choice")
    request.app[STORE].save_setting(name, value)
    return web.json_response({name: value})


async def move_camera(request: web.Request) -> web.Response:
    direction = request.match_info["direction"]
    if direction not in DIRECTIONS:
        raise web.HTTPBadRequest(text="Unknown direction")
    try:
        await request.app[CAMERA].move(direction)
    except CameraError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.json_response(request.app[CAMERA].state())


async def aim_camera(request: web.Request) -> web.Response:
    """Turn by any angle, for a click on the live view: {"right": 12, "up": -5}."""
    try:
        wanted = await request.json()
        angles = {name: float(wanted[name]) for name in ("right", "up") if name in wanted}
        await request.app[CAMERA].aim(**angles)
    except (ValueError, TypeError, OverflowError):
        raise web.HTTPBadRequest(text='Send {"right": degrees, "up": degrees}')
    except CameraError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.json_response(request.app[CAMERA].state())


async def live_view(request: web.Request) -> web.StreamResponse:
    """Moving pictures, straight from the Pi to this page, for as long as the page shows them."""
    camera = request.app[CAMERA]
    reply = web.StreamResponse(
        headers={"Content-Type": "multipart/x-mixed-replace; boundary=frame", "Cache-Control": "no-store"}
    )
    try:
        async with camera.on():
            frame = await camera.next_frame()
            await reply.prepare(request)
            while True:
                heading = f"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: {len(frame)}\r\n\r\n"
                await reply.write(heading.encode() + frame + b"\r\n")
                await asyncio.sleep(LIVE_SECONDS)
                frame = await camera.next_frame()
    except CameraError as error:
        if not reply.prepared:
            raise web.HTTPServiceUnavailable(text=str(error))
    except ConnectionError:
        pass  # the page was closed
    return reply


async def speak(request: web.Request) -> web.Response:
    """Turn one piece of an answer into speech, for the page to play."""
    text = (await request.text()).strip()
    if not 1 <= len(text) <= LONGEST_PIECE:
        raise web.HTTPBadRequest(text=f"Send 1 to {LONGEST_PIECE} characters")
    try:
        sound = await request.app[VOICE].say(text)
    except VoiceError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.Response(body=sound, content_type="audio/wav", headers={"Cache-Control": "no-store"})


async def new_conversation(request: web.Request) -> web.Response:
    """The models forget; the saved messages stay."""
    store = request.app[STORE]
    store.save_setting("conversation_after", str(store.last_id()))
    try:
        await request.app[GEMINI].new_conversation()
        await request.app[CLAUDE].new_conversation()
    except BackendError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.json_response({"conversation_after": store.last_id()})


async def warm_up(app: web.Application) -> None:
    """Open Claude Code now, so the first question does not wait for it to start."""
    await app[TOOLS].start()
    await app[VOICE].start()
    await app[GEMINI].connect_tools(app[TOOLS].command)
    try:
        await app[CLAUDE].start()
    except BackendError as error:
        logging.warning("%s. Fixed commands still work.", error)


async def close_all(app: web.Application) -> None:
    await app[CLAUDE].stop()
    await app[TOOLS].stop()
    await app[VOICE].stop()
    await app[CAMERA].close()
    app[STORE].close()


def make_app(token: str, database: Path, claude: Path, gemini: Path) -> web.Application:
    app = web.Application(middlewares=[require_token])
    app[TOKEN] = token
    app[STORE] = Store(database)
    app[CAMERA] = Camera()
    app[TOOLS] = Tools(app[CAMERA], database.parent / "tools.sock")
    app[VOICE] = Voice(database.parent / "voice.sock")
    app[GUARD] = Guard()
    app[PASSWORD] = database.parent / "password"
    app[GEMINI] = Gemini(
        gemini,
        folder=database.parent / "gemini",
        session=app[STORE].setting("gemini_session"),
        save_session=lambda session: app[STORE].save_setting("gemini_session", session),
    )
    app[CLAUDE] = Claude(
        claude,
        folder=database.parent / "claude",
        session=app[STORE].setting("session"),
        save_session=lambda session: app[STORE].save_setting("session", session),
        tools=app[TOOLS].command,
    )
    app.on_startup.append(warm_up)
    app.on_cleanup.append(close_all)
    app.router.add_get("/login", show_login)
    app.router.add_post("/login", log_in)
    app.router.add_post("/first-password", choose_first_password)
    app.router.add_get("/", show_page)
    app.router.add_get("/ping", ping)
    app.router.add_get("/commands", list_commands)
    app.router.add_post("/commands", add_command)
    app.router.add_get("/status", show_status)
    app.router.add_put("/choice/{name}/{value}", save_choice)
    app.router.add_post("/camera/aim", aim_camera)
    app.router.add_post("/camera/{direction}", move_camera)
    app.router.add_get("/camera/live", live_view)
    app.router.add_post("/voice", speak)
    app.router.add_post("/new-conversation", new_conversation)
    app.router.add_static("/web", WEB)
    return app
