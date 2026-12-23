"""The Pillow audit ignore must end when 13.1.0 is published."""

from __future__ import annotations

import importlib.util
import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

_PATH = Path(__file__).resolve().parent / "check-pillow-audit-ignore.py"
_SPEC = importlib.util.spec_from_file_location("check_pillow_audit_ignore", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
check = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = check
_SPEC.loader.exec_module(check)


class PillowAuditIgnoreTest(unittest.TestCase):
    def test_an_absent_ignore_passes_without_reading_pypi(self) -> None:
        with (
            patch.object(check, "ignore_is_set", return_value=False),
            patch.object(check, "published_versions", side_effect=AssertionError("PyPI should not be read")),
        ):
            self.assertEqual(check.main(), 0)

    def test_the_ignore_passes_while_13_1_0_is_unpublished(self) -> None:
        with (
            patch.object(check, "ignore_is_set", return_value=True),
            patch.object(check, "published_versions", return_value=["13.0.0"]),
        ):
            self.assertEqual(check.main(), 0)

    def test_the_ignore_fails_once_13_1_0_is_published(self) -> None:
        err = io.StringIO()
        with (
            patch.object(check, "ignore_is_set", return_value=True),
            patch.object(check, "published_versions", return_value=["13.0.0", "13.1.0"]),
            redirect_stderr(err),
        ):
            self.assertEqual(check.main(), 1)
        self.assertIn("13.1.0", err.getvalue())
        self.assertIn("CVE-2026-137940", err.getvalue())

    def test_a_prerelease_does_not_end_the_ignore(self) -> None:
        with (
            patch.object(check, "ignore_is_set", return_value=True),
            patch.object(check, "published_versions", return_value=["13.0.0", "13.1.0rc1"]),
        ):
            self.assertEqual(check.main(), 0)

    def test_the_live_check_matches_the_ignore_and_pypi(self) -> None:
        published = check.patched_release_published(check.published_versions())
        if check.ignore_is_set() and published:
            self.assertEqual(check.main(), 1)
        else:
            self.assertEqual(check.main(), 0)
