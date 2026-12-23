"""Run with: uv run python -m unittest tests.test_weather"""

import unittest
from unittest.mock import patch

from core import weather

READING = {"name": "Reading", "admin1": "England", "country": "United Kingdom", "country_code": "GB", "latitude": 51.4, "longitude": -1}
OTHER = {"name": "Reading", "admin1": "Pennsylvania", "country": "United States", "country_code": "US", "latitude": 40.3, "longitude": -75.9}
SEEN = {
    "current": {"time": "2026-12-23T09:15", "temperature_2m": 6.2, "apparent_temperature": 3.0, "weather_code": 3, "wind_speed_10m": 12.6},
    "hourly": {"precipitation_probability": [2, 40, 5]},
    "daily": {"time": ["2026-12-23"], "weather_code": [61], "temperature_2m_max": [12.1], "temperature_2m_min": [5.5], "precipitation_probability_max": [60]},
}


class WeatherTest(unittest.IsolatedAsyncioTestCase):
    async def ask(self, found, *where):
        async def get(url, **what):
            return {"results": found} if url == weather.PLACES else SEEN

        with patch.object(weather, "_get", get):
            return await weather.weather(*where)

    async def test_it_tells_now_and_the_next_days(self):
        told = await self.ask([READING], "Reading")
        for part in ("Reading, England", "6 °C, feels like 3, cloudy", "next 12 hours: 40%", "2026-12-23: light rain, 6 to 12 °C, rain 60%"):
            self.assertIn(part, told)

    async def test_the_country_decides(self):
        self.assertIn("England", await self.ask([OTHER, READING], "Reading", "United Kingdom"))
        self.assertIn("England", await self.ask([OTHER, READING], "Reading", "gb"))

    async def test_the_start_page_asks_only_now_and_then(self):
        asked = []

        async def get(url, **what):
            asked.append(url)
            return {"results": [OTHER, READING]} if url == weather.PLACES else SEEN

        with patch.object(weather, "_get", get), patch.dict(weather._seen, clear=True):
            for _ in range(2):
                self.assertEqual(await weather.sky_over("Reading, United Kingdom"), {"now": 6, "sky": "cloudy", "high": 12})
        self.assertEqual(len(asked), 2)

    async def test_a_misheard_name(self):
        self.assertIn("misheard", await self.ask([], "Redding", "United Kingdom"))


if __name__ == "__main__":
    unittest.main()
