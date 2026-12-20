"""Validate environment boundaries before opening the database or starting any worker."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    environment: str
    hosted: bool
    offline: bool
    origin: str
    poll_seconds: int
    firebase_project: str
    app_check: bool

    @classmethod
    def read(cls, env: Mapping[str, str]):
        def flag(name):
            value = env.get(name, "0")
            if value not in ("0", "1"):
                raise RuntimeError(f"Use 0 or 1 for {name}")
            return value == "1"

        environment = env.get("RESQ_ENV", "development")
        if environment not in {"development", "test", "staging", "production"}:
            raise RuntimeError("Unrecognized RESQ_ENV")
        local = environment in {"development", "test"}
        hosted = flag("RESQ_HOSTED")
        offline = flag("RESQ_OFFLINE")
        origin = env.get("RESQ_ORIGIN", "").rstrip("/")
        if origin or not local or hosted:
            validate_url(origin, local=local, origin=True)
        raw_interval = env.get("RESQ_POLL_SECONDS", "600")
        if not re.fullmatch("[0-9]{1,8}", raw_interval):
            raise RuntimeError("Invalid RESQ_POLL_SECONDS")
        seconds = max(300, int(raw_interval))

        project = env.get("RESQ_FIREBASE_PROJECT", "")
        if project and not re.fullmatch("[a-z][a-z0-9-]{4,28}[a-z0-9]", project):
            raise RuntimeError("Invalid RESQ_FIREBASE_PROJECT")
        mode = env.get("RESQ_APP_CHECK", "")
        if mode not in ("", "required") or (mode and not project):
            raise RuntimeError("Check RESQ_APP_CHECK and Firebase project")
        emulators = [
            env.get(k)
            for k in ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST")
        ]
        if (
            project
            and any(emulators)
            and not (
                local
                and project.startswith("demo-")
                and all(emulators)
                and all(
                    re.fullmatch(r"(localhost|127\.0\.0\.1):[1-9][0-9]{0,4}", host)
                    for host in emulators
                )
            )
        ):
            raise RuntimeError("Use paired loopback emulators with a demo project")
        issuer, client, jwks = (
            env.get("RESQ_OIDC_" + field) for field in ("ISSUER", "CLIENT", "JWKS")
        )
        if any((issuer, client, jwks)):
            if not all((issuer, client, jwks)):
                raise RuntimeError("Incomplete OIDC configuration")
            validate_url(issuer)
            validate_url(jwks)
        if hosted and (
            not local
            or project
            or issuer
            or any(
                env.get(k)
                for k in (
                    "RESQ_ROUTINE_TEST_HANDLE",
                    "GOOGLE_APPLICATION_CREDENTIALS",
                    "RESQ_DATABASE_URL",
                    "RESQ_S3_ENDPOINT",
                    "RESQ_S3_ACCESS_KEY",
                    "RESQ_S3_SECRET_KEY",
                    "RESQ_S3_BUCKET",
                )
            )
        ):
            raise RuntimeError("Hosted drills cannot use private service configuration")
        return cls(
            environment, hosted, offline, origin, seconds, project, mode == "required"
        )


def validate_url(value, local=False, origin=False):
    try:
        uri = urlsplit(value)
        if (
            not uri.hostname
            or uri.username is not None
            or uri.query
            or uri.fragment
            or (origin and uri.path)
            or uri.port == 0
            or "\\" in value
            or any(c.isspace() for c in value)
            or not (
                uri.scheme == "https"
                or (
                    local
                    and uri.scheme == "http"
                    and uri.hostname in {"127.0.0.1", "localhost", "::1"}
                )
            )
        ):
            raise ValueError
    except ValueError:
        raise RuntimeError("Invalid service URL or insecure origin") from None
