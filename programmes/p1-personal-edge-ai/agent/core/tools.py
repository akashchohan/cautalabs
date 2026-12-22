"""The tools Cauta gives to Claude and Gemini, over the Model Context Protocol (MCP).

Both programs start core/bridge.py, which connects them to the socket opened here.
"""

import asyncio
import base64
import json
import sys
from pathlib import Path

from core.backends import Tell
from core.camera import Camera, CameraError

ANGLES = {
    "right": {"type": "number", "description": "degrees to the right in the picture; negative is left"},
    "up": {"type": "number", "description": "degrees up; negative is down"},
    "zoom": {"type": "number", "description": "percent, from 100 to 150"},
    "relative": {
        "type": "boolean",
        "description": "true (default): add to where it points now. false: exact position from the middle",
    },
}
RANGE = " It reaches 150 degrees to each side and 90 up and down. One picture is about 57 degrees wide."
TOOLS = [
    {
        "name": "look",
        "description": "See through the user's camera now. Can turn it first. Returns a photo. Use only when "
        "the user wants you to see something. Call it again to look around." + RANGE,
        "inputSchema": {"type": "object", "properties": ANGLES},
    },
    {
        "name": "move_camera",
        "description": "Turn or zoom the user's camera to any angle, without taking a photo." + RANGE,
        "inputSchema": {"type": "object", "properties": ANGLES},
    },
    {
        "name": "track_person",
        "description": "Make the camera follow the person in view by itself (on), or stop (off).",
        "inputSchema": {"type": "object", "properties": {"on": {"type": "boolean"}}, "required": ["on"]},
    },
]


class Tools:
    def __init__(self, camera: Camera, socket: Path):
        self.camera = camera
        self.socket = socket
        self.tell: Tell | None = None  # set only while a question is being answered
        self.server: asyncio.Server | None = None

    @property
    def command(self) -> list[str]:
        """What Claude Code and Antigravity run to reach these tools."""
        return [sys.executable, str(Path(__file__).with_name("bridge.py")), str(self.socket)]

    async def start(self) -> None:
        self.socket.unlink(missing_ok=True)
        self.server = await asyncio.start_unix_server(self._talk, self.socket)
        self.socket.chmod(0o600)

    async def stop(self) -> None:
        if self.server:
            self.server.close()

    async def _talk(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            async for line in reader:
                message = json.loads(line)
                if "id" in message:  # the others are only notices
                    answer = {"jsonrpc": "2.0", "id": message["id"], **await self._answer(message)}
                    writer.write(json.dumps(answer).encode() + b"\n")
                    await writer.drain()
        except (ConnectionError, ValueError):
            pass
        finally:
            writer.close()

    async def _answer(self, message: dict) -> dict:
        method, details = message.get("method"), message.get("params") or {}
        if method == "initialize":
            about = {"name": "cauta", "version": "0.1"}
            version = details.get("protocolVersion", "2025-06-18")
            return {"result": {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": about}}
        if method == "ping":
            return {"result": {}}
        if method == "tools/list":
            return {"result": {"tools": TOOLS}}
        if method == "tools/call":
            try:
                content = await self._use(details.get("name"), details.get("arguments") or {})
                return {"result": {"content": content}}
            except (CameraError, TypeError, ValueError) as error:
                return {"result": {"content": [_text(str(error))], "isError": True}}
        return {"error": {"code": -32601, "message": "Unknown method"}}

    async def _use(self, name: str, wanted: dict) -> list[dict]:
        tell, camera = self.tell, self.camera
        if tell is None:
            raise CameraError("The camera can only be used while answering the user")
        if name == "track_person":
            on = wanted.get("on") is True
            await tell({"type": "working", "text": "Following you" if on else "Stopping"})
            await camera.track(on)
            return [_text("The camera now follows the person." if on else "Tracking is off.")]
        if name not in ("look", "move_camera"):
            raise ValueError("Unknown tool")
        angles = {n: float(wanted[n]) for n in ("right", "up", "zoom") if wanted.get(n) is not None}
        if angles:
            await tell({"type": "working", "text": "Turning the camera"})
            relative = wanted.get("relative") is not False
            if relative and "zoom" in angles:  # the zoom is always an exact percentage
                angles["zoom"] -= camera.position["zoom"]
            await camera.aim(**angles, relative=relative)
        now = camera.position
        words = f"It points {now['right']} degrees right and {now['up']} up of the middle, zoom {now['zoom']}%."
        if name == "move_camera":
            return [_text(words)]
        await tell({"type": "working", "text": "Looking through the camera"})
        photo = base64.b64encode(await camera.photo()).decode()
        await tell({"type": "photo", "data": photo})  # the user always sees what a model sees
        return [{"type": "image", "data": photo, "mimeType": "image/jpeg"}, _text(words)]


def _text(words: str) -> dict:
    return {"type": "text", "text": words}
