"""ResQ local web service. Workspace selectors rely on a trusted loopback host."""

import asyncio
import json
import logging
import os
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from services.intelligence import router as intelligence

from . import (
    accounts,
    community,
    delivery,
    federation,
    hub,
    neighbors,
    objects,
    preview,
    relief,
    reports,
    routine,
)
from .common import DB, resolve
from .database import LOCAL, ORIGIN, key, transaction
from .schema_v1 import Job, Notification, Source

logger = logging.getLogger("uvicorn.error")
VERSION = "/api/v1"
MAX_REQUEST = 6 * 1024 * 1024
if not LOCAL and preview.ENABLED:
    raise RuntimeError("Use a separate disposable preview environment")


@asynccontextmanager
async def lifespan(app):
    key()
    objects.configuration()
    if preview.ENABLED:
        import threading

        stop = threading.Event()
        thread = threading.Thread(target=preview.work, args=(stop,), daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join(timeout=4)
    elif os.getenv("RESQ_ENV") == "test" or os.getenv("RESQ_OFFLINE") == "1":
        yield
    else:
        poll = asyncio.create_task(routine.collect())
        try:
            yield
        finally:
            poll.cancel()
            await asyncio.gather(poll, return_exceptions=True)


app = FastAPI(title="ResQ local exercise", version="1.0", lifespan=lifespan)
buckets = defaultdict(deque)


def allowed(origin):
    if not origin:
        return True
    if ORIGIN:
        return origin == ORIGIN
    parsed = urlsplit(origin)
    return parsed.scheme in {"http", "https"} and parsed.hostname in {
        "127.0.0.1",
        "localhost",
    }


@app.middleware("http")
async def boundaries(request: Request, call_next):
    request_id = uuid.uuid4().hex
    start = time.monotonic()
    method = request.method
    mutating = method not in ("GET", "HEAD")
    try:
        origin_ok = allowed(request.headers.get("origin"))
        length = int(request.headers.get("content-length", 0))
    except ValueError:
        origin_ok = False
        length = 0
    if not origin_ok or request.headers.get("sec-fetch-site") == "cross-site":
        response = JSONResponse({"detail": "Invalid request origin"}, 403)
    elif length < 0 or length > MAX_REQUEST:
        response = JSONResponse({"detail": "Request exceeds limit"}, 413)
    elif mutating and "content-length" not in request.headers:
        # Next proxies requests as streams. Bound chunked payloads before parsing multipart.
        chunks = bytearray()
        async for chunk in request.stream():
            if len(chunks) + len(chunk) > MAX_REQUEST:
                return JSONResponse(
                    {"detail": "Request exceeds limit"},
                    413,
                    headers={"X-Request-ID": request_id},
                )
            chunks.extend(chunk)
        request._body = bytes(chunks)
        response = await dispatch(request, call_next, start, mutating)
    else:
        response = await dispatch(request, call_next, start, mutating)
    response.headers.update(
        {
            "X-Request-ID": request_id,
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        }
    )
    route = request.scope.get("route")
    logger.info(
        json.dumps(
            {
                "request_id": request_id,
                "method": method,
                "route": getattr(route, "path", "unknown"),
                "status": response.status_code,
                "duration_ms": round((time.monotonic() - start) * 1000, 1),
            }
        )
    )
    return response


async def dispatch(request, call_next, start, mutating):
    if (
        preview.ENABLED
        and mutating
        and request.url.path
        not in {
            VERSION + "/demo/report",
            VERSION + "/demo/message",
            VERSION + "/notifications/read",
            VERSION + "/demo/reset",
            VERSION + "/water/calculate",
        }
    ):
        return JSONResponse(
            {"detail": "Public demo accepts only synthetic exercises"}, 403
        )
    if os.getenv("RESQ_ENV") != "test":
        recent = buckets[mutating]
        while recent and recent[0] < start - 60:
            recent.popleft()
        if len(recent) >= (180 if mutating else 1800):
            return JSONResponse(
                {"detail": "Local service busy. Try again shortly."},
                429,
                headers={"Retry-After": "15"},
            )
        recent.append(start)
    try:
        return await call_next(request)
    except Exception as exc:  # noqa: BLE001 - keep unknown exceptions out of logs and responses
        logger.error("Unhandled service error (%s)", type(exc).__name__)
        return JSONResponse({"detail": "Service error. Check local service logs."}, 500)


app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost", "testserver", "api"]
    + (["10.0.2.2"] if LOCAL and not preview.ENABLED else []),
)


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    field = str(exc.errors()[0]["loc"][-1])[:60]
    return JSONResponse({"detail": f"Invalid or missing value for {field}"}, 422)


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse(
        {"detail": "Conflicting record. Refresh and check current data."}, 409
    )


@app.exception_handler(OperationalError)
async def busy(request, exc):
    return JSONResponse(
        {"detail": "Database unavailable. Retry the same request."},
        503,
        headers={"Retry-After": "3"},
    )


@app.get(VERSION + "/health")
def health():
    return {"status": "ok"}


@app.get(VERSION + "/deployment")
def deployment(db: DB):
    from .database import DATA

    path = DATA / "worker.heartbeat"
    return {
        "demo": preview.ENABLED,
        "sample_jobs_completed": db.scalar(
            select(func.count(Job.id)).where(Job.status == "completed")
        )
        if preview.ENABLED
        else None,
        "revision": os.getenv("RENDER_GIT_COMMIT"),
        "migration": db.scalar(text("SELECT version_num FROM alembic_version")),
        "worker": path.exists() and time.time() - path.stat().st_mtime < 90,
        "external_emergency_delivery": "unavailable",
    }


@app.get(VERSION + "/ready")
def ready(db: DB):
    db.execute(text("SELECT 1 FROM alembic_version"))
    if not db.scalar(select(Source.id).limit(1)):
        raise HTTPException(503, "Database has not been initialized")
    return {"status": "ok"}


def latest_notification(region, workspace, socket):
    with transaction() as db:
        actor = accounts.authenticate(db, socket)
        if not actor and os.getenv("RESQ_ENV") == "test":
            actor = resolve(db, region, workspace)
        if not actor or preview.ENABLED:
            raise HTTPException(403, "Sign in")
        return (
            db.scalar(
                select(func.max(Notification.id)).where(Notification.uid == actor.id)
            )
            or 0
        )


@app.websocket(VERSION + "/events")
async def events(socket: WebSocket, workspace: str = "citizen", region: str = "Pune"):
    if not allowed(socket.headers.get("origin")):
        await socket.close(code=1008)
        return
    await socket.accept()
    previous = None
    try:
        while True:
            latest = await run_in_threadpool(
                latest_notification, region, workspace, socket
            )
            if latest != previous:
                await socket.send_json({"type": "refresh", "cursor": latest})
                previous = latest
            try:
                await asyncio.wait_for(socket.receive_text(), timeout=2)
                await asyncio.sleep(1)
            except TimeoutError:
                continue
    except WebSocketDisconnect:
        pass
    except HTTPException:
        await socket.close(code=1008)


if preview.ENABLED:
    from fastapi import Response

    from .common import Actor

    @app.post(VERSION + "/demo/report")
    def exercise(db: DB, actor: Actor):
        # Ignore free text and identifier headers. Use only server-owned exercise content.
        db.info["key"] = "sample-" + actor.region
        result = reports.submit(
            reports.ReportInput(
                client_id="exercise-" + actor.region,
                hazard="flood",
                description="Synthetic drill · water in the training hall",
                location="Exercise sector",
                people=2,
            ),
            db,
            actor,
        )
        row = reports.get_report(db, actor, result["id"])
        if row.status == "received":
            staff = resolve(db, actor.region, "operator", True)
            reports.change(
                db,
                staff,
                row,
                reports.Decision(
                    action="acknowledge",
                    priority="medium",
                    version=row.version,
                    note="Scripted exercise acknowledgment. No live operator or dispatch.",
                ),
            )
        return {"id": row.id, "status": row.status}

    from typing import Literal

    from .common import Form, Language

    class ExerciseMessage(Form):
        language: Language
        confirmed: Literal[True]

    samples = {
        "en": (
            "Drill · Is the training hall open?",
            "Simulated district reply · The exercise hall is closed. This is a fictional location.",
        ),
        "hi": (
            "अभ्यास · क्या प्रशिक्षण कक्ष खुला है?",
            "जिले का काल्पनिक उत्तर · अभ्यास कक्ष बंद है। यह काल्पनिक स्थान है।",
        ),
        "mr": (
            "सराव · प्रशिक्षण कक्ष उघडा आहे का?",
            "जिल्ह्याचे काल्पनिक उत्तर · सराव कक्ष बंद आहे. हे काल्पनिक ठिकाण आहे.",
        ),
    }

    @app.get(VERSION + "/demo/message")
    def message_preview(language: Language):
        return {"text": samples[language][0]}

    @app.post(VERSION + "/demo/message")
    def exercise_message(body: ExerciseMessage, db: DB, actor: Actor):
        # Both posts are server-defined. No visitor gains access to a staff workspace.
        prompt, sample_reply = samples[body.language]
        db.info["key"] = f"demo-thread-{actor.region}-{body.language}"
        result = hub.create(
            hub.Problem(
                text=prompt,
                language=body.language,
                confirmed=True,
                region=actor.region,
                category="facility",
            ),
            db,
            actor,
        )
        staff = resolve(db, actor.region, "operator", True)
        db.info["key"] = f"demo-response-{result['id']}"
        hub.reply(
            result["id"],
            hub.Reply(text=sample_reply, language=body.language, confirmed=True),
            db,
            staff,
        )
        return {"id": result["id"], "simulated": True}

    @app.post(VERSION + "/demo/reset")
    def reset(request: Request, response: Response):
        preview.reset(request.cookies.get("__Host-resq-drill"))
        response.delete_cookie("__Host-resq-drill", secure=True, httponly=True)
        return {"reset": True}


app.include_router(routine.router, prefix=VERSION)
app.include_router(federation.router, prefix=VERSION)
app.include_router(hub.router, prefix=VERSION)
if not preview.ENABLED:
    app.include_router(neighbors.router, prefix=VERSION)
app.include_router(delivery.router, prefix=VERSION)
app.include_router(accounts.router, prefix=VERSION)
app.include_router(reports.router, prefix=VERSION)
app.include_router(community.router, prefix=VERSION)
app.include_router(relief.router, prefix=VERSION)
app.include_router(intelligence.router, prefix=VERSION)
