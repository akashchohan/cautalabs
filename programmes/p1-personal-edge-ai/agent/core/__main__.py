"""Start the core with: python -m core"""

import logging

from aiohttp import web

from core.app import HERE, make_app
from core.settings import read_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

settings = read_settings()
app = make_app(settings.token, settings.database, settings.claude, settings.gemini)
app[HERE]["url"] = f"http://{settings.host}:{settings.port}"
web.run_app(app, host=settings.host, port=settings.port, shutdown_timeout=5)
