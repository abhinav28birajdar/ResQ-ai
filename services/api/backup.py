"""Online SQLite snapshots for a single local exercise. Keep the key separately."""

import argparse
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import database

HEADER = b"ResQ-local-db-v1\x00"
CHUNK = 1024 * 1024


def protected(path):
    return open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb")


def cipher(salt, nonce, tag=None):
    material = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=salt, info=HEADER
    ).derive(database.key())
    c = Cipher(algorithms.AES(material), modes.GCM(nonce, tag))
    ctx = c.encryptor() if tag is None else c.decryptor()
    ctx.authenticate_additional_data(HEADER)
    return ctx


def validated(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if (
            db.execute("PRAGMA integrity_check").fetchone() != ("ok",)
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Snapshot integrity check failed")
        return db.execute("SELECT COUNT(*) FROM reports").fetchone()[0]


def create(target: Path):
    src = database.DATA / "resq.db"
    if not database.SQLITE or Path(database.engine.url.database).resolve() != src:
        raise RuntimeError(
            "This backup command supports the default local SQLite file only"
        )
    with tempfile.TemporaryDirectory(dir=database.DATA) as directory:
        path = Path(directory) / "snapshot.db"
        with (
            closing(sqlite3.connect(src.as_uri() + "?mode=ro", uri=True)) as db,
            closing(sqlite3.connect(path)) as out,
        ):
            db.backup(out, pages=128)
        count = validated(path)
        salt, nonce = os.urandom(32), os.urandom(12)
        ctx = cipher(salt, nonce)
        with protected(target) as dest, path.open("rb") as inp:
            dest.write(HEADER + salt + nonce)
            while chunk := inp.read(CHUNK):
                dest.write(ctx.update(chunk))
            dest.write(ctx.finalize())
            dest.write(ctx.tag)
            dest.flush()
            os.fsync(dest.fileno())
    return count


def restore(source: Path, destination: Path):
    dest = destination.resolve()
    if dest.exists():
        raise FileExistsError("Choose an unused restore directory")
    # Verify the authentication tag before opening a restored file as SQLite.
    with (
        source.open("rb") as inp,
        tempfile.TemporaryDirectory(dir=dest.parent) as directory,
    ):
        stage = Path(directory) / "resq.db"
        if inp.read(len(HEADER)) != HEADER:
            raise ValueError("Not a ResQ backup")
        salt, nonce = inp.read(32), inp.read(12)
        start = inp.tell()
        end = inp.seek(-16, os.SEEK_END)
        ctx = cipher(salt, nonce, inp.read(16))
        inp.seek(start)
        with protected(stage) as out:
            while inp.tell() < end:
                chunk = inp.read(min(CHUNK, end - inp.tell()))
                if not chunk:
                    raise ValueError("Truncated snapshot")
                out.write(ctx.update(chunk))
            out.write(ctx.finalize())
        count = validated(stage)
        dest.mkdir(mode=0o700)
        with protected(dest / "secret.key") as keyfile:
            keyfile.write(database.key())
        stage.rename(dest / "resq.db")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="action")
    sub.add_parser("create").add_argument("path", type=Path)
    p = sub.add_parser("restore")
    p.add_argument("path", type=Path)
    p.add_argument("new_directory", type=Path)
    args = parser.parse_args()
    records = (
        create(args.path)
        if args.action == "create"
        else restore(args.path, args.new_directory)
    )
    print(f"{args.action} verified, {records} report rows")
