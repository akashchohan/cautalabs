"""Joins a program's typed input and output to one of Cauta's private sockets.

Claude Code and Antigravity start this to reach Cauta's tools. The socket sits in a folder only
the cauta user can open, so there is no network port and no extra password.
Use: python bridge.py /path/to/socket
"""

import os
import socket
import sys
import threading


def main() -> None:
    line = socket.socket(socket.AF_UNIX)
    try:
        line.connect(sys.argv[1])
    except OSError:
        sys.exit("Cauta is not running")

    def inwards() -> None:
        while data := os.read(0, 65536):
            line.sendall(data)
        line.shutdown(socket.SHUT_WR)

    threading.Thread(target=inwards, daemon=True).start()
    while data := line.recv(65536):
        while data:
            data = data[os.write(1, data) :]


if __name__ == "__main__":
    main()
