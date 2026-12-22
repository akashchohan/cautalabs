"""Decide where a command goes. In L4 this grows into the real router."""

import re
from dataclasses import dataclass

# Fixed commands. They run without any model. Anything else is a question for a model.
#   what you type: (which machine does it, the name of the action there)
KNOWN = {
    "uptime": ("pi", "uptime"),
    "hello mac": ("mac", "hello"),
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
}

# These send one photo to the model, so it must be clear from the words that a photo is wanted.
SEE = ("what do you see", "what can you see", "look at this", "what am i holding")


# "tilt up 35 degrees", "turn the camera left by 12"
TURN = re.compile(
    r"(?:look|turn|tilt|pan|move|rotate)(?: the)?(?: camera)?(?: to the)? (left|right|up|down)"
    r"(?: by)? (\d{1,3})(?: ?(?:degrees?|°))?"
)


@dataclass(frozen=True)
class Route:
    node: str  # "pi", "mac", "camera", "model", or "none" if there is nothing to do
    action: str  # the action's name on that machine, or "" if there is none
    reason: str  # one short sentence for the log: why this decision?


def route(text: str) -> Route:
    """Look at what was typed and decide who does it."""
    tidy = text.strip().lower().rstrip("?.!")  # "  Uptime " becomes "uptime"
    if tidy in KNOWN:
        node, action = KNOWN[tidy]
        return Route(node, action, f"'{tidy}' is a known command for the {node}")
    if turn := TURN.fullmatch(tidy):
        return Route("camera", f"{turn[1]} {turn[2]}", "The words give a direction and an angle")
    if not tidy:
        return Route("none", "", "Nothing was typed")
    if tidy.startswith(SEE):
        return Route("model", "see", "You asked it to look through the camera")
    return Route("model", "", "Not a fixed command, so a model answers")
