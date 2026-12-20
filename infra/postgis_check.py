"""Optional Windows integration test using a project-local PostgreSQL/PostGIS kit."""

import hashlib
import os
import secrets
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
PG = LOCAL / "pg-kit" / "embedded_postgres" / "pginstall"
ARCHIVE = LOCAL / "pg18-extension.zip"
EXPECTED = "c24d2407b4a5b8a7511d8e6f400de0bac8c214d93323b409516eab89bb474077"
URL = "https://download.osgeo.org/postgis/windows/pg18/postgis-bundle-pg18-3.7.0x64.zip"


def install_extension():
    if not (PG / "bin" / "initdb.exe").is_file():
        raise RuntimeError(
            "Install the optional Windows embedded-postgres==18.6.2 wheel in .local/pg-kit first."
        )
    if not ARCHIVE.is_file():
        raise RuntimeError("Download " + URL + " to .local/pg18-extension.zip")
    with ARCHIVE.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != EXPECTED:
            raise ValueError("Unexpected PostGIS package")
    with ZipFile(ARCHIVE) as z:
        for info in z.infolist():
            name = info.filename.removeprefix("postgis-bundle-pg18-3.7.0x64/")
            if name in {
                "bin/postgisgui/libbrotlicommon.dll",
                "bin/postgisgui/libbrotlidec.dll",
            }:
                name = "bin/" + Path(name).name
            if name not in {
                "lib/postgis-3.dll",
                "share/extension/postgis.control",
                "share/extension/postgis--3.7.0.sql",
                "bin/COPYING",
            } and not (
                name.startswith("bin/")
                and name.count("/") == 1
                and name.endswith(".dll")
            ):
                continue
            path = (PG / name).resolve()
            if not path.is_relative_to(PG.resolve()):
                raise ValueError("Invalid path")
            if not path.exists():
                with path.open("xb") as dest:
                    dest.write(z.read(info))
    nghttp = LOCAL / "pg18-nghttp2.tar.zst"
    if (
        hashlib.sha256(nghttp.read_bytes()).hexdigest()
        != "e868085eed6dd47d81fe19e5048477f8ca0dcc8b8bd3b74a8181b063b6609c6f"
    ):
        raise ValueError("Unexpected nghttp2 package")
    for member in (
        "mingw64/bin/libnghttp2-14.dll",
        "mingw64/share/licenses/nghttp2/COPYING",
    ):
        path = PG / member.removeprefix("mingw64/")
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = subprocess.check_output(
                ["tar.exe", "-xOf", nghttp, member], timeout=20
            )
            with path.open("xb") as dest:
                dest.write(payload)


def run(base):
    root_password = secrets.token_hex(32)
    app_password = secrets.token_hex(32)
    data = base / "data"
    init_key = base / "test.key"
    init_key.write_text(root_password, encoding="ascii")
    bin_dir = PG / "bin"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    subprocess.run(
        [
            bin_dir / "initdb.exe",
            "-D",
            data,
            "-U",
            "postgres",
            "--auth=scram-sha-256",
            "--locale=C",
            "--encoding=UTF8",
            f"--pwfile={init_key}",
        ],
        stdin=subprocess.DEVNULL,
        check=True,
        timeout=300,
        stdout=subprocess.DEVNULL,
    )
    init_key.unlink()
    ctl = [bin_dir / "pg_ctl.exe", "-D", data, "-w", "-t", "240"]
    subprocess.run(
        [
            *ctl,
            "start",
            "-l",
            base / "log.txt",
            "-o",
            f"-h 127.0.0.1 -p {port} -B 1024 -N 20",
        ],
        check=True,
        timeout=300,
    )
    try:
        params = {
            "host": "127.0.0.1",
            "port": port,
            "user": "postgres",
            "password": root_password,
            "connect_timeout": 5,
        }
        with psycopg.connect(**params, dbname="postgres", autocommit=True) as db:
            db.execute("CREATE DATABASE resq_ci")
            db.execute(
                sql.SQL(
                    "CREATE ROLE resq_app LOGIN PASSWORD {} NOSUPERUSER NOBYPASSRLS"
                ).format(sql.Literal(app_password))
            )
        with psycopg.connect(**params, dbname="resq_ci", autocommit=True) as db:
            db.execute("CREATE EXTENSION postgis")
            db.execute("GRANT USAGE, CREATE ON SCHEMA public TO resq_app")
            print(
                db.execute("SELECT version(),postgis_version()").fetchone(), flush=True
            )
        env = {
            **os.environ,
            "RESQ_TEST_POSTGIS": f"postgresql+psycopg://resq_app:{app_password}@127.0.0.1:{port}/resq_ci",
            "RESQ_ENV": "test",
            "RESQ_DATA": str(base / "app"),
        }
        env.pop("RESQ_DATABASE_URL", None)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-v",
                "tests/test_operations.py",
                "-k",
                "postgis",
                "--tb=short",
            ],
            env=env,
            cwd=ROOT,
            check=True,
            timeout=120,
        )
    finally:
        subprocess.run([*ctl, "stop", "-m", "fast"], check=True, timeout=300)


if __name__ == "__main__":
    install_extension()
    with tempfile.TemporaryDirectory(prefix="postgis-check-", dir=LOCAL) as tmp:
        run(Path(tmp))
