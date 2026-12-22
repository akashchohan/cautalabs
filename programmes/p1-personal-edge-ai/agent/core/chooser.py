"""Pick a model and an effort for each question. Rules first; a small local model may do this in L4."""

import re
from dataclasses import dataclass

CLAUDE = ("haiku", "sonnet", "opus")
GEMINI = ("helium", "hydrogen")
MODELS = ("auto", *CLAUDE, *GEMINI)
EFFORTS = ("auto", "low", "medium", "high", "xhigh", "max")
USUAL_EFFORT = {"haiku": "low", "sonnet": "medium", "opus": "high", "helium": "medium", "hydrogen": "medium"}

HARD = re.compile(
    r"\b(design|architecture|prove|debug|analyse|analyze|compare|trade-?offs?|strategy|"
    r"step by step|think hard|in depth|research plan|review (my|this)|write (a|the) (plan|essay|report|program))\b"
)
SEARCH = re.compile(
    r"\b(search|look up|latest|news|today|tonight|tomorrow|weather|price|current(ly)?|this week|google)\b"
)
FOLLOW_UP = re.compile(r"^(why|how so|and|but|so|what about|go on|continue|more|explain|are you sure)\b")


@dataclass(frozen=True)
class Choice:
    model: str
    effort: str
    reason: str

    @property
    def backend(self) -> str:
        return "gemini" if self.model in GEMINI else "claude"


def choose(text: str, model: str = "auto", effort: str = "auto", previous: str = "") -> Choice:
    """model and effort are the owner's settings; previous is the model that answered last."""
    if model != "auto":
        picked, reason = model, "you chose it"
    else:
        picked, reason = _pick(text.lower().strip(), previous)
    return Choice(picked, USUAL_EFFORT[picked] if effort == "auto" else effort, reason)


def _pick(text: str, previous: str) -> tuple[str, str]:
    if re.search(r"\bgemini\b", text):
        return "helium", "you asked for Gemini"
    if HARD.search(text) or len(text) > 700:
        return "opus", "needs careful thinking"
    if previous in USUAL_EFFORT and FOLLOW_UP.search(text):
        return previous, "follows the last answer"
    if SEARCH.search(text):
        return "sonnet", "may need a web search"
    if len(text) <= 80:
        return "haiku", "short and simple"
    return "sonnet", "everyday question"
