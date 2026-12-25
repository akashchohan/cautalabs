"""Decide where a command goes. In L4 this grows into the real router."""

import re
from dataclasses import dataclass
from functools import lru_cache

from core.lamps import OTHER_WORDS, SCENES, TOGETHER, scene_named
from core.reminders import quick

# Fixed commands. They run without any model. Anything else is a question for a model.
#   what you type: (which machine does it, the name of the action there)
KNOWN = {
    "uptime": ("pi", "uptime"),
    "hello mac": ("mac", "status"),
    "mac status": ("mac", "status"),
    "look left": ("camera", "left"),
    "look right": ("camera", "right"),
    "look up": ("camera", "up"),
    "look down": ("camera", "down"),
    "look ahead": ("camera", "centre"),
    "zoom in": ("camera", "in"),
    "zoom out": ("camera", "out"),
    "take a photo": ("camera", "photo"),
    "track me": ("camera", "track"),
    "follow me": ("camera", "track"),
    "stop tracking": ("camera", "untrack"),
    "stop tracking me": ("camera", "untrack"),
    "stop following me": ("camera", "untrack"),
    "delete that recording": ("recordings", "remove last"),
    "delete the last recording": ("recordings", "remove last"),
    "delete my last recording": ("recordings", "remove last"),
    "don't keep that recording": ("recordings", "remove last"),
}

# These send one photo to the model, so it must be clear from the words that a photo is wanted.
SEE = ("what do you see", "what can you see", "look at this", "what am i holding")


# "tilt up 35 degrees", "turn the camera left by 12"
TURN = re.compile(
    r"(?:look|turn|tilt|pan|move|rotate)(?: the)?(?: camera)?(?: to the)? (left|right|up|down)"
    r"(?: by)? (\d{1,3})(?: ?(?:degrees?|°))?"
)


# Quick things on the Mac, done at once without a model.
OPEN = re.compile(r"(?:please )?(?:open|launch|start) (?:up )?(?:the )?(?:app )?([\w .+&-]{2,40}?)(?: app)?(?: on my mac)?(?: for me)?(?: please)?")
VOLUME = re.compile(r"(?:set |turn |put )?(?:the )?volume (?:to |at )?(\d{1,3})(?: ?%| percent)?(?: (?:to|or) (\d{1,3})(?: ?%| percent)?)?(?: please)?")
PLAY = re.compile(r"play (?:the song |some |me )?(.{2,80}?) (?:on|from) youtube|play (?:the song|some) (.{2,80})")
SOUND = {
    "mute": "mute",
    "unmute": "unmute",
    "pause": "play_pause",
    "pause the music": "play_pause",
    "play music": "play_pause",
    "play the music": "play_pause",
    "resume": "play_pause",
    "resume the music": "play_pause",
    "stop the music": "pause",
    "stop the song": "pause",
    "stop the video": "pause",
    "pause the song": "pause",
    "pause the video": "pause",
    "skip": "next",
    "skip it": "next",
    "skip this": "next",
    "skip that": "next",
    "skip this song": "next",
    "skip the song": "next",
    "next video": "next",
    "next song": "next",
    "next track": "next",
    "next one": "next",
    "the next song": "next",
    "play the next song": "next",
    "play next song": "next",
    "play the next one": "next",
    "previous song": "previous",
    "the previous song": "previous",
    "play the previous song": "previous",
    "play the previous one": "previous",
}
LITTLE = r"(?:(?:just )?(?:a )?(?:little|bit|lot)(?: bit)? )?"
THIS = r"(?:the |this |that |my )?(?:volume|music|song|sound|video|it)"
SOFTER = {
    way: re.compile(
        rf"(?:(?:can|could) you )?(?:(?:the )?volume {LITTLE}{words}|(?:turn|make|put) {THIS} {LITTLE}{words}|turn {verb} {THIS}|{LITTLE}{alone})"
        r"(?: (?:just )?a (?:little|bit|lot)(?: bit)?)?(?: please)?"
    )
    for way, words, verb, alone in (
        ("quieter", "(?:down|low|lower|quieter|softer|less loud)", "down", "(?:quieter|softer|less loud)"),
        ("louder", "(?:up|high|higher|louder)", "up", "louder"),
    )
}


# Windows and displays: "move the Finder to the other screen", "put Safari on the left half", "make this window bigger".
SHOW = r"(?:screen|display|monitor)"
THIS = r"(?:this |that |the |my )?(?:window|(?P<app>(?!text\b|page\b)[\w .&-]{2,30}?)(?: window)?)"
MOVE = re.compile(rf"(?:please )?(?:move|drag|put|send|throw|bring|shift) {THIS} (?:over )?(?:to|on|onto) (?:the |my )?(?P<which>other|second|main|first|big|bigger|large|small|smaller) {SHOW}(?: please)?")
SNAP = re.compile(rf"(?:please )?(?:move|put|snap|place) {THIS} (?:to|on|in) (?:the )?(?P<place>left|right|top|bottom|middle|center|centre)(?: half| side)?(?: of (?:the |my )?{SHOW})?(?: please)?")
SIZE = re.compile(rf"(?:please )?(?:make|resize) {THIS} (?P<size>bigger|larger|smaller|full ?screen|fill the {SHOW})(?: please)?|(?P<most>maximi[sz]e) {THIS.replace('app>', 'app2>')}")
TEXT = re.compile(rf"(?:please )?(?:make (?:the |this )?(?:text|page|writing|letters) (?P<way>bigger|larger|smaller)|zoom (?P<zoom>in|out) (?:on |of )?(?:the |this |my )?(?:page|text|window|{SHOW}|mac))(?: please)?")


# The page in front: "scroll down", "scroll down a lot", "next tab", "go to the BBC tab", "close this tab", "open a new tab".
SCROLL = re.compile(r"(?:please )?(?:keep )?scroll(?:ing)?(?: (?:it|the page|this page|this))?(?: (?:to|all the way)(?: to)?)?(?: the)? (?P<way>up|down|top|bottom)(?: (?:of the page|the page|this page|a bit))?(?P<more> (?:a lot|more|further))?(?: please)?")
# Or only "scroll", "scroll more", "a little bit scroll only": down, and as far as you say.
SCROLL_ON = re.compile(r"(?P<a>(?:just )?(?:a )?(?:little bit|little|bit) )?(?:keep )?scroll(?:ing)?(?: (?:it|this|the page|this page))?(?: (?P<way>up|down))?"
                       r"(?P<b> (?:just )?(?:a )?(?:little bit|little|bit))?(?: (?:more|further|again|on))?(?: only)?(?: please)?")
TAB = re.compile(r"(?:please )?(?:(?P<new>(?:open )?(?:a )?new tab)|(?:go to |switch to |show )?(?:the )?(?P<step>next|previous) tab|"
                 r"(?P<close>close) (?:this|the|that|my) (?:(?P<shut>[\w .&-]{2,40}?) )?tab|(?:go to|switch to|show me|show|open) (?:the |my )?(?P<go>(?!new\b)[\w .&-]{2,40}?) tab)(?: please)?")


# The Mac's screens: "wake my Mac", "good morning", "brightness 40", "make the screen darker", "turn off the screens".
MAC_SCREEN = r"(?:(?:the |my |both |all |of )*(?:mac(?:book)?(?:'s)?(?: screens?| displays?)?|computer screens?|screens?|displays?|monitors?))"
SCREENS_ON = re.compile(rf"good morning|(?:wake(?: up)?|turn on|switch on) {MAC_SCREEN}(?: up)?(?: (?:from|out of) sleep)?(?: please)?|(?:wake|turn|switch) {MAC_SCREEN} (?:up|on)(?: please)?")
SCREENS_OFF = re.compile(r"(?:turn|switch) (?:off (?:the |my |both |all )*(?:mac )?(?:screens?|displays?|monitors?)|(?:the |my |both |all )*(?:mac )?(?:screens?|displays?|monitors?) off)(?: please)?")
BRIGHT = re.compile(rf"(?:set |turn |put |make )?(?:the |my )?(?:{MAC_SCREEN} )?brightness(?: (?:of|on|for) {MAC_SCREEN})? ?(?:to |at |up to |down to )?(?P<level>\d{{1,3}}|half|full)(?: ?%| ?percent)?(?: please)?"
                    rf"|(?:set|turn|put|make) {MAC_SCREEN} (?:to )?(?P<level2>\d{{1,3}}) ?(?:%|percent)(?: bright)?(?: please)?"
                    rf"|(?:make |turn )?{MAC_SCREEN} {LITTLE}(?P<way>brighter|darker|dimmer)(?: please)?|(?:turn )?(?:the |my )?(?:{MAC_SCREEN} )?brightness {LITTLE}(?P<way2>up|down)(?: a (?:little|bit))?(?: please)?")


# The light: "turn on the light", "light off", "dim the light to 30%", "make the light blue", "set the lights to warm white".
# With several lamps: "turn off the small lamp", "fireplace effect", "set the lights to sunset", "make the flames slower".
HUE = r"(?P<hue>red|orange|yellow|green|turquoise|cyan|blue|purple|pink|(?:warm |cold |cool )?white)"


@lru_cache(4)
def _light(names: tuple[str, ...]) -> tuple[re.Pattern, re.Pattern, re.Pattern]:
    """The sentences about lamps with these names: for a lamp, for a scene, and for how fast a scene moves."""
    own = "".join(rf"{re.escape(name)}(?: lamp| light| bulb)?|" for name in names)
    LAMP = rf"(?:all |both )?(?:the |my |that |this |of )*(?:{own}(?:room |desk |bedroom )?(?:lights?|lamps?|bulbs?|light ?bulbs?))"
    scene = "|".join(re.escape(name) for name in sorted([*SCENES, *TOGETHER, *OTHER_WORDS], key=len, reverse=True))
    verb = r"(?:(?:turn|switch|put|set|start|play|show|make|give|change|do)(?: me| us)?(?: on)? )"
    to = r"(?:to |on to |onto |into |on |in |like )(?:the |a |an )?"
    kind = r"(?: (?:scene|effect|lighting|look|colou?rs?|mode))"
    return re.compile(
        rf"(?:please )?(?:(?:turn|switch|put) (?P<a>on|off) {LAMP}|(?:turn |switch |put )?{LAMP} (?P<b>on|off)"
        rf"|(?:set |dim |turn |make |put )?{LAMP}(?: brightness)?(?: (?:up|down))?(?: to| at)? (?P<level>\d{{1,3}}|half|full)(?: ?%| ?percent)?(?: brightness)?"
        rf"|(?P<dim>dim) {LAMP}|(?:make |turn )?{LAMP} (?P<way>brighter|darker|dimmer|up|down)|turn (?P<way2>up|down) {LAMP}"
        rf"|(?:(?:make |turn |set |change |put )?{LAMP}(?: colou?r)?|(?:set|change|switch) (?:the |its )?colou?r)(?: to)? {HUE})(?: in (?:the|my) room)?(?:,? please)?"
    ), re.compile(
        rf"(?:please )?(?:{verb}?(?:the |a |an |my )?(?P<a>{scene})(?: (?:scene|effect|lighting))(?: (?:on|in|for) {LAMP})?(?: on)?"
        rf"|{verb}(?:the |a |an |my )?(?P<b>{scene})(?: lights?|{kind})?(?: on)? (?:on|in|for|with) {LAMP}"
        rf"|{verb}?{LAMP} {to}(?P<c>{scene}){kind}?|(?:turn|switch|put) on (?:the |a |an |my )?(?P<d>{scene}) lights?)(?: in (?:the|my) room)?(?:,? please)?"
    ), re.compile(rf"(?:please )?(?:make |let |turn )?(?:{LAMP}|(?:the |my )?(?:flames?|fire|candles?|light effect|light scene))(?: go| move| flicker| burn)? (?P<way>faster|slower|calmer|wilder)(?: please)?")


def lamp(tidy: str, names: tuple[str, ...] = ()) -> str:
    """What to do with the lights, such as "on", "level 30", "by -25", "colour blue", "scene sunset" or "pace 40"; or nothing.
    "@small" at the end means only that one."""
    names = tuple(sorted((re.sub(r"(?<=\w) (lamp|light|bulb)$", "", name.lower()) for name in names), key=len, reverse=True))
    light, scene, pace = _light(names)
    tidy = digits(tidy)  # "lamp two" is "lamp 2"
    which = lambda words: next((f" @{name}" for name in names if re.search(rf"\b{re.escape(name)}\b", words)), "")
    if said := scene.fullmatch(tidy):
        found = next(group for group in "abcd" if said[group])  # a lamp may be called "candle" too, so its name is looked for beside the scene
        return f"scene {scene_named(said[found])}{which(tidy[:said.start(found)] + ' , ' + tidy[said.end(found):])}"
    only = which(tidy)
    if said := pace.fullmatch(tidy):
        return f"pace {40 if said['way'] in ('faster', 'wilder') else -40}{only}"
    return f"{_lit(said)}{only}" if (said := light.fullmatch(tidy)) else ""


def _lit(said: re.Match) -> str:
    if switch := said["a"] or said["b"]:
        return switch
    if level := said["level"]:
        return f"level {({'half': 50, 'full': 100}).get(level) or min(100, int(level))}"
    if said["hue"]:
        return f"colour {said['hue'].replace('cool', 'cold')}"
    return "by 25" if (said["way"] or said["way2"]) in ("brighter", "up") else "by -25"


# "change your model to Sonnet", "use Opus from now on", "go back to automatic"
MODEL = re.compile(
    r"(?:please )?(?:(?:change|switch|set) (?:your|the) (?:model|brain) (?:back )?to|(?:use|switch to|change to|go back to)(?= \w+(?: mode| model)?(?: from now on)?$)) "
    r"(?P<model>haiku|sonnet|opus|auto|automatic)(?: mode| model)?(?: from now on)?(?:,? please)?"
)
APPS = re.compile(r"\b(finder|safari|chrome|notes|mail|messages|calendar|music|spotify|preview|photos|maps|word|excel|powerpoint|pages|numbers|keynote|slack|teams|zoom|whatsapp|code|xcode|figma)\b")


def on_screen(tidy: str) -> str:
    """What to do with a window, as "display|place|app" after the word window, or "zoom in". Empty if it is something else."""
    if found := TEXT.fullmatch(tidy):
        return f"zoom {found['zoom'] or ('out' if found['way'] == 'smaller' else 'in')}"
    if found := SCROLL.fullmatch(tidy):
        return f"scroll {found['way']}|{3 if found['more'] else 1}"
    if found := SCROLL_ON.fullmatch(tidy):
        return f"scroll {found['way'] or 'down'}|{0.5 if found['a'] or found['b'] else 1}"
    if found := TAB.fullmatch(tidy):
        way = "new" if found["new"] else "close" if found["close"] else "switch"
        if way == "close" and found["shut"] in ("previous", "last", "next", "other", "first", "old", "new", "music", "video", "song"):
            return ""  # which one is meant depends on what was just done, so a model decides
        return f"tab {way}|{found['step'] or found['shut'] or found['go'] or ''}"
    own = lambda app: "" if app in (None, "it", "this", "that") else app
    if not re.search(rf"\b(window|it|this|half|{SHOW})\b", tidy) and not APPS.search(tidy):
        return ""  # "move the meeting to the right" is about something else
    if found := MOVE.fullmatch(tidy):
        which = {"second": "2", "main": "1", "first": "1", "bigger": "big", "large": "big", "smaller": "small"}.get(found["which"], found["which"])
        return f"window {which}||{own(found['app'])}"
    if found := SNAP.fullmatch(tidy):
        return f"window |{found['place'].replace('middle', 'center').replace('centre', 'center')}|{own(found['app'])}"
    if found := SIZE.fullmatch(tidy):
        place = "full" if found["most"] or "f" == found["size"][0] else "smaller" if found["size"] == "smaller" else "larger"
        return f"window |{place}|{own(found['app'] or found['app2'])}"
    return ""


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
SPOKEN = re.compile(rf"\b(?:({'|'.join(TENS)})(?:[ -]({'|'.join(ONES[1:10])}))?|({'|'.join(ONES)})|a hundred|one hundred)\b")


def digits(text: str) -> str:
    """ "thirty five percent" becomes "35 percent"."""
    text = re.sub(r"\b(?:a|one) hundred\b", "100", text)
    return SPOKEN.sub(
        lambda m: str(ONES.index(m[3])) if m[3] else str(20 + 10 * TENS.index(m[1]) + (ONES.index(m[2]) if m[2] else 0)),
        text,
    )


@dataclass(frozen=True)
class Route:
    node: str  # "pi", "mac", "camera", "light", "reminder", "recordings", "model", or "none" if there is nothing to do
    action: str  # the action's name on that machine, or "" if there is none
    reason: str  # one short sentence for the log: why this decision?


# "What's the time?", but not "what time is it in Delhi"
CLOCK = re.compile(r"(?:(?:can|could) you )?(?:tell me |say )?(?:what(?:'s| is) the time|what time (?:is it|it is)|the time)(?: right)?(?: now)?(?: please)?")
DAY = re.compile(r"(?:(?:can|could) you )?(?:tell me )?(?:what(?:'s| is) (?:the date|today's date|the day)|what (?:day|date) (?:is it|is today|it is))(?: today| now)?(?: please)?")


def route(text: str, lamps: tuple[str, ...] = ()) -> Route:
    """Look at what was typed and decide who does it."""
    # "  Hey Cauta, uptime! " becomes "uptime"
    tidy = re.sub(r"^((hey|ok|okay),? )?(cauta|kauta|carta|cowta)[,.!]? ", "", text.strip().lower().rstrip("?.!"))
    tidy = re.sub(r"^(?:(?:ok|okay|yeah|yes|now|please|so|ah|uh|um|er|hmm?|and|then|just|again|maybe|i guess|i think|can you|could you)[,.]? )+(?=\S)", "", tidy)
    if tidy in KNOWN:
        node, action = KNOWN[tidy]
        return Route(node, action, f"'{tidy}' is a known command for the {node}")
    if CLOCK.fullmatch(tidy) or DAY.fullmatch(tidy):
        return Route("pi", "time" if CLOCK.fullmatch(tidy) else "date", "The Pi has a clock")
    if turn := TURN.fullmatch(digits(tidy)):
        return Route("camera", f"{turn[1]} {turn[2]}", "The words give a direction and an angle")
    if quick(tidy):
        return Route("reminder", re.sub(r"^\W*((hey|ok|okay),? )?(cauta|kauta|carta|cowta)[,.!]? ", "", text.strip(), flags=re.IGNORECASE), "A timer or a reminder")
    if tidy in SOUND:
        return Route("mac", f"media {SOUND[tidy]}", "A quick sound command for the Mac")
    if volume := VOLUME.fullmatch(digits(tidy)):
        return Route("mac", f"volume {(int(volume[1]) + int(volume[2] or volume[1])) // 2}", "A quick sound command for the Mac")
    if way := next((way for way, words in SOFTER.items() if words.fullmatch(tidy)), ""):
        return Route("mac", f"media {way}", "A quick sound command for the Mac")
    if len(parts := re.split(r"[,.]? (?:and then|and|then) |[,.] ", tidy)) == 2:  # "volume to 30 percent, and next song"
        both = [route(part, lamps) for part in parts]
        if all(one.node == "mac" and one.action.split()[0] in ("media", "volume", "scroll") for one in both):
            return Route("mac", " ; ".join(one.action for one in both), both[0].reason)
    if play := PLAY.fullmatch(tidy):
        return Route("mac", f"play {play[1] or play[2]}", "You asked for music or a video")
    if screen := on_screen(tidy):
        return Route("mac", screen, "A quick window command for the Mac")
    if SCREENS_ON.fullmatch(tidy) or SCREENS_OFF.fullmatch(tidy):
        return Route("mac", "screens on" if SCREENS_ON.fullmatch(tidy) else "screens off", "A quick command for the Mac's screens")
    if bright := BRIGHT.fullmatch(digits(tidy)):
        level, way = bright["level"] or bright["level2"], bright["way"] or bright["way2"]
        wish = f"at {({'half': 50, 'full': 100}).get(level) or min(100, int(level))}" if level else "by 20" if way in ("brighter", "up") else "by -20"
        return Route("mac", f"screens {wish}", "A quick command for the Mac's screens")
    if model := MODEL.fullmatch(tidy):
        return Route("choice", model["model"].replace("automatic", "auto"), "You chose the model")
    if light := lamp(tidy, lamps):
        return Route("light", light, "A quick command for the light")
    if app := OPEN.fullmatch(tidy):
        return Route("mac", f"open {app[1]}", "You asked to open something on the Mac")
    if not tidy:
        return Route("none", "", "Nothing was typed")
    if tidy.startswith(SEE):
        return Route("model", "see", "You asked it to look through the camera")
    return Route("model", "", "Not a fixed command, so a model answers")
