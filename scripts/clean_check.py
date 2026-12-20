"""Create a new source-only checkout under .local and verify setup, restart and stop."""

import json
import os
import shutil
import socket
import sqlite3
import subprocess as sp
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)


def copy_clean(target):
    for name in (
        "apps/web",
        "services",
        "packages",
        "scripts",
        "tests",
        "docs",
        "infra",
        ".github",
    ):
        if not (ROOT / name).exists():
            continue
        shutil.copytree(
            ROOT / name,
            target / name,
            ignore=shutil.ignore_patterns(
                "node_modules",
                ".next",
                ".local",
                "*.log",
                "*.tsbuildinfo",
                "__pycache__",
                ".env*",
                "test-results",
                "*.key",
                "*.db",
                "playwright-report",
                "ResQ-Build.md",
                "*.pem",
                "*.tif",
                "*.onnx",
                "*.pt",
                "*.tmp",
                "valley.png",
            ),
        )
    for name in (
        "requirements.txt",
        ".gitignore",
        ".dockerignore",
        "docker-compose.yml",
    ):
        shutil.copyfile(ROOT / name, target / name)
    return target


def main():
    (ROOT / ".local").mkdir(exist_ok=True)
    if "--published" in sys.argv:
        target = Path(
            tempfile.mkdtemp(
                dir=os.getenv("RESQ_CHECKOUT_ROOT") or ROOT / ".local",
                prefix="published checkout ",
            )
        )
        sp.run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                "master",
                "https://github.com/abhinav28birajdar/ResQ-ai.git",
                str(target),
            ],
            check=True,
        )
        sha = sp.check_output(["git", "rev-parse", "HEAD"], cwd=target)
        assert sha == sp.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT)
        print("Published master", sha.decode().strip(), flush=True)
    else:
        target = copy_clean(
            Path(tempfile.mkdtemp(dir=ROOT / ".local", prefix="clean checkout "))
        )
    print(target, flush=True)
    env = os.environ.copy()
    env.pop("RESQ_DATABASE_URL", None)
    env.update(
        RESQ_ENV="test",
        RESQ_DATA=str(target / ".local"),
        RESQ_WEB_PORT="3434",
        RESQ_API_PORT="8282",
    )

    def task(name):
        sp.run(
            [sys.executable, "scripts/resq.py", name], cwd=target, env=env, check=True
        )

    def count():
        with sqlite3.connect(target / ".local/resq.db") as db:
            return [
                db.execute("select count(*) from " + table).fetchone()[0]
                for table in ["users", "events", "organizations", "stock", "movements"]
            ]

    task("setup")
    task("seed-demo")
    initial = count()
    task("setup")
    task("seed-demo")
    assert initial == count() and all(initial)
    task("build")
    with socket.socket() as other:
        other.bind(("127.0.0.1", 3434))
        other.listen()
        try:
            task("up")
            state = json.loads((target / ".local/run.json").read_text())
            assert state["web"] != "http://127.0.0.1:3434"
            task("restart")
            task("status")
            assert count() == initial
            with urllib.request.urlopen(state["web"] + "/api/v1/health") as result:
                assert json.load(result)["status"] == "ok"
        finally:
            task("down")
        assert other.getsockname()[1] == 3434
        assert not (target / ".local/run.json").exists()
        assert count() == initial
    print(
        "T01 T13 T18 clean setup + seed twice, restart, health and stop passed.",
        initial,
    )


if __name__ == "__main__":
    main()
