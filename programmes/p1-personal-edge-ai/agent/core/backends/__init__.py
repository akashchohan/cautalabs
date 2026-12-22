"""The brains Cauta can ask. Each one hides behind the same ask() function."""

import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

LONGEST_SECONDS = 120
Tell = Callable[[dict], Awaitable[None]]  # sends news to the page while a model works


@dataclass(frozen=True)
class Answer:
    text: str
    model: str
    first_words_ms: float | None
    total_ms: float
    tokens_in: int
    tokens_out: int


class BackendError(Exception):
    """The model could not answer. The message is safe to show on the page."""


def clean_environment() -> dict[str, str]:
    """Only these settings are passed on, so no other program ever sees Cauta's token."""
    kept = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", "USER") if k in os.environ}
    # Signing in over SSH makes Google's program keep its login in its own file. Without this
    # switch (undocumented, found in version 1.6.1) it looks for a desktop keyring instead.
    return kept | {"AGY_CLI_FORCE_FILE_TOKEN_STORAGE": "true"}
