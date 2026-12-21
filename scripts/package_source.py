"""Package only approved source formats, omitting binary data and local settings."""

import hashlib
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts"
TOP = {
    "README.md",
    "LICENSE",
    "NOTICE",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "render.yaml",
    "requirements.txt",
    "docker-compose.yml",
    ".dockerignore",
    ".env.example",
    ".gitignore",
}
AREAS = {
    ".github",
    "services",
    "infra",
    "scripts",
    "apps",
    "packages",
    "tests",
    "ml",
    "docs",
    "research",
    "firebase",
}
EXT = {
    ".py",
    ".ts",
    ".tsx",
    ".mjs",
    ".js",
    ".css",
    ".svg",
    ".yml",
    ".Dockerfile",
    ".md",
}
ASSETS = {
    "firebase/firebase.json",
    "firebase/firestore.indexes.json",
    "firebase/firestore.rules",
    "firebase/package.json",
    "firebase/package-lock.json",
    "apps/mobile/firebase.json",
    "apps/mobile/package.json",
    "apps/mobile/package-lock.json",
    "apps/mobile/tsconfig.json",
    "docs/images/home.png",
    "docs/images/water.png",
    "docs/images/android-offline.png",
    "docs/images/android-resident.png",
    "docs/images/android-responder.png",
    "apps/web/public/valley.webp",
    "apps/web/public/licenses/inter.txt",
    "apps/web/public/licenses/instrument-serif.txt",
    "apps/web/package-lock.json",
    "apps/web/package.json",
    "apps/web/tsconfig.json",
    "tests/intelligence_cases.json",
    "ml/damage/requirements.txt",
    "ml/requirements.txt",
    "services/intelligence/requirements-voice.txt",
}
EXCLUDE = {
    ".git",
    ".local",
    ".venv",
    ".mlvenv",
    ".next",
    "node_modules",
    "data",
    "runs",
    "artifacts",
    "__pycache__",
}


def candidates():
    files = subprocess.check_output(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT
    ).decode("utf-8")
    for name in sorted(set(files.split(chr(0))) - {""}):
        p = ROOT / name
        parts = p.relative_to(ROOT).parts
        if (
            name not in TOP
            and name not in ASSETS
            and (parts[0] not in AREAS or p.suffix not in EXT)
        ):
            continue
        if (
            EXCLUDE.intersection(parts)
            or p.name.lower() == "resq-build.md"
            or p.resolve() != p
            or p.stat().st_size > 2_000_000
        ):
            raise ValueError("Unexpected source path")
        data = p.read_bytes()
        if (b"-----BEGIN " + b"PRIVATE KEY-----") in data or str(ROOT).encode() in data:
            raise ValueError("Private content marker in " + name)
        yield name, data


def main():
    OUT.mkdir(exist_ok=True)
    source = OUT / "resq-source.zip"
    records = dict(candidates())
    required = (
        TOP
        | ASSETS
        | {
            "apps/web/app/page.tsx",
            "services/api/main.py",
            "services/worker/engine.py",
            "scripts/resq.py",
            "ml/run.py",
            "ml/impacts.py",
            "docs/STATUS.md",
        }
    )
    if required - records.keys():
        raise ValueError(sorted(required - records.keys()))
    with zipfile.ZipFile(source, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in records.items():
            entry = zipfile.ZipInfo("ResQ AI/" + name)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)
    with zipfile.ZipFile(source) as z:
        assert z.testzip() is None
        assert all(z.read("ResQ AI/" + k) == v for k, v in records.items())
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    (OUT / "SOURCE-SHA256SUMS").write_text(digest + "  resq-source.zip\n")
    print(
        "Source archive verified",
        len(records),
        "members",
        source.stat().st_size,
        "bytes",
        digest,
    )


if __name__ == "__main__":
    main()
