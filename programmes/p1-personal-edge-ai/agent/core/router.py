"""Decide where a command goes. In L4 this grows into the real router."""

import re
from dataclasses import dataclass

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
OPEN = re.compile(r"(?:please )?(?:open|launch|start) (?:up )?(?:the )?(?:app )?([\w .+&-]{2,40}?)(?: app)?(?: on my mac)?(?: please)?")
VOLUME = re.compile(r"(?:set |turn )?(?:the )?volume (?:to |at )?(\d{1,3})(?: ?%| percent)?")
PLAY = re.compile(r"play (?:the song |some |me )?(.{2,80}?) (?:on|from) youtube|play (?:the song|some) (.{2,80})")
SOUND = {
    "mute": "mute",
    "unmute": "unmute",
    "pause": "play_pause",
    "pause the music": "play_pause",
    "play music": "play_pause",
    "play the music": "play_pause",
    "next song": "next",
    "next track": "next",
    "previous song": "previous",
}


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
    node: str  # "pi", "mac", "camera", "reminder", "recordings", "model", or "none" if there is nothing to do
    action: str  # the action's name on that machine, or "" if there is none
    reason: str  # one short sentence for the log: why this decision?


def route(text: str) -> Route:
    """Look at what was typed and decide who does it."""
    # "  Hey Cauta, uptime! " becomes "uptime"
    tidy = re.sub(r"^((hey|ok|okay),? )?(cauta|kauta|carta|cowta)[,.!]? ", "", text.strip().lower().rstrip("?.!"))
    if tidy in KNOWN:
        node, action = KNOWN[tidy]
        return Route(node, action, f"'{tidy}' is a known command for the {node}")
    if turn := TURN.fullmatch(digits(tidy)):
        return Route("camera", f"{turn[1]} {turn[2]}", "The words give a direction and an angle")
    if quick(tidy):
        return Route("reminder", re.sub(r"^\W*((hey|ok|okay),? )?(cauta|kauta|carta|cowta)[,.!]? ", "", text.strip(), flags=re.IGNORECASE), "A timer or a reminder")
    if tidy in SOUND:
        return Route("mac", f"media {SOUND[tidy]}", "A quick sound command for the Mac")
    if volume := VOLUME.fullmatch(digits(tidy)):
        return Route("mac", f"volume {volume[1]}", "A quick sound command for the Mac")
    if play := PLAY.fullmatch(tidy):
        return Route("mac", f"play {play[1] or play[2]}", "You asked for music or a video")
    if app := OPEN.fullmatch(tidy):
        return Route("mac", f"open {app[1]}", "You asked to open something on the Mac")
    if not tidy:
        return Route("none", "", "Nothing was typed")
    if tidy.startswith(SEE):
        return Route("model", "see", "You asked it to look through the camera")
    return Route("model", "", "Not a fixed command, so a model answers")
