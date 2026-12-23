"""The way to a place, for the glasses. Two free services on OpenStreetMap's data (© OpenStreetMap, ODbL): Photon finds the
place, Valhalla's public server (FOSSGIS) finds the way. They get the place's name and where you are, and only when the
owner asks for a way. From then on the glasses follow it by themselves, so it also works without a network."""

import math

import aiohttp

PLACES = "https://photon.komoot.io/api/"
ROUTES = "https://valhalla1.openstreetmap.de/route"
HOW = {"walk": "pedestrian", "bike": "bicycle", "car": "auto"}
LONGEST = {"walk": 60, "bike": 200, "car": 1500}  # km
CLIENT = {"User-Agent": "personal-assistant/1.0", "X-Client-Id": "personal-assistant"}
# Valhalla's numbers for what happens at a corner, in the few signs the glasses can draw
SIGNS = {4: "there", 5: "there", 6: "there", 9: "slight-right", 10: "right", 11: "sharp-right", 12: "back", 13: "back", 14: "sharp-left", 15: "left", 16: "slight-left", 18: "right", 19: "left", 20: "right", 21: "left", 23: "slight-right", 24: "slight-left", 26: "round", 27: "round"}  # fmt: skip


class WayProblem(Exception):
    """No way there. The message is safe to show."""


def far(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Metres between two points close enough to call the earth flat."""
    east = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot(east, math.radians(b[0] - a[0])) * 6_371_000


def points(packed: str) -> list[tuple[float, float]]:
    """Valhalla packs a line of points into letters: five bits each, and only the differences."""
    found, place, at = [], [0, 0], 0
    while at < len(packed):
        for axis in (0, 1):
            value = shift = 0
            while True:
                bits, at = ord(packed[at]) - 63, at + 1
                value |= (bits & 31) << shift
                shift += 5
                if bits < 32:
                    break
            place[axis] += ~(value >> 1) if value & 1 else value >> 1
        found.append((place[0] / 1e6, place[1] / 1e6))
    return found


async def find(name: str, near: tuple[float, float]) -> dict:
    """The best match close by: a nearer place with the same name beats a famous one far away."""
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8), headers=CLIENT) as web:
        async with web.get(PLACES, params={"q": name[:120], "lat": near[0], "lon": near[1], "zoom": 14, "limit": 5, "lang": "en"}) as reply:
            reply.raise_for_status()
            found = (await reply.json())["features"]
    if not found:
        raise WayProblem(f"I can't find {name}")
    first = found[0]
    facts, (east, north) = first["properties"], first["geometry"]["coordinates"]
    street = " ".join(filter(None, (facts.get("street"), facts.get("housenumber"))))
    return {"name": facts.get("name") or street or name, "where": ", ".join(dict.fromkeys(filter(None, (street, facts.get("city") or facts.get("county"))))), "at": (north, east)}


async def way(name: str, near: tuple[float, float], how: str = "walk", to: tuple[float, float] | None = None) -> dict:
    """to: the place itself, when it is known already, such as after a wrong turn."""
    if how not in HOW:
        raise WayProblem("Walk, bike or car")
    try:
        place = {"name": name, "where": "", "at": to} if to else await find(name, near)
        if far(near, place["at"]) > LONGEST[how] * 1000:
            raise WayProblem(f"{place['name']}, {place['where']} is too far for that")
        wish = {"locations": [{"lat": lat, "lon": lon} for lat, lon in (near, place["at"])], "costing": HOW[how], "units": "kilometers", "directions_options": {"language": "en-GB"}}
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15), headers=CLIENT) as web, web.post(ROUTES, json=wish) as reply:
            if reply.status == 400:
                raise WayProblem(f"I found {place['name']}, but no way there")
            reply.raise_for_status()
            trip = (await reply.json())["trip"]
    except (aiohttp.ClientError, TimeoutError, KeyError, ValueError):
        raise WayProblem("The map service does not answer right now") from None
    leg = trip["legs"][0]
    line = points(leg["shape"])
    steps = [
        {"text": step.get("instruction", ""), "street": (step.get("street_names") or [""])[0], "sign": SIGNS.get(step["type"], "ahead"), "at": step["begin_shape_index"], "metres": round(step["length"] * 1000)}
        for step in leg["maneuvers"]
    ]  # fmt: skip
    return {**place, "how": how, "metres": round(trip["summary"]["length"] * 1000), "seconds": round(trip["summary"]["time"]), "steps": steps,
            "line": [(round(lat, 6), round(lon, 6)) for lat, lon in line]}  # fmt: skip
