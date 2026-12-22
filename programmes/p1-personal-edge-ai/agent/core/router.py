"""Decide where a command goes. In L4 this grows into the real router."""

from dataclasses import dataclass

# Fixed commands. They run without any model. Anything else is a question for Claude.
#   what you type: (which machine does it, the name of the action there)
KNOWN = {
    "uptime": ("pi", "uptime"),
    "hello mac": ("mac", "hello"),
}


@dataclass(frozen=True)
class Route:
    node: str  # "pi", "mac", "claude", or "none" if there is nothing to do
    action: str  # the action's name on that machine, or "" if there is none
    reason: str  # one short sentence for the log: why this decision?


def route(text: str) -> Route:
    """Look at what was typed and decide who does it."""
    tidy = text.strip().lower()  # "  Uptime " becomes "uptime"
    if tidy in KNOWN:
        node, action = KNOWN[tidy]
        return Route(node, action, f"'{tidy}' is a known command for the {node}")
    if not tidy:
        return Route("none", "", "Nothing was typed")
    return Route("claude", "", "Not a fixed command, so Claude answers")
