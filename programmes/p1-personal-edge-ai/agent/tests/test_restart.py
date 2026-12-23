"""A restart must be quick, although a microphone line is open."""

import asyncio
import time
import unittest

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from core.app import OPEN, PAGES, lasting, say_goodbye


class Restart(unittest.IsolatedAsyncioTestCase):
    async def test_open_lines_do_not_hold_it_up(self):
        async def line(request):
            socket = web.WebSocketResponse()
            await socket.prepare(request)
            async for _ in socket:
                pass
            return socket

        app = web.Application()
        app[OPEN], app[PAGES] = set(), {}
        app.on_shutdown.append(say_goodbye)
        app.router.add_get("/line", lasting(line))
        client = TestClient(TestServer(app))
        await client.start_server()
        socket = await client.ws_connect("/line")
        self.assertEqual(len(app[OPEN]), 1)
        begun = time.monotonic()
        await client.server.runner.cleanup()
        self.assertLess(time.monotonic() - begun, 1)
        self.assertEqual(len(app[OPEN]), 0)
        self.assertIn((await asyncio.wait_for(socket.receive(), 2)).type.name, ("CLOSE", "CLOSED", "CLOSING", "ERROR"))
        await client.close()
