"""Private encrypted media. Keep the sole wrapped object key with the report."""

import os
import re
import secrets
from contextlib import closing
from functools import lru_cache
from urllib.parse import urlsplit

from botocore.exceptions import BotoCoreError, ClientError
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Column, String, delete, select
from sqlalchemy.orm import DeclarativeBase

from .database import LOCAL, key
from .schema_v1 import Media

STORAGE_ERRORS = (
    BotoCoreError,
    ClientError,
    OSError,
    InvalidToken,
    RuntimeError,
    ValueError,
)
PREFIX = b"resq-object-v1:"
MAX_CIPHERTEXT = 8 * 1024 * 1024


class Base(DeclarativeBase):
    pass


class Purge(Base):
    __tablename__ = "media_purge"
    locator = Column(String(64), primary_key=True)


def configuration():
    endpoint = os.getenv("RESQ_S3_ENDPOINT", "")
    bucket = os.getenv("RESQ_S3_BUCKET", "")
    if not endpoint and not bucket and LOCAL:
        return None
    uri = urlsplit(endpoint)
    local = LOCAL and uri.hostname in {"localhost", "127.0.0.1", "::1"}
    if (
        os.getenv("RESQ_HOSTED") == "1"
        or not uri.hostname
        or uri.username is not None
        or uri.query
        or uri.fragment
        or uri.path not in {"", "/"}
        or not (uri.scheme == "https" or (local and uri.scheme == "http"))
        or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", bucket)
        or not all(os.getenv(k) for k in ("RESQ_S3_ACCESS_KEY", "RESQ_S3_SECRET_KEY"))
    ):
        raise RuntimeError("Invalid private object store configuration")
    return endpoint, bucket


@lru_cache(maxsize=1)
def client(endpoint):
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=os.getenv("RESQ_S3_REGION", "us-east-1"),
        aws_access_key_id=os.environ["RESQ_S3_ACCESS_KEY"],
        aws_secret_access_key=os.environ["RESQ_S3_SECRET_KEY"],
        config=Config(
            signature_version="s3v4",
            retries={"total_max_attempts": 2},
            connect_timeout=2,
            read_timeout=5,
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
        ),
    )


def target(locator):
    settings = configuration()
    if not settings or not re.fullmatch("[0-9a-f]{64}", locator):
        raise RuntimeError("Private object unavailable")
    endpoint, bucket = settings
    return client(endpoint), {"Bucket": bucket, "Key": "evidence/" + locator}


def seal(data):
    wrapper = Fernet(key())
    if not configuration():
        return wrapper.encrypt(data)
    locator = secrets.token_hex(32)
    secret = Fernet.generate_key()
    s3, args = target(locator)
    s3.put_object(
        **args,
        Body=Fernet(secret).encrypt(data),
        ContentType="application/octet-stream",
    )
    return PREFIX + wrapper.encrypt(locator.encode() + secret)


def pointer(record):
    packed = Fernet(key()).decrypt(record[len(PREFIX) :])
    return packed[:64].decode("ascii"), packed[64:]


def read(record):
    if not record.startswith(PREFIX):
        return Fernet(key()).decrypt(record)
    locator, secret = pointer(record)
    s3, args = target(locator)
    with closing(s3.get_object(**args)["Body"]) as body:
        ciphertext = body.read(MAX_CIPHERTEXT + 1)
    if len(ciphertext) > MAX_CIPHERTEXT:
        raise ValueError("Invalid private object size")
    return Fernet(secret).decrypt(ciphertext)


def discard(db, evidence_ids):
    # Destroy access atomically with erasure. A worker retries physical deletion.
    match = Media.evidence_id.in_(evidence_ids)
    for record in db.scalars(
        select(Media.content).where(match).execution_options(yield_per=8)
    ):
        if record.startswith(PREFIX):
            db.add(Purge(locator=pointer(record)[0]))
    db.execute(delete(Media).where(match))


def drain(db):
    query = select(Purge).limit(5).with_for_update(skip_locked=True)
    for item in db.scalars(query):
        s3, args = target(item.locator)
        s3.delete_object(**args)
        db.delete(item)
