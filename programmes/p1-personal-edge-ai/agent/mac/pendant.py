"""Cauta's pendant (../wear/pendant) on this Mac's USB cable. This only passes on what goes in and out; core/pendant.py on
the Pi understands it."""

from __future__ import annotations  # the Python that comes with macOS is an older one

import base64
import logging
import os
import threading
import time
import tty

from ear import busy, claim, kinds, let_go, ports

HELLO = b"v=1 pendant"


class Cable:
    def __init__(self):
        self.listener = None  # (number, tell): the Pi asks for it on one line at a time
        self.out, self.lock, self.working = bytearray(), threading.Lock(), threading.Lock()

    def listen(self, number: int, tell) -> None:
        self.listener = (number, tell)
        threading.Thread(target=self._work, daemon=True).start()

    def leave(self, number: int | None = None) -> None:
        if self.listener and number in (None, self.listener[0]):
            self.listener = None

    def write(self, what: bytes) -> None:
        with self.lock:
            if len(self.out) < 400_000:  # 12 seconds of the voice: a pendant that hangs must not fill the memory
                self.out += what

    def _tell(self, what: bytes) -> None:
        if listener := self.listener:
            listener[1]({"pendant": base64.b64encode(what).decode()})

    def _work(self) -> None:
        with self.working:  # the one before ends first
            while self.listener:
                for port in [] if busy() else ports():
                    if kinds.get(port) == "ear" or not claim(port):
                        continue
                    try:
                        self._pass_on(port)
                    except OSError as error:
                        logging.info("The pendant is gone: %s", error)
                    except Exception:
                        logging.exception("The pendant's cable failed")
                    finally:
                        let_go(port)
                    self._tell(b"")
                time.sleep(2)

    def _pass_on(self, port: str) -> None:
        line, first, known, last, mine = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK), b"", False, time.time(), self.listener
        try:
            tty.setraw(line)
            while self.listener and self.listener is mine and not busy():
                moved = False
                try:
                    if got := os.read(line, 65536):
                        moved, last = True, time.time()
                        if known:
                            self._tell(got)
                        else:  # nothing is sent to a board before it has said who it is
                            first = (first + got)[-4000:]
                            if HELLO in first:
                                known, kinds[port] = True, "pendant"
                                logging.info("The pendant is on the cable")
                                with self.lock:
                                    self.out.clear()
                                self._tell(first[first.index(HELLO) :])
                            elif b"v=1 array=" in first:
                                kinds[port] = "ear"
                                return
                except BlockingIOError:
                    pass
                if known and self.out:
                    with self.lock:
                        piece = bytes(self.out[:4096])
                    try:
                        gone = os.write(line, piece)
                        moved = True
                        with self.lock:
                            del self.out[:gone]
                    except BlockingIOError:
                        pass
                if not moved:
                    if time.time() - last > 12:
                        return  # another board, or one that hangs
                    time.sleep(0.005)
        finally:
            os.close(line)
