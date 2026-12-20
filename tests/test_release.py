"""Local-only deployment guard tests. No deploy hook is contacted."""

import pytest

from scripts.render_release import approved_target


def test_render_profile_requires_exact_target_and_sha():
    sha = "a" * 40
    settings = {
        "RESQ_RENDER_URL": "https://resq-test.onrender.com",
        "RESQ_RENDER_HOOK": "https://api.render.com/deploy/srv-exercise?key=fixture",
        "RESQ_RENDER_SERVICE": "srv-exercise",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REPOSITORY": "abhinav28birajdar/ResQ-ai",
        "GITHUB_REF": "refs/heads/master",
        "GITHUB_SHA": sha,
    }
    assert approved_target(settings, sha) == (
        settings["RESQ_RENDER_HOOK"] + "&ref=" + sha,
        settings["RESQ_RENDER_URL"],
    )
    for field in settings:
        with pytest.raises(ValueError):
            approved_target({**settings, field: ""}, sha)
    for suffix in ("&ref=wrong", "#fragment", "&key=duplicate"):
        with pytest.raises(ValueError):
            approved_target(
                {**settings, "RESQ_RENDER_HOOK": settings["RESQ_RENDER_HOOK"] + suffix},
                sha,
            )
    with pytest.raises(ValueError):
        approved_target(settings, "b" * 40)
