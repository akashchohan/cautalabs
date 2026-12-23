"""Pick the model that starts each question.

In automatic mode Sonnet always starts: measured here, its first words come as soon as Haiku's (1.1 against 1.4 s,
2026-12-23), and it understands far better what was meant. It reads the
question with your memory and judges its meaning: is this worth a stronger model? If so, it hands over
with the think_deeper tool (core/tools.py), by the rules in CHOOSING (core/backends). Length and keywords do not count.
"""

import re
from dataclasses import dataclass

CLAUDE = ("haiku", "sonnet", "opus")
GEMINI = ("helium", "hydrogen")
MODELS = ("auto", *CLAUDE, *GEMINI)
START = "sonnet"
EFFORTS = ("auto", "low", "medium", "high", "xhigh", "max")
# What each program really offers (Claude Code 2.1.352 and `agy models`, 2026-12-22). Gemini has no "max".
OFFERED = {**{m: EFFORTS for m in CLAUDE}, **{m: EFFORTS[:-1] for m in GEMINI}}
USUAL_EFFORT = {"haiku": "medium", "sonnet": "medium", "opus": "high", "helium": "medium", "hydrogen": "medium"}


@dataclass(frozen=True)
class Choice:
    model: str
    effort: str
    reason: str
    may_hand_over: bool = False

    @property
    def backend(self) -> str:
        return "gemini" if self.model in GEMINI else "claude"


def choose(text: str, model: str = "auto", effort: str = "auto") -> Choice:
    """model and effort are the owner's settings. In automatic mode the quick start stays quick, and the
    chosen effort counts for the stronger model that takes over."""
    if model != "auto":
        picked, reason = model, "you chose it"
    elif re.search(r"\bgemini\b", text.lower()):
        picked, reason = "helium", "you asked for Gemini"
    else:
        picked, reason = START, "quick start"
    quick = reason == "quick start"
    return Choice(picked, usual(picked, "auto" if quick else effort), reason, may_hand_over=quick)


def usual(model: str, effort: str) -> str:
    return effort if effort != "auto" and effort in OFFERED[model] else USUAL_EFFORT[model]
