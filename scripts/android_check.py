"""Native drill on a dedicated Android 35 emulator. No public recipients."""

import os
import re
import secrets
import socket
import subprocess as sp
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree

import httpx
import pyotp

ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8290/api/v1"
APP = "org.resqai.drill"
DEVICE = "emulator-5588"
OUT = ROOT / "artifacts" / "android"
SCHEME = "resqdrill://expo-development-client/?url=http%3A%2F%2F10.0.2.2%3A8093"


def send(client, path, **payload):
    r = client.post(path, json=payload, headers={"Idempotency-Key": uuid4().hex})
    r.raise_for_status()
    return r.json()


@contextmanager
def isolated():
    with tempfile.TemporaryDirectory() as space:
        data = Path(space)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("RESQ_", "FIREBASE_", "GOOGLE_"))
        }
        env.update(RESQ_ENV="development", RESQ_OFFLINE="1", RESQ_DATA=space)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 8290))

        def task(module, *args):
            sp.run([sys.executable, "-m", module, *args], check=True, cwd=ROOT, env=env)

        task("services.api.migrate")
        proc = sp.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "services.api.main:app",
                "--no-access-log",
                "--port",
                "8290",
                "--host",
                "127.0.0.1",
            ],
            env=env,
            cwd=ROOT,
        )
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError("Test API did not start")
                try:
                    if httpx.get(API + "/ready", trust_env=False, timeout=3).is_success:
                        break
                except httpx.TransportError:
                    time.sleep(0.5)
            else:
                raise RuntimeError("Test API not ready")
            users = {}
            for role in ("admin", "operator", "responder", "citizen"):
                with httpx.Client(base_url=API, trust_env=False, timeout=30) as c:
                    values = {
                        "email": role + "@example.org",
                        "password": secrets.token_hex(14),
                    }
                    send(
                        c,
                        "/auth/register",
                        **values,
                        name="Exercise " + role,
                        region="Pune",
                    )
                    code = max(
                        (data / "mail").glob("*verify.txt"),
                        key=lambda p: p.stat().st_mtime_ns,
                    ).read_text()
                    send(c, "/auth/redeem", code=code)
                    user = send(c, "/auth/login", **values)["user"]
                    users[role] = (user["id"], values)
                    if role == "citizen":
                        continue
                    secret = send(c, "/auth/enroll")["secret"]
                    values["otp"] = pyotp.TOTP(secret)
                    send(c, "/auth/confirm", otp=values["otp"].now())
                    if role == "admin":
                        task("services.api.accounts", str(user["id"]))
                        accepted = int(time.time() // 30)
                    else:
                        send(c, "/auth/request", role=role)
            accepted = max(accepted, int(time.time() // 30))
            while int(time.time() // 30) <= accepted or time.time() % 30 > 25:
                time.sleep(1)
            with httpx.Client(base_url=API, trust_env=False, timeout=30) as admin:
                _, credentials = users["admin"]
                send(
                    admin,
                    "/auth/login",
                    **{**credentials, "otp": credentials["otp"].now()},
                )
                for role in ("operator", "responder"):
                    send(
                        admin,
                        "/auth/applications/" + str(users[role][0]),
                        role=role,
                        approve=True,
                    )
            yield users
        finally:
            proc.terminate()
            proc.wait(timeout=20)


def adb(*args):
    r = sp.run(
        ["adb", "-s", DEVICE, *args], capture_output=True, timeout=45, check=False
    )
    if r.returncode:
        raise RuntimeError("Dedicated emulator command failed")
    return r.stdout


def layout():
    raw = adb("exec-out", "uiautomator", "dump", "/dev/tty")
    if b"<hierarchy" not in raw:
        return []
    return list(
        ElementTree.fromstring(
            raw[raw.index(b"<hierarchy") : raw.index(b"</hierarchy>") + 12]
        ).iter("node")
    )


def locate(label, timeout=35, scroll=False):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        for node in layout():
            if node.get("package") != APP:
                continue
            if label not in (node.get("content-desc"), node.get("text")):
                continue
            left, top, right, bottom = map(int, re.findall(r"\d+", node.get("bounds")))
            if bottom - top > 12:
                return str((left + right) // 2), str((top + bottom) // 2)
        if scroll:
            adb("shell", "input", "swipe", "430", "1430", "430", "570", "350")
        time.sleep(0.4)
    raise RuntimeError("Missing drill control: " + label)


def tap(label, scroll=False):
    adb("shell", "input", "tap", *locate(label, scroll=scroll))


def type_value(label, value):
    tap(label, True)
    time.sleep(0.5)
    adb("shell", "input", "text", value)
    time.sleep(0.3)
    if b"mInputShown=true" in adb("shell", "dumpsys", "input_method"):
        adb("shell", "input", "keyevent", "4")


def open_app():
    adb(
        "shell",
        "am",
        "start",
        "-a",
        "android.intent.action.VIEW",
        "-d",
        SCHEME,
        "-p",
        APP,
    )
    locate("Account", 120)


def login(values):
    tap("Account")
    type_value("Email", values["email"])
    type_value("Password", values["password"])
    if "otp" in values:
        while time.time() % 30 > 17:
            time.sleep(1)
        type_value("Authenticator code", values["otp"].now())
    tap("Continue", True)


def snap(name):
    if not any(node.get("package") == APP for node in layout()):
        raise RuntimeError("ResQ window missing")
    (OUT / (name + ".png")).write_bytes(adb("exec-out", "screencap", "-p"))


def receipt(desk, expected):
    for _ in range(55):
        items = desk.get("/reports").raise_for_status().json()
        if len(items) == 1 and (not expected or items[0]["status"] == expected):
            return items[0]
        time.sleep(1)
    raise RuntimeError("Server report state not observed")


def assign(desk, uid):
    report = receipt(desk, None)
    for verb, extra in (
        ("acknowledge", {"priority": "high"}),
        ("assign", {"responder_id": uid}),
    ):
        report = send(
            desk,
            f"/reports/{report['id']}/actions",
            version=report["version"],
            action=verb,
            note="Local exercise",
            **extra,
        )
    assert report["status"] == "assigned"


def main():
    api_only = "--api-only" in sys.argv
    if not api_only:
        if adb("emu", "avd", "name").splitlines()[0] != b"ResQ_API35":
            raise RuntimeError("Use the dedicated ResQ_API35 emulator")
        OUT.mkdir(exist_ok=True, parents=True)
    with (
        isolated() as users,
        httpx.Client(
            base_url=API,
            trust_env=False,
            headers={"x-resq-region": "Pune"},
            timeout=20,
        ) as desk,
    ):
        _, operator = users["operator"]
        send(desk, "/auth/login", **{**operator, "otp": operator["otp"].now()})
        uid, staff = users["responder"]
        if api_only:
            with httpx.Client(base_url=API, trust_env=False) as c:
                send(c, "/auth/login", **users["citizen"][1])
                send(
                    c,
                    "/reports",
                    description="Android drill",
                    hazard="flood",
                    client_id=uuid4().hex,
                )
            assign(desk, uid)
            print(
                "PASS isolated API fixture and assignment only. No mobile runtime tested."
            )
            return
        open_app()
        login(users["citizen"][1])
        tap("SOS · Report")
        type_value("What happened?", "Exercise")
        tap("Confirm drill · flood", True)
        assign(desk, uid)
        print("Citizen submission received and assigned", flush=True)
        snap("resident")
        tap("Account")
        tap("Sign out")
        tap("Sign out")
        locate("Email")
        login(staff)
        tap("Reports")
        locate("#1 · assigned")
        type_value("Note", "Accepted")
        tap("Accept", True)
        receipt(desk, "accepted")
        snap("responder")
        print(
            "PASS installed Android citizen and responder roles with one persisted report"
        )


if __name__ == "__main__":
    main()
