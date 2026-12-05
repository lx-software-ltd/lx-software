"""An unreadable review is retried once. An unchanged deliverable is not reviewed again."""

from __future__ import annotations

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

    def test_two_unreadable_replies_are_not_a_return(self) -> None:
        task = {"taskId": "t-blank", "status": "review", "origin": "duty", "revisions": 0}
        calls = {"n": 0}

        def retry() -> _Completion:
            calls["n"] += 1
            return _Completion("still not json")

        def apply_review(*_args: object, **_kwargs: object) -> dict[str, str]:
            raise AssertionError("an unreadable review must not be applied")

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
        self.assertEqual(calls["n"], 1)
        self.assertEqual(task["status"], "review")
        self.assertEqual(task["revisions"], 0)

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
