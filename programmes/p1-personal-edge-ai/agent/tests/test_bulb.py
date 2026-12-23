import hashlib
import hmac
import io
import json
import stat
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from core import bulb

PROJECT, SECRET, KEY = "project-1", "secret-1", "0123456789abcdef"


class Tuya(BaseHTTPRequestHandler):
    """Checks the signature like the real one, and knows one bulb."""

    def do_GET(self):
        given, token = self.headers, self.headers.get("access_token", "")
        text = f"{PROJECT}{token}{given['t']}GET\n{hashlib.sha256(b'').hexdigest()}\n\n{self.path}"
        if hmac.new(SECRET.encode(), text.encode(), hashlib.sha256).hexdigest().upper() != given["sign"]:
            answer = {"success": False, "code": 1004, "msg": "sign invalid"}
        elif self.path.startswith("/v1.0/token"):
            answer = {"success": True, "result": {"access_token": "token-1"}}
        elif "associated-users" in self.path:
            answer = {"success": True, "result": {"devices": [{"id": "bulb-1", "name": "Desk light", "category": "dj", "local_key": ""}]}}
        else:
            answer = {"success": True, "result": {"id": "bulb-1", "local_key": KEY}}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    def log_message(self, *_):
        pass


class BulbKeyTest(unittest.TestCase):
    def setUp(self):
        server = HTTPServer(("127.0.0.1", 0), Tuya)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", CAUTA_DB=str(self.folder / "cauta.db")))
        self.enterContext(patch.object(bulb, "CLOUDS", {"Test": f"http://127.0.0.1:{server.server_port}"}))
        self.enterContext(patch.object(bulb, "at_home", lambda: ["192.168.0.9"]))

    def run_with(self, secret):
        out = io.StringIO()
        with patch("builtins.input", lambda _: PROJECT), patch("getpass.getpass", lambda _: secret), redirect_stdout(out):
            bulb.main()
        return out.getvalue()

    def test_the_key_is_saved_for_cauta_only_and_never_shown(self):
        shown = self.run_with(SECRET)
        file = self.folder / "bulbs.json"
        self.assertEqual(json.loads(file.read_text()), [{"name": "Desk light", "id": "bulb-1", "key": KEY, "kind": "dj", "address": "192.168.0.9"}])
        self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
        self.assertNotIn(KEY, shown)
        self.assertNotIn(SECRET, shown + file.read_text())

    def test_a_wrong_secret_saves_nothing(self):
        with self.assertRaises(SystemExit):
            self.run_with("wrong")
        self.assertFalse((self.folder / "bulbs.json").exists())


if __name__ == "__main__":
    unittest.main()
