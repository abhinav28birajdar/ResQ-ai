"""Exercise the Render configuration on loopback or a verified deployment origin."""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def verify(origin, revision=""):
    url = urlparse(origin)
    if url.scheme != "https" and url.hostname != "127.0.0.1":
        raise ValueError("Use an HTTPS deployment or loopback")
    if url.scheme == "https":
        # A sleeping free instance may need longer than a browser navigation.
        for attempt in range(3):
            try:
                with urllib.request.urlopen(
                    origin.rstrip("/") + "/api/v1/deployment", timeout=100
                ) as response:
                    info = json.load(response)
                if (
                    not info.get("demo")
                    or info.get("revision") != revision
                    or info.get("external_emergency_delivery") != "unavailable"
                ):
                    raise RuntimeError("Unexpected deployment profile or revision")
                if not info.get("worker"):
                    raise OSError("Worker heartbeat pending")
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(5)
    subprocess.run(
        ["node", "e2e/preview.mjs"],
        env={**os.environ, "RESQ_CHECK_URL": origin, "RESQ_CHECK_SHA": revision},
        cwd=ROOT / "apps/web",
        check=True,
        timeout=240,
    )


def local():
    with tempfile.TemporaryDirectory() as tmp:
        stop = Path(tmp) / "stop"
        origin = "http://127.0.0.1:10323"
        env = {
            **os.environ,
            "RENDER_EXTERNAL_URL": origin,
            "RESQ_PRIVATE_PORT": "8398",
            "RESQ_PREVIEW_STOP": str(stop),
            "PORT": "10323",
        }
        env.pop("RESQ_DATABASE_URL", None)
        with subprocess.Popen(
            [sys.executable, "infra/render.py"], cwd=ROOT, env=env
        ) as service:
            try:
                for _ in range(100):
                    if service.poll() is not None:
                        raise RuntimeError("Preview failed to start")
                    try:
                        with urllib.request.urlopen(
                            origin + "/api/v1/ready", timeout=3
                        ) as r:
                            if r.status == 200:
                                break
                    except OSError:
                        time.sleep(0.4)
                else:
                    raise RuntimeError("Preview readiness timeout")
                verify(origin)
            finally:
                stop.touch()
                if service.wait(timeout=40) != 0:
                    raise RuntimeError("Preview shutdown failed")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        verify(
            sys.argv[1],
            subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
        )
    else:
        local()
