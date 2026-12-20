import hmac
import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from services.worker.transport import ROUTINE, drill, payload, sign


def test_T23_strict_allowlist():
    ref = secrets.token_hex(32)
    for kind in ROUTINE:
        assert set(payload(kind, ref)) == {"ref", "kind", "path"}
    for kind in (
        "sos",
        "evacuation",
        "flood",
        "emergency",
        "dispatch",
        "urgent",
        "unknown",
        "",
        "weather_alert",
        "account_update\n",
    ):
        with pytest.raises(ValueError):
            payload(kind, ref)


def test_T24_signed_receiver():
    key = secrets.token_bytes(32)
    ref = secrets.token_hex(32)
    receipts = set()

    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            body = json.loads(data)
            if (
                self.path != "/drill"
                or not hmac.compare_digest(sign(key, data), self.headers["X-Signature"])
                or not body["exercise"]
                or abs(time.time() - body["issued"]) > 30
            ):
                self.send_error(403)
                return
            if body["id"] not in receipts:
                receipts.add(body["id"])
                time.sleep(0.3)
                return
            data = json.dumps({"accepted": body["id"]}).encode()
            self.send_response(200)
            self.send_header("X-Receipt", sign(key, data))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Receiver) as server:
        port = server.server_port
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            assert drill(port, key, ref, 0.15) == {
                "status": "test receiver accepted",
                "attempts": 2,
            }
            assert receipts == {ref}
        finally:
            server.shutdown()
    assert "unavailable" in drill(port, key, ref, 0.1, 1)["status"]
