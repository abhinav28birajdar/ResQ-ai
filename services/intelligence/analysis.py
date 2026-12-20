"""Explainable, advisory-only text, photograph and speech checks."""

import io
import json
import math
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat

from .guidance import embedding, normalize, similarity
from .voice_model import FILES, MODEL_DIR, verified

NEEDS = {
    "food": "meals?|food|rations?|खाना|भोजन|अन्न|जेवण|राशन",
    "water": "drinking water|clean water|potable water|पेयजल|पीने का पानी|पिण्याचे पाणी",
    "medical": "first aid|medicines?|medical|ambulance|doctor|दवा|चिकित्सा|एम्बुलेंस|औषध[े]?|रुग्णवाहिका|डॉक्टर",
    "transport": "boats?|transport|vehicles?|नाव|नौका|वाहन|बोट",
    "shelter": "shelter|tents?|आश्रय|टेंट|निवारा|तंबू",
    "equipment": "equipment|ropes?|blankets?|रस्सी|दोर|साधन|उपकरण|कंबल|चादर",
    "personnel": "rescuers?|volunteers?|बचाव दल|स्वयंसेवक|बचाव पथक",
}
URGENCY = {
    "injury": "injured|bleeding|unconscious|घायल|बेहोश|जखमी|बेशुद्ध",
    "trapped": "trapped|stranded|stuck|फंसे|फँसे|फंसा|फँसा|अडकलेले|अडकले|अडकलो|अडकली|अडकला",
    "urgent": "urgent|immediately|emergency|तुरंत|तातडीने|त्वरित",
}
PATTERNS = [
    (
        field,
        kind,
        re.compile(
            r"(?<![\w\u0900-\u0963])(?:" + terms + r")(?![\w\u0900-\u0963])",
            re.IGNORECASE,
        ),
    )
    for field, table in (("needs", NEEDS), ("urgency", URGENCY))
    for kind, terms in table.items()
]
COUNTS = {
    word: str(i + 1)
    for words in (
        "one two three four five six seven eight nine ten",
        "एक दो तीन चार पाँच छह सात आठ नौ दस",
        "एक दोन तीन चार पाच सहा सात आठ नऊ दहा",
    )
    for i, word in enumerate(words.split())
}
PEOPLE = re.compile(
    r"(?<![\w\u0900-\u0963])(\d{1,5}|"
    + "|".join(COUNTS)
    + r")\s*(?:people|persons?|adults?|children|लोगों|लोग|व्यक्ति|बच्चे|मुले|माणसे|लोक|जण|व्यक्ती|नागरिक)",
    re.IGNORECASE,
)
TIME = re.compile(
    r"(?<!\d)(?:(?:[01]?\d|2[0-3]):[0-5]\d(?:\s?[ap]m)?|\d{1,2}\s?(?:am|pm|बजे|वाजता)|today|tonight|now|आज|अभी|आत्ता|आता)",
    re.IGNORECASE,
)
LOCATION = re.compile(
    r"(?:(?:\bnear|\bat|\bin)\s+([A-Za-z][A-Za-z .'-]{0,40}?)(?=,|$|[.!?\n]|\s+(?:since|at|from|need|we|are|with|and|for|now|is|\d))|([^\s,।]+(?:\s+[^\s,।]+){0,1})\s*(?:के पास|जवळ|येथे|पर|में))",
    re.IGNORECASE,
)


def distance_km(a: float, b: float, c: float, d: float) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (a, b, c, d))
    x = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 12742 * math.asin(math.sqrt(min(x, 1)))


def spans(text):
    result = []

    def add(field, value, start, end):
        result.append(
            {
                "field": field,
                "text": text[start:end],
                "value": value,
                "start": start,
                "end": end,
            }
        )

    for field, value, pattern in PATTERNS:
        for m in pattern.finditer(text):
            add(field, value, m.start(), m.end())
    for m in PEOPLE.finditer(text):
        count = str(int(m[1])) if m[1].isdecimal() else COUNTS[m[1].lower()]
        add("people", count, m.start(), m.end())
    for m in TIME.finditer(text):
        add("time", m.group(), m.start(), m.end())
    for m in LOCATION.finditer(text):
        g = 1 if m[1] else 2
        add("location", m[g].strip(), m.start(g), m.end(g))
    return sorted(result, key=lambda x: x["start"])[:80]


def _meaning(text, extracted):
    # Align known concepts across scripts without rewriting original evidence.
    terms = [s["value"] for s in extracted if s["field"] in {"needs", "urgency"}]
    return embedding(text + " " + " ".join(terms * 2))


def analyze_report(report: dict, peers: list[dict]) -> dict:
    text = report["description"]
    found = spans(text)
    conflicts = []
    counts = {int(x["value"]) for x in found if x["field"] == "people"}
    if report.get("people") is not None:
        counts.add(report["people"])
    if len(counts) > 1:
        conflicts.append("Several people counts, confirm the total")
    if re.search(r"\b(?:no|not|without)\b|नहीं|नाही|नको", text, re.IGNORECASE):
        conflicts.append("Possible negation, check every detected phrase")
    possible = []
    vec = _meaning(text, found)
    for other in peers:
        if (
            other["id"] == report["id"]
            or other.get("region") != report.get("region")
            or other.get("withdrawn")
        ):
            continue
        age = (
            abs(
                (
                    datetime.fromisoformat(report["created_at"])
                    - datetime.fromisoformat(other["created_at"])
                ).total_seconds()
            )
            / 60
        )
        if age > 360:
            continue
        points = [r.get(f) for r in (report, other) for f in ("lat", "lng")]
        metres = None if None in points else round(distance_km(*points) * 1000)
        if metres is not None and metres > 1500:
            continue
        loc = normalize(report.get("location") or "")
        same_place = bool(loc) and loc == normalize(other.get("location") or "")
        other_text = other["description"]
        sim = similarity(vec, _meaning(other_text, spans(other_text)))
        if sim < 0.25 or (not same_place and metres is None and sim < 0.8):
            continue
        flags = []
        if report.get("hazard") != other.get("hazard"):
            flags.append("Different hazards")
        if (
            None not in [report.get("people"), other.get("people")]
            and report["people"] != other["people"]
        ):
            flags.append("Different people counts")
        if metres is None and not same_place:
            flags.append("Location unconfirmed")
        if metres is not None and metres > 500:
            flags.append("Locations over 500 m apart")
        possible.append(
            {
                "id": other["id"],
                "minutes": round(age, 1),
                "distance_m": metres,
                "similarity": round(sim, 3),
                "conflicts": flags,
            }
        )
    possible.sort(key=lambda p: (-p["similarity"], p["minutes"]))
    return {
        "model": "span-trigram-1",
        "reviewer": "pending",
        "spans": found,
        "duplicates": possible[:5],
        "conflicts": conflicts,
    }


def analyze_media(content: bytes, mime: str) -> dict:
    if mime.startswith("image/"):
        with Image.open(io.BytesIO(content)) as im:
            w, h = im.size
            if w * h > 24_000_000:
                raise ValueError("Image too large")
            im.thumbnail((640, 640))
            gray = im.convert("L")
            edge = gray.filter(ImageFilter.FIND_EDGES)
            flags = []
            if min(w, h) < 240:
                flags.append("Low resolution")
            if ImageStat.Stat(gray).mean[0] < 35:
                flags.append("Very dark")
            if ImageStat.Stat(gray).mean[0] > 235:
                flags.append("Very bright")
            if ImageStat.Stat(edge).stddev[0] < 12:
                flags.append("Low detail")
        return {
            "status": "ok",
            "model": "photo-quality-1",
            "reviewer": "pending",
            "width": w,
            "height": h,
            "flags": flags,
        }
    if not mime.startswith("audio/"):
        raise ValueError("Unsupported media")
    interpreter = Path(
        os.getenv(
            "RESQ_VOICE_PYTHON",
            ".local/voice-env/Scripts/python.exe"
            if os.name == "nt"
            else ".local/voice-env/bin/python",
        )
    )
    result = {"model": "faster-whisper-tiny-int8", "reviewer": "pending"}
    if not interpreter.is_file() or not all(
        verified(MODEL_DIR / name, name) for name in FILES
    ):
        return {
            **result,
            "status": "unavailable",
            "flags": ["Local speech model unavailable, manual transcript needed"],
        }
    try:
        p = subprocess.run(
            [
                str(interpreter),
                "-I",
                str(Path(__file__).with_name("transcribe.py")),
                str(MODEL_DIR.resolve()),
            ],
            input=content,
            capture_output=True,
            # Leave time for model startup under shared CPU load, within the
            # worker's 150-second outer limit.
            timeout=85,
            check=True,
        )
        data = json.loads(p.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise RuntimeError("Local speech analysis failed") from None
    return {**result, "status": "ok", **data}
