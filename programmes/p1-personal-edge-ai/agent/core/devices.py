"""How your devices are: their batteries, and whether they are there. For the page, the iPhone and Cauta's own answers."""

import json
import time
from datetime import datetime
from pathlib import Path

NOW = 3 * 3600  # older than this, a battery says nothing about now


def glasses_battery(file: Path, now: float | None = None) -> dict | None:
    """The last note of the glasses app, and how long the rest lasts at the pace since they last left the charger."""
    now, notes = now or time.time(), []
    for line in reversed(file.read_text().splitlines() if file.exists() else []):
        try:
            at, said = datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S").timestamp(), json.loads(line[20:])
        except ValueError:
            continue
        if not isinstance(percent := said.get("battery"), (int, float)):
            continue
        if notes and (percent < notes[-1][1] - 2 or said.get("charging")):  # before this they were charged
            break
        notes.append((at, percent, bool(said.get("charging"))))
    if not notes or now - notes[0][0] > 24 * 3600:
        return None
    (at, percent, charging), first = notes[0], notes[-1]
    found = {"percent": round(percent), "charging": charging, "at": at, "old": now - at > NOW}
    hours, used = (at - first[0]) / 3600, first[1] - percent
    if not charging and hours > 0.5 and used >= 4:
        found["until"] = at + percent / (used / hours) * 3600
    return found


def in_words(devices: list[dict], now: float | None = None) -> str:
    """One line each, for a model."""
    now, lines = now or time.time(), []
    for one in devices:
        words = [f"{one['percent']}%"] if one.get("percent") is not None else []
        words += ["charging"] if one.get("charging") else []
        if one.get("until", 0) > now:
            words.append("lasts more than a day" if one["until"] - now > 20 * 3600 else f"lasts until about {datetime.fromtimestamp(one['until']):%H:%M}")
        if one.get("at") and now - one["at"] > 600:
            words.append(f"as of {datetime.fromtimestamp(one['at']):%H:%M}")
        lines.append(f"{one['name']}: {', '.join([*words, *([one['about']] if one.get('about') else [])]) or 'not known'}")
    return "\n".join(lines)
