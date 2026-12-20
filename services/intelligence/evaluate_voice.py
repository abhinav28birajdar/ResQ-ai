"""Bounded public FLEURS sample. Uses the same local recognizer as the review worker."""

import csv
import hashlib
import io
import json
import re
import tarfile
from pathlib import Path
from time import perf_counter

import httpx

from .analysis import analyze_media
from .guidance import normalize

REVISION = "86d16aee3bf3cff25a23a354882b8e36a721f9b1"
BASE = f"https://huggingface.co/datasets/google/fleurs/resolve/{REVISION}/data/"
CACHE = Path(".local/fleurs") / REVISION
OUT = Path("artifacts/intelligence")
LANGUAGES = ("en_us", "hi_in", "mr_in")


def download(client, lang, suffix, maximum):
    target = CACHE / lang / Path(suffix).name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        return target.read_bytes()
    headers = {"Range": f"bytes=0-{maximum - 1}"}
    raw = bytearray()
    with client.stream("GET", BASE + lang + "/" + suffix, headers=headers) as response:
        response.raise_for_status()
        for chunk in response.iter_bytes(64 * 1024):
            raw.extend(chunk[: maximum - len(raw)])
            if len(raw) >= maximum:
                break
    target.write_bytes(raw)
    return raw


def samples(client, lang, count=3):
    rows = download(client, lang, "test.tsv", 2_000_000).decode()
    refs = {
        r[1]: r[3]
        for r in csv.reader(io.StringIO(rows), delimiter="\t", quoting=csv.QUOTE_NONE)
    }
    prefix = download(client, lang, "audio/test.tar.gz", 6_000_000)
    found = 0
    # No archive paths are extracted to disk. Decode only small, matching files.
    with tarfile.open(fileobj=io.BytesIO(prefix), mode="r|gz") as archive:
        for member in archive:
            name = Path(member.name).name
            if (
                member.isfile()
                and re.fullmatch(r"\d+\.wav", name)
                and name in refs
                and member.size <= 5_000_000
            ):
                with archive.extractfile(member) as stream:
                    yield name, refs[name], stream.read()
                found += 1
                if found == count:
                    return
    raise ValueError("Too few complete matching records in archive prefix")


def distance(reference, hypothesis):
    prev = list(range(len(hypothesis) + 1))
    for i, a in enumerate(reference, 1):
        curr = [i]
        for j, b in enumerate(hypothesis, 1):
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + int(a != b)))
        prev = curr
    return prev[-1]


def evaluate():
    OUT.mkdir(parents=True, exist_ok=True)
    report = {
        "dataset": "Google FLEURS",
        "revision": REVISION,
        "split": "test",
        "selection": "First three archive-order test records matched by WAV basename per language",
        "license": "CC BY 4.0",
        "model": "faster-whisper-tiny-int8",
        "languages": {},
    }
    with httpx.Client(timeout=40, follow_redirects=True) as client:
        for lang in LANGUAGES:
            summary = {"words": 0, "edits": 0, "samples": []}
            for name, text, data in samples(client, lang):
                start = perf_counter()
                result = analyze_media(data, "audio/wav")
                if result["status"] != "ok":
                    raise RuntimeError(
                        "Install the verified local voice model and interpreter first"
                    )
                reference = normalize(text).split()
                hypothesis = normalize(result.get("transcript", "")).split()
                edits = distance(reference, hypothesis)
                summary["samples"].append(
                    {
                        "id": name,
                        "sha256": hashlib.sha256(data).hexdigest(),
                        "language_detected": result.get("language"),
                        "words": len(reference),
                        "edits": edits,
                        "latency_seconds": round(perf_counter() - start, 3),
                    }
                )
                summary["words"] += len(reference)
                summary["edits"] += edits
                print(lang, name, len(reference), edits, flush=True)
            summary["wer"] = round(summary["edits"] / summary["words"], 5)
            report["languages"][lang] = summary
            (OUT / "voice.json").write_text(
                json.dumps(report, indent=2), encoding="utf-8"
            )


if __name__ == "__main__":
    evaluate()
