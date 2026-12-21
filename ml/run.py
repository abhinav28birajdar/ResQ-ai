"""Project-local, deterministic CPU pipeline. See research/README.md."""

import argparse
import os
from contextlib import nullcontext
from time import perf_counter

for name in ("MKL_NUM_THREADS", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[name] = "1"
from .acquire import DATA, MORE, OUT, REVISION, SMALL, acquire, load, now, save, sha
from .context import fetch_assets, fetch_environment
from .publishing import publication

RUNS = DATA.parent / "runs"


def setup(ids):
    acquire(ids)
    for key in ids:
        fetch_environment(key)
    fetch_assets()


def execute(args):
    import psutil
    import torch

    from .models import METHODS, network, train
    from .scene import prepare

    torch.set_num_threads(args.threads)
    start = perf_counter()
    if args.action in ("data-small", "data-full", "train-smoke", "train"):
        small = args.action in ("data-small", "train-smoke")
        keys = SMALL if small else SMALL + MORE
        cfg = {
            "keys": keys,
            "mode": "smoke" if small else "local",
            "seed": args.seed,
            "step": 4 if small else args.step,
            "epochs": 1 if small else args.epochs,
            "steps": 4 if small else args.steps,
            "batch": 4,
            "threads": args.threads,
            "version": "flood-1",
            "revision": REVISION,
        }
        setup(keys)
    else:
        cfg = load(RUNS / "current.json")
    scenes = prepare(cfg["keys"], cfg["step"])
    print("Validated", len(scenes), "scenes on", cfg["step"] * 10, "m grid", flush=True)
    if args.action.startswith("data-") or args.action == "validate":
        return
    folder = RUNS / cfg["mode"]
    folder.mkdir(parents=True, exist_ok=True)
    training = args.action in ("train-smoke", "train")
    models = {}
    weights = {}
    for method in METHODS[1:]:
        path = folder / (method + ".pt")
        if training:
            model, loss = train(method, scenes, cfg, path)
        else:
            if sha(path) != cfg["weights"][method]["sha256"]:
                raise ValueError("Unexpected model checksum")
            state = torch.load(path, map_location="cpu", weights_only=True)
            model = network(method)
            model.load_state_dict(state["weights"])
            model.eval()
            loss = state["history"]
        models[method] = model
        weights[method] = {
            "sha256": sha(path),
            "loss": loss,
            "parameters": sum(p.numel() for p in model.parameters()),
        }
        print(method, "loss", loss[-1], flush=True)
    if training:
        cfg.update(
            created=now(),
            weights=weights,
            torch=str(torch.__version__),
            train_seconds=round(perf_counter() - start, 3),
            inputs=[
                {k: v["sha256"] for k, v in s.info["sources"].items()} for s in scenes
            ],
        )
        save(folder / "config.json", cfg)
        save(RUNS / "current.json", cfg)
    elif cfg["inputs"] != [
        {k: v["sha256"] for k, v in s.info["sources"].items()} for s in scenes
    ]:
        raise ValueError("Input changed since training")
    from .evaluate import evaluate

    result = evaluate(scenes, models, cfg, folder)
    mem = psutil.Process().memory_info()
    result.update(
        elapsed_seconds=round(perf_counter() - start, 3),
        rss_mib=round(mem.rss / 1024**2, 1),
        peak_mib=round(mem.peak_wset / 1024**2, 1)
        if hasattr(mem, "peak_wset")
        else None,
    )
    save(folder / "metrics.json", result)
    for name in result["artifacts"]:
        temp = OUT / (name + ".tmp")
        temp.write_bytes((folder / name).read_bytes())
        temp.replace(OUT / name)
    save(OUT / "latest.json", result)
    print("Saved", OUT / "latest.json", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "action",
        choices=[
            "data-small",
            "data-full",
            "train-smoke",
            "train",
            "evaluate",
            "validate",
            "assets",
        ],
    )
    p.add_argument("--threads", type=int, choices=(1, 2), default=2)
    p.add_argument("--seed", type=int, default=27)
    p.add_argument("--step", type=int, choices=(1, 2, 4), default=2)
    p.add_argument("--epochs", type=int, default=6)
    p.add_argument("--steps", type=int, default=32)
    a = p.parse_args()
    if a.steps < 1 or a.epochs < 1 or a.seed < 0:
        p.error("Use positive steps and epochs and a non-negative seed")
    if a.action == "assets":
        fetch_assets()
        return
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        publishing = a.action in ("train", "train-smoke", "evaluate")
        with publication(OUT / "latest.json") if publishing else nullcontext():
            execute(a)
    except Exception as e:
        if a.action in ("train", "train-smoke", "evaluate"):
            save(
                OUT / "failure.json",
                {
                    "status": "failed",
                    "timestamp": now(),
                    "command": a.action,
                    "error": type(e).__name__,
                },
            )
        raise


if __name__ == "__main__":
    main()
