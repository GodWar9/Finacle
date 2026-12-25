import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_ci_and_core_image_use_the_same_pinned_rust():
    docker = (ROOT / "core/Dockerfile").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    image = re.search(r"^FROM rust:(\d+\.\d+\.\d+)-bookworm AS builder", docker, re.MULTILINE)
    ci = re.search(r"toolchain: (\d+\.\d+\.\d+)", workflow)
    assert image is not None
    assert ci is not None
    assert image.group(1) == ci.group(1)
