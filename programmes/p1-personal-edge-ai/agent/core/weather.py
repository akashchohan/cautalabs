"""The weather now and for the next days. Web search only finds old weather pages, so this asks a weather service directly:
open-meteo.com, free for personal use, no account (its data is CC BY 4.0). It gets the name of the place, nothing else."""

import asyncio
import time

import aiohttp

PLACES = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"
SKY = {
    0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "fog", 48: "freezing fog", 51: "light drizzle", 53: "drizzle",
    55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain",
    67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers",
    82: "heavy showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail",
}  # fmt: skip


async def _get(url: str, **what) -> dict:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as web, web.get(url, params=what) as reply:
        reply.raise_for_status()
        return await reply.json()


def pick(found: list[dict], country: str) -> dict | None:
    """The first is the best known one. With a country, only a place in that country counts."""
    wanted = country.strip().lower()
    return next((p for p in found if not wanted or wanted in (p.get("country", "").lower(), p.get("country_code", "").lower())), None)


def tell(place: dict, seen: dict) -> str:
    now, days, hours = seen["current"], seen["daily"], seen["hourly"]
    where = ", ".join(filter(None, (place["name"], place.get("admin1"), place.get("country"))))
    lines = [
        f"{where}, measured at {now['time'][11:]} local time: {now['temperature_2m']:.0f} °C, feels like {now['apparent_temperature']:.0f}, "
        f"{SKY.get(now['weather_code'], 'unclear')}, wind {now['wind_speed_10m']:.0f} km/h. "
        f"Highest chance of rain in the next 12 hours: {max(hours['precipitation_probability'])}%."
    ]
    for day, code, low, high, rain in zip(days["time"], days["weather_code"], days["temperature_2m_min"], days["temperature_2m_max"], days["precipitation_probability_max"]):
        lines.append(f"{day}: {SKY.get(code, 'unclear')}, {low:.0f} to {high:.0f} °C, rain {rain}%")
    return "\n".join(lines) + "\nLive from open-meteo.com. Say only what they asked for."


_seen: dict[str, tuple[float, dict]] = {}  # each town's weather and when it was asked for


async def sky_over(town: str) -> dict | None:
    """The weather in a few words, asked for at most every ten minutes."""
    if town not in _seen or time.monotonic() - _seen[town][0] > 600:
        name, _, country = town.partition(",")
        if not (place := pick((await _get(PLACES, name=name, count=10, language="en")).get("results", []), country)):
            return None
        seen = await _get(FORECAST, latitude=place["latitude"], longitude=place["longitude"], timezone="auto", forecast_days=1,
                          current="temperature_2m,weather_code", daily="temperature_2m_max")  # fmt: skip
        now = seen["current"]
        _seen[town] = time.monotonic(), {"now": round(now["temperature_2m"]), "sky": SKY.get(now["weather_code"], "unclear"), "high": round(seen["daily"]["temperature_2m_max"][0])}
    return _seen[town][1]


async def weather(name: str, country: str = "") -> str:
    try:
        found = (await _get(PLACES, name=name.strip()[:80], count=10, language="en")).get("results", [])
        if not (place := pick(found, country)):
            return (
                f"There is no place called {name}{f' in {country}' if country else ''}. It was probably misheard: think of a real town that sounds "
                "like it, in the country they live in or talked about, try that at once, and say which one you took."
            )
        seen = await _get(
            FORECAST, latitude=place["latitude"], longitude=place["longitude"], timezone="auto", forecast_days=5, forecast_hours=12,
            current="temperature_2m,apparent_temperature,weather_code,wind_speed_10m", hourly="precipitation_probability",
            daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        )  # fmt: skip
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return "The weather service does not answer right now. Search the web instead."
    return tell(place, seen)
