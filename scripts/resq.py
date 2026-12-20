"""Local task runner. Stop only child handles owned by this project's supervisor."""

import hashlib
import json
import os
import platform
import secrets
import shutil
import socket
import subprocess as sp
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
WEB = ROOT / "apps/web"
WIN = os.name == "nt"
EXE = "Scripts/python.exe" if WIN else "bin/python"
PY = ROOT / ".venv" / EXE
ML = ROOT / ".mlvenv" / EXE
VOICE = ROOT / ".local/voice-env" / EXE
NPM = "npm.cmd" if WIN else "npm"
NODE = shutil.which("node") or "node"
NEXT = WEB / "node_modules/next/dist/bin/next"
ART = ROOT / "artifacts"
ART.mkdir(exist_ok=True)
DATA = Path(os.getenv("RESQ_DATA", ".local")).resolve()
DATA.mkdir(exist_ok=True, parents=True)
STATE = DATA / "run.json"
os.environ.update(NEXT_TELEMETRY_DISABLED="1", RESQ_DATA=str(DATA), PYTHONUTF8="1")
LOOP = "127.0.0.1"


def run(*args, cwd=ROOT):
    print(">", " ".join(str(a) for a in args), flush=True)
    sp.run(list(map(str, args)), cwd=cwd, check=True)


def install(exe, requirements):
    if not exe.exists():
        run(sys.executable, "-m", "venv", exe.parents[1])
    source = Path(requirements)
    marker = exe.parents[1] / ".resq-lock"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if not marker.exists() or marker.read_text() != digest:
        run(exe, "-m", "pip", "install", "--disable-pip-version-check", "-r", source)
        run(exe, "-m", "pip", "check")
        marker.write_text(digest)


def setup():
    install(PY, "requirements.txt")
    digest = hashlib.sha256((WEB / "package-lock.json").read_bytes()).hexdigest()
    marker = WEB / "node_modules/.resq-lock"
    if not NEXT.exists() or not marker.exists() or marker.read_text() != digest:
        if alive():
            raise SystemExit("Stop the preview with down before changing packages.")
        run(NPM, "ci", "--no-audit", "--no-fund", "--prefer-offline", cwd=WEB)
        marker.write_text(digest)
    run(PY, "-m", "services.api.migrate")


def port(default):
    for number in range(default, default + 100):
        with socket.socket() as s:
            try:
                s.bind((LOOP, number))
                return number
            except OSError:
                continue
    raise RuntimeError("No available loopback port")


def health(url, timeout=2):
    try:
        with urllib.request.urlopen(url + "/api/v1/ready", timeout=timeout) as res:
            return json.load(res)["status"] == "ok"
    except (OSError, ValueError, KeyError):
        return False


def state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def alive():
    return bool(state()) and time.time() - STATE.stat().st_mtime < 10


def status():
    st = state()
    if not alive() or not st.get("ready"):
        print("Starting" if alive() else "Stopped")
        return False
    for label in ("web", "api"):
        if not health(st[label], 6):
            print("Health check failed for", label)
            return False
    print("Healthy web", st["web"], "| API", st["api"] + "/docs", "| worker running")
    print("Open More > Account for local sign-in. Local verification codes stay in the data directory under mail. Stop with python scripts/resq.py down")
    return True


def wait_for(url, process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("Service exited while starting")
        if health(url):
            return
        time.sleep(0.4)
    raise RuntimeError("Timeout for " + url)


def supervise(token):
    children = []
    worker = None
    logs = []

    def spawn(label, args, cwd=ROOT):
        log = (DATA / (label + ".log")).open("w", encoding="utf-8")
        logs.append(log)
        proc = sp.Popen(
            [str(a) for a in args],
            cwd=cwd,
            env={**os.environ, "RESQ_WORKER_STOP": str(trigger)}
            if label == "worker"
            else None,
            stdout=log,
            stderr=sp.STDOUT,
            stdin=sp.DEVNULL,
        )
        children.append(proc)
        return proc

    webport = port(int(os.getenv("RESQ_WEB_PORT", "3000")))
    apiport = port(int(os.getenv("RESQ_API_PORT", "8181")))
    api = f"http://{LOOP}:{apiport}"
    web = f"http://{LOOP}:{webport}"
    os.environ.update(
        RESQ_API=api, RESQ_ORIGIN=web, RESQ_RESEARCH=str(ROOT / "artifacts/research")
    )
    info = {"token": token, "web": web, "api": api, "ready": False}
    trigger = DATA / ("stop-" + token)
    try:
        STATE.write_text(json.dumps(info))
        service = spawn(
            "api",
            [
                PY,
                "-m",
                "uvicorn",
                "services.api.main:app",
                "--host",
                LOOP,
                "--port",
                apiport,
                "--no-access-log",
            ],
        )
        wait_for(api, service)
        worker = spawn("worker", [PY, "-m", "services.worker"])
        front = spawn("web", [NODE, NEXT, "start", "-H", LOOP, "-p", webport], WEB)
        wait_for(web, front)
        with urllib.request.urlopen(web, timeout=12) as r:
            if b"ResQ AI" not in r.read():
                raise RuntimeError("Wrong homepage")
        info["ready"] = True
        STATE.write_text(json.dumps(info))
        while not trigger.exists():
            if any(child.poll() is not None for child in children):
                raise RuntimeError("Child service exited. Inspect .local logs.")
            STATE.touch()
            time.sleep(0.7)
    finally:
        trigger.touch()
        for child in reversed(children):
            if child is worker:
                # Let a bounded inference finish and release its inherited Windows log handle.
                deadline = time.monotonic() + 165
                while child.poll() is None and time.monotonic() < deadline:
                    if state().get("token") == token:
                        STATE.touch()
                    time.sleep(0.25)
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(8)
                except sp.TimeoutExpired:
                    child.kill()
                    child.wait()
        for log in logs:
            log.close()
        if state().get("token") == token:
            STATE.unlink(missing_ok=True)
        trigger.unlink(missing_ok=True)


def up():
    if alive():
        if not status():
            raise SystemExit("Preview is starting or unhealthy. Inspect the logs.")
        return
    if not (WEB / ".next/BUILD_ID").exists():
        build()
    run(PY, "-m", "services.api.migrate")
    token = secrets.token_hex(16)
    options = (
        {"creationflags": sp.CREATE_NEW_PROCESS_GROUP | sp.CREATE_NO_WINDOW}
        if WIN
        else {"start_new_session": True}
    )
    with (DATA / "supervisor.log").open("w") as log:
        proc = sp.Popen(
            [sys.executable, str(Path(__file__).resolve()), "_serve", token],
            stdin=sp.DEVNULL,
            stdout=log,
            stderr=sp.STDOUT,
            **options,
        )
    for _ in range(180):
        if proc.poll() is not None:
            break
        if state().get("ready") and state().get("token") == token and status():
            return
        time.sleep(0.5)
    raise SystemExit(
        f"Startup failed. Check {DATA} supervisor.log, api.log, web.log and worker.log"
    )


def down():
    st = state()
    if not alive():
        print("Stopped")
        return
    token = st["token"]
    if len(token) != 32 or not all(c in "0123456789abcdef" for c in token):
        raise SystemExit("Invalid local control file")
    (DATA / ("stop-" + token)).touch()
    for _ in range(390):
        if state().get("token") != token:
            print("Stopped project services. Data retained.")
            return
        time.sleep(0.5)
    raise SystemExit("Shutdown not confirmed. Check supervisor.log")


def build():
    if alive():
        raise SystemExit("Use down before rebuilding the active preview.")
    run(NPM, "run", "build", cwd=WEB)
    output = ART / "resq-web.zip"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in [
            "package.json",
            "package-lock.json",
            "next.config.mjs",
            "public/sw.js",
            "public/valley.webp",
            "public/mark.svg",
            "public/licenses/inter.txt",
            "public/licenses/instrument-serif.txt",
        ]:
            archive.write(WEB / name, name)
        for path in (WEB / ".next").rglob("*"):
            if path.is_file() and not set(path.relative_to(WEB).parts) & {
                "cache",
                "dev",
                "diagnostics",
                "trace",
                "trace-build",
                "types",
            }:
                archive.write(path, path.relative_to(WEB))
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    (ART / "SHA256SUMS").write_text(digest + "  resq-web.zip\n")
    print(output, digest)


def check():
    run(PY, "-m", "pytest", "tests", "-q")
    for name in ("typecheck", "lint"):
        run(NPM, "run", name, cwd=WEB)


def main(task):
    if task == "_serve":
        return supervise(sys.argv[2])
    if task == "doctor":
        print(
            platform.platform(),
            sys.version,
            "Free GiB",
            shutil.disk_usage(ROOT).free // 2**30,
        )
        for command in ["node", NPM, "git", "docker", "psql"]:
            print(command, shutil.which(command) or "Unavailable")
    elif task == "setup":
        setup()
    elif task == "start":
        if not alive():
            setup()
            build()
        up()
    elif task == "up":
        up()
    elif task == "down":
        down()
    elif task == "restart":
        down()
        up()
    elif task == "status":
        sys.exit(0 if status() else 1)
    elif task in ["migrate", "seed-demo"]:
        run(PY, "-m", "services.api.migrate")
        if task == "seed-demo":
            run(PY, "-m", "services.api.seed")
    elif task == "build":
        build()
    elif task in ["test", "verify", "e2e"]:
        if task != "e2e":
            check()
        if task != "test":
            run(NPM, "test", cwd=WEB)
    elif task in ("outlook", "impacts"):
        install(ML, "ml/requirements.txt")
        run(ML, "-m", "ml.outlook.run" if task == "outlook" else "ml.impacts")
    elif task in ("damage", "import-pair"):
        exe = ROOT / ".local/damage-env" / EXE
        install(exe, "ml/damage/requirements.txt")
        entry = "ml.damage.local_pair" if task == "import-pair" else "ml.damage.run"
        run(exe, "-m", entry, *sys.argv[2:])
    elif task == "package":
        run(sys.executable, "scripts/package_source.py")
    elif task == "measure":
        run(sys.executable, "scripts/measure.py")
    elif task == "audit":
        run(sys.executable, "scripts/audit.py")
    elif task == "voice":
        install(VOICE, "services/intelligence/requirements-voice.txt")
        run(PY, "-m", "services.intelligence.voice_model")
    elif task in [
        "data-small",
        "data-full",
        "train-smoke",
        "train",
        "evaluate",
        "validate",
        "assets",
    ]:
        install(ML, "ml/requirements.txt")
        run(ML, "-m", "ml.run", task, *sys.argv[2:])
    elif task in {"mobile", "test-mobile"}:
        mobile = ROOT / "apps/mobile"
        marker = mobile / "node_modules/.resq-lock"
        digest = hashlib.sha256((mobile / "package-lock.json").read_bytes()).hexdigest()
        if not (mobile / "node_modules/expo").exists() or not marker.exists() or marker.read_text() != digest:
            run(NPM, "ci", "--no-audit", "--no-fund", "--prefer-offline", cwd=mobile)
            marker.write_text(digest)
        if task == "test-mobile":
            run(NPM, "run", "typecheck", cwd=mobile)
            run(NPM, "test", cwd=mobile)
        else:
            run(NPM, "run", "start", "--", "--localhost", cwd=mobile)
    else:
        raise SystemExit(
            "Tasks: doctor setup start up down restart status migrate seed-demo build test e2e verify measure audit package voice damage import-pair outlook impacts data-small data-full train-smoke train evaluate validate assets mobile test-mobile"
        )


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "start")
