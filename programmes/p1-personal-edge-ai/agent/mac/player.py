"""Finds a video for some words. Only YouTube's public result page is read, without any login or cookie of the owner."""

import json
import re
import urllib.parse
import urllib.request

FOUND = re.compile(r'"videoRenderer":\{"videoId":"([\w-]{11})".{0,3000}?"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"', re.DOTALL)
PLAYERS = re.compile(r"//([\w-]+\.)*(youtube\.com/(watch|shorts|playlist)|music\.youtube\.com|open\.spotify\.com|soundcloud\.com|netflix\.com/watch|vimeo\.com/\d)")


def find(words: str) -> tuple[str, str]:
    """The address and title of the first video."""
    page = urllib.request.Request(
        "https://www.youtube.com/results?hl=en&search_query=" + urllib.parse.quote_plus(words),
        headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", "Accept-Language": "en", "Cookie": "SOCS=CAI"},  # no to optional cookies
    )
    with urllib.request.urlopen(page, timeout=8) as answer:
        found = FOUND.search(answer.read().decode(errors="replace"))
    if not found:
        raise ValueError("YouTube showed no result for that")
    return f"https://www.youtube.com/watch?v={found[1]}", json.loads(f'"{found[2]}"')
