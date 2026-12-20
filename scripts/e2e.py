"""Build-dependent tests against a clean exercise database, never the preview."""

import json
import os
import subprocess as sp
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.chdir(root)
(root / ".local").mkdir(exist_ok=True)
if not (root / "apps/web/.next/BUILD_ID").exists():
    sp.run([sys.executable, "scripts/resq.py", "build"], check=True)
with tempfile.TemporaryDirectory(dir=root / ".local", prefix="browser-") as test:
    env = os.environ.copy()
    env.pop("RESQ_DATABASE_URL", None)
    env.update(
        RESQ_ENV="test", RESQ_DATA=test, RESQ_WEB_PORT="3436", RESQ_API_PORT="8286"
    )

    def run(*args):
        sp.run(args, check=True, env=env)

    try:
        run(sys.executable, "scripts/resq.py", "seed-demo")
        run(sys.executable, "scripts/resq.py", "up")
        env["RESQ_TEST_WEB"] = json.loads((Path(test) / "run.json").read_text())["web"]
        sp.run(
            ["node", "node_modules/@playwright/test/cli.js", "test", *sys.argv[1:]],
            cwd=root / "apps/web",
            env=env,
            check=True,
        )
    finally:
        run(sys.executable, "scripts/resq.py", "down")
