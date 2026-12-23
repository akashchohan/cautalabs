"""The owner's iPhone, through the Cauta app on it. The app asks for its work on the news line and answers with /phone/<number>."""

import asyncio
import itertools
from collections.abc import Callable

ACTIONS = ("look", "open", "shortcut", "location", "calendar", "add_event", "battery", "copy", "music")
AWAY = "The iPhone app is not open. The user opens Cauta on the iPhone, then it works"


class PhoneError(Exception):
    """The phone cannot do this now. The message is safe to show."""


class Phone:
    def __init__(self, send: Callable[[dict], bool]):
        self.send = send  # gives the work to the app; says whether one is there
        self.numbers = itertools.count(1)
        self.waiting: dict[int, asyncio.Future] = {}
        self.battery: dict | None = None  # the last one it told, with the time
        self.ear = ""  # the small Bluetooth microphone, as the iPhone sees it

    async def ask(self, job: dict, seconds: float = 20) -> dict:
        number, answer = next(self.numbers), asyncio.get_running_loop().create_future()
        self.waiting[number] = answer
        try:
            if not self.send({"phone": {**job, "id": number}}):
                raise PhoneError(AWAY)
            async with asyncio.timeout(seconds):
                result = await answer
        except TimeoutError:
            raise PhoneError("The iPhone did not answer in time") from None
        finally:
            del self.waiting[number]
        if "error" in result:
            raise PhoneError(str(result["error"])[:300])
        return result

    def answered(self, number: int, result: dict) -> bool:
        waiting = self.waiting.get(number)
        if waiting is None or waiting.done():
            return False
        waiting.set_result(result)
        return True
