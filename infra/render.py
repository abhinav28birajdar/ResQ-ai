"""Run an isolated exercise on one Render port with an internal API."""

import os
from contextlib import contextmanager
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path


@contextmanager
def temporary_database():
    directory = tempfile.TemporaryDirectory(prefix="resq-preview-")
    try:
        yield directory.name
    finally:
        # Windows can hold the SQLite file briefly after uvicorn has exited.
        for attempt in range(11):
            try:
                directory.cleanup()
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) != 32 or attempt == 10:
                    raise
                time.sleep(0.25)


def main():
    base = Path(__file__).resolve().parents[1]
    os.chdir(base)
    port = int(os.getenv("PORT", "10000"))
    internal = int(os.getenv("RESQ_PRIVATE_PORT", "8181"))
    if port == internal:
        raise ValueError("Use separate preview and internal ports")
    preview = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not preview.startswith("https://") and not preview.startswith(
        "http://127.0.0.1:"
    ):
        raise RuntimeError("Configure an HTTPS preview URL")
    private = f"http://127.0.0.1:{internal}"
    children = []
    with temporary_database() as data:
        env = {
            **os.environ,
            "RESQ_HOSTED": "1",
            "RESQ_ENV": "development",
            "RESQ_DATA": data,
            "RESQ_API": private,
            "RESQ_ORIGIN": preview,
            "NEXT_TELEMETRY_DISABLED": "1",
        }
        if env.get("RESQ_DATABASE_URL"):
            raise RuntimeError("The preview cannot use an existing database")

        def stop(*_):
            raise SystemExit(0)

        signal.signal(signal.SIGTERM, stop)
        try:
            subprocess.run(
                [sys.executable, "-m", "services.api.migrate"], env=env, check=True
            )
            api = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "services.api.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(internal),
                    "--no-proxy-headers",
                    "--no-access-log",
                ],
                env=env,
            )
            children.append(api)
            for _ in range(100):
                if api.poll() is not None:
                    raise RuntimeError("Preview API startup failed")
                try:
                    with urllib.request.urlopen(
                        private + "/api/v1/ready", timeout=2
                    ) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.25)
            else:
                raise RuntimeError("Preview API not ready")
            web = base / "apps/web"
            children.append(
                subprocess.Popen(
                    [
                        "node",
                        "node_modules/next/dist/bin/next",
                        "start",
                        "--hostname",
                        "0.0.0.0" if preview.startswith("https:") else "127.0.0.1",
                        "--port",
                        str(port),
                    ],
                    cwd=web,
                    env=env,
                )
            )
            while all(p.poll() is None for p in children):
                if (
                    preview.startswith("http:")
                    and os.getenv("RESQ_PREVIEW_STOP")
                    and Path(os.environ["RESQ_PREVIEW_STOP"]).is_file()
                ):
                    return
                time.sleep(0.5)
            raise RuntimeError("One of the preview processes exited")
        finally:
            for p in reversed(children):
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(12)
                    except subprocess.TimeoutExpired:
                        p.kill()
                        p.wait()


if __name__ == "__main__":
    main()
