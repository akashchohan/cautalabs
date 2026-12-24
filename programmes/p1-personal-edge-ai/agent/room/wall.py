"""The wall around Cauta's own computer, on the Mac. It is that computer's only way to the internet.

Public websites only (ports 80 and 443). Nothing at home, on this Mac, on Tailscale or in any private network: the name is
looked up here, and the connection goes to exactly the address that was checked. Every visited site is written down.
Use: python3 wall.py <folder>
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import socket
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlsplit

PORTS = (80, 443)
EXTRA = [ipaddress.ip_network(net) for net in ("100.64.0.0/10", "64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32", "fec0::/10")]


class Forbidden(Exception):
    pass


def is_public(address: str) -> bool:
    one = ipaddress.ip_address(address.partition("%")[0])
    one = getattr(one, "ipv4_mapped", None) or one
    return one.is_global and not one.is_multicast and not one.is_reserved and not any(one in net for net in EXTRA if net.version == one.version)


async def public_address(name: str, port: int) -> str:
    if port not in PORTS:
        raise Forbidden(f"port {port}")
    try:
        found = await asyncio.get_running_loop().getaddrinfo(name, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise Forbidden("no such name") from None
    addresses = [entry[4][0] for entry in found]
    if not addresses or not all(is_public(one) for one in addresses):  # one private address among them is reason enough
        raise Forbidden("not a public address")
    return next((one for one in addresses if ":" not in one), addresses[0])


async def carry(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while piece := await reader.read(65536):
            writer.write(piece)
            await writer.drain()
        writer.write_eof()
    except (OSError, RuntimeError):
        pass


async def visit(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    far = None
    name = "?"
    try:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 20)
        first, _, rest = head.partition(b"\r\n")
        method, target, _ = first.decode("latin-1").split(" ", 2)
        if method == "CONNECT":
            where = urlsplit(f"//{target}")
            name, port, opening = where.hostname or "", where.port or 443, b""
        else:  # plain http
            where = urlsplit(target)
            name, port = where.hostname or "", where.port or 80
            if where.scheme != "http":
                raise Forbidden("only http and https")
            lines = [line for line in rest.split(b"\r\n") if line and not line.lower().startswith((b"proxy-", b"connection:"))]
            path = (where.path or "/") + (f"?{where.query}" if where.query else "")
            opening = b"\r\n".join([f"{method} {path} HTTP/1.1".encode("latin-1"), *lines, b"Connection: close", b"", b""])
        address = await public_address(name, port)
        far_reader, far = await asyncio.wait_for(asyncio.open_connection(address, port), 20)
        logging.info("%s:%s", name, port)
        if opening:
            far.write(opening)
        else:
            writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await asyncio.gather(carry(reader, far), carry(far_reader, writer))
    except Forbidden as reason:
        logging.info("REFUSED %s: %s", name[:120], reason)
        words = f"Cauta's wall: {reason}\n".encode()
        writer.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: %d\r\n\r\n%s" % (len(words), words))
    except (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        pass
    finally:
        for one in (far, writer):
            if one:
                one.close()


async def main(folder: Path) -> None:
    door = folder / "wall.sock"
    if door.exists():
        door.unlink()
    server = await asyncio.start_unix_server(visit, str(door), limit=65536)
    os.chmod(door, 0o600)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    here = Path(sys.argv[1])
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=[RotatingFileHandler(here / "visited.log", maxBytes=5_000_000, backupCount=2)])
    asyncio.run(main(here))
