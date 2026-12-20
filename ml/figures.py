"""Render study figures using aggregate results from the immutable local training snapshot."""

from html import escape
from pathlib import Path

from .acquire import OUT, load


def chart(data):
    rows = data["results"]
    elements = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 350" role="img" aria-labelledby="title desc"><title id="title">Segmentation on the Ukerewe holdout</title><desc id="desc">F1 with within-scene block bootstrap intervals, and calibration error by method</desc><rect width="820" height="350" rx="14" fill="#f2f7f5"/><g font-family="Arial,sans-serif" fill="#142d21">'
    ]

    def label(x, y, value, size=14):
        elements.append(
            f'<text x="{x}" y="{y}" font-size="{size}">{escape(value)}</text>'
        )

    label(22, 33, "Historical water mapping · Ukerewe, 6 May 2020", 21)
    label(22, 66, "Method")
    label(165, 66, "F1 and 95% interval")
    label(560, 66, "Expected calibration error")
    for i, r in enumerate(rows):
        y = 95 + 43 * i
        label(22, y + 6, r["name"])
        width = 310 * r["f1"]
        elements.append(
            f'<rect x="165" y="{y - 10}" width="310" height="20" fill="#dce6e2"/><rect x="165" y="{y - 10}" width="{width}" height="20" fill="#88b793"/>'
        )
        if r["interval"]:
            a, b = [165 + 310 * v for v in r["interval"]]
            elements.append(
                f'<path d="M{a} {y} H{b} M{a} {y - 5} v10 M{b} {y - 5} v10" stroke="#173e23" stroke-width="2"/>'
            )
        label(485, y + 6, f"{r['f1']:.3f}")
        elements.append(
            f'<rect x="560" y="{y - 10}" width="165" height="20" fill="#dce6e2"/><rect x="560" y="{y - 10}" width="{1100 * r["ece"]}" height="20" fill="#c58651"/>'
        )
        label(740, y + 6, f"{r['ece']:.3f}")
    label(
        22,
        316,
        "F1 runs from 0 to 1. Calibration error runs from 0 to 0.15. Lower error is better.",
        13,
    )
    label(
        22,
        337,
        "WorldFloodsv2 · Portalés-Julià et al. (2023) · CC BY-NC 4.0 · 107,668 scored pixels",
        12,
    )
    return "".join(elements) + "</g></svg>"


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, default=OUT / "latest.json")
    p.add_argument("--out", type=Path, default=OUT / "comparison.svg")
    args = p.parse_args()
    d = load(args.run)
    if (
        d["config"]["mode"] != "local"
        or d["results"][0]["n"] != 107668
        or any(r["ece"] > 0.15 for r in d["results"])
    ):
        raise ValueError("Figure designed for paper profile only")
    args.out.write_text(chart(d), encoding="utf-8")
