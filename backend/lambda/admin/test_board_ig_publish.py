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
            code=9007,
            subcode=2207027,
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

    def test_a_carousel_makes_a_container_per_picture_then_one_post(self) -> None:
        graph = ScriptedGraph(
            [
                {"id": "child-1"},
                {"id": "child-2"},
                {"id": "child-3"},
                {"status_code": "FINISHED"},
                {"status_code": "IN_PROGRESS"},
                {"status_code": "FINISHED"},
                {"status_code": "FINISHED"},
                {"id": "parent-1"},
                {"status_code": "FINISHED"},
                {"id": "pub-1"},
            ]
        )
        urls = [f"https://example.com/{n}.jpg" for n in (1, 2, 3)]
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            post_id = board_ig_publish.publish_images("ig-1", urls, "Three ideas")
        self.assertEqual(post_id, "pub-1")
        bodies = [c[2].get("body") for c in graph.calls if c[0:2] == ("POST", "ig-1/media")]
        self.assertEqual(bodies[:3], [{"image_url": url, "is_carousel_item": True} for url in urls])
        self.assertEqual(
            bodies[3], {"media_type": "CAROUSEL", "children": "child-1,child-2,child-3", "caption": "Three ideas"}
        )
        publishes = [c[2].get("body") for c in graph.calls if c[1].endswith("/media_publish")]
        self.assertEqual(publishes, [{"creation_id": "parent-1"}])
        # The set is made only after every picture is ready.
        self.assertEqual([c[1] for c in graph.calls][3:7], ["child-1", "child-2", "child-2", "child-3"])

    def test_a_carousel_picture_that_fails_stops_the_post(self) -> None:
        graph = ScriptedGraph([{"id": "child-1"}, {"id": "child-2"}, {"status_code": "FINISHED"}, {"status_code": "ERROR"}])
        urls = ["https://example.com/1.jpg", "https://example.com/2.jpg"]
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            with self.assertRaises(board_meta.MetaError):
                board_ig_publish.publish_ig_carousel("ig-1", urls, "Two ideas")
        self.assertFalse(any(c[1].endswith("/media_publish") for c in graph.calls))
        self.assertEqual(len([c for c in graph.calls if c[0:2] == ("POST", "ig-1/media")]), 2)

    def test_a_carousel_out_of_time_never_publishes(self) -> None:
        urls = [f"https://example.com/{n}.jpg" for n in (1, 2, 3)]
        for calls_before_the_clock_runs_out in (0, 2, 3, 6):
            with self.subTest(calls=calls_before_the_clock_runs_out):
                made: list[tuple[str, str]] = []
                kinds: list[str] = []

                def graph(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
                    made.append((method, path))  # noqa: B023
                    kinds.append(str((kwargs.get("body") or {}).get("media_type") or ""))  # noqa: B023
                    return {"id": f"c-{len(made)}", "status_code": "FINISHED"}  # noqa: B023

                def left() -> float:
                    return 20.0 if len(made) < calls_before_the_clock_runs_out else 1.0  # noqa: B023

                with (
                    patch("board_meta.graph", graph),
                    patch("board_ig_publish.board_deadline.seconds_left", left),
                    patch("board_ig_publish.time.sleep"),
                ):
                    with self.assertRaises(board_meta.MetaError) as ctx:
                        board_ig_publish.publish_ig_carousel("ig-1", urls, "Three ideas")
                self.assertEqual(str(ctx.exception), board_ig_publish.CAROUSEL_OUT_OF_TIME)
                self.assertFalse(any(path.endswith("/media_publish") for _method, path in made))
                self.assertNotIn("CAROUSEL", kinds)

    def test_a_carousel_takes_two_to_ten_pictures(self) -> None:
        graph = ScriptedGraph([])
        with patch("board_meta.graph", graph):
            for count in (0, 1, 11):
                with self.assertRaises(board_meta.MetaError):
                    board_ig_publish.publish_ig_carousel("ig-1", ["https://example.com/a.jpg"] * count, "x")
        self.assertEqual(graph.calls, [])

    def test_one_picture_is_still_one_container(self) -> None:
        graph = ScriptedGraph([{"id": "create-1"}, {"status_code": "FINISHED"}, {"id": "pub-1"}])
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            post_id = board_ig_publish.publish_images("ig-1", ["https://example.com/a.png"], "hi", story=True)
        self.assertEqual(post_id, "pub-1")
        self.assertEqual(
            graph.calls[0][2].get("body"),
            {"image_url": "https://example.com/a.png", "caption": "hi", "media_type": "STORIES"},
        )

    def test_story_tool_uses_the_slow_budget(self) -> None:
        import board_tools
        from contract_constants import BOARD_TOOL_CALL_TIMEOUT_SLOW_SECONDS

        self.assertEqual(
            board_tools.REGISTRY["meta_propose_story"].timeout_seconds,
            BOARD_TOOL_CALL_TIMEOUT_SLOW_SECONDS,
        )

    def test_wait_stops_when_four_seconds_remain(self) -> None:
        graph = ScriptedGraph([{"id": "create-1"}, {"id": "pub-1"}])
        token = board_deadline.set_deadline(board_ig_publish.PUBLISH_RESERVE_SECONDS - 1)
        try:
            with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep") as slept:
                post_id = board_ig_publish.publish_ig_container("ig-1", {"image_url": "https://example.com/a.png"})
        finally:
            board_deadline.reset(token)
        self.assertEqual(post_id, "pub-1")
        self.assertEqual(slept.call_count, 0)
        self.assertFalse(any(method == "GET" for method, _path, _kwargs in graph.calls))

    def test_unbound_wait_stops_after_a_poll_budget(self) -> None:
        err = board_meta.MetaError("not ready", status=400, code=9007, subcode=2207027)
        graph = ScriptedGraph(
            [{"id": "create-1"}]
            + [{"status_code": "IN_PROGRESS"}] * board_ig_publish.MAX_UNBOUND_POLLS
            + [err]
            + [{"status_code": "IN_PROGRESS"}] * board_ig_publish.MAX_UNBOUND_POLLS
            + [{"id": "nope"}]
        )
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            with self.assertRaises(board_meta.MetaError) as ctx:
                board_ig_publish.publish_ig_container("ig-1", {"image_url": "https://example.com/a.png"})
        gets = [c for c in graph.calls if c[0] == "GET"]
        publishes = [c for c in graph.calls if c[1].endswith("/media_publish")]
        self.assertEqual(len(gets), board_ig_publish.MAX_UNBOUND_POLLS)
        self.assertEqual(len(publishes), 1)
        self.assertEqual(ctx.exception.subcode, 2207027)

    def test_not_ready_after_the_deadline_does_not_publish_again(self) -> None:
        err = board_meta.MetaError("Media ID is not available", status=400, code=9007, subcode=2207027)
        seen = {"publish": 0}
        calls: list[tuple[str, str]] = []

        def graph(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
            calls.append((method, path))
            if method == "POST" and path.endswith("/media") and not path.endswith("/media_publish"):
                return {"id": "create-1"}
            if method == "GET":
                return {"status_code": "FINISHED"}
            if method == "POST" and path.endswith("/media_publish"):
                seen["publish"] += 1
                if seen["publish"] == 1:
                    raise err
                return {"id": "should-not"}
            return {}

        def left() -> float:
            return -1.0 if seen["publish"] else 10.0

        with (
            patch("board_meta.graph", graph),
            patch("board_ig_publish.board_deadline.seconds_left", left),
            patch("board_ig_publish.time.sleep"),
        ):
            with self.assertRaises(board_meta.MetaError) as ctx:
                board_ig_publish.publish_ig_container("ig-1", {"image_url": "https://example.com/a.png"})
        self.assertEqual(seen["publish"], 1)
        self.assertEqual(ctx.exception.subcode, 2207027)
        self.assertEqual(len([path for _method, path in calls if path.endswith("/media_publish")]), 1)

    def test_a_trace_id_containing_9007_is_not_retried(self) -> None:
        err = board_meta.MetaError(
            'Meta Graph 400: {"error":{"message":"other","code":100,"fbtrace_id":"9007 not available"}}',
            status=400,
            code=100,
            subcode=33,
        )
        graph = ScriptedGraph(
            [{"id": "create-1"}, {"status_code": "FINISHED"}, err, {"status_code": "FINISHED"}, {"id": "nope"}]
        )
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            with self.assertRaises(board_meta.MetaError):
                board_ig_publish.publish_ig_container("ig-1", {"image_url": "https://example.com/a.png"})
        publishes = [c for c in graph.calls if c[1].endswith("/media_publish")]
        self.assertEqual(len(publishes), 1)

    def test_a_failed_status_check_is_retried(self) -> None:
        err = board_meta.MetaError("Meta Graph 500: temporary", status=500)
        graph = ScriptedGraph([{"id": "create-1"}, err, {"status_code": "FINISHED"}, {"id": "pub-1"}])
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            post_id = board_ig_publish.publish_ig_container("ig-1", {"image_url": "https://example.com/a.png"})
        self.assertEqual(post_id, "pub-1")
        self.assertEqual([c[0] for c in graph.calls], ["POST", "GET", "GET", "POST"])

    def test_published_container_is_not_published_again(self) -> None:
        graph = ScriptedGraph([{"id": "create-1"}, {"status_code": "PUBLISHED"}, {"id": "nope"}])
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            with self.assertRaises(board_meta.MetaError) as ctx:
                board_ig_publish.publish_ig_container("ig-1", {"image_url": "https://example.com/a.png"})
        self.assertIn("already published", str(ctx.exception).lower())
        self.assertFalse(any(c[1].endswith("/media_publish") for c in graph.calls))

    def test_container_error_includes_the_status_text(self) -> None:
        graph = ScriptedGraph(
            [{"id": "create-1"}, {"status_code": "ERROR", "status": "Failed to fetch the media from the URL"}]
        )
        with patch("board_meta.graph", graph), patch("board_ig_publish.time.sleep"):
            with self.assertRaises(board_meta.MetaError) as ctx:
                board_ig_publish.publish_ig_container("ig-1", {"image_url": "https://example.com/a.png"})
        self.assertIn("Failed to fetch the media from the URL", str(ctx.exception))
        self.assertEqual(graph.calls[1][2]["params"]["fields"], "status_code,status")
        self.assertFalse(any(c[1].endswith("/media_publish") for c in graph.calls))
