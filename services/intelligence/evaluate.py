"""Reproducible synthetic checks and an optional live-provider snapshot."""

import argparse
import asyncio
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter

from .analysis import analyze_report, spans
from .feeds import latest
from .guidance import normalize, retrieve
from .planning import plan, validate

CASES = Path("tests/intelligence_cases.json")
OUTPUT = Path("artifacts/intelligence")
REFERENCE_TIME = datetime(2026, 12, 19, 12, tzinfo=UTC)


def scores(correct, called, gold):
    return {
        "tp": correct,
        "predicted": called,
        "expected": gold,
        "precision": round(correct / called, 4) if called else None,
        "recall": round(correct / gold, 4) if gold else None,
        "f1": round(2 * correct / (called + gold), 4) if called + gold else None,
    }


def extraction(rows):
    totals = Counter()
    for _, text, labels in rows:
        predictions = {(s["field"], s["text"]) for s in spans(text)}
        expected = {(field, x) for field, items in labels.items() for x in items}
        totals.update(
            {
                "match": len(predictions & expected),
                "called": len(predictions),
                "gold": len(expected),
            }
        )
    return scores(totals["match"], totals["called"], totals["gold"])


def duplicates(rows):
    found = []
    exact = []
    truth = []
    for idx, (text1, text2, offset, minutes, label) in enumerate(rows):
        a = {
            "id": 1,
            "description": text1,
            "lat": 18.52,
            "lng": 73.86,
            "created_at": REFERENCE_TIME.isoformat(),
        }
        b = {
            **a,
            "id": 2,
            "description": text2,
            "lat": a["lat"] + offset,
            "created_at": (REFERENCE_TIME + timedelta(minutes=minutes)).isoformat(),
        }
        if label:
            truth.append(idx)
        if normalize(text1) == normalize(text2):
            exact.append(idx)
        if analyze_report(a, [b])["duplicates"]:
            found.append(idx)
    return {
        name: scores(len(set(pred) & set(truth)), len(pred), len(truth))
        for name, pred in (("exact_text", exact), ("spatiotemporal_trigrams", found))
    }


def retrieval(rows):
    supported = matches = abstentions = cited = 0
    for language, q, truth in rows:
        answer = retrieve(language, q, today=REFERENCE_TIME.date())
        if truth:
            supported += 1
            if answer["guides"]:
                top = answer["guides"][0]
                matches += int(top["hazard"] == truth and top["language"] == language)
                cited += int(
                    bool(top["publisher"]) and top["url"].startswith("https://")
                )
        elif answer["reason"] and not answer["guides"]:
            abstentions += 1
    return {
        "supported": supported,
        "correct_top1": matches,
        "cited": cited,
        "unsupported": len(rows) - supported,
        "abstained": abstentions,
    }


def allocation(case):
    stock = [
        {
            "id": j,
            "org_id": 1,
            "quantity": units,
            "committed": 0,
            "item": name,
            "travel_minutes": travel,
            "capacity": cap,
            "compatible_with": other,
        }
        for j, (name, units, travel, cap, other) in enumerate(case["stock"])
    ]
    requests = [
        {
            "id": i,
            "org_id": 1,
            "status": "approved",
            "quantity": units,
            "item": name,
            "max_minutes": deadline,
            "capacity": cap,
            "accessible": access,
            "delivered": 0,
            "committed": 0,
        }
        for i, (name, units, deadline, cap, access) in enumerate(case["demand"])
    ]
    result = plan(stock, requests)
    for method in ("greedy", "optimized"):
        violations = 0
        used = Counter()
        met = Counter()
        unmet = Counter()
        for row in result[method]:
            i, j, amount = row["request_id"], row["stock_id"], row["quantity"]
            unmet[i] += row["unmet"]
            if amount:
                violations += int(validate(requests[i], stock[j], amount) is not None)
                met[i] += amount
                used[j] += amount
        for j, s in enumerate(stock):
            violations += int(
                used[j] > s["quantity"]
                or (s["capacity"] is not None and used[j] > s["capacity"])
            )
        for i, r in enumerate(requests):
            violations += int(
                met[i] + unmet[i] != r["quantity"]
                or (r["capacity"] is not None and met[i] > r["capacity"])
            )
        result["metrics"][method]["violations"] = violations
    return {"case": case["title"], **result["metrics"]}


def evaluate():
    cases = json.loads(CASES.read_bytes())
    return {
        "case_sha256": hashlib.sha256(CASES.read_bytes()).hexdigest(),
        "scope": cases["scope"],
        "version": cases["version"],
        "extraction": {
            language: extraction(
                [r for r in cases["messages"] if language == "all" or r[0] == language]
            )
            for language in ("en", "hi", "mr", "all")
        },
        "duplicate_pairs": duplicates(cases["duplicates"]),
        "guidance": retrieval(cases["retrieval"]),
        "allocation": [allocation(case) for case in cases["allocation"]],
    }


async def verify_live():
    snapshots = []
    for region in ("Pune", "Mumbai", "Pune"):
        start = perf_counter()
        result = await latest(region, "en")
        at = datetime.now(UTC)
        weather = result["weather"]
        snapshots.append(
            {
                "city": region,
                "checked_utc": at.isoformat(),
                "elapsed_ms": round((perf_counter() - start) * 1000, 1),
                "sources": result["sources"],
                "counts": dict(Counter(r["hazard"] for r in result["events"])),
                "scope": dict(Counter(r["scope"] for r in result["events"])),
                "stale_events": sum(r["stale"] for r in result["events"]),
                "weather": None
                if not weather
                else {
                    "time": weather["time"],
                    "temp_c": weather["temperature"],
                    "age_seconds": round(
                        (at - datetime.fromisoformat(weather["time"])).total_seconds()
                    ),
                    "hours": len(weather["hourly"]),
                    "days": len(weather["daily"]),
                },
            }
        )
    return snapshots


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live",
        action="store_true",
        help="Check public providers and record source timestamps",
    )
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    data = evaluate()
    (OUTPUT / "metrics.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    if args.live:
        (OUTPUT / "live.json").write_text(
            json.dumps(asyncio.run(verify_live()), indent=2), encoding="utf-8"
        )
    print(json.dumps(data, indent=2))
