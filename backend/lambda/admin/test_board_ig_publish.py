"""Instagram waits until the container is FINISHED before media_publish."""

from __future__ import annotations

import unittest
from typing import Any
from unittest.mock import patch

import board_deadline
import board_ig_publish
import board_meta


class ScriptedGraph:
    def __init__(self, script: list[Any]) -> None:
        self.script = list(script)
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def __call__(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        self.calls.append((method, path, kwargs))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class IgPublishTests(unittest.TestCase):
    def test_seconds_left_is_none_without_a_deadline(self) -> None:
        self.assertIsNone(board_deadline.seconds_left())

    def test_seconds_left_tracks_the_op_budget(self) -> None:
        token = board_deadline.set_deadline(10)
        try:
            left = board_deadline.seconds_left()
            self.assertIsNotNone(left)
            assert left is not None
            self.assertGreater(left, 9)
            self.assertLessEqual(left, 10)
        finally:
            board_deadline.reset(token)

    def test_in_progress_then_finished_then_publish(self) -> None:
        graph = ScriptedGraph(
            [
                {"id": "create-1"},
                {"status_code": "IN_PROGRESS"},
                {"status_code": "FINISHED"},
                {"id": "pub-1"},
            ]
        )
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep") as slept:
            post_id = board_ig_publish.publish_ig_container(
                "ig-1", {"image_url": "https://example.com/a.png", "caption": "hi"}
            )
        self.assertEqual(post_id, "pub-1")
        self.assertEqual(
            [c[0:2] for c in graph.calls],
            [
                ("POST", "ig-1/media"),
                ("GET", "create-1"),
                ("GET", "create-1"),
                ("POST", "ig-1/media_publish"),
            ],
        )
        slept.assert_called()

    def test_container_error_does_not_publish(self) -> None:
        graph = ScriptedGraph([{"id": "create-1"}, {"status_code": "ERROR"}])
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            with self.assertRaises(board_meta.MetaError) as ctx:
                board_ig_publish.publish_ig_container("ig-1", {"image_url": "https://example.com/a.png"})
        self.assertIn("error", str(ctx.exception).lower())
        self.assertFalse(any(c[1].endswith("/media_publish") for c in graph.calls))

    def test_not_ready_publish_is_retried_after_another_wait(self) -> None:
        err = board_meta.MetaError(
            'Meta Graph 400: {"error":{"message":"Media ID is not available","code":9007,"error_subcode":2207027}}',
            status=400,
        )
        graph = ScriptedGraph(
            [
                {"id": "create-1"},
                {"status_code": "FINISHED"},
                err,
                {"status_code": "FINISHED"},
                {"id": "pub-1"},
            ]
        )
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            post_id = board_ig_publish.publish_ig_container("ig-1", {"image_url": "https://example.com/a.png"})
        self.assertEqual(post_id, "pub-1")
        publishes = [c for c in graph.calls if c[1].endswith("/media_publish")]
        self.assertEqual(len(publishes), 2)

    def test_story_op_uses_the_same_wait(self) -> None:
        graph = ScriptedGraph(
            [
                {"id": "create-1"},
                {"status_code": "FINISHED"},
                {"id": "story-1"},
            ]
        )
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            out = board_meta.op_propose_story(
                None, {"igUserId": "ig-1", "imageUrl": "https://example.com/a.png", "caption": "hi"}
            )
        self.assertEqual(out["mediaId"], "story-1")
        self.assertEqual(graph.calls[1][0:2], ("GET", "create-1"))
        self.assertEqual((graph.calls[0][2].get("body") or {}).get("media_type"), "STORIES")
