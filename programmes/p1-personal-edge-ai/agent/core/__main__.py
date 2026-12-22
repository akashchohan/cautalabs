"""Start the core with: python -m core"""

import logging

from aiohttp import web

from core.app import make_app
from core.settings import read_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

settings = read_settings()
web.run_app(make_app(settings.token, settings.database, settings.claude), host=settings.host, port=settings.port, shutdown_timeout=5)
