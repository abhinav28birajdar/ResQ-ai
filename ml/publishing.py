"""Keep interrupted or failed research attempts separate from the last artifact."""

from contextlib import contextmanager

from .acquire import now, save, sha


@contextmanager
def publication(path):
    marker = path.with_suffix(".state.json")
    start = now()
    save(marker, {"status": "processing", "started": start})
    try:
        yield
        save(
            marker,
            {"status": "ok", "started": start, "finished": now(), "sha256": sha(path)},
        )
    except BaseException as error:
        save(
            marker,
            {
                "status": "failed",
                "started": start,
                "finished": now(),
                "kind": type(error).__name__,
            },
        )
        raise
