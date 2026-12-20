"""T29. Local-only queue exercise with a worker process replacement."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from statistics import quantiles

from sqlalchemy import select

from services.api import database
from services.api.database import now, transaction
from services.api.delivery import ingest
from services.api.schema_v1 import User
from services.api.schema_v3 import Bulletin, Delivery, Installation, Subscription


def test_T29_restart(api):
    total = 100
    with transaction(write=True) as db:
        for index in range(total):
            region = ("Pune", "Mumbai")[index % 2]
            user = User(
                region=region,
                role="citizen",
                approved=True,
                demo=True,
                name="exercise",
                address_key=f"load-{index}",
            )
            db.add(user)
            db.flush()
            db.add_all(
                [
                    Installation(uid=user.id, handle=str(index)),
                    Subscription(uid=user.id, tag="home", region=region),
                ]
            )
    start = time.perf_counter()
    with transaction(write=True) as db:
        for region in ("Pune", "Mumbai"):
            ingest(
                db,
                Bulletin(
                    region=region,
                    event=region,
                    revision=1,
                    message="DRILL · अभ्यास · सराव",
                    issued=now(),
                    expires=now(minutes=15),
                ),
                now(),
            )
    env = dict(os.environ, RESQ_DATA=str(database.DATA), RESQ_ENV="test")
    env.pop("RESQ_DATABASE_URL", None)
    sample = []
    worker = """from services.api.delivery import process
from services.api.database import transaction,now
import time,json,sys,ctypes
from ctypes import wintypes
samples=[]
for _ in range(int(sys.argv[1])):
    with transaction(write=True,system=True) as db:
        count=process(db,now(),10)
    samples.extend([time.perf_counter()]*count)
peak=None
if sys.platform=='win32':
    mem=(ctypes.c_size_t*10)()
    if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(mem),ctypes.sizeof(mem)):peak=mem[1]
else:
    import resource
    peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
print(json.dumps([samples,peak,time.process_time()]))"""
    memory = []
    cpu = []
    for batches in (3, 7):
        out = subprocess.check_output(
            [sys.executable, "-c", worker, str(batches)], env=env
        )
        times, peak, seconds = json.loads(out)
        sample.extend([round(1000 * (t - start), 2) for t in times])
        memory.append(peak)
        cpu.append(seconds)
        if batches == 3:
            assert len(sample) == 30
    elapsed = time.perf_counter() - start
    with transaction() as db:
        rows = db.execute(
            select(Delivery.uid, User.region, Bulletin.region, Delivery.state)
            .select_from(Delivery)
            .join(User, Delivery.uid == User.id)
            .join(Bulletin, Delivery.bulletin == Bulletin.id)
        ).all()
    assert len(rows) == len({r.uid for r in rows}) == len(sample) == total
    assert all(a == b and state == "available" for _, a, b, state in rows)
    percentiles = quantiles(sample, n=100, method="inclusive")
    result = {
        "recipients": total,
        "transport": "SQLite in-app exercise",
        "seconds": elapsed,
        "per_second": total / elapsed,
        "p50_ms": percentiles[49],
        "p95_ms": percentiles[94],
        "p99_ms": percentiles[98],
        "worker_cpu_seconds": sum(cpu),
        "worker_peak_bytes": max(memory) if all(memory) else None,
        "duplicates": 0,
        "misroutes": 0,
        "backlog_at_restart": 70,
        "final_backlog": 0,
    }
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/burst.json").write_text(json.dumps(result, indent=2))
