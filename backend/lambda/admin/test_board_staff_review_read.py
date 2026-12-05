"""An unreadable review is retried once. An unchanged deliverable is not reviewed again."""

from __future__ import annotations

import os
from unittest.mock import patch

import board_staff
import board_staff_review_read
import board_store
from test_board import BoardTestCase


class _Completion:
    def __init__(self, text: str) -> None:
        self.text = text
        self.usage: dict[str, int] = {}


class ReviewReadTests(BoardTestCase):
    def test_unreadable_then_json_applies_the_second_verdict(self) -> None:
        task = {"taskId": "t-read", "status": "review", "origin": "chat", "revisions": 0}
        applied: list[str] = []

        def retry() -> _Completion:
            return _Completion('{"verdict":"accept","notes":"ok"}')

        def apply_review(*_args: object, verdict: str, **_kwargs: object) -> dict[str, str]:
            applied.append(verdict)
            return {}

        board_staff_review_read.settle(
            self.table,
            {},
            task,
            "the deliverable",
            _Completion("not json"),
            retry,
            apply_review,
            lambda *_a, **_k: None,
        )
        self.assertEqual(applied, ["accept"])
        self.assertEqual(task.get("revisions") or 0, 0)

    def test_two_unreadable_replies_close_a_duty_and_fail_an_owner_task(self) -> None:
        calls = {"n": 0}

        def retry() -> _Completion:
            calls["n"] += 1
            return _Completion("still not json")

        def apply_review(*_args: object, **_kwargs: object) -> dict[str, str]:
            raise AssertionError("an unreadable review must not be applied")

        board_store.put_task(self.table, {"taskId": "t-blank", "status": "review", "origin": "duty", "revisions": 0})
        duty = board_store.get_task(self.table, "t-blank")
        assert duty is not None
        board_staff_review_read.settle(
            self.table,
            {},
            duty,
            "the deliverable",
            _Completion("not json"),
            retry,
            apply_review,
            lambda *_a, **_k: None,
        )
        self.assertEqual(calls["n"], 1)
        saved = board_store.get_task(self.table, "t-blank")
        assert saved is not None
        self.assertEqual(saved["status"], "cancelled")
        self.assertEqual(saved.get("cancelledBy"), "board_staff:unreadable")
        board_store.put_task(self.table, {"taskId": "t-owner", "status": "review", "origin": "owner", "revisions": 0})
        owner = board_store.get_task(self.table, "t-owner")
        assert owner is not None
        board_staff_review_read.settle(
            self.table,
            {},
            owner,
            "another deliverable",
            _Completion("not json"),
            retry,
            apply_review,
            lambda *_a, **_k: None,
        )
        failed = board_store.get_task(self.table, "t-owner")
        assert failed is not None
        self.assertEqual(failed["status"], "failed")
        self.assertFalse(failed.get("lastReview"))

    def test_same_digest_after_a_return_cancels_a_duty(self) -> None:
        raw = "the same deliverable"
        board_store.put_task(
            self.table,
            {
                "taskId": "t-same",
                "status": "review",
                "origin": "duty",
                "revisions": 1,
                "reviewedDigest": board_staff_review_read.digest(raw),
                "lastReview": {"verdict": "return"},
            },
        )
        task = board_store.get_task(self.table, "t-same")
        assert task is not None

        def retry() -> _Completion:
            raise AssertionError("an unchanged deliverable must not call the model")

        def apply_review(*_args: object, **_kwargs: object) -> dict[str, str]:
            raise AssertionError("an unchanged deliverable must not be reviewed")

        board_staff_review_read.settle(
            self.table,
            {},
            task,
            raw,
            _Completion('{"verdict":"accept","notes":""}'),
            retry,
            apply_review,
            lambda *_a, **_k: None,
        )
        saved = board_store.get_task(self.table, "t-same")
        assert saved is not None
        self.assertEqual(saved["status"], "cancelled")

    def test_an_unchanged_deliverable_is_closed_before_the_model_is_called(self) -> None:
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = board_store.load_settings(self.table)
        settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True})
        board_store.save_settings(self.table, settings)
        raw = "the same deliverable"
        board_store.put_task(
            self.table,
            {
                "taskId": "t-skip",
                "status": "review",
                "origin": "duty",
                "assignee": "cfo",
                "assigneeKind": "persona",
                "deliverableKey": "deliverables/t-skip",
                "reviewedDigest": board_staff_review_read.digest(raw),
                "lastReview": {"verdict": "return"},
            },
        )

        def boom(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("the model must not be called")

        with (
            patch.object(board_staff, "_blob_get", return_value=raw.encode("utf-8")),
            patch("board_budget.board_completion", boom),
        ):
            from board_staff_review import run_review

            run_review({"taskId": "t-skip"})
        closed = board_store.get_task(self.table, "t-skip")
        assert closed is not None
        self.assertEqual(closed["status"], "cancelled")
