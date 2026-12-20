"""Measure public responses on this project's running loopback preview."""

import json
import math
import os
import re
import statistics
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
state = Path(os.environ.get("RESQ_DATA", ".local")) / "run.json"


def main():
    base = json.loads(state.read_text())["web"]
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", base):
        raise ValueError("Start the loopback preview first.")
    out = {
        "timestamp": datetime.now(UTC).isoformat(),
        "web": base,
        "warm_requests_per_path": 10,
        "responses": {},
    }
    for path in [
        "/",
        "/api/v1/ready",
        "/api/v1/guidance?language=hi&q=flood",
        "/api/v1/facilities?region=Pune",
        "/api/v1/live?region=Pune",
        "/api/v1/live?region=Mumbai",
        "/research-data/latest.json",
    ]:
        elapsed = []
        for _ in range(11):
            start = time.perf_counter()
            with urllib.request.urlopen(base + path, timeout=42) as response:
                body = response.read()
                assert response.status == 200
            elapsed.append(round((time.perf_counter() - start) * 1000, 2))
        first, *warm = elapsed
        row = {
            "first_ms": first,
            "p50_ms": round(statistics.median(warm), 2),
            "p95_ms": sorted(warm)[math.ceil(0.95 * len(warm)) - 1],
            "bytes": len(body),
        }
        if path.startswith("/api/v1/live"):
            live = json.loads(body)
            row.update(
                events=len(live["events"]),
                weather=(live.get("weather") or {}).get("time"),
                providers={s["name"]: s["status"] for s in live["sources"]},
            )
        if path.endswith("/ready"):
            assert json.loads(body)["status"] == "ok"
        if path == "/":
            assert b"ResQ AI" in body
        out["responses"][path] = row
        print(path, row, flush=True)
    (ROOT / "artifacts/performance.json").write_text(
        json.dumps(out, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    main()
