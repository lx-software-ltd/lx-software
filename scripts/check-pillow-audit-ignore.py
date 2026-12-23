#!/usr/bin/env python3
"""Fail when the Pillow audit ignore is still set after 13.1.0 is published."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "security.yml"
ADVISORY = "CVE-2026-137940"
PATCHED = (13, 1, 0)
PYPI = "https://pypi.org/pypi/pillow/json"


def ignore_is_set() -> bool:
    return ADVISORY in WORKFLOW.read_text(encoding="utf-8")


def published_versions() -> list[str]:
    # PYPI is a fixed https URL. The mark matches the other API clients.
    with urllib.request.urlopen(
        PYPI, timeout=30
    ) as response:  # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected # nosec B310
        payload = json.load(response)
    releases = payload.get("releases")
    if not isinstance(releases, dict):
        raise RuntimeError("PyPI pillow metadata has no releases map")
    return [str(name) for name in releases]


def _final_version(name: str) -> tuple[int, int, int] | None:
    parts = name.split(".")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return None
    return int(parts[0]), int(parts[1]), int(parts[2])


def patched_release_published(versions: list[str]) -> bool:
    return any((parsed := _final_version(name)) is not None and parsed >= PATCHED for name in versions)


def main() -> int:
    if not ignore_is_set():
        print("Pillow audit ignore is not set")
        return 0
    try:
        versions = published_versions()
    except (urllib.error.URLError, TimeoutError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"Pillow audit ignore check could not read PyPI: {exc}", file=sys.stderr)
        return 1
    if patched_release_published(versions):
        print(
            "Pillow 13.1.0 or later is on PyPI. Bump backend/lambda/admin/requirements.txt "
            f"and drop the {ADVISORY} ignore in .github/workflows/security.yml.",
            file=sys.stderr,
        )
        return 1
    print("Pillow audit ignore stays: 13.1.0 is not published")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
