"""Decide where a command goes. In L4 this grows into the real router."""

from dataclasses import dataclass

# Every command Cauta knows. Anything that is not here is refused.
#   what you type: (which machine does it, the name of the action there)
KNOWN = {
    "uptime": ("pi", "uptime"),
    "hello mac": ("mac", "hello"),
}


@dataclass(frozen=True)
class Route:
    node: str  # "pi", "mac", or "none" if the command is refused
    action: str  # the action's name on that machine, or "" if refused
    reason: str  # one short sentence for the log: why this decision?


def route(text: str) -> Route:
    """Look at what was typed and decide who does it."""
    tidy = text.strip().lower()  # "  Uptime " becomes "uptime"
    if tidy in KNOWN:
        node, action = KNOWN[tidy]
        return Route(node, action, f"'{tidy}' is a known command for the {node}")
    return Route("none", "", "I don't know that command yet")
