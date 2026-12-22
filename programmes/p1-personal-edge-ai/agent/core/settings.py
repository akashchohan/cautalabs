"""Read the settings, and refuse to start if they are unsafe."""

import ipaddress
import os
from dataclasses import dataclass, field
from pathlib import Path

# The core may listen on Tailscale (D-018), or on this machine alone for tests.
ALLOWED = [
    ipaddress.ip_network("100.64.0.0/10"),  # Tailscale, IPv4
    ipaddress.ip_network("fd7a:115c:a1e0::/48"),  # Tailscale, IPv6
    ipaddress.ip_network("127.0.0.0/8"),  # this machine only
]


def database_file() -> Path:
    # Outside the code folder, so a deploy can never touch it (D-020).
    return Path(os.environ.get("CAUTA_DB", Path.home() / ".local/share/cauta/cauta.db"))


def password_file() -> Path:
    return database_file().parent / "password"


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    token: str = field(repr=False)  # keeps the token out of logs and error messages
    database: Path
    claude: Path  # the Claude Code program
    gemini: Path  # the Antigravity program


def read_settings() -> Settings:
    host = os.environ.get("CAUTA_HOST", "127.0.0.1")
    port = int(os.environ.get("CAUTA_PORT", "8420"))
    token = os.environ.get("CAUTA_TOKEN", "")
    database = database_file()

    address = ipaddress.ip_address(host)
    if not any(address in network for network in ALLOWED):
        raise SystemExit(f"CAUTA_HOST={host} is not a Tailscale address; not starting.")
    if len(token) < 32:
        raise SystemExit("CAUTA_TOKEN is missing or shorter than 32 characters; not starting.")
    claude = Path(os.environ.get("CAUTA_CLAUDE", Path.home() / ".local/bin/claude"))
    gemini = Path(os.environ.get("CAUTA_GEMINI", Path.home() / ".local/bin/agy"))
    return Settings(host, port, token, database, claude, gemini)
