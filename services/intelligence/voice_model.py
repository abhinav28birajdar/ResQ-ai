"""Explicit, bounded download for the optional local speech model. No user input."""

import hashlib
import os
import shutil
import time
import urllib.request
from pathlib import Path

REVISION = "d90ca5fe260221311c53c58e660288d3deb8d356"
BASE = f"https://huggingface.co/Systran/faster-whisper-tiny/resolve/{REVISION}/"
MODEL_DIR = Path(os.getenv("RESQ_VOICE_DIR", ".local/voice"))
# Git blob IDs for small files and SHA-256 from the model's LFS manifest.
FILES = {
    "config.json": (2249, "3baa18e2b321a2f489614607852a729fcd516480"),
    "vocabulary.txt": (459861, "c9074644d9d1205686f16d411564729461324b75"),
    "tokenizer.json": (2203239, "7818adb6de9fa3064d3ff81226fdd675be1f6344"),
    "model.bin": (
        75538270,
        "dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1",
    ),
}


def verified(path: Path, name: str) -> bool:
    length, identifier = FILES[name]
    if not path.is_file() or path.stat().st_size != length:
        return False
    with path.open("rb") as f:
        if len(identifier) == 64:
            return hashlib.file_digest(f, "sha256").hexdigest() == identifier
        # Compare the published Git object identifier. HTTPS authenticates the download.
        h = hashlib.sha1(f"blob {length}\0".encode(), usedforsecurity=False)
        h.update(f.read())
        return h.hexdigest() == identifier


def obtain(name: str) -> None:
    size, _ = FILES[name]
    path = MODEL_DIR / name
    if verified(path, name):
        return
    part = path.with_suffix(".partial")
    for n in range(3):
        offset = part.stat().st_size if part.exists() else 0
        if offset >= size:
            if verified(part, name):
                part.replace(path)
                return
            offset = 0
        req = urllib.request.Request(BASE + name)
        if offset:
            req.add_header("Range", f"bytes={offset}-")
        try:
            with urllib.request.urlopen(req, timeout=40) as stream:
                resume = offset and stream.status == 206
                count = offset if resume else 0
                with part.open("ab" if resume else "wb") as out:
                    while chunk := stream.read(256 * 1024):
                        count += len(chunk)
                        if count > size:
                            raise ValueError("Unexpected file size")
                        out.write(chunk)
            if verified(part, name):
                part.replace(path)
                return
        except OSError as exc:
            print(f"{name}: {type(exc).__name__} while downloading", flush=True)
        time.sleep(n + 1)
    raise RuntimeError(f"Could not verify {name}. Check connectivity and retry.")


def install() -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(MODEL_DIR).free < 200 * 1024 * 1024:
        raise RuntimeError("Need 200 MB free disk space.")
    for name in FILES:
        obtain(name)
        print(f"{name} verified", flush=True)


if __name__ == "__main__":
    install()
