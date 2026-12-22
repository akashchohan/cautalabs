"""Pick the model that starts each question.

In automatic mode the fast model always starts, because it answers in under a second. It reads the
question with your memory and judges its meaning: is this worth a stronger model? If so, it hands over
in the middle of the answer with the think_deeper tool (core/tools.py). Length and keywords do not count.
"""

import re
from dataclasses import dataclass

CLAUDE = ("haiku", "sonnet", "opus")
GEMINI = ("helium", "hydrogen")
MODELS = ("auto", *CLAUDE, *GEMINI)
EFFORTS = ("auto", "low", "medium", "high", "xhigh", "max")
USUAL_EFFORT = {"haiku": "low", "sonnet": "medium", "opus": "high", "helium": "medium", "hydrogen": "medium"}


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
    """model and effort are the owner's settings."""
    if model != "auto":
        picked, reason = model, "you chose it"
    elif re.search(r"\bgemini\b", text.lower()):
        picked, reason = "helium", "you asked for Gemini"
    else:
        picked, reason = "haiku", "quick start"
    return Choice(picked, usual(picked, effort), reason, may_hand_over=model == "auto" and picked == "haiku")


def usual(model: str, effort: str) -> str:
    return USUAL_EFFORT[model] if effort == "auto" else effort
