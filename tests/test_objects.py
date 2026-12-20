"""Exercise a private S3 provider on loopback. No public services are contacted."""

import os
import secrets
import socket
import subprocess
import time

import pytest
from sqlalchemy import select
from test_operations import photo, sos

from services.api import objects
from services.api.database import now, transaction
from services.api.schema_v1 import Evidence, Media
from services.worker.engine import retention


def test_reject_partial_or_public_storage(monkeypatch):
    monkeypatch.setenv("RESQ_S3_BUCKET", "resq-test")
    for endpoint in (
        "",
        "http://example.org",
        "https://user@example.org",
        "https://example.org/bad",
    ):
        monkeypatch.setenv("RESQ_S3_ENDPOINT", endpoint)
        with pytest.raises(RuntimeError):
            objects.configuration()
    monkeypatch.setenv("RESQ_S3_ENDPOINT", "http://127.0.0.1:8105")
    monkeypatch.setenv("RESQ_HOSTED", "1")
    with pytest.raises(RuntimeError):
        objects.configuration()


def test_s3_contract(api, tmp_path, monkeypatch):
    program = os.getenv("RESQ_TEST_RCLONE")
    if not program:
        pytest.skip("Set RESQ_TEST_RCLONE to an installed rclone binary")
    root = tmp_path / "s3"
    bucket = root / "resq-test"
    bucket.mkdir(parents=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    address = f"127.0.0.1:{port}"
    secret = secrets.token_hex(24)
    monkeypatch.setenv("RESQ_S3_ENDPOINT", "http://" + address)
    monkeypatch.setenv("RESQ_S3_BUCKET", bucket.name)
    monkeypatch.setenv("RESQ_S3_ACCESS_KEY", "drill")
    monkeypatch.setenv("RESQ_S3_SECRET_KEY", secret)
    proc = subprocess.Popen(
        [
            program,
            "serve",
            "s3",
            str(root),
            "--addr",
            address,
            "--config",
            str(tmp_path / "isolated.conf"),
        ],
        env={**os.environ, "RCLONE_AUTH_KEY": f'"drill,{secret}"'},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        import httpx

        for _ in range(100):
            assert proc.poll() is None
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)
        assert httpx.get(f"http://{address}/", trust_env=False).status_code in (
            401,
            403,
        )
        api("/reports", body=sos())
        image = photo()
        for _ in range(2):
            api("/reports/1/media", files={"file": ("test.png", image, "image/png")})
        with transaction(write=True, system=True) as db:
            record = db.scalar(select(Media.content))
            locator, _ = objects.pointer(record)
            path = bucket / "evidence" / locator
            assert image not in path.read_bytes()
            assert len(list(path.parent.glob("*"))) == 1
        api("/media/1", "operator", region="Mumbai", status=404)
        assert api("/media/1", "operator", raw=True).content == image
        with transaction(write=True, system=True) as db:
            db.get(Evidence, 1).expires_at = now(seconds=-1)
        retention()
        api("/media/1", "operator", status=404)
        with transaction(write=True, system=True) as db:
            assert db.scalar(select(Media.content)) is None
            assert db.scalar(select(objects.Purge.locator)) == locator
            objects.drain(db)
        assert not path.exists()
        with transaction(system=True) as db:
            assert not db.scalar(select(objects.Purge.locator))
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        objects.client.cache_clear()
