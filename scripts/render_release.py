"""Approval-gated, revision-pinned Render drill deployment from GitHub Actions."""

import json
import os
import re
import subprocess
import time
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def approved_target(env, head):
    hook = env.get("RESQ_RENDER_HOOK", "")
    service = env.get("RESQ_RENDER_SERVICE", "")
    origin = env.get("RESQ_RENDER_URL", "")
    url = urlsplit(hook)
    params = parse_qs(url.query, keep_blank_values=True)
    if not (
        env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
        and env.get("GITHUB_REPOSITORY") == "abhinav28birajdar/ResQ-ai"
        and env.get("GITHUB_REF") == "refs/heads/master"
        and env.get("GITHUB_SHA") == head
        and re.fullmatch("[a-f0-9]{40}", head)
        and re.fullmatch("srv-[a-z0-9]+", service)
        and re.fullmatch(r"https://[a-z0-9-]+\.onrender\.com", origin)
        and url.scheme == "https"
        and url.netloc == "api.render.com"
        and url.path == "/deploy/" + service
        and not url.fragment
        and list(params) == ["key"]
        and len(params["key"]) == 1
        and params["key"][0]
    ):
        raise ValueError("Review the approved drill target and master revision")
    return hook + "&" + urlencode({"ref": head}), origin


def main():
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    target, origin = approved_target(os.environ, sha)
    opener = build_opener(DirectOnly)
    try:
        with opener.open(
            Request(target, method="POST", data=b""), timeout=25
        ) as response:
            if not 200 <= response.status < 300:
                raise ValueError()
    except (OSError, ValueError):
        raise SystemExit(
            "Render did not confirm acceptance. Check the dashboard before retrying."
        ) from None
    for _ in range(90):
        time.sleep(15)
        try:
            with opener.open(origin + "/api/v1/deployment", timeout=8) as response:
                info = json.loads(response.read(4096))
            if (
                isinstance(info, dict)
                and info.get("demo") is True
                and info.get("revision") == sha
                and info.get("worker") is True
            ):
                print("Render reports the expected demo revision and worker.")
                return
        except (OSError, ValueError):
            continue
    raise SystemExit(
        "Revision and worker unconfirmed. Inspect the service and roll back if needed."
    )


if __name__ == "__main__":
    main()
