"""Static distribution checks that also run on machines without a Docker engine."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    return yaml.load((ROOT / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_T18_compose_no_host_api_or_external_worker():
    services = load("docker-compose.yml")["services"]
    assert set(services) == {"api", "worker", "migrate", "web"}
    assert services["web"]["ports"] == ["127.0.0.1:${RESQ_WEB_PORT:-3000}:3000"]
    for name in ("api", "migrate", "worker"):
        assert "ports" not in services[name]
    assert services["worker"]["network_mode"] == "none"
    assert (
        services["api"]["depends_on"]["migrate"]["condition"]
        == "service_completed_successfully"
    )
    assert all(
        (ROOT / services[name]["build"]["dockerfile"]).is_file()
        for name in ("web", "migrate")
    )


def test_T18_build_context_and_review_gate():
    patterns = (ROOT / ".dockerignore").read_text().splitlines()
    rules = [p for p in patterns if p and not p.startswith("#")]
    assert rules[0] == "**"
    assert all(
        p in rules
        for p in (
            "**/.env*",
            "**/*.key",
            "**/ResQ-Build.md",
            "**/.local/",
            "**/artifacts/",
        )
    )
    assert not any(
        p.startswith(("!ml/", "!research/", "!.local/", "!artifacts/")) for p in rules
    )
    for dockerfile in (ROOT / "infra").glob("*.Dockerfile"):
        lines = dockerfile.read_text().splitlines()
        assert any(line in {"USER node", "USER resq"} for line in lines)
        assert not any(line.startswith(("ADD ", "ARG ")) for line in lines)
    review = load(".github/workflows/release.yml")
    assert list(review["on"]) == ["workflow_dispatch"]
    release = review["jobs"]["package"]
    assert release["environment"] == "local-exercise-review"
    assert release["needs"] == "checks" and "inputs.approval" in release["if"]
    assert review["permissions"] == {"contents": "read"}
    ci = load(".github/workflows/checks.yml")
    assert set(ci["jobs"]) == {"backend", "web", "render-image"}
    steps = ci["jobs"]["render-image"]["steps"]
    commands = "\n".join(step.get("run", "") for step in steps)
    for required in (
        "docker build --file infra/render.Dockerfile",
        "docker run",
        "--memory=512m",
        "/api/v1/ready",
        "/api/v1/deployment",
        ".worker",
        ".revision == $sha",
        '.external_emergency_delivery == "unavailable"',
    ):
        assert required in commands
