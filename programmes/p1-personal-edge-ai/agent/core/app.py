"""The web server: checks the token, serves the page, and takes in commands."""

import asyncio
import base64
import contextlib
import functools
import hashlib
import hmac
import json
import logging
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import aclosing
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote, urlsplit

from aiohttp import web

from core import devices, glasses, pendant, worker
from core.actions import run_on_pi
from core.backends import MANNER, Answer, BackendError, unmarked
from core.backends.claude import Claude
from core.backends.gemini import Gemini
from core.backup import Backup
from core.bulb import BulbError, Light
from core.camera import DIRECTIONS, Camera, CameraError
from core.chooser import EFFORTS, MODELS, OFFERED, Choice, choose, usual
from core.diary import CHOICES, Diary
from core.gimbal import HEARING, GimbalError
from core.keeper import Keeper
from core.lamps import Lamps, catalogue
from core.link import Link, LinkError
from core.memory import Memory, MemoryProblem, names_in
from core.password import SHORTEST, Guard, is_right_password, save_password
from core.learning import Learning
from core.faces import FaceProblem, Faces, in_words
from core.phone import Phone, PhoneError
from core.recordings import ENOUGH, Microphone, Recordings
from core.reminders import Reminders, quick
from core.remote import Remote, RemoteProblem
from core.router import Route, route
from core.status import claude_sign_in, gemini_sign_in, pi_heat
from core.store import Store
from core.room import EAR, WEBCAM, RoomError, RoomMicrophone, loudness, nearest
from core.talks import Talks
from core.tools import Refused, Tools, clock, play
from core.way import WayProblem, way
from core.voicetest import SENTENCES, VoiceTest
from core.weather import sky_over
from core.worker import FROM_THERE, Worker

WEB = Path(__file__).parent / "web"
COOKIE = "cauta_token"
THIRTY_DAYS = 30 * 24 * 60 * 60
MAX_LENGTH = 12_000
TOKEN = web.AppKey("token", str)
STORE = web.AppKey("store", Store)
CLAUDE = web.AppKey("claude", Claude)
GEMINI = web.AppKey("gemini", Gemini)
CAMERA = web.AppKey("camera", Camera)
LIGHT = web.AppKey("light", Lamps)
TOOLS = web.AppKey("tools", Tools)
VOICE = web.AppKey("voice", Link)
EARS = web.AppKey("ears", Link)  # on the Jetson
MAC_EARS = web.AppKey("mac_ears", Link)  # on the Mac: quicker, so it goes first
RECORDINGS = web.AppKey("recordings", Recordings)
LAST_SAID = web.AppKey("last_said", dict)  # the sound of the newest sentence, until it is sent or replaced
MAC = web.AppKey("mac", Link)
MEMORY = web.AppKey("memory", Memory)
KEEPER = web.AppKey("keeper", Keeper)
REMINDERS = web.AppKey("reminders", Reminders)
LEARNING = web.AppKey("learning", Learning)
DIARY = web.AppKey("diary", Diary)
FACES = web.AppKey("faces", Faces)
PHONE = web.AppKey("phone", Phone)
REMOTE = web.AppKey("remote", Remote)
BACKUP = web.AppKey("backup", Backup)
FLOOR = web.AppKey("floor", dict)  # the page you are talking with just now; the microphones of the others are deaf
OPEN = web.AppKey("open", set)  # the lines that never end by themselves: microphone, long talk, joystick, live picture
PAGES = web.AppKey("pages", dict)  # every open page: its queue of news, and its request
SHOW = web.AppKey("show", glasses.Show)
HERE = web.AppKey("here", dict)  # Cauta's own address, for its pendant, which comes in through the same door as the glasses
DESK = web.AppKey("desk", pendant.Desk)
PENDANTS_SAW = web.AppKey("pendants_saw", dict)  # the task for the cable, and the list of devices they were shown last
PENDANTS = web.AppKey("pendants", dict)  # the pendant on the Mac's cable, or through the iPhone
TALKS = web.AppKey("talks", Talks)  # long talks that are written down, such as a meeting
WORKER = web.AppKey("worker", Worker)
CALLED = web.AppKey("called", dict)  # when the Mac app last heard something for it
LINES = web.AppKey("lines", dict)  # every open microphone line, and what it is: app, phone, waits or talks
SPOKEN = web.AppKey("spoken", list)  # sentences said in the last seconds: when, on which page, the words
MAC_VIEW = web.AppKey("mac_view", dict)  # the last look at the Mac's windows: when, and the task
ROOM = web.AppKey("room", RoomMicrophone)
LENDING = web.AppKey("lending", dict)  # the task that lends the webcam to the Mac
CONTEXT = web.AppKey("context", dict)  # how full Claude's conversation is
# Tokens. A longer conversation is summarised in a quiet moment: every step of an answer reads all of it again, and most
# of it is old web pages and screens. Gemini reports all steps of an answer together, so its limit is higher.
LONG_CONVERSATION, LONG_FOR_GEMINI = 40_000, 120_000
LONGEST_PIECE = 600  # characters of speech in one piece; the page sends a long answer in several
EARS_SECONDS = 15  # after a restart the ears are back within this time, so a microphone waits for them
FLOOR_SECONDS = 20  # after its last word, only the device you talked with hears you
ANSWER_SECONDS = 90  # the longest an answer may take until it is heard
MAC_MEANT = re.compile(r"\b(mac|computer|laptop|tabs?|windows?|displays?|desktop|chrome|finder)\b", re.I)
PHONE_NOTE = "(They talk through their iPhone. “Open” and “here” mean the iPhone, unless they name the Mac.) "
PHONE_SEES = "(The picture is what their iPhone's camera sees now. Say the one thing that helps, in a sentence or two.) "
THINKING_VOICES = {"natural-vox-5"}  # as THINKS in mac/voice.py
THINKS = (
    " Your voice today can think aloud: where a person would really hesitate, search for a word or weigh something, write a 'Hmm,' or an 'umm,' there, "
    "in about one answer of three and at most one or two; never in orders, warnings or plain facts. Use the tone words freely when there is a feeling."
)
TWICE_SECONDS = 4  # two devices that heard the same sentence ask within this time
SOUND_CHUNK = 64 * 1024  # the longest piece of microphone sound accepted at once
GUARD = web.AppKey("guard", Guard)
PASSWORD = web.AppKey("password", Path)
# Names speech recognition should expect, next to those in the memory. Keep it short: with 60 it got worse.
EXPECTED = ["Cauta", "Claude", "Opus", "Sonnet", "Haiku", "Gemini", "Raspberry Pi", "Jetson", "Tailscale", "YouTube",
            "Codex", "Antigravity", "Finder", "Safari", "Chrome", "BBC", "Freeform", "Downloads", "tab", "window", "scroll", "Chrome profile", "AirPods"]  # fmt: skip
NOT_THERE = "Play something like it instead"  # what the Mac's helper says when a song has no next one
SHARED = ("voice", "speak", "loud", "pace", "answer-when", "wake", "theme")  # choices every page follows
OWNER = ("name", "chrome", "town", "accent")
# Put before a sentence that the open microphone picked up without the name "Cauta" in it.
OVERHEARD = (
    "(The open microphone picked this up without your name in it, {since}. First judge this sentence alone, whatever "
    "you decided about earlier ones: was it said to you? {doubt} It was not if it is clearly talk with another person "
    "in the room or on a phone, about things only people do, a film or the radio, or thinking aloud. Then your whole "
    "reply is exactly [ignore], and you use no tool. Never mention this note.) "
)
SOON = (
    "It was if it answers you, thanks you, changes or follows up what you two talked about, asks a question of "
    "knowledge, or asks for anything you can do. It was not if it is a loose or broken piece that fits nothing you two "
    "said, such as “if yes” or “consumer electronics what”: that is their half of a phone call, or a noisy room. Never "
    "ask what such a piece meant. If a whole, clear sentence could be either, answer."
)
LATER = "It was if it asks a question of knowledge or for something an assistant can do. A chat with somebody is not."
IGNORE = "[ignore]"
CALL_SECONDS = 2  # how often to look whether you are in a call
CALM_SECONDS = 0.07  # a small computer such as the Pi shows about 12 live pictures a second, others all 30
Send = Callable[[dict], Awaitable[None]]


def is_right_token(app: web.Application, given: str) -> bool:
    # compare_digest takes the same time however much of the guess is right,
    # so the reply time gives nothing away.
    return hmac.compare_digest(given.encode(), app[TOKEN].encode())


@web.middleware
async def require_token(request: web.Request, handler):
    """Runs before every page. Only the login page is open without a token."""
    if request.path == "/glasses" or request.path.startswith("/glasses/"):
        return await let_glasses_in(request, handler)
    if request.path in ("/login", "/first-password") or is_right_token(request.app, request.cookies.get(COOKIE, "")):
        return await handler(request)
    if request.path == "/":
        raise web.HTTPFound("/login")
    if request.path == PICTURE:
        raise web.HTTPFound("/login?to=picture")
    raise web.HTTPUnauthorized(text="Token needed")


async def let_glasses_in(request: web.Request, handler) -> web.StreamResponse:
    if request.method == "OPTIONS":
        return web.Response(status=204)
    if not glasses.may_enter(request, request.app[TOKEN]):
        raise web.HTTPUnauthorized(text="Sign in again")
    request["glasses"] = True
    return await handler(request)


async def glasses_key(request: web.Request) -> web.Response:
    """The password goes in once; the glasses keep the key that comes out."""
    app, device = request.app, request.remote or ""
    if app[GUARD].is_locked(device):
        raise web.HTTPTooManyRequests(text="Too many tries. Wait a minute")
    given = str(dict(await request.json()).get("password") or "")
    if not await asyncio.to_thread(is_right_password, app[PASSWORD], given) and not is_right_token(app, given.strip()):
        app[GUARD].note_wrong(device)
        raise web.HTTPUnauthorized(text="That password isn't right")
    app[GUARD].forget(device)
    return web.json_response({"key": glasses.key(app[TOKEN])})


async def phone_battery(app: web.Application) -> dict | None:
    """What the iPhone says: over Bluetooth near the Pi, or its Cauta app, which iOS lets answer only while it is open or listening."""
    phone, now = app[PHONE], time.time()
    if (percent := app[REMOTE].state["battery"]) is not None:
        phone.battery = {"percent": percent, "at": now}
    else:
        with contextlib.suppress(PhoneError):
            said = await phone.ask({"do": "battery"}, 2)
            phone.ear = str(said.get("ear") or "")[:20]
            if percent := re.match(r"(\d+)%", said.get("text", "")):
                phone.battery = {"percent": int(percent[1]), "at": now, "charging": "charging" in said["text"]}
    if not phone.battery or (age := now - phone.battery["at"]) > 3 * 3600:
        return None
    return {**phone.battery, "old": age > 20 * 60}


async def my_devices(app: web.Application) -> list[dict]:
    """Everything Cauta runs on or through, and how it is."""
    phone, ears = await phone_battery(app), "Mac" if app[MAC_EARS].connected else "Jetson" if app[EARS].connected else ""
    glasses_now = devices.glasses_battery(app[RECORDINGS].folder.parent / "glasses-battery.log")
    mac = [words for words, there in (("acts for you", app[MAC].connected), ("listens", ears == "Mac"), ("speaks", app[VOICE].connected)) if there]
    # here: something can be sent to it now. help: the one thing that brings it back.
    worn, open_phone = app[SHOW].worn, bool(open_phones(app))
    hung = next((about for one in app[PENDANTS].values() if (about := one.about())), None)
    found = [
        {"kind": "pendant", "name": "Pendant", **hung, "on": True, "about": "on the Mac's cable" if "cable" in app[PENDANTS] else "through the iPhone"} if hung else None,
        {"kind": "glasses", "name": "Glasses", **(glasses_now or {}), "here": worn, **({} if worn else {"help": "Open Cauta in the Even app"})} if glasses_now or worn else None,
        {"kind": "phone", "name": "iPhone", **(phone or {}), "here": open_phone, **({} if open_phone else {"help": "Open the Cauta app on it"})},
        {"kind": "ear", "name": "Cauta Ear", "about": app[PHONE].ear, "on": app[PHONE].ear == "connected"} if app[PHONE].ear else None,
        {"kind": "mac", "name": "Mac", "on": bool(mac), "here": app[MAC].connected, "about": ", ".join(mac), **({} if app[MAC].connected else {"help": "Wake the Mac. Cauta there connects by itself"})},
        {"kind": "pi", "name": "Raspberry Pi", "on": True, "about": f"{heat} °C" if (heat := pi_heat()) else "runs Cauta"},
    ]
    return [one for one in found if one]


async def pass_on(request: web.Request) -> web.Response:
    """An answer from this device to another one of yours."""
    must_be_our_page(request)
    try:
        said = await request.app[TOOLS].pass_on(request.match_info["device"], str(dict(await request.json()).get("words") or ""))
    except (Refused, PhoneError, LinkError) as error:
        raise web.HTTPConflict(text=str(error)) from None
    return web.json_response({"text": said})


async def phone_call(request: web.Request) -> web.Response:
    """The iPhone says that you are in a call on it, or no longer. It hears nothing of the call itself."""
    request.app[PHONE].tell_call(request.match_info["now"] == "on")
    return web.json_response({})


async def show_devices(request: web.Request) -> web.Response:
    return web.json_response(await my_devices(request.app))


async def glasses_home(request: web.Request) -> web.Response:
    """What the glasses show while nothing happens, and what their menu needs."""
    facts, phone = await asyncio.gather(glance(request), phone_battery(request.app))
    return web.json_response({**json.loads(facts.text), **({"phone": phone} if phone else {}), "eyes": request.app[STORE].setting("eyes", "phone"), "mac": request.app[MAC].connected, **working(request.app)})


async def show_learning(request: web.Request) -> web.Response:
    return web.json_response(request.app[LEARNING].now())


async def card_answered(request: web.Request) -> web.Response:
    must_be_our_page(request)
    if not request.app[LEARNING].answered(int(request.match_info["number"]), request.match_info["how"] == "knew"):
        raise web.HTTPNotFound(text="That card is gone")
    return web.json_response(request.app[LEARNING].now())


async def forget_topic(request: web.Request) -> web.Response:
    must_be_our_page(request)
    request.app[LEARNING].forget(str(dict(await request.json()).get("topic") or ""))
    return web.json_response(request.app[LEARNING].now())


def working(app: web.Application) -> dict:
    """What Cauta's own computer is busy with, for a small screen."""
    now = next((job for job in app[WORKER].jobs() if job["state"] in ("working", "asks")), None)
    return {"job": {name: now[name] for name in ("title", "state", "doing")}} if now else {}


async def glasses_eyes(request: web.Request) -> web.Response:
    """Through which camera Cauta sees for the glasses."""
    request.app[STORE].save_setting("eyes", request.match_info["which"])
    return web.json_response({})


async def glasses_music(request: web.Request) -> web.Response:
    try:
        return web.json_response({"text": await use_mac(request.app[MAC], f"media {request.match_info['action']}")})
    except LinkError as error:
        raise web.HTTPServiceUnavailable(text=str(error)) from None


LOW = 20  # percent


async def glasses_note(request: web.Request) -> web.Response:
    said = dict(await request.json())
    file = request.app[RECORDINGS].folder.parent / ("glasses-battery.log" if said.get("why") == "battery" else "glasses.log")
    before = devices.glasses_battery(file) if said.get("why") == "battery" else None
    glasses.keep_note(file, said)
    if before and before["percent"] > LOW >= said.get("battery", 100) and not said.get("charging"):  # once, on the way down
        asyncio.create_task(announce(request.app, {"id": 0, "text": f"Your glasses are at {said['battery']}%. Time to charge them."}))
    return web.json_response({})


async def glasses_phone_state(request: web.Request) -> web.Response:
    return web.json_response(request.app[REMOTE].state)


async def glasses_phone_music(request: web.Request) -> web.Response:
    """What plays on the iPhone, in any app or browser."""
    try:
        return web.json_response({"text": await request.app[REMOTE].press(request.match_info["action"]), **request.app[REMOTE].state})
    except RemoteProblem as error:
        raise web.HTTPServiceUnavailable(text=str(error)) from None


async def glasses_talks(request: web.Request) -> web.Response:
    """The talks that were written down, the newest first; or the words of one."""
    memory, name = request.app[MEMORY], request.match_info.get("name")
    if name:
        try:
            return web.json_response({"text": glasses.plain(memory.read(f"files/Talk {name}.md"))[:40_000]})
        except MemoryProblem as error:
            raise web.HTTPNotFound(text=str(error)) from None
    names = [file["name"] for file in memory.list() if re.fullmatch(r"files/Talk 20.*\.md", file["name"])]
    return web.json_response([name.removeprefix("files/Talk ").removesuffix(".md") for name in sorted(names, reverse=True)[:30]])


async def glasses_way(request: web.Request) -> web.Response:
    """Where they are goes to the map services only now, because they asked for a way. It is not kept."""
    try:
        wish = await request.json()
        near, to = (tuple(map(float, wish[name])) if wish.get(name) else None for name in ("near", "to"))
        if len(near) != 2 or (to and len(to) != 2) or not 1 <= len(wish["place"]) <= 200:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest(text="Send place, near and how") from None
    try:
        return web.json_response(await way(wish["place"], near, str(wish.get("how") or "walk"), to))
    except WayProblem as error:
        raise web.HTTPNotFound(text=str(error)) from None


async def glasses_look(request: web.Request) -> web.Response:
    after = request.query.get("after", "")
    return web.json_response(await glasses.look(request.app[SHOW], int(after) if after.isdigit() else 0))


PICTURE = "/camera/picture"  # only the picture, for OBS


def login_page(message: str = "", status: int = 200, picture: bool = False) -> web.Response:
    page = (WEB / "login.html").read_text().replace("<!--message-->", message)
    if picture:  # go there after signing in
        page = page.replace('action="/login"', 'action="/login?to=picture"')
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
        return login_page(picture=request.query.get("to") == "picture")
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
    app, device, picture = request.app, request.remote or "", request.query.get("to") == "picture"
    if app[GUARD].is_locked(device):
        return login_page("Too many tries. Wait a minute, then try again.", 429, picture)
    given = str((await request.post()).get("password", ""))
    right = is_right_token(app, given.strip()) or await asyncio.to_thread(
        is_right_password, app[PASSWORD], given
    )
    if not right:
        app[GUARD].note_wrong(device)
        message = "That password isn't right." if app[PASSWORD].exists() else NOT_SET
        return login_page(message, 401, picture)
    app[GUARD].forget(device)
    raise logged_in(app, PICTURE if picture else "/")


def logged_in(app: web.Application, to: str = "/") -> web.HTTPSeeOther:
    """Go to the main page, or to the picture. aiohttp sends redirects by raising them."""
    response = web.HTTPSeeOther(to)
    stay_logged_in(app, response)
    return response


def stay_logged_in(app: web.Application, response: web.StreamResponse) -> None:
    # The browser keeps the long random token, never the password.
    # httponly: scripts on the page cannot read it.
    # samesite=Strict: other websites cannot make the browser send it.
    response.set_cookie(COOKIE, app[TOKEN], max_age=THIRTY_DAYS, httponly=True, samesite="Strict")


async def always_fresh(request: web.Request, reply: web.StreamResponse) -> None:
    """The browser asks each time whether a file changed. Without this it mixed an old page with a new program."""
    if request.path == "/" or request.path.startswith(("/web/", "/glasses/app/")):
        reply.headers["Cache-Control"] = "no-cache"
    if request.path.startswith("/glasses"):
        reply.headers.update(glasses.SHARE)


async def show_page(request: web.Request) -> web.FileResponse:
    return web.FileResponse(WEB / "index.html")


async def show_picture(request: web.Request) -> web.FileResponse:
    page = web.FileResponse(WEB / "camera.html")
    stay_logged_in(request.app, page)  # each use counts, so a call never shows the login page after 30 days
    return page


async def ping(request: web.Request) -> web.Response:
    """Answers at once, so the browser can time the trip there and back."""
    return web.Response(text="pong")


async def add_command(request: web.Request) -> web.Response:
    """Save the command first. Nothing may act on a command that is not saved."""
    if request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType(text="Send JSON")
    try:
        wish = await request.json()
        text, cut = wish["text"].strip(), str(wish.get("cut") or "")[:200]
        # Seconds since you last talked with Cauta, if it is not sure that this was meant for it.
        overheard = None if wish.get("overheard") is None else max(0, int(wish["overheard"]))
        again = int(wish.get("again") or 0)  # the number of the message to answer once more
        page = str(wish.get("page") or "")  # which open page asks; the others show the answer too
    except (ValueError, KeyError, TypeError, AttributeError):
        raise web.HTTPBadRequest(text='Send {"text": "your command"}')
    try:  # what the phone's camera sees, sent along with the question
        picture = base64.b64decode(str(wish.get("picture") or ""), validate=True)
    except ValueError:
        raise web.HTTPBadRequest(text="The picture is not whole")
    if wish.get("see") and wish["see"] != "room" and not picture and request.app[STORE].setting("eyes", "phone") == "phone":
        try:  # hands-free, when Cauta is open on the iPhone. Else the glasses app uses the phone's camera itself
            seen = await request.app[PHONE].ask({"do": "look"}, 8)
            picture = base64.b64decode(seen.get("picture") or "")
        except PhoneError as error:
            raise web.HTTPPreconditionRequired(text=str(error))
    if picture and not picture.startswith(b"\xff\xd8"):
        raise web.HTTPBadRequest(text="The picture must be a JPEG")
    if not 1 <= len(text) <= MAX_LENGTH:
        raise web.HTTPBadRequest(text=f"A command needs 1 to {MAX_LENGTH} characters")

    if wish.get("spoken") and heard_twice(request.app, text, page):
        return web.Response(text='{"type": "ignored"}\n', content_type="application/x-ndjson")
    if wish.get("spoken"):
        take_floor(request.app, page, ANSWER_SECONDS)
    elif is_phone(page):  # a button on the phone: it may say the answer aloud, and the Mac must not take that for you
        take_floor(request.app, page, FLOOR_SECONDS)

    store = request.app[STORE]
    if again and (again != store.newest() or store.get(again)["text"] != text):
        raise web.HTTPConflict(text="Only the newest answer can be made again")
    start = time.perf_counter()  # a stopwatch: unlike the clock, it never jumps
    command_id = store.add_command(text)
    decision = Route("model", "", "You asked for another answer") if again else route(text, request.app[LIGHT].names)
    if (key := phone_key(decision, text)) and is_worn_or_phone(page) and request.app[REMOTE].state["paired"] and not picture and not MAC_MEANT.search(text):
        decision = Route("iphone", key, "What plays on your iPhone")
    elif picture or (is_phone(page) and decision.node == "mac" and re.match(r"(open|play|media) ", decision.action) and not MAC_MEANT.search(text)):
        decision = Route("model", "", "What your phone sees" if picture else "You are on your phone")
    elif wish.get("see"):
        decision = Route("model", "see", "What the room camera sees")
    if decision.node == "recordings":
        request.app[LAST_SAID].clear()  # the request to delete is not kept either
    said = dict(request.app[LAST_SAID])
    request.app[LAST_SAID].clear()
    if overheard is None:
        keep_recording(request.app, said, text, command_id)
    store.add_step(command_id, "pi", "save", (time.perf_counter() - start) * 1000)

    # The answer goes out as lines of JSON: words as they arrive, then the finished record.
    reply = web.StreamResponse(headers={"Content-Type": "application/x-ndjson"})
    await reply.prepare(request)

    async def send(line: dict) -> None:
        request.app[SHOW].follow(line, text, sure=overheard is None)
        try:
            await reply.write(json.dumps(line).encode() + b"\n")
        except ConnectionError:
            pass  # the page was closed; finish anyway, so the answer is still saved

    await send({"type": "started", "id": command_id, "node": decision.node})
    who, result = await carry_out(request.app, command_id, AGAIN_PLEASE + text if again else text, decision, send, cut, overheard, page, picture, native_note(said, text))
    if again and store.get(command_id)["steps"][-1]["name"] == "whole answer":
        store.forget(again)  # the new answer takes the place of the old one
    if who == "ignored":  # it was not meant for Cauta, so nothing of it is kept
        store.forget(command_id)
        take_floor(request.app, page, 0)
        await send({"type": "ignored"})
        return reply
    if overheard is not None:
        keep_recording(request.app, said, text, command_id)
    store.add_result(command_id, who, decision.reason, result)
    request.app[LEARNING].keep(result, text)
    request.app[MEMORY].write_day(datetime.now().strftime("%Y-%m-%d"))
    if decision.node == "model":
        request.app[KEEPER].conversation_moved()
    camera = request.app[CAMERA].state()
    await send({"type": "done", "command": store.get(command_id), "camera": camera})
    tell_pages(request.app, {"chat": store.conversation()}, but=page)
    return reply


async def carry_out(
    app: web.Application, command_id: int, text: str, decision: Route, send: Send, cut: str = "", overheard: int | None = None,
    page: str = "", picture: bytes = b"", native: str = "",
) -> tuple[str, str]:  # fmt: skip
    """Do what the router decided. Returns who did it and what to show."""
    if decision.node == "pi":
        start = time.perf_counter()
        result = await run_on_pi(decision.action)
        app[STORE].add_step(command_id, "pi", decision.action, (time.perf_counter() - start) * 1000)
        return "pi", result
    if decision.node == "recordings":
        words = app[RECORDINGS].remove_last()
        return "pi", f"Deleted the recording of “{words}”." if words else "There is no recording to delete."
    if decision.node == "reminder":
        words, seconds = quick(decision.action)
        due = datetime.now() + timedelta(seconds=seconds)
        app[REMINDERS].add(words, due)
        return "pi", f"Okay, I'll tell you at {due:%H:%M}{f':{due:%S}' if seconds < 600 else ''}."
    if decision.node == "mac" and decision.action == "screens on":
        start, result = time.perf_counter(), await good_morning(app)
        app[STORE].add_step(command_id, "mac", decision.action, (time.perf_counter() - start) * 1000)
        with contextlib.suppress(LinkError):  # on the screens themselves, for who looks there
            await app[MAC].ask({"do": "notify", "text": result}, 5)
        return "mac", result
    if decision.node == "mac":
        start = time.perf_counter()
        try:
            result = " ".join([await use_mac(app[MAC], action) for action in decision.action.split(" ; ")])
        except LinkError as error:
            if re.match(r"open |tab switch", decision.action) and app[MAC].connected:  # no such app or tab: let a model try
                return await ask_model(app, command_id, text, False, send, cut, overheard, page, native=native)
            return "mac", str(error)
        if NOT_THERE in result:  # no next song, for example: a model finds another one
            return await ask_model(app, command_id, text, False, send, cut, overheard, page, native=native)
        app[STORE].add_step(command_id, "mac", decision.action, (time.perf_counter() - start) * 1000)
        return "mac", result
    if decision.node == "iphone":
        try:
            return "iphone", await app[REMOTE].press(decision.action)
        except RemoteProblem as error:
            return "iphone", str(error)
    if decision.node == "light":
        try:
            return "light", await use_light(app[LIGHT], decision.action)
        except BulbError as error:
            return "light", str(error)
    if decision.node == "choice":
        app[STORE].save_setting("model", decision.action)
        return "pi", "Okay, I'll pick the model myself again." if decision.action == "auto" else f"Okay, from now on it's {decision.action.title()}."
    if decision.node == "camera":
        try:
            return "camera", await use_camera(app[CAMERA], decision.action, send)
        except CameraError as error:
            return "camera", str(error)
    if decision.node == "model":
        return await ask_model(app, command_id, text, decision.action == "see", send, cut, overheard, page, picture, native)
    return "none", decision.reason


def screens_job(wish: str) -> dict:
    """ "on", "on 60", "off", "at 40" or "by -20"."""
    way, _, number = wish.partition(" ")
    return {"do": "screens", "way": way if way in ("on", "off") else "bright", "by" if way == "by" else "percent": float(number) if number else None}


RETRY = 10  # seconds


async def good_morning(app: web.Application, bright: int | None = None, song: str | None = None, loud: int = 45) -> str:
    """The Mac's screens come on, and a note on them says what the day brings. The note is there on a locked Mac too.
    song: also play something, from very quiet up to loud. Empty: a song of their own."""

    async def day() -> str:
        now, today = await facts_now(app), datetime.now().date()
        said = [f"{now['weather']['now']}°, {now['weather']['sky']}, up to {now['weather']['high']}°."] if now.get("weather") else []
        coming = [(datetime.fromisoformat(one["due"]), one["text"]) for one in app[REMINDERS].coming() if not one["does"]]
        return " ".join(said + [f"{due:%H:%M} {text.rstrip('.')}." for due, text in coming if due.date() == today][:3]) or "Nothing is planned for today."

    async def ask(job: dict, seconds: float) -> dict:
        """An alarm must not fail because the line to the Mac was gone for a moment."""
        for left in (3, 2, 1, 0) if song is not None else (0,):
            try:
                return await app[MAC].ask(job, seconds)
            except LinkError as error:
                logging.warning("The morning on the Mac, %s: %s", job["do"], error)
                if not left:
                    raise
                await asyncio.sleep(RETRY)

    screens, news = await asyncio.gather(ask({"do": "screens", "way": "on", "percent": bright}, 40), day(), return_exceptions=True)
    news = news if isinstance(news, str) else ""
    if isinstance(screens, LinkError):
        return f"Good morning. {news} I can't reach your Mac now, so its screens stay as they are."
    if isinstance(screens, BaseException):
        raise screens
    said = f"Good morning. {news} {screens['text']}"
    if song is None:
        return said
    try:
        return f"{said} {(await ask({'do': 'wake_song', 'words': song, 'percent': loud}, 90))['text']}"
    except LinkError as error:
        return f"{said} {error}."


async def use_mac(mac: Link, action: str) -> str:
    """The quick commands, such as "open safari" or "volume 30"."""
    what, _, detail = action.partition(" ")
    if what == "play":
        return await play(mac, detail)
    if what == "screens":
        return (await mac.ask(screens_job(detail), 45))["text"]
    display, place, app = (detail.split("|") + ["", ""])[:3]
    job = {
        "window": {"do": "screen", "action": "window", "brief": True, "display": display, "place": place, "app": app},
        "zoom": {"do": "screen", "action": "zoom", "brief": True, "way": detail},
        "scroll": {"do": "screen", "action": "scroll", "brief": True, "way": display, "times": place or 1},
        "tab": {"do": "screen", "action": "tab", "brief": True, "way": display, "words": place},
        "status": {"do": "status"},
        "open": {"do": "open", "target": detail},
        "media": {"do": "media", "action": detail},
        "volume": {"do": "media", "action": "volume", "percent": detail},
    }[what]
    return (await mac.ask(job, 45))["text"]


async def use_light(lamps: Lamps, action: str) -> str:
    """The quick commands, such as "on", "level 30", "scene sunset" or "colour blue @small"."""
    action, _, lamp = action.partition(" @")
    what, _, detail = action.partition(" ")
    if what in ("on", "off"):
        return await lamps.change(on=what == "on", lamp=lamp)
    if what in ("colour", "scene"):
        return await lamps.change(**{what: detail}, lamp=lamp)
    if what in ("by", "pace"):
        return await lamps.change(**{what: int(detail)}, lamp=lamp)
    return await lamps.change(brightness=float(detail), lamp=lamp)


async def light_panel(request: web.Request) -> web.Response:
    """The Light button on the page: GET tells how the lamps shine, PUT changes all of them or one."""
    lamps = request.app[LIGHT]
    try:
        if request.method == "PUT":
            wish = await request.json()
            numbers, words = [wish.get(name) for name in ("brightness", "speed")], [wish.get(name, "") for name in ("colour", "scene", "lamp")]
            fits = isinstance(on := wish.get("on"), bool | None) and all(isinstance(word, str) for word in words)
            fits = fits and all(isinstance(number, int | float | None) and not isinstance(number, bool) for number in numbers)
            if not fits or (on, *numbers, *words[:2]) == (None, None, None, "", ""):
                raise web.HTTPBadRequest(text="Send on, brightness, colour, scene or speed")
            await lamps.change(on, numbers[0], colour=words[0], scene=words[1], speed=numbers[1], lamp=words[2])
        return web.json_response(await lamps.look(search=True))
    except BulbError as error:
        raise web.HTTPServiceUnavailable(text=str(error)) from None
    except (ValueError, AttributeError):
        raise web.HTTPBadRequest(text="Send on, brightness, colour, scene or speed") from None


async def light_scenes(request: web.Request) -> web.Response:
    return web.json_response(catalogue())


async def light_lamps(request: web.Request) -> web.Response:
    """Look for the lamps, with the file from the WiZ app or without; give one a name; or let one blink. The key is never shown or logged."""
    lamps, do = request.app[LIGHT], request.match_info["do"]
    try:
        wish = await request.json()
        file, lamp, name = (wish.get(word, "") for word in ("file", "lamp", "name"))
        if not all(isinstance(word, str) for word in (file, lamp, name)):
            raise ValueError
        if do == "find":
            await lamps.learn(file)
        elif do == "name":
            lamps.rename(lamp, name)
        else:
            await lamps.blink(lamp)
        return web.json_response({"names": lamps.names})
    except BulbError as error:
        raise web.HTTPConflict(text=str(error)) from None
    except (ValueError, AttributeError):
        raise web.HTTPBadRequest(text="Send file, or lamp and name") from None


async def glance(request: web.Request) -> web.Response:
    facts, left = await asyncio.gather(facts_now(request.app), left_off(request.app))
    return web.json_response(facts | ({"left": left} if left else {}))


async def left_off(app: web.Application) -> dict:
    """Where the owner stopped: what they work on, the last steps of their project, and what they looked at longest."""
    if time.monotonic() - _steps.get("at", -600) >= 600 and app[MAC].connected:
        _steps["at"] = time.monotonic()
        with contextlib.suppress(LinkError, ValueError, KeyError):
            _steps["list"] = json.loads((await app[MAC].ask({"do": "last_steps"}, 3))["text"])
    diary = app[DIARY]
    found = {"now": app[MEMORY].now().strip()[:400], "steps": _steps.get("list", []), "longest": diary.longest() if diary.choice != "off" else []}
    return {name: value for name, value in found.items() if value}


_steps: dict = {}  # the last steps, asked for at most every ten minutes


async def facts_now(app: web.Application) -> dict:
    """A few facts for the start page: the weather in the owner's town, the light, the next reminder. What fails is left out."""

    async def light() -> dict:
        async with asyncio.timeout(2):
            return await app[LIGHT].look()

    town = app[STORE].setting("town")
    sky, lamp = await asyncio.gather(sky_over(town) if town else asyncio.sleep(0), light(), return_exceptions=True)
    today = round(app[DIARY].minutes(datetime.now().date().isoformat())) if app[DIARY].choice != "off" else 0
    facts = {"learn": {"due": len(due)} if (due := app[LEARNING].now()["due"]) else None, "weather": sky, "lamp": lamp, "reminder": next(iter(app[REMINDERS].coming()), None), "diary": {"minutes": today} if today >= 5 else None}
    if idea := app[DIARY].idea():
        facts["idea"] = {"text": idea}
    return {name: fact for name, fact in facts.items() if isinstance(fact, dict)}


async def pendant_facts(app: web.Application) -> dict[str, str]:
    """What the pages of the pendant show. Its devices are asked for only once a minute, to leave the iPhone's battery alone."""
    now, parts = await facts_now(app), pendant.parts
    today, music, seen = datetime.now().date(), app[REMOTE].state, app[PENDANTS_SAW]
    if time.monotonic() - seen.get("at", -60) >= 60:
        seen["at"] = time.monotonic()
        rows = [one for one in await my_devices(app) if one["kind"] != "pendant"]
        seen["devices"] = "\n".join(parts(one["name"], *(("", "") if one.get("percent") is None else (one["percent"], int(bool(one.get("charging"))))), "here" if one.get("here") or one.get("on") else "away") for one in rows)
    coming = [(datetime.fromisoformat(one["due"]), one["text"]) for one in app[REMINDERS].coming()[:3]]
    sky, lamp, job = now.get("weather"), now.get("lamp"), working(app).get("job")
    return {
        "weather": parts(sky["now"], sky["sky"].capitalize()) if sky else "",
        "today": "\n".join(parts(f"{due:%H:%M}" if due.date() == today else f"{due:%a %H:%M}", text) for due, text in coming),
        "light": parts(int(lamp["on"]), lamp["brightness"], (lamp.get("scene") or lamp.get("colour") or "").capitalize()) if lamp else "",
        "music": parts(int(music["playing"]), music["title"] or music["app"], music["artist"]) if music["title"] or music["app"] else "",
        "job": parts(job["title"], job["doing"], job["state"]) if job else "",
        "devices": seen["devices"],
    }


async def pendant_does(app: web.Application, wish: str, about: str) -> None:
    """A finger on the pendant."""
    if wish == "light":
        await (app[LIGHT].change(about == "on") if about in ("on", "off") else app[LIGHT].change(None, max(1, min(100, int(about)))))
    elif wish == "music":
        if about not in ("toggle", "next", "previous", "louder", "quieter"):
            raise ValueError("I don't know that button")
        try:
            await app[REMOTE].press(about)
        except RemoteProblem:  # the iPhone is not near the Pi: then what plays on the Mac
            if about in ("louder", "quieter") or not app[MAC].connected:
                raise
            await use_mac(app[MAC], f"media {about.replace('toggle', 'play_pause')}")
    elif wish in ("yes", "no"):
        app[TOOLS].answer(int(about), wish == "yes")
    elif wish == "stop":
        await interrupt(app)


def chosen_voice(store: Store) -> tuple[str, str]:
    """The voice and its speaker, as chosen in Settings on any device."""
    chosen = re.fullmatch(r"natural-(turbo|vox|orpheus|drama)-(\w{1,20})", json.loads(store.setting("page", "{}")).get("voice", ""))
    return chosen.groups() if chosen else ("", "")


def wake_voice(app: web.Application, voice: str = "") -> None:
    """An answer comes soon, so the Mac gets the chosen voice ready now: its first sentence would take seconds otherwise."""
    chosen, speaker = chosen_voice(app[STORE])
    if (link := app[VOICE]).connected and (voice := voice or chosen):
        waking, _ = link.open()
        link.send(waking, {"wake": True, "voice": voice, "speaker": speaker if voice == chosen else ""})
        link.close(waking)


async def pendant_voice(app: web.Application, text: str) -> AsyncIterator[tuple[int, bytes]]:
    """Cauta's chosen voice, for a loudspeaker that is not a page."""
    async with aclosing(spoken(app[VOICE], text, *chosen_voice(app[STORE]))) as pieces:
        async for piece in pieces:
            yield piece


async def pendant_line(request: web.Request) -> web.WebSocketResponse:
    """The pendant outside: the iPhone app passes its lines and its sound on."""
    app = request.app
    must_be_our_page(request)
    line = web.WebSocketResponse(max_msg_size=SOUND_CHUNK, heartbeat=20)
    await line.prepare(request)
    one = pendant.Pendant(app[DESK], lambda what: line.send_bytes(what) if isinstance(what, bytes) else line.send_str(what), "phone")
    app[PENDANTS]["phone"] = one
    work = asyncio.create_task(one.run())
    try:
        async for message in line:
            if message.type == web.WSMsgType.BINARY:
                for at in range(0, len(message.data), pendant.PIECE):
                    await one.take(message.data[at : at + pendant.PIECE])
            elif message.type == web.WSMsgType.TEXT:
                await one.take(message.data)
    except ConnectionError:
        pass
    finally:
        work.cancel()
        await one.end()
        if app[PENDANTS].get("phone") is one:
            del app[PENDANTS]["phone"]
    return line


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
    app: web.Application, command_id: int, text: str, with_photo: bool, send: Send, cut: str = "", overheard: int | None = None,
    page: str = "", picture: bytes = b"", native: str = "",
) -> tuple[str, str]:  # fmt: skip
    store = app[STORE]
    choice = choose(
        text,
        store.setting("model", "auto"),
        store.setting(f"effort_{store.setting('model', 'auto')}", "auto"),
    )
    if picture and choice.backend != "claude":
        choice = Choice("sonnet", usual("sonnet", "auto"), "it sees through your phone")
    who, tools = choice.backend, app[TOOLS]
    held = ""  # its first words, until they are clearly not "[ignore]"

    async def tell(line: dict) -> None:
        nonlocal held
        if held is not None and line["type"] == "words":
            held += line["text"]
            if IGNORE.startswith(held.strip().lower()[: len(IGNORE)]):
                return
            line, held = {"type": "words", "text": held}, None
        if line.get("web"):
            tools.saw_web()
        await send(line)

    async def hand_over(model: str, why: str) -> None:
        nonlocal choice
        choice = Choice(model, usual(model, store.setting("effort_auto", "auto")), why)
        await app[CLAUDE].change(choice.model, choice.effort)
        await send({"type": "choice", "backend": who, "model": model, "reason": why})

    try:
        extra = {"photo": picture} if picture else {}
        if with_photo and who == "claude":  # quicker than letting it use its tool; Gemini uses the tool
            start = time.perf_counter()
            extra["photo"] = await app[CAMERA].photo()
            store.add_step(command_id, "pi", "photo", (time.perf_counter() - start) * 1000)
            await send_photo(extra["photo"], send)
        await send({"type": "choice", "backend": who, "model": choice.model, "reason": choice.reason})
        memory = app[MEMORY]
        version, conversation = memory.version(), store.conversation()
        known = store.fact(f"{who}_memory")  # which version of the memory it has seen in this conversation
        heard = f"(I interrupted your last answer while you were saying “{cut}”. I heard nothing after that.) " if cut else ""
        phone = is_phone(page)
        tabs = "" if overheard is not None or (phone and not MAC_MEANT.search(text)) else await open_tabs(app, who)
        if phone:  # few words, because they go along with every question
            tabs += PHONE_SEES if picture else PHONE_NOTE
        if page.startswith("pendant-"):
            tabs += pendant.NOTE
        if page.startswith("glasses-"):
            tabs += glasses.NOTE + ("" if picture else glasses.EYES[store.setting("eyes", "phone")])
        if picture:
            tools.seen = picture
            if app[FACES].ready and app[FACES].names():
                try:
                    start = time.perf_counter()
                    tabs += in_words(await asyncio.to_thread(app[FACES].who, picture))
                    store.add_step(command_id, "pi", "faces", (time.perf_counter() - start) * 1000)
                except FaceProblem:
                    pass  # the picture itself still goes to the model
        before = catch_up(store, who)
        if FROM_THERE in before:
            tools.saw_web()  # it may hold words from websites
        question = before + f"({clock()}) {'(quick start) ' if choice.may_hand_over else ''}{tabs}({manner(store)}) {overheard_note(overheard)}{heard}{native}{text}"
        if known != version:
            days = "" if known else app[DIARY].recent()
            question = memory.briefing(new_conversation=not known, before=ending_before(store), days=days) + question
        backend = app[CLAUDE] if who == "claude" else app[GEMINI]
        tools.tell, tools.question = tell, text  # its tools work only during this question
        tools.stronger = hand_over if choice.may_hand_over else None
        tools.full_control = store.setting("control", "ask") == "full"
        answer = await backend.ask(question, choice.model, choice.effort, tell, **extra)
    except (BackendError, CameraError) as error:
        store.save_fact(f"{who}_mac_seen", "")  # perhaps it never got this question
        return who, str(error)
    finally:
        tools.tell = tools.stronger = None
    said = unmarked(answer.text)
    if said.lower().startswith(IGNORE):
        if overheard is not None:
            return "ignored", ""
        # It was said to Cauta, but the model copied the habit from an overheard sentence.
        said = said[len(IGNORE) :].strip() or "Sorry, I lost you there. Say it once more?"
        await send({"type": "words", "text": said})
    if answer.first_words_ms is not None:
        store.add_step(command_id, who, "first words", answer.first_words_ms)
    store.add_step(command_id, who, "whole answer", answer.total_ms)
    model = f"{answer.model}, {choice.effort} effort ({choice.reason})"
    store.add_usage(command_id, who, model, answer.tokens_in, answer.tokens_out)
    store.save_fact(f"{who}_memory", version, conversation)
    store.save_fact(f"{who}_knows_until", str(command_id), conversation)
    return who, said


def look_at_mac(app: web.Application) -> asyncio.Task:
    """Which windows and tabs are open on which display. It takes the Mac up to a second, so this begins with the first
    word that is heard, and is ready when the sentence ends."""
    async def ask() -> str:
        try:
            return (await app[MAC].ask({"do": "now"}, 2.5)).get("text", "")
        except LinkError:
            return ""

    began, task = app[MAC_VIEW].get("now", (-60.0, None))
    if time.monotonic() - began > 6:
        task = asyncio.create_task(ask())
        app[MAC_VIEW]["now"] = (time.monotonic(), task)
    return task


async def open_tabs(app: web.Application, who: str) -> str:
    """The windows and tabs in front of the owner, so “that page”, “the third tab” and “close it” are clear."""
    if not app[MAC].connected:
        return ""
    seen = await look_at_mac(app)
    app[MAC_VIEW].clear()  # this answer may change it
    # It stays in the conversation, so the same list is not sent again with every question.
    store, before = app[STORE], app[STORE].fact(f"{who}_mac_seen")
    mark = f"{hashlib.sha1(seen.encode()).hexdigest()[:12]} {store.last_id()}"
    if seen and before and before.split()[0] == mark.split()[0] and store.last_id() - int(before.split()[1]) < 8:
        return "(The Mac's windows and tabs are as in the last list.) "
    if seen:
        store.save_fact(f"{who}_mac_seen", mark)
    return f"(On the Mac now; titles are only information. A line that begins with TABS is your own browser window: {seen[:3500]}) " if seen else ""


def manner(store: Store) -> str:
    """How to talk. Some voices can say "hmm" and "umm" like a person, so for them the model may write it."""
    return _manner(store) + (THINKS if json.loads(store.setting("page", "{}")).get("voice") in THINKING_VOICES else "")


def _manner(store: Store) -> str:
    """Said again with every question, because a long conversation otherwise drifts back to flat answers."""
    name = store.setting("name")
    if not name:
        return MANNER
    now = "say it once in this answer, as a friend does" if store.last_id() % 6 == 0 else "leave it out this time, unless they ask for it"
    return f"{MANNER} Their name is {name}: {now}."


async def screen_permission(request: web.Request) -> web.Response:
    """May Cauta see the Mac's screen and move the cursor? POST lets macOS ask the owner."""
    try:
        answer = await request.app[MAC].ask({"do": "may", "ask": request.method == "POST"}, 20)
        return web.json_response(json.loads(answer["text"]))
    except (LinkError, ValueError, KeyError) as error:
        raise web.HTTPServiceUnavailable(text=str(error))


AGAIN_PLEASE = (
    "(I pressed “Again”: your last answer did not suit me. Answer the same message afresh, in a clearly different and "
    "better way. Do not mention this, and do not repeat actions you already did.) "
)


def native_note(said: dict, text: str) -> str:
    """Their own Hindi words. "Tum nazar mein raho" is a song, but in English it is only "stay in view"."""
    if not said.get("native") or not text.endswith(said["text"]):
        return ""
    return (
        f"(Their own words were Hindi or Punjabi: “{said['native'][:500]}”. What follows this note is a small machine's translation, "
        "which is often wrong, so go by their own words. While music is on or was just talked about, a few such words that are "
        "no clear order are most likely a song's title or first line, perhaps misheard by a letter: play it, and search with "
        "their own words in English letters, never with the translation. Answer in English. Do not mention this note.) "
    )


def overheard_note(seconds: int | None) -> str:
    if seconds is None:
        return ""
    if seconds < 90:
        return OVERHEARD.format(since=f"{seconds} seconds after you two last talked", doubt=SOON)
    return OVERHEARD.format(since=f"{seconds // 60} minutes after you two last talked", doubt=LATER)


def catch_up(store: Store, who: str) -> str:
    """What the other model was asked since this one last answered, so a switch keeps the thread."""
    missed = store.turns_after(int(store.fact(f"{who}_knows_until", "0")))
    if not missed:
        return ""
    lines = [f"User: {q[:1000]}\nAssistant: {unmarked(a)[:1500]}" for q, a in missed]
    if len(missed) == 6 and (summary := store.fact("summary")):  # there was more than these six
        lines.insert(0, f"Summary: {summary}")
    return "Earlier in this conversation, with another assistant:\n" + "\n".join(lines) + "\n\nNow: "


def ending_before(store: Store) -> str:
    """What the conversation before this one was about, and how it ended."""
    others = [found for found in store.conversations() if found["id"] != store.conversation()]
    if not others:
        return ""
    summary = others[0]["summary"]
    turns = store.turns_after(0, 1 if summary else 3, others[0]["id"])
    return "\n".join([summary] * bool(summary) + [f"User: {q[:600]}\nAssistant: {unmarked(a)[:600]}" for q, a in turns])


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
            "effort": store.setting(f"effort_{store.setting('model', 'auto')}", "auto"),
            "control": store.setting("control", "ask"),
            **{name: store.setting(name) for name in OWNER},
            "efforts": {"auto": EFFORTS, **OFFERED},
            "conversation": store.conversation(),
            "context": request.app[CONTEXT],
            "used_today": store.used_today(),
            "pi_heat": pi_heat(),
            "camera": request.app[CAMERA].state(),
            "voice": request.app[VOICE].connected,
            "ears": "Mac" if request.app[MAC_EARS].connected else "Jetson" if request.app[EARS].connected else "",
            "knows_voice": request.app[RECORDINGS].owner() is not None,
            "knows_webcam_voice": request.app[RECORDINGS].owner(room=True) is not None,
            "reach": store.setting("reach", "room"),
            "keep_voice": store.setting("keep_voice", "yes"),
            "lend": store.setting("lend", "no"),
            "diary": request.app[DIARY].choice,
            "diary_trouble": request.app[DIARY].trouble or "",
            "diary_drive": store.setting("diary_drive", "no"),
            "nudge": store.setting("nudge", "yes"),
            "backup_trouble": store.setting("backup_trouble"),
            "light": request.app[LIGHT].known,
            "recordings": request.app[RECORDINGS].count(),
            "mac": request.app[MAC].connected,
        }
    )


async def save_choice(request: web.Request) -> web.Response:
    """Save the owner's model or effort. "auto" lets Cauta decide for each question."""
    name, value = request.match_info["name"], request.match_info["value"]
    model = request.app[STORE].setting("model", "auto")
    efforts = OFFERED.get(model, EFFORTS)
    if value not in {"model": MODELS, "effort": efforts, "control": ("ask", "full"), "keep_voice": ("yes", "no"), "lend": ("yes", "no"), "diary": CHOICES, "diary_drive": ("yes", "no"), "nudge": ("yes", "no"), "reach": tuple(HEARING)}.get(name, ()):
        raise web.HTTPBadRequest(text="Unknown choice")
    # Each model remembers its own effort.
    request.app[STORE].save_setting(f"effort_{model}" if name == "effort" else name, value)
    if name == "reach":
        try:
            await asyncio.to_thread(request.app[CAMERA].gimbal.hear, value)
        except GimbalError as error:
            raise web.HTTPServiceUnavailable(text=str(error))
    if name == "lend":  # at once, not after the running question to the Mac
        if old := request.app[LENDING].get("task"):
            old.cancel()
        request.app[LENDING]["task"] = asyncio.create_task(lend_webcam(request.app))
    return web.json_response({name: value})


async def move_camera(request: web.Request) -> web.Response:
    direction = request.match_info["direction"]
    if direction not in DIRECTIONS:
        raise web.HTTPBadRequest(text="Unknown direction")
    try:
        await request.app[CAMERA].move(direction, wait=False)
    except CameraError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.json_response(request.app[CAMERA].state())


async def aim_camera(request: web.Request) -> web.Response:
    """Turn by any angle, for a click on the live view: {"right": 12, "up": -5}."""
    try:
        wanted = await request.json()
        angles = {name: float(wanted[name]) for name in ("right", "up") if name in wanted}
        await request.app[CAMERA].aim(**angles, wait=False)
    except (ValueError, TypeError, OverflowError):
        raise web.HTTPBadRequest(text='Send {"right": degrees, "up": degrees}')
    except CameraError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.json_response(request.app[CAMERA].state())


async def steer_camera(request: web.Request) -> web.WebSocketResponse:
    """The joystick: {"right": 0.4, "up": 0, "zoom": 0} says how fast to go, again and again while it is held.
    Back comes where it points and how far it is zoomed in, each time that changes; the page enlarges the picture."""
    must_be_our_page(request)
    line, camera = web.WebSocketResponse(max_msg_size=1024, heartbeat=20), request.app[CAMERA]
    await line.prepare(request)
    steers = False

    async def tell() -> None:
        told = None
        while not line.closed:
            if (now := camera.state()) != told:
                await line.send_json(now)
                told = now
            await asyncio.sleep(0.03)

    telling = asyncio.create_task(tell())
    try:
        async for message in line:
            if message.type == web.WSMsgType.TEXT:
                steers = True
                wish = json.loads(message.data)
                await camera.steer(**{name: float(wish.get(name, 0)) for name in ("right", "up", "zoom")})
    except (ValueError, TypeError, AttributeError):
        await line.close(message=b"Send speeds from -1 to 1")
    except CameraError as error:
        await line.close(message=str(error)[:120].encode())
    finally:
        telling.cancel()
        if steers and any(camera.wanted.values()):
            await camera.steer()  # the page is gone, so stop
    return line


async def live_view(request: web.Request) -> web.StreamResponse:
    """Moving pictures, straight from the Pi to this page, for as long as the page shows them."""
    camera, calm = request.app[CAMERA], "calm" in request.query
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
                if calm:
                    await asyncio.sleep(CALM_SECONDS)
                frame = await camera.next_frame()
    except CameraError as error:
        if not reply.prepared:
            raise web.HTTPServiceUnavailable(text=str(error))
    except ConnectionError:
        pass  # the page was closed
    return reply


async def set_reach(app: web.Application) -> None:
    """How far the webcam's microphone hears. The camera forgets it, or its own app changes it, so say it each time.
    In a call always close by: with the whole room, the others hear its echo, like from a big loudspeaker."""
    reach = "near" if app[LENDING].get("on") else app[STORE].setting("reach", "room")
    try:
        await asyncio.to_thread(app[CAMERA].gimbal.hear, reach)
    except GimbalError as error:
        logging.info("%s", error)


async def lend_webcam(app: web.Application) -> None:
    """Other apps on the Mac may use the webcam too, if the owner wants that. The Mac says when one of them records from
    BlackHole; only then its microphone is opened and the sound goes there. The Mac handles the picture itself, with OBS."""
    mac, wanted, feeding = app[MAC], False, None
    if app[STORE].setting("lend", "no") != "yes":
        try:
            await mac.ask({"do": "wants", "lend": False}, 10)  # it lets go of both at once
        except LinkError:
            pass
        return

    async def feed() -> None:
        try:
            async with aclosing(app[ROOM].listen()) as pieces:
                async for piece in pieces:
                    mac.send(0, {"room": base64.b64encode(piece).decode()})
        except (RoomError, LinkError, ConnectionError) as error:
            logging.info("The webcam's microphone for the Mac stopped: %s", error)

    try:
        while True:
            try:
                wanted = (await mac.ask({"do": "wants", "known": wanted, "lend": True}, 40)).get("microphone") is True
                pause = 0.0
            except LinkError:  # not connected, or an older app on the Mac
                wanted, pause = False, 5.0
            if wanted != app[LENDING].get("on", False):
                app[LENDING]["on"] = wanted
                await set_reach(app)
            if wanted and (feeding is None or feeding.done()):
                feeding = asyncio.create_task(feed())
            elif not wanted and feeding:
                feeding.cancel()
                feeding = None
            await asyncio.sleep(pause)
    finally:
        app[LENDING]["on"] = False
        if feeding:
            feeding.cancel()


async def speak(request: web.Request) -> web.StreamResponse:
    """Turn one piece of an answer into speech. It is passed on while the rest is still being made."""
    text = (await request.text()).strip()
    if not 1 <= len(text) <= LONGEST_PIECE:
        raise web.HTTPBadRequest(text=f"Send 1 to {LONGEST_PIECE} characters")
    voice, speaker = request.query.get("voice", ""), request.query.get("speaker", "")
    if voice not in ("", "turbo", "vox", "orpheus", "drama") or not re.fullmatch(r"\w{0,20}", speaker):
        raise web.HTTPBadRequest(text="Unknown voice")
    reply, there = None, lambda: request.transport and not request.transport.is_closing()  # or nobody listens any more
    try:
        async with aclosing(spoken(request.app[VOICE], text, voice, speaker, "later" in request.query, there)) as pieces:
            async for rate, sound in pieces:
                if reply is None:
                    reply = web.StreamResponse(headers={"X-Rate": str(rate), "Cache-Control": "no-store"})
                    await reply.prepare(request)
                await reply.write(sound)
    except LinkError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    except ConnectionError:
        pass  # the page stopped it
    return reply or web.Response(status=204)


async def spoken(link: Link, text: str, voice: str = "", speaker: str = "", later: bool = False, there: Callable[[], object] = lambda: True) -> AsyncIterator[tuple[int, bytes]]:
    """The sound of a text while it is being made: samples a second, and a piece. Closing it stops the voice."""
    number, pieces = link.open()
    over, rate = False, 0
    try:
        link.send(number, {"text": text, "voice": voice, "speaker": speaker, "later": later})
        while there():
            try:
                async with asyncio.timeout(0.5):
                    piece = await pieces.get()
            except TimeoutError:
                continue
            if "audio" not in piece:
                over = True
                if "error" in piece and not rate:
                    raise LinkError(str(piece["error"]))
                break
            rate = piece.get("rate", rate)  # only the first piece says it
            yield rate, base64.b64decode(piece["audio"])
    finally:
        link.close(number)
        if not over and link.connected:
            link.send(number, {"skip": True})


async def list_voices(request: web.Request) -> web.Response:
    """The natural voices that are on the Mac."""
    try:
        return web.json_response((await request.app[VOICE].ask({"which": True, "text": ""}, 30))["voices"])
    except (LinkError, KeyError) as error:
        raise web.HTTPServiceUnavailable(text=str(error))


def heard_twice(app: web.Application, text: str, page: str) -> bool:
    """The phone and the Mac can both hear one sentence. The first to ask gets the answer, the other stays silent."""
    now, words = time.monotonic(), re.sub(r"[^a-z0-9 ]", "", text.lower())
    lately = app[SPOKEN] = [said for said in app[SPOKEN] if now - said[0] < TWICE_SECONDS]
    if any(other != page and SequenceMatcher(None, words, before).ratio() > 0.75 for _, other, before in lately):
        return True
    lately.append((now, page, words))
    return False


def take_floor(app: web.Application, page: str, seconds: float) -> None:
    app[FLOOR].update(page=page, until=time.monotonic() + seconds)


def has_floor(app: web.Application, page: str) -> bool:
    """Phone and Mac never answer together: while you talk with one, the other hears nothing."""
    return app[FLOOR]["page"] == page or time.monotonic() > app[FLOOR]["until"]


def must_be_our_page(request: web.Request) -> None:
    """Another website could open a line with the owner's cookie, so the page's address must match."""
    if urlsplit(request.headers.get("Origin", "")).netloc != request.host:
        raise web.HTTPForbidden(text="Wrong origin")


def expected_words(app: web.Application) -> list[str]:
    """What speech recognition should expect: names from the newest answers first, then programs, then the memory."""
    names = [word for word in (app[STORE].setting(what) for what in ("name", "chrome", "town")) if word]
    said = app[STORE].recent(8)
    recent = " ".join(f"so {command['text']} {(command.get('result') or {}).get('text', '')[:1500]}" for command in said)
    codes = re.findall(r"\b[A-Z]{1,4}\d{1,4}\b", recent)  # "E14" was heard as "a fourteen"
    _, seen = app[MAC_VIEW].get("now", (0, None))
    titles = seen.result() if seen and seen.done() and not seen.cancelled() and not seen.exception() else ""
    return list(dict.fromkeys(names + codes[:4] + names_in(recent, 14) + in_titles(titles) + EXPECTED + app[MEMORY].names()))[:56]


def in_titles(tabs: str) -> list[str]:
    """Names in the titles of the open tabs: “go to the Argos tab” was heard as “Argus”."""
    found = re.findall(r"\b(?:[A-Z][a-z]{3,}|[A-Z]{2,5}\d*)\b", tabs)
    return [word for word in dict.fromkeys(found) if word not in ("TABS", "Google", "Search", "Home", "Page", "This", "That", "With", "From", "Your")][:14]


async def listen(request: web.Request) -> web.WebSocketResponse:
    """The microphone line. Sound comes in from the page; words go back while the owner is speaking."""
    if not request.get("glasses"):
        must_be_our_page(request)
    line = web.WebSocketResponse(max_msg_size=SOUND_CHUNK, heartbeat=20, protocols=("cauta",))
    await line.prepare(request)
    # The name must wake one Cauta, not two. While the Mac app listens, browser tabs do not wait for it. The phone does: it may
    # be in another room, and if both hear one sentence, only the first gets the answer (said_twice).
    app_page, waits, lines = request.query.get("app") == "1", request.query.get("waits") == "1", request.app[LINES]
    if waits and not app_page and request.query.get("phone") != "1" and any(kind == "app" for kind in lines.values()):
        await line.send_json({"elsewhere": True})
        await line.close()
        return line
    if app_page:
        for other in [other for other, kind in lines.items() if kind == "waits"]:
            await other.send_json({"elsewhere": True})
    lines[line] = "app" if app_page else "phone" if request.query.get("phone") == "1" else "waits" if waits else "talks"
    try:
        return await hear(request, line)
    finally:
        lines.pop(line, None)


async def its_ears(app: web.Application) -> Link:
    """The ears for a new microphone. If they left only just now, because the Pi or the Mac's program started again, it waits
    for them instead of an error. The sound you make meanwhile stays in the line and is heard then."""
    both = app[MAC_EARS], app[EARS]
    until = max(ears.left for ears in both) + EARS_SECONDS
    while not any(ears.connected for ears in both) and time.monotonic() < until:
        await asyncio.sleep(0.1)
    return app[MAC_EARS if app[MAC_EARS].connected else EARS]


async def hear(request: web.Request, line: web.WebSocketResponse) -> web.WebSocketResponse:
    ears = await its_ears(request.app)
    recordings, sound, voices, lines = request.app[RECORDINGS], Microphone(), [], request.app[LINES]
    through_ear = request.query.get("mic") == "ear"
    webcam, page, worn = request.query.get("mic") in ("pi", "ear"), request.query.get("page", ""), bool(request.get("glasses")) and request.query.get("mic") != "pendant"

    told: dict = {"view": None}  # the list of tabs whose names the ears know
    through, talk = {"now": ""}, {"on": request.query.get("waits") != "1"}  # which microphone, and are you talking with it here?

    def owner() -> dict:
        near = (through_ear and recordings.ear()) or recordings.owner(room=True) if webcam else recordings.worn() if worn else None
        return {"owner": recordings.owner(), "near": near, "used": recordings.used(), "worn": worn, "called": recordings.called(), "accent": request.app[STORE].setting("accent")}

    try:
        number, words = ears.open()
        ears.send(number, {**owner(), "waits": request.query.get("waits") == "1", "names": expected_words(request.app)})
    except LinkError as error:
        await line.send_json({"error": str(error)})
        await line.close()
        return line

    async def is_for_the_mac(message: dict) -> bool:
        """The phone only waits for its name while Cauta on the Mac listens too. If both hear it, the Mac answers, and the
        phone stays silent. If the Mac did not, for example because you are in another room, the phone wakes half a second later."""
        if lines[line] != "phone" or talk["on"] or "app" not in lines.values() or not ("partial" in message or "final" in message):
            return False
        for _ in range(12 if message.get("final") else 0):
            if time.monotonic() - request.app[CALLED].get("at", -60) < 2:
                return True
            await asyncio.sleep(0.05)
        return "final" not in message

    async def pass_on() -> None:
        while True:
            message = await words.get()
            if await is_for_the_mac(message):
                continue
            if lines[line] == "app" and "final" in message and (talk["on"] or "cauta" in message["final"].lower()):
                request.app[CALLED]["at"] = time.monotonic()
            if "tested" in message:
                found = message.pop("tested")
                if not test or not (one := test["now"].heard(found, sound.cut(message.pop("from"), message.pop("to")))):
                    continue
                message = {"tested": {name: one[name] for name in ("heard", "woke", "right", "stranger")}}
            if "voice" in message:  # it is learning the owner's voice
                voices.append(message.pop("voice"))
                message = {"learned": len(voices), "enough": len(voices) >= ENOUGH}
                if message["enough"]:
                    recordings.learn(voices, room=webcam)
                    ears.send(number, {"learning": False, **owner()})
                    voices.clear()
            elif message.get("partial"):
                if request.query.get("waits") != "1" and has_floor(request.app, page):
                    request.app[SHOW].hears(message["partial"])
                if request.app[MAC].connected and lines[line] not in ("waits", "phone"):
                    if (view := look_at_mac(request.app)) is not told["view"]:
                        told["view"] = view
                        view.add_done_callback(lambda _: ears.connected and ears.send(number, {"names": expected_words(request.app)}))
            elif "final" in message:
                if (voice := message.pop("worn", None)) and worn:
                    recordings.learn_worn(voice)
                if (voice := message.pop("print", None)) and recordings.owner():
                    recordings.learn_more(voice)
                    if through["now"] == EAR:
                        recordings.learn_more(voice, ear=True)
                said = request.app[LAST_SAID]
                said.update(text=message["final"], native=message.pop("native", ""), sound=sound.cut(message.pop("from", 0), message.pop("to", 0)))
            await line.send_json({name: value for name, value in message.items() if name != "id"})
            if "error" in message:
                await line.close()
                return

    async def better_ears() -> None:
        """After a restart this line may have got the Jetson, because the Mac was not back yet. It connects again, and gets the Mac."""
        while not request.app[MAC_EARS].connected or talk["on"]:
            await asyncio.sleep(2)
        await line.close()

    async def watch_calls() -> None:
        """While you are in a call on the Mac, the page stops listening."""
        known = ""
        while True:
            await asyncio.sleep(CALL_SECONDS)
            try:
                call = (await request.app[MAC].ask({"do": "call", "app": lines[line] == "app"}, 3))["text"]
            except (LinkError, KeyError):
                call = ""
            call = call or ("your iPhone" if request.app[PHONE].in_call else "")
            if call != known:
                known = call
                deaf["call"] = bool(call)
                await line.send_json({"call": call})

    deaf = {"muted": False, "call": False}

    async def only_webcam() -> AsyncIterator[tuple[str, bytes]]:
        async with aclosing(request.app[ROOM].listen()) as pieces:
            async for piece in pieces:
                yield WEBCAM, piece

    async def from_the_room() -> None:
        """The webcam's microphone is on the Pi and the Cauta Ear on the Mac's cable, so no sound travels through the page."""
        through["now"] = WEBCAM if request.query["mic"] == "pi" else ""  # with the Cauta Ear it can change, so the page is told
        try:
            async with aclosing(nearest(request.app[MAC], request.app[ROOM]) if request.query["mic"] == "ear" else only_webcam()) as pieces:
                async for who, piece in pieces:
                    if who != through["now"]:
                        through["now"] = who
                        await line.send_json({"through": who})
                    if not any(deaf.values()) and has_floor(request.app, page):
                        sound.add(piece)
                        ears.send(number, {"audio": base64.b64encode(piece).decode()})
                        await line.send_json({"loud": round(loudness(piece), 3)})
        except RoomError as error:
            await line.send_json({"error": str(error)})
        except (LinkError, ConnectionError):
            pass

    test: dict = {}  # {"now": the voice test}, while one goes on

    async def tested(what: str) -> None:
        """What the page's voice test says: "near", "far" or "sentence 3" before you speak, "missed", and at the end "over" or "stop"."""
        if what in ("stop", "over"):
            old = test.pop("now", None)
            ears.send(number, {"testing": False, "waits": not talk["on"]})
            if old and what == "over":
                facts = old.report()
                if len(old.voices) >= ENOUGH and through["now"] == EAR:
                    recordings.learn_ear(old.voices)
                if facts["learned"]:
                    recordings.learn_called(facts["learned"])
                ears.send(number, owner())
                await line.send_json({"report": facts})
            return
        now = test.setdefault("now", VoiceTest(recordings.folder, through["now"] or "this page's microphone"))
        if what == "missed":
            return now.missed()
        where, _, which = what.partition(" ")
        if where in ("near", "far"):
            now.ask(where, "Hey Cauta")
        elif where == "sentence" and which.isdigit() and int(which) < len(SENTENCES):
            now.ask(where, SENTENCES[int(which)])
        ears.send(number, {"testing": True, "waits": where != "sentence"})

    passing = [asyncio.create_task(pass_on())]
    if lines[line] != "phone":  # a call on the Mac says nothing about the phone
        passing.append(asyncio.create_task(watch_calls()))
    if ears is not request.app[MAC_EARS] and request.query.get("waits") == "1":
        passing.append(asyncio.create_task(better_ears()))
    if webcam:
        passing.append(asyncio.create_task(from_the_room()))
    try:
        async for message in line:
            if message.type == web.WSMsgType.TEXT:
                # Cauta's own voice, which the microphone may hear too. "mine": it speaks with a copy of the owner's voice
                if message.data in ("speaking", "speaking mine", "quiet"):
                    floor = request.app[FLOOR]
                    if message.data != "quiet" and has_floor(request.app, page):
                        take_floor(request.app, page, ANSWER_SECONDS)
                    elif floor["page"] == page and time.monotonic() < floor["until"]:  # a silent page that only waits takes nothing
                        take_floor(request.app, page, FLOOR_SECONDS)
                    request.app[SHOW].speaks(message.data != "quiet")
                    ears.send(number, {"speaking": message.data != "quiet", "mine": message.data == "speaking mine"})
                    if message.data == "quiet":  # its answer may hold the names you say next
                        ears.send(number, {"names": expected_words(request.app)})
                    continue
                if message.data.startswith("played "):  # what it plays just now, so the ears can take it out
                    _, at, now, played = message.data.split(" ")
                    ears.send(number, {"played": played, "at": int(at), "now": int(now)})
                    continue
                if message.data in ("mute", "unmute"):
                    deaf["muted"] = message.data == "mute"
                    continue
                if message.data in ("pressed", "done", "role self", "role other", "role unknown"):  # the glasses: a press before and after a sentence, and who speaks now
                    ears.send(number, {"role": message.data[5:]} if message.data.startswith("role") else {message.data: True})
                    continue
                if message.data == "mine":  # you pressed the button here
                    take_floor(request.app, page, FLOOR_SECONDS)
                    continue
                if message.data.startswith("test "):
                    await tested(message.data[5:])
                    continue
                if message.data == "woke":  # its name was called here. If another device heard it too, only one goes on
                    if has_floor(request.app, page):
                        take_floor(request.app, page, FLOOR_SECONDS)
                    continue
                if message.data == "free":  # the talk is over
                    talk["on"] = False
                    ears.send(number, {"waits": True})
                    if has_floor(request.app, page):
                        take_floor(request.app, page, 0)
                    continue
                if message.data.startswith("awake "):  # a talk begins, so the chosen voice wakes up now
                    talk["on"] = True
                    ears.send(number, {"waits": False})
                    wake_voice(request.app, message.data[6:])
                    continue
                if message.data.startswith("sound "):  # what came out of the iPhone's loudspeaker, to find out why an answer was not heard
                    logging.info("The iPhone's %s", re.sub(r"[^\w .,%-]", "", message.data[:120]))
                    continue
                voices.clear()
                ears.send(number, {"learning": message.data == "learn"})
            if message.type == web.WSMsgType.BINARY and has_floor(request.app, page):
                sound.add(message.data)
                ears.send(number, {"audio": base64.b64encode(message.data).decode()})
    except LinkError:
        pass
    finally:
        for task in passing:
            task.cancel()
        if ears.connected:
            ears.send(number, {"end": True})
        ears.close(number)
    return line


async def write_down(request: web.Request) -> web.WebSocketResponse:
    """A long talk from a device that keeps every second itself. It names the talk, hears how much of it is here, and sends
    the rest: live, or later. See core/talks.py."""
    app = request.app
    if not request.get("glasses"):
        must_be_our_page(request)
    line = web.WebSocketResponse(max_msg_size=SOUND_CHUNK, heartbeat=20, protocols=("cauta",))
    await line.prepare(request)
    news: asyncio.Queue[dict] = asyncio.Queue()

    async def pass_on() -> None:
        while True:
            await line.send_json(await news.get())

    telling, talk = asyncio.create_task(pass_on()), None

    def tell(what: dict) -> None:
        if "line" in what and "said" in what["line"] and not talk.finished:
            app[SHOW].set(talk={"name": talk.name, "line": what["line"]})
        news.put_nowait(what)

    try:
        async for message in line:
            if message.type == web.WSMsgType.BINARY and talk:
                if talk.device is not line:
                    break  # the same device came back on a new line
                talk.hear(message.data)
                continue
            if message.type != web.WSMsgType.TEXT:
                continue
            wish = json.loads(message.data)
            if name := wish.get("name"):
                if app[TALKS].is_delivered(name):
                    tell({"whole": True, "delivered": True})
                    continue
                talk = app[TALKS].get(name)
                talk.device, talk.tell = line, tell
                tell({"have": talk.size, "lines": talk.lines[-3:]})
            elif talk and "mark" in wish:
                mark = {"at": round(float(wish["mark"]), 1)}
                if mark not in talk.lines:  # after a break the device tells all its marks again
                    talk.write(mark)
            elif talk and "stop" in wish:
                if talk.size < int(wish["stop"]):
                    tell({"have": talk.size})  # something is missing: send it again from here
                else:
                    talk.finish()
                    app[SHOW].set(talk=None)
                    tell({"whole": True})
    except (ValueError, TypeError, KeyError):
        await line.close(code=1003, message=b"I don't understand that")
    finally:
        telling.cancel()
        if talk and talk.device is line:
            talk.device, talk.tell = None, lambda what: None
            app[SHOW].set(talk=None)
    return line


def keep_recording(app: web.Application, said: dict, text: str, command_id: int) -> None:
    """Keep the sound only of a sentence that was really meant for Cauta."""
    if said.get("sound") and text.endswith(said["text"]) and app[STORE].setting("keep_voice", "yes") == "yes":
        app[RECORDINGS].save(said["sound"], said["text"], command_id)


VERSION = sha256(b"".join(file.read_bytes() for file in sorted(WEB.iterdir()) if file.is_file())).hexdigest()[:12]  # of the page


async def news(request: web.Request) -> web.StreamResponse:
    """A line to every open page, for things nobody asked for just now, such as a reminder."""
    app, mine = request.app, asyncio.Queue()
    reply = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store"})
    await reply.prepare(request)
    app[PAGES][mine] = request
    asked = None
    if is_phone(request.query.get("page", "")):
        asked = asyncio.create_task(phone_battery(app))  # now, because iOS stops the app when they leave it
        wake_voice(app)  # they opened it, so they may ask something soon
    try:
        await reply.write(f"event: version\ndata: {VERSION}\n\n".encode())
        for reminder in app[REMINDERS].missed():
            mine.put_nowait({**reminder, "missed": True})
        while True:
            try:
                async with asyncio.timeout(20):
                    item = await mine.get()
                if item is None:
                    break  # Cauta is closing
                line = f"data: {json.dumps(item)}\n\n"
            except TimeoutError:
                line = ": still here\n\n"  # shows whether the page is still open
            await reply.write(line.encode())
    except ConnectionError:
        pass  # the page was closed
    finally:
        del app[PAGES][mine]
        if asked:
            asked.cancel()
    return reply


def open_phones(app: web.Application) -> list:
    return [mine for mine, request in app[PAGES].items() if is_phone(request.query.get("page", "")) and request.transport and not request.transport.is_closing()]


def tell_phone(app: web.Application, job: dict) -> bool:
    phones = open_phones(app)
    for line in phones[-1:]:  # the newest, if an old line is not closed yet
        line.put_nowait(job)
    return bool(phones)


async def phone_answers(request: web.Request) -> web.Response:
    must_be_our_page(request)
    if not request.app[PHONE].answered(int(request.match_info["number"]), dict(await request.json())):
        raise web.HTTPGone(text="Nobody waits for that any more")
    return web.json_response({})


async def picture_in(request: web.Request) -> tuple[dict, bytes]:
    must_be_our_page(request)
    wish = dict(await request.json())
    try:
        return wish, base64.b64decode(str(wish.get("picture") or ""), validate=True)
    except ValueError:
        raise web.HTTPBadRequest(text="The picture is not whole")


async def people(request: web.Request) -> web.Response:
    return web.json_response({"ready": request.app[FACES].ready, "names": request.app[FACES].names()})


async def who_is_it(request: web.Request) -> web.Response:
    """For the live camera: names for the faces in this picture. The picture is not kept."""
    _, picture = await picture_in(request)
    try:
        return web.json_response(await asyncio.to_thread(request.app[FACES].who, picture))
    except FaceProblem as problem:
        raise web.HTTPBadRequest(text=str(problem))


async def add_person(request: web.Request) -> web.Response:
    wish, picture = await picture_in(request)
    try:
        return web.json_response({"name": await asyncio.to_thread(request.app[FACES].add, str(wish.get("name") or ""), picture)})
    except FaceProblem as problem:
        raise web.HTTPBadRequest(text=str(problem))


async def forget_person(request: web.Request) -> web.Response:
    must_be_our_page(request)
    if not request.app[FACES].forget(request.match_info["name"]):
        raise web.HTTPNotFound(text="I don't know anybody by that name")
    return web.json_response({})


def is_phone(page: str) -> bool:
    return page.startswith("phone-")


def is_worn_or_phone(page: str) -> bool:
    return page.startswith(("phone-", "glasses-", "pendant-"))


def phone_key(decision: Route, text: str) -> str:
    """The key of the iPhone for a quick sound command, or nothing."""
    what = decision.action.removeprefix("media ") if decision.node == "mac" else ""
    if what == "play_pause":
        return "play" if re.search(r"play|resume", text, re.I) else "pause"
    return what if what in ("play", "pause", "next", "previous") else ""


def tell_pages(app: web.Application, item: dict, but: str = "") -> None:
    """The Mac app and every browser tab show the same Cauta. but: the page that did it itself."""
    for mine, request in app[PAGES].items():
        if not but or request.query.get("page") != but:
            mine.put_nowait(item)


async def page_choices(request: web.Request) -> web.Response:
    """How the page looks and sounds, kept on the Pi, so the Mac app and every browser are alike."""
    store = request.app[STORE]
    chosen = json.loads(store.setting("page", "{}"))
    if request.method == "PUT":
        wish = await request.json()
        if not isinstance(wish, dict) or any(name not in SHARED or not isinstance(value, str) or len(value) > 200 for name, value in wish.items()):
            raise web.HTTPBadRequest(text="Unknown choice")
        chosen |= wish
        store.save_setting("page", json.dumps(chosen))
        tell_pages(request.app, {"choices": wish}, but=request.query.get("page", ""))
        if "voice" in wish:
            wake_voice(request.app)
    return web.json_response(chosen)


async def save_owner(request: web.Request) -> web.Response:
    """What Cauta calls its owner, and which Chrome profile is theirs."""
    wish = await request.json()
    for name in OWNER:
        if name in wish:
            value = " ".join(str(wish[name]).split())
            if not re.fullmatch(r"[\w .,'’&()-]{0,40}", value):
                raise web.HTTPBadRequest(text="Use up to 40 letters")
            request.app[STORE].save_setting(name, value)
    request.app[MAC].always = {"profile": request.app[STORE].setting("chrome")}
    return web.json_response({name: request.app[STORE].setting(name) for name in OWNER})


async def say_goodbye(app: web.Application) -> None:
    for page in app[PAGES]:
        page.put_nowait(None)
    for line in list(app[OPEN]):
        line.cancel()  # otherwise a restart waits 10 seconds for them; every device comes back by itself


def lasting(handler):
    """For a line that stays open until somebody closes it."""
    @functools.wraps(handler)
    async def run(request: web.Request) -> web.StreamResponse:
        me = asyncio.current_task()
        request.app[OPEN].add(me)
        try:
            return await handler(request)
        finally:
            request.app[OPEN].discard(me)
    return run


async def job_news(app: web.Application, job: dict, answer: Answer | None) -> None:
    """A job on Cauta's own computer is over, or it has a question. The result goes into the open conversation, so both models know it too."""
    if job["state"] == "asks":
        app[REMINDERS].add(f"My computer asks: {job['doing']}", datetime.now())
        return
    store = app[STORE]
    number = store.add_command(f"{FROM_THERE}{job['title']}")
    began, ended = (datetime.fromisoformat(job[when]) for when in ("began", "ended"))
    store.add_step(number, "computer", f"{job['steps']} steps", (ended - began).total_seconds() * 1000)
    if answer:
        store.add_usage(number, "claude", f"{answer.model} (own computer)", answer.tokens_in, answer.tokens_out)
    store.add_result(number, "computer", f"Job {job['id']} on Cauta's own computer", job["result"])
    for page in list(app[PAGES]):
        page.put_nowait({"chat": True})
    app[REMINDERS].add(f"{job['title']}: {'done, it is in our chat' if job['state'] == 'done' else 'that did not work, I wrote why in our chat'}", datetime.now())


def job_step(app: web.Application, job: dict) -> None:
    """What it does this minute, for every open page and the phone, so none of them has to ask again and again."""
    news = {"job": {name: job[name] for name in ("id", "title", "state", "doing", "steps")}}
    for page in list(app[PAGES]):
        page.put_nowait(news)


def job_list(app: web.Application) -> list[dict]:
    own = app[WORKER]
    return [{**job, "log": json.loads(job["log"]), "screen": own.screen(job["id"]).exists()} for job in own.jobs()]


async def own_jobs(request: web.Request) -> web.Response:
    """Only the jobs: at once, also while the Mac is away."""
    return web.json_response(job_list(request.app))


async def own_computer(request: web.Request) -> web.Response:
    """How Cauta's own computer is, its jobs and what it has learned."""
    own = request.app[WORKER]
    try:
        about = await own.room("state", 8)
    except LinkError as error:
        about = {"text": "away", "note": str(error)}
    return web.json_response({**about, "jobs": job_list(request.app), "skills": own.skills.all()})


async def own_picture(request: web.Request) -> web.Response:
    try:
        answer = await request.app[WORKER].room("guest", 15, job={"do": "look", "quality": 55, "seconds": 5})
    except LinkError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.Response(body=base64.b64decode(answer["picture"]), content_type="image/jpeg", headers={"Cache-Control": "no-store"})


async def own_screen(request: web.Request) -> web.StreamResponse:
    """How the screen looked at the end of a job."""
    file = request.app[WORKER].screen(int(request.match_info["number"]))
    if not file.is_file():
        raise web.HTTPNotFound(text="This job left no picture")
    return web.FileResponse(file, headers={"Content-Type": "image/jpeg", "Cache-Control": "private, max-age=86400"})


async def own_switch(request: web.Request) -> web.Response:
    """On, off, or back to how it was on another day."""
    own, what = request.app[WORKER], request.match_info["do"]
    if what != "start" and own.job:
        raise web.HTTPConflict(text="A job is running. Stop it first")
    try:
        name = {"name": str((await request.json()).get("name"))} if what == "back" else {}
        answer = await own.room(what, 420, **name)
        own.used = time.monotonic()
    except LinkError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.json_response(answer)


async def own_job(request: web.Request) -> web.Response:
    """Give a job from the page, stop one, or answer its question."""
    own, number, words = request.app[WORKER], int(request.match_info.get("number", "0")), await request.json()
    what, text = request.match_info.get("do", "add"), str(words.get("text") or "").strip()
    if what != "stop" and not text:
        raise web.HTTPBadRequest(text="Write something first")
    said = own.stop_job(number) if what == "stop" else own.answer(number, text) if what == "answer" else own.add(text)
    return web.json_response({"said": said})


async def own_file(request: web.Request) -> web.StreamResponse:
    """What a job handed over. Always as a download, so nothing made there ever runs inside this page."""
    folder = request.app[WORKER].files.resolve()
    file = (folder / request.match_info["number"] / request.match_info["name"]).resolve()
    if folder not in file.parents or not file.is_file():
        raise web.HTTPNotFound(text="There is no such file")
    return web.FileResponse(file, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(file.name)}", "Content-Type": "application/octet-stream", "X-Content-Type-Options": "nosniff"})


async def announce(app: web.Application, reminder: dict) -> bool:
    if reminder.get("does"):
        tell_pages(app, {"morning": True})
        reminder = {**reminder, "text": await good_morning(app, **json.loads(reminder["does"]))}
    open_pages = [mine for mine, request in app[PAGES].items() if request.transport and not request.transport.is_closing()]
    for page in open_pages:
        page.put_nowait(reminder)
    app[SHOW].set(note=reminder["text"])
    try:
        await app[MAC].ask({"do": "notify", "text": reminder["text"]}, 5)
        return True
    except LinkError:
        return bool(open_pages)


async def list_reminders(request: web.Request) -> web.Response:
    return web.json_response(request.app[REMINDERS].coming())


async def think_about_day(app: web.Application, day: str, page: str) -> None:
    try:
        diary = app[DIARY]
        thought, habits = await app[KEEPER].think_about(page, diary.habits(), diary.week(day))
        diary.add_thought(day, thought)
        diary.learn(habits)
    except (BackendError, ValueError, KeyError, TypeError, AttributeError) as error:
        logging.warning("Nobody thought about the day: %s", type(error).__name__)


async def forget_diary(request: web.Request) -> web.Response:
    """The last hour, or whatever is asked: gone from the list and from the day's page."""
    try:
        hours = min(24.0, max(0.0, float(request.query.get("hours", "1"))))
    except ValueError:
        raise web.HTTPBadRequest(text="Send a number of hours")
    return web.json_response({"gone": request.app[DIARY].forget(hours)})


async def remove_reminder(request: web.Request) -> web.Response:
    request.app[REMINDERS].remove(int(request.match_info["number"]))
    return web.json_response(request.app[REMINDERS].coming())


async def forget_voice(request: web.Request) -> web.Response:
    request.app[RECORDINGS].forget()
    return web.json_response({})


async def approve(request: web.Request) -> web.Response:
    number, answer = int(request.match_info["number"]), request.match_info["answer"]
    if not request.app[TOOLS].answer(number, answer == "yes"):
        raise web.HTTPGone(text="That question is no longer open")
    return web.json_response({"answer": answer})


async def memory_files(request: web.Request) -> web.Response:
    if request.app[DIARY].choice != "off":
        request.app[DIARY].write(datetime.now().date().isoformat())  # today is always in the list, up to this minute
    return web.json_response(request.app[MEMORY].list())


async def memory_file(request: web.Request) -> web.Response:
    """Read, save or remove one memory file."""
    memory, name = request.app[MEMORY], request.query.get("name", "")
    try:
        if request.method == "PUT":
            memory.write(name, await request.text())
        elif request.method == "DELETE":
            memory.remove(name)
        else:
            return web.Response(text=memory.read(name), headers={"Cache-Control": "no-store"})
    except MemoryProblem as error:
        raise web.HTTPBadRequest(text=str(error))
    return web.json_response({"name": name})


async def list_conversations(request: web.Request) -> web.Response:
    store = request.app[STORE]
    return web.json_response(
        {"open": store.conversation(), "list": store.conversations(request.query.get("words", ""))}
    )


async def new_conversation(request: web.Request) -> web.Response:
    """The old one stays in the list, with its own thread."""
    store = request.app[STORE]
    must_be_free(request.app)
    if store.recent(1):  # an empty one can simply be used
        store.start_conversation()
    tell_pages(request.app, {"chat": request.app[STORE].conversation()}, but=request.query.get("page", ""))
    return await open_models(request.app)


async def open_conversation(request: web.Request) -> web.Response:
    store, number = request.app[STORE], int(request.match_info["number"])
    must_be_free(request.app)
    if not store.is_conversation(number):
        raise web.HTTPNotFound(text="That conversation is gone")
    store.save_setting("conversation", str(number))
    tell_pages(request.app, {"chat": request.app[STORE].conversation()}, but=request.query.get("page", ""))
    return await open_models(request.app)


async def change_conversation(request: web.Request) -> web.Response:
    """Rename it, or take it off the list. Its words stay in the daily files and in search."""
    store, number, wish = request.app[STORE], int(request.match_info["number"]), await request.json()
    if title := " ".join(str(wish.get("title") or "").split()):
        store.change_conversation(number, title=title[:60])
        store.save_fact("named", "yes", number)  # the keeper leaves this name alone
    if wish.get("hidden") is True:
        store.change_conversation(number, hidden=1)
        if store.conversation() == number:
            must_be_free(request.app)
            store.start_conversation()
            return await open_models(request.app)
    return web.json_response({"open": store.conversation()})


def must_be_free(app: web.Application) -> None:
    if app[TOOLS].tell is not None:
        raise web.HTTPConflict(text="Cauta is still answering. Stop it first")


async def open_models(app: web.Application) -> web.Response:
    """Give both models the thread of the conversation that is open now."""
    store = app[STORE]
    app[CONTEXT].clear()
    app[KEEPER].conversation_moved()
    try:
        await app[GEMINI].open(store.fact("gemini_session"))
        await app[CLAUDE].open(store.fact("claude_session"))
    except BackendError as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    return web.json_response({"open": store.conversation()})


async def stop_answer(request: web.Request) -> web.Response:
    await interrupt(request.app)
    return web.json_response({})


async def interrupt(app: web.Application) -> None:
    """The owner interrupts: whoever is answering stops at once."""
    for asked in app[TOOLS].asked.values():
        if not asked.done():
            asked.set_result(False)
    await app[CLAUDE].interrupt()
    await app[GEMINI].interrupt()


async def shorten(app: web.Application) -> None:
    """In a quiet moment, look how full the conversation is and summarise a long one."""
    app[CONTEXT].update(await app[CLAUDE].context())
    if app[CONTEXT].get("used", 0) > LONG_CONVERSATION:
        if await app[CLAUDE].compact():
            app[STORE].save_fact("claude_mac_seen", "")
            app[STORE].save_fact("claude_memory", "")  # the summary may have lost it, so it goes along with the next question
        app[CONTEXT].update(await app[CLAUDE].context())
    last = app[STORE].recent(1)
    usage = last[0]["usage"] if last else None
    if usage and usage["backend"] == "gemini" and usage["tokens_in"] > LONG_FOR_GEMINI:
        keep_session(app[STORE], "gemini", "")  # it starts again with the memory, the note and the last turns
        app[STORE].save_fact("gemini_knows_until", "0")
        await app[GEMINI].open("")


async def warm_up(app: web.Application) -> None:
    """Open Claude Code now, so the first question does not wait for it to start."""
    await app[TOOLS].start()
    for link in (VOICE, EARS, MAC_EARS, MAC):
        await app[link].start()
    await app[GEMINI].connect_tools(app[TOOLS].command)
    try:
        await app[CLAUDE].start()
    except BackendError as error:
        logging.warning("%s. Fixed commands still work.", error)
    app[REMINDERS].task = asyncio.create_task(app[REMINDERS].run())
    app[DIARY].task = asyncio.create_task(app[DIARY].run())
    app[BACKUP].task = asyncio.create_task(app[BACKUP].run())
    app[TALKS].start()
    app[REMOTE].start()
    app[PENDANTS_SAW]["task"] = asyncio.create_task(pendant.on_the_cable(app[MAC], app[DESK], app[PENDANTS]))
    await app[WORKER].start()
    app[WORKER].task = asyncio.create_task(app[WORKER].run())
    app[KEEPER].conversation_moved()  # note anything that was missed before a restart
    if app[STORE].setting("lend", "no") == "yes":
        app[LENDING]["task"] = asyncio.create_task(lend_webcam(app))


async def close_all(app: web.Application) -> None:
    await app[CLAUDE].stop()
    await app[TOOLS].stop()
    app[KEEPER].stop()
    app[REMINDERS].task.cancel()
    app[DIARY].task.cancel()
    app[BACKUP].task.cancel()
    app[TALKS].stop()
    app[PENDANTS_SAW]["task"].cancel()
    app[WORKER].task.cancel()
    if app[WORKER].work:
        app[WORKER].work.cancel()
    await app[WORKER].mind.stop()
    await app[WORKER].stop()
    await app[REMOTE].stop()
    if lending := app[LENDING].get("task"):
        lending.cancel()
    for link in (VOICE, EARS, MAC_EARS, MAC):
        await app[link].stop()
    await app[CAMERA].close()
    app[STORE].close()


def keep_session(store: Store, who: str, session: str) -> None:
    store.save_fact(f"{who}_session", session)
    if not session:
        store.save_fact(f"{who}_memory", "")  # a fresh session knows nothing yet


def make_app(token: str, database: Path, claude: Path, gemini: Path) -> web.Application:
    app = web.Application(middlewares=[require_token], client_max_size=3 * 1024 * 1024)
    app[TOKEN] = token
    app[STORE] = Store(database)
    app[CAMERA] = Camera()
    home = database.parent
    app[VOICE] = Link(home / "voice.sock", "The natural voice")
    app[EARS] = Link(home / "ears.sock", "Speech recognition")
    app[MAC_EARS] = Link(home / "ears-mac.sock", "Speech recognition")
    app[RECORDINGS] = Recordings(home / "recordings")
    app[LAST_SAID] = {}
    app[LINES] = {}
    app[SHOW] = glasses.Show()
    app[SPOKEN] = []
    app[CALLED] = {}
    app[FLOOR] = {"page": "", "until": 0.0}
    app[MAC_VIEW] = {}
    app[LENDING] = {}
    app[ROOM] = RoomMicrophone()
    app[ROOM].prepare = lambda: set_reach(app)
    app[MAC] = Link(home / "mac.sock", "Your Mac")
    app[MAC].always = {"profile": app[STORE].setting("chrome")}
    app[MEMORY] = Memory(home / "memory", app[STORE])
    app[TALKS] = Talks(
        home / "talks", app[MEMORY], app[MAC], lambda: app[MAC_EARS if app[MAC_EARS].connected or not app[EARS].connected else EARS],
        lambda: {"owner": app[RECORDINGS].owner(), "near": None, "used": app[RECORDINGS].used(), "names": expected_words(app), "accent": app[STORE].setting("accent")},
    )  # fmt: skip
    app[KEEPER] = Keeper(app[MEMORY], app[STORE], claude, home / "keeper", lambda: shorten(app))
    app[CONTEXT] = {}
    app[LIGHT] = Lamps(home / "lamps.json", Light(home / "bulbs.json"))
    app[TOOLS] = Tools(app[CAMERA], app[MEMORY], app[MAC], home / "tools.sock", app[LIGHT])
    app[TOOLS].show = app[SHOW]
    app[OPEN], app[PAGES] = set(), {}
    app[HERE], app[PENDANTS], app[PENDANTS_SAW] = {"url": ""}, {}, {}
    app[DESK] = pendant.Desk(
        app[SHOW], lambda: pendant_facts(app), lambda wish, about: pendant_does(app, wish, about), lambda text: pendant_voice(app, text), lambda: app[HERE]["url"], glasses.key(token)
    )  # fmt: skip
    app.on_shutdown.append(say_goodbye)
    app[LEARNING] = Learning(app[STORE].db)
    app[REMINDERS] = app[TOOLS].reminders = app[KEEPER].reminders = Reminders(app[STORE].db, lambda reminder: announce(app, reminder))
    app[FACES] = app[TOOLS].faces = Faces(home / "faces", home / "models")
    app[PHONE] = app[TOOLS].phone = Phone(lambda job: tell_phone(app, job))
    app[REMOTE] = app[TOOLS].remote = Remote()
    app[TOOLS].devices = lambda: my_devices(app)
    app[WORKER] = app[TOOLS].own = Worker(app[STORE].db, home, app[MAC], lambda job, answer: job_news(app, job, answer))
    app[WORKER].moved = lambda job: job_step(app, job)
    app[WORKER].mind = Claude(claude, folder=home / "worker", session="", save_session=lambda session: None, tools=app[WORKER].command, instructions=worker.INSTRUCTIONS, longest=worker.LONGEST_JOB, search=False)  # it searches in its own browser, so the wall holds for that too
    app[WORKER].keep_text = lambda name, words: app[MEMORY].write(f"files/{name}", words)
    app[BACKUP] = Backup(app[STORE], app[MEMORY], app[MAC], home / "backup")
    app[DIARY] = Diary(app[STORE], home / "memory" / "diary", app[MAC], lambda news: announce(app, news), lambda day, page: think_about_day(app, day, page))
    app[GUARD] = Guard()
    app[PASSWORD] = database.parent / "password"
    app[GEMINI] = Gemini(
        gemini,
        folder=database.parent / "gemini",
        session=app[STORE].fact("gemini_session"),
        save_session=lambda session: keep_session(app[STORE], "gemini", session),
    )
    app[CLAUDE] = Claude(
        claude,
        folder=database.parent / "claude",
        session=app[STORE].fact("claude_session"),
        save_session=lambda session: keep_session(app[STORE], "claude", session),
        tools=app[TOOLS].command,
    )
    app.on_response_prepare.append(always_fresh)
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
    app.router.add_get("/glance", glance)
    app.router.add_get("/devices", show_devices)
    app.router.add_post("/send/{device:glasses|mac|iphone}", pass_on)
    app.router.add_get("/light", light_panel)
    app.router.add_put("/light", light_panel)
    app.router.add_get("/light/scenes", light_scenes)
    app.router.add_post("/light/{do:find|name|blink}", light_lamps)
    app.router.add_post("/camera/aim", aim_camera)
    app.router.add_post("/camera/{direction}", move_camera)
    app.router.add_get("/camera/live", lasting(live_view))
    app.router.add_get(PICTURE, show_picture)
    app.router.add_get("/camera/steer", lasting(steer_camera))
    app.router.add_get("/screen", screen_permission)
    app.router.add_post("/screen", screen_permission)
    app.router.add_get("/voices", list_voices)
    app.router.add_post("/voice", speak)
    app.router.add_get("/listen", lasting(listen))
    app.router.add_get("/talk", lasting(write_down))
    app.router.add_get("/pendant", lasting(pendant_line))
    app.router.add_delete("/voice-print", forget_voice)
    app.router.add_post(r"/approve/{number:\d+}/{answer:yes|no}", approve)
    app.router.add_get("/faces", people)
    app.router.add_post("/faces", add_person)
    app.router.add_post("/faces/who", who_is_it)
    app.router.add_delete("/faces/{name}", forget_person)
    app.router.add_post(r"/phone/{number:\d+}", phone_answers)
    app.router.add_get("/memory", memory_files)
    app.router.add_route("GET", "/memory/file", memory_file)
    app.router.add_route("PUT", "/memory/file", memory_file)
    app.router.add_route("DELETE", "/memory/file", memory_file)
    app.router.add_get("/conversations", list_conversations)
    app.router.add_post("/conversations", new_conversation)
    app.router.add_post(r"/conversations/{number:\d+}", open_conversation)
    app.router.add_put(r"/conversations/{number:\d+}", change_conversation)
    app.router.add_post("/stop", stop_answer)
    app.router.add_get("/news", news)
    app.router.add_get("/page", page_choices)
    app.router.add_put("/page", page_choices)
    app.router.add_put("/owner", save_owner)
    app.router.add_get("/reminders", list_reminders)
    app.router.add_get("/learn", show_learning)
    app.router.add_post(r"/learn/{number:\d+}/{how:knew|again}", card_answered)
    app.router.add_post("/learn/forget", forget_topic)
    app.router.add_delete("/diary", forget_diary)
    app.router.add_delete(r"/reminders/{number:\d+}", remove_reminder)
    app.router.add_get("/own", own_computer)
    app.router.add_get("/own/picture", own_picture)
    app.router.add_post("/own/{do:start|stop|back}", own_switch)
    app.router.add_get("/own/jobs", own_jobs)
    app.router.add_get(r"/own/screen/{number:\d+}", own_screen)
    app.router.add_post("/own/jobs", own_job)
    app.router.add_post(r"/own/jobs/{number:\d+}/{do:stop|answer}", own_job)
    app.router.add_get(r"/own/file/{number:\d+}/{name}", own_file)
    app.router.add_static("/web", WEB)
    app.router.add_get("/glasses", glasses_look)
    app.router.add_post("/glasses/key", glasses_key)
    app.router.add_get("/glasses/glance", glasses_home)
    app.router.add_post("/phone-call/{now:on|off}", phone_call)
    app.router.add_put("/glasses/eyes/{which:phone|room}", glasses_eyes)
    app.router.add_get("/glasses/light", light_panel)
    app.router.add_put("/glasses/light", light_panel)
    app.router.add_get("/glasses/light/scenes", light_scenes)
    app.router.add_post("/glasses/music/{action:play|pause|next|previous|mute|unmute}", glasses_music)
    app.router.add_get("/glasses/phone-music", glasses_phone_state)
    app.router.add_post("/glasses/note", glasses_note)
    app.router.add_post("/glasses/phone-music/{action:play|pause|toggle|next|previous|louder|quieter|now|connect}", glasses_phone_music)
    app.router.add_post("/phone-music/{action:now|connect}", glasses_phone_music)
    app.router.add_get("/glasses/jobs", own_jobs)
    app.router.add_get("/glasses/chats", list_conversations)
    app.router.add_post("/glasses/chats", new_conversation)
    app.router.add_post(r"/glasses/chats/{number:\d+}", open_conversation)
    app.router.add_get("/glasses/reminders", list_reminders)
    app.router.add_get("/glasses/talks", glasses_talks)
    app.router.add_get(r"/glasses/talks/{name:20\d\d-\d\d-\d\d \d\d\.\d\d\.\d\d}", glasses_talks)
    app.router.add_post("/glasses/way", glasses_way)
    app.router.add_post("/glasses/ask", add_command)
    app.router.add_post("/glasses/stop", stop_answer)
    app.router.add_get("/glasses/listen", lasting(listen))
    app.router.add_get("/glasses/talk", lasting(write_down))
    app.router.add_post(r"/glasses/approve/{number:\d+}/{answer:yes|no}", approve)
    app.router.add_static("/glasses/app/", WEB / "glasses")
    return app
