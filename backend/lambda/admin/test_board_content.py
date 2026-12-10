"""Content calendar, holds and publish (WP7)."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import patch

import board_async
import board_content
import board_hk
import board_holds
import board_staff
import board_store
import board_tools
from contract_constants import BOARD_KEY
from test_board import BoardTestCase, freeze_board_daytime


def _enable_staff(table: Any) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True})
    settings["tools"]["globalMode"] = "act"
    return board_store.save_settings(table, settings)


class FakeGraph:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def __call__(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        self.calls.append((method, path, kwargs))
        if method == "POST" and path.endswith("/media"):
            return {"id": "ig-create-1"}
        if method == "POST" and path.endswith("/media_publish"):
            return {"id": "ig-pub-1"}
        if method == "POST" and "/photos" in path:
            return {"id": "fb-post-1"}
        if method == "GET":
            params = kwargs.get("params") or {}
            blob = f"{params.get('metric') or ''} {params.get('fields') or ''}"
            if "post_impressions" in blob or blob.strip().startswith("impressions"):
                import board_meta

                raise board_meta.MetaError("metric retired", status=400)
            if "post_media_view" in blob:
                return {"insights": {"data": [{"name": "post_media_view", "values": [{"value": 120}]}]}}
            if "views" in blob:
                rows = [
                    {"name": "views", "values": [{"value": 90}]},
                    {"name": "reach", "values": [{"value": 40}]},
                ]
                if "saved" in blob:
                    rows.append({"name": "saved", "values": [{"value": 3}]})
                return {"data": rows}
            if "insights" in path:
                return {"insights": {"page_media_view": 10}}
            return {"status_code": "FINISHED", "id": path}
        return {"id": "ok"}


class ContentTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        os.environ["META_PAGE_ID"] = "page-1"
        os.environ["META_IG_USER_ID"] = "ig-1"
        os.environ["META_BOARD_TOKEN"] = "token"  # nosec B105
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        self.addCleanup(lambda: os.environ.pop("META_PAGE_ID", None))
        self.addCleanup(lambda: os.environ.pop("META_IG_USER_ID", None))
        self.addCleanup(lambda: os.environ.pop("META_BOARD_TOKEN", None))
        self.settings = _enable_staff(self.table)
        board_store.save_staff_override(self.table, "content-marketer", {"isActive": True})
        self.graph = FakeGraph()
        graph_patch = patch("board_meta.graph", self.graph)
        graph_patch.start()
        self.addCleanup(graph_patch.stop)
        page_patch = patch("board_meta.page_id", lambda: "page-1")
        page_patch.start()
        self.addCleanup(page_patch.stop)
        ig_patch = patch("board_meta.ig_user_id", lambda: "ig-1")
        ig_patch.start()
        self.addCleanup(ig_patch.stop)

    def test_plan_json_creates_rows_and_approvals(self) -> None:
        freeze_board_daytime(self)
        # Noon HKT, a week out. validate_publish compares slotAt to the wall
        # clock, and the hold shifts any slot inside quiet hours [22, 8] HKT
        # to 08:00. Keeping the clock hour (now + 7 days) landed in that
        # window whenever CI ran after 14:00 UTC, so executeAt no longer
        # matched the slot.
        slot = (
            (datetime.now(board_hk.HKT) + timedelta(days=7))
            .replace(hour=12, minute=0, second=0, microsecond=0)
            .isoformat()
        )
        task = board_staff.create_task(
            self.table,
            self.settings,
            assignee="content-marketer",
            origin="duty",
            brief="Plan the week",
            deliverable_type="json",
            event_ref={"kind": "duty", "id": "content-plan:2026-09-10"},
            created_by="test",
            status="review",
        )
        items = []
        for i, channel in enumerate(["facebook"] * 7 + ["instagram"] * 7 + ["instagram_story"] * 7):
            items.append(
                {
                    "slotAt": slot,
                    "channel": channel,
                    "pillar": "activity spotlight",
                    "copyEn": f"Play {i}",
                    "copyZh": f"玩 {i}",
                    "hashtags": ["siutindei"],
                    "template": "spotlight",
                    "fields": {"title": f"Play {i}"},
                    "linkPath": "/activities",
                }
            )
        board_staff._blob_put(  # noqa: SLF001
            f"board/{BOARD_KEY}/staff/{task['taskId']}/deliverable.json",
            __import__("json").dumps({"items": items}).encode("utf-8"),
        )
        task["deliverableKey"] = f"board/{BOARD_KEY}/staff/{task['taskId']}/deliverable.json"
        board_store.put_task(self.table, task)
        out = board_content.on_plan_delivered(self.table, self.settings, task)
        self.assertEqual(out["items"], 21)
        rows = board_store.list_content(self.table, "creative")
        self.assertEqual(len(rows), 21)
        self.assertEqual(board_store.list_holds(self.table, "scheduled"), [])
        self.assertEqual([c for c in self.graph.calls if c[0] == "POST"], [])
        pending = [a for a in board_store.list_approvals(self.table) if a.get("status") == "pending"]
        self.assertEqual(len(pending), 21)
        self.assertEqual({a["op"] for a in pending}, {"content_publish"})
        fb = next(a for a in pending if a["arguments"]["channel"] == "facebook")
        board_tools.decide_approval(self.table, self.settings, fb["approvalId"], approve=True, owner_sub="owner-sub")
        holds = board_store.list_holds(self.table, "scheduled")
        self.assertEqual([h["classKey"] for h in holds], ["publish:facebook"])
        self.assertEqual(board_hk.parse_iso(holds[0]["executeAt"]), board_hk.parse_iso(slot))
        self.assertEqual([c for c in self.graph.calls if c[0] == "POST"], [])

    def test_publish_fakes_and_ig_cap(self) -> None:
        doc = board_content.upsert_item(
            self.table,
            {
                "channel": "facebook",
                "slotAt": board_store.now_iso(),
                "copyEn": "Hello",
                "copyZh": "你好",
                "template": "news",
                "fields": {"title": "Hello"},
            },
        )
        doc = board_content.render_item(self.table, doc)
        sent = board_content.publish(self.table, self.settings, doc["contentId"])
        self.assertTrue(sent.get("ok"))
        self.assertEqual(sent["platformPostId"], "fb-post-1")
        ig = board_content.upsert_item(
            self.table,
            {
                "channel": "instagram",
                "slotAt": board_store.now_iso(),
                "copyEn": "IG",
                "copyZh": "IG中",
                "template": "guide",
                "fields": {"title": "IG"},
            },
        )
        ig = board_content.render_item(self.table, ig)
        sent_ig = board_content.publish(self.table, self.settings, ig["contentId"])
        self.assertTrue(sent_ig.get("ok"))
        self.assertEqual(sent_ig["platformPostId"], "ig-pub-1")
        self.assertTrue(any(c[0] == "GET" and c[1] == "ig-create-1" for c in self.graph.calls))
        story = board_content.upsert_item(
            self.table,
            {"channel": "instagram_story", "copyEn": "Story", "template": "quote", "fields": {"title": "Story"}},
        )
        story = board_content.render_item(self.table, story)
        self.assertTrue(str(story["creativeKeys"][0]).endswith("/0.png"))
        self.assertTrue(str(story["creativeKeys"][0]).startswith(f"board/{BOARD_KEY}/content/"))
        self.assertEqual(len(story["creativeKeys"]), 1)
        sent_story = board_content.publish(self.table, self.settings, story["contentId"])
        self.assertTrue(sent_story.get("ok"))
        self.assertEqual(sent_story["platformPostId"], "ig-pub-1")
        self.assertTrue(
            any(
                c[1].endswith("/media") and (c[2].get("body") or {}).get("media_type") == "STORIES"
                for c in self.graph.calls
            )
        )
        capped = board_content.upsert_item(
            self.table,
            {
                "channel": "instagram",
                "slotAt": board_store.now_iso(),
                "copyEn": "IG2",
                "copyZh": "IG2中",
                "template": "guide",
                "fields": {"title": "IG2"},
            },
        )
        capped = board_content.render_item(self.table, capped)
        board_store.put_cache(self.table, f"igpublish:{board_hk.today_hkt()}", {"count": 25}, ttl_seconds=86400)
        refused = board_content.publish(self.table, self.settings, capped["contentId"])
        self.assertEqual(refused["error"], "ig daily cap reached")

    def test_publish_is_a_slow_op(self) -> None:
        # Instagram is two Graph calls plus Meta fetching the image; 10 seconds is not enough.
        self.assertEqual(
            board_tools.REGISTRY["content_publish"].timeout_seconds,
            board_tools.BOARD_TOOL_CALL_TIMEOUT_SLOW_SECONDS,
        )

    def _ig(self, copy: str) -> dict[str, Any]:
        doc = board_content.upsert_item(
            self.table,
            {
                "channel": "instagram",
                "slotAt": board_store.now_iso(),
                "copyEn": copy,
                "copyZh": "中",
                "template": "guide",
                "fields": {"title": copy},
            },
        )
        return board_content.render_item(self.table, doc)

    def test_missing_creation_id_is_reported_and_does_not_count(self) -> None:
        def graph(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
            self.graph.calls.append((method, path, kwargs))
            if method == "POST" and path.endswith("/media"):
                return {}
            return {"id": "unused"}

        ig = self._ig("No container")
        with patch("board_meta.graph", graph):
            sent = board_content.publish(self.table, self.settings, ig["contentId"])
        self.assertIn("creation id", sent["error"])
        self.assertNotIn("media id", sent["error"])
        self.assertEqual(board_content._ig_count(self.table), 0)
        self.assertFalse(any(path.endswith("/media_publish") for _method, path, _kwargs in self.graph.calls))

    def test_a_publish_with_no_media_id_still_counts_toward_the_cap(self) -> None:
        def graph(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
            self.graph.calls.append((method, path, kwargs))
            if method == "POST" and path.endswith("/media_publish"):
                return {}
            if method == "POST" and path.endswith("/media"):
                return {"id": "create-x"}
            if method == "GET":
                return {"status_code": "FINISHED"}
            return {"id": "unused"}

        ig = self._ig("No media id")
        with patch("board_meta.graph", graph):
            sent = board_content.publish(self.table, self.settings, ig["contentId"])
        self.assertEqual(sent["error"], "Instagram did not return a media id")
        self.assertEqual(board_content._ig_count(self.table), 1)

    def test_an_unreachable_publish_blocks_the_same_caption(self) -> None:
        import board_ig_publish
        import board_meta

        def graph(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
            self.graph.calls.append((method, path, kwargs))
            if method == "POST" and path.endswith("/media_publish"):
                raise board_meta.MetaError("Meta Graph unreachable: timed out")
            if method == "POST" and path.endswith("/media"):
                return {"id": "create-x"}
            if method == "GET":
                return {"status_code": "FINISHED"}
            return {}

        first = self._ig("Maybe live")
        with patch("board_meta.graph", graph):
            sent = board_content.publish(self.table, self.settings, first["contentId"])
            self.assertIn("unreachable", sent["error"])
            second = self._ig("Maybe live")
            again = board_content.publish(self.table, self.settings, second["contentId"])
        self.assertEqual(again["error"], board_ig_publish.AMBIGUOUS_ERROR)
        publishes = [path for _method, path, _kwargs in self.graph.calls if path.endswith("/media_publish")]
        self.assertEqual(len(publishes), 1)

    def test_assisted_and_readout_boost(self) -> None:
        doc = board_content.upsert_item(
            self.table,
            {
                "channel": "assisted_xiaohongshu",
                "slotAt": "2000-01-01T00:00:00+00:00",
                "copyZh": "小红书",
                "copyEn": "xhs",
                "template": "spotlight",
                "fields": {"title": "XHS"},
            },
            status="scheduled",
        )
        due = board_content.assisted_due(self.table, self.settings)
        self.assertEqual(due[0]["contentId"], doc["contentId"])
        posted = board_content.mark_posted(self.table, doc["contentId"])
        self.assertEqual(posted["platformPostId"], "manual")
        live = board_content.upsert_item(
            self.table,
            {"channel": "facebook", "copyEn": "Boost me", "template": "news", "fields": {"title": "Boost"}},
            status="published",
        )
        live["platformPostId"] = "fb-best"
        board_store.put_content(self.table, live)
        with patch.object(board_tools, "execute_call") as boost:
            perf = board_content.write_performance(self.table, self.settings)
        self.assertGreaterEqual(perf["updated"], 1)
        self.assertFalse(boost.called)
        self.assertIsNone(perf["boost"])
        stored = board_store.get_content(self.table, live["contentId"])
        assert stored is not None
        self.assertEqual(stored["performance"]["metrics"]["post_media_view"], 120)
        self.assertNotIn("reach", stored["performance"]["metrics"])
        fields = [kwargs.get("params", {}).get("fields", "") for _m, _p, kwargs in self.graph.calls]
        self.assertTrue(any("post_media_view" in str(item) for item in fields))
        self.assertFalse(any("post_impressions" in str(item) for item in fields))

    def test_a_failed_readout_is_a_gap_and_not_the_best_post(self) -> None:
        import board_config_gaps
        import board_meta

        live = board_content.upsert_item(
            self.table,
            {"channel": "facebook", "copyEn": "Unreadable", "template": "news", "fields": {"title": "Gap"}},
            status="published",
        )
        live["platformPostId"] = "fb-gap"
        board_store.put_content(self.table, live)

        def graph(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
            raise board_meta.MetaError("(#100) post_impressions retired", status=400)

        with (
            patch("board_meta.graph", graph),
            patch.object(board_tools, "execute_call") as boost,
        ):
            perf = board_content.write_performance(self.table, self.settings)
        self.assertEqual(perf["updated"], 1)
        self.assertFalse(boost.called)
        stored = board_store.get_content(self.table, live["contentId"])
        self.assertIsNotNone(stored)
        assert stored is not None
        self.assertTrue(stored["performance"]["metrics"]["unavailable"])
        self.assertNotIn("reach", stored["performance"]["metrics"])
        gaps = board_config_gaps.list_config_gaps(self.table)
        self.assertTrue(any(row.get("gapId") == "content:insights" for row in gaps))

    def test_one_failed_read_keeps_the_gap(self) -> None:
        import board_config_gaps
        import board_meta

        facebook = board_content.upsert_item(
            self.table,
            {"channel": "facebook", "copyEn": "Unreadable", "template": "news", "fields": {"title": "Gap"}},
            status="published",
        )
        facebook["platformPostId"] = "fb-gap"
        board_store.put_content(self.table, facebook)
        instagram = board_content.upsert_item(
            self.table,
            {"channel": "instagram", "copyEn": "Readable", "template": "news", "fields": {"title": "Reach"}},
            status="published",
        )
        instagram["platformPostId"] = "ig-ok"
        board_store.put_content(self.table, instagram)

        def graph(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
            if "fb-gap" in path:
                raise board_meta.MetaError("(#100) post_media_view refused", status=400)
            return self.graph(method, path, **kwargs)

        with patch("board_meta.graph", graph), patch.object(board_tools, "execute_call") as boost:
            board_content.write_performance(self.table, self.settings)
        self.assertFalse(boost.called)
        gaps = board_config_gaps.list_config_gaps(self.table)
        self.assertTrue(any(row.get("gapId") == "content:insights" for row in gaps))
        stored = board_store.get_content(self.table, instagram["contentId"])
        assert stored is not None
        self.assertEqual(stored["performance"]["metrics"]["reach"], 40)

    def test_a_story_read_omits_saved(self) -> None:
        story = board_content.upsert_item(
            self.table,
            {"channel": "instagram_story", "copyEn": "Story", "template": "news", "fields": {"title": "Story"}},
            status="published",
        )
        story["platformPostId"] = "ig-story-1"
        board_store.put_content(self.table, story)
        with patch.object(
            board_tools, "execute_call", return_value=board_tools.ToolOutcome(status="ok", result={}, summary="")
        ):
            board_content.write_performance(self.table, self.settings)
        metrics = [
            str((kwargs.get("params") or {}).get("metric") or "")
            for _method, path, kwargs in self.graph.calls
            if path.endswith("/insights")
        ]
        self.assertIn("views,reach", metrics)
        self.assertNotIn("views,reach,saved", metrics)

    def test_hold_classification(self) -> None:
        row = board_content.upsert_item(
            self.table, {"channel": "instagram", "copyEn": "x", "template": "news", "fields": {}}
        )
        ctx = board_tools.ToolContext(table=self.table, settings=self.settings, persona_id="cmo", kind="task")
        action, key = board_holds.classify(
            board_tools.REGISTRY["content_publish"],
            ctx,
            {"contentId": row["contentId"]},
            self.settings,
        )
        self.assertEqual(action, "publish")
        self.assertEqual(key, "publish:instagram")

    def test_veto_hold_marks_content_vetoed(self) -> None:
        doc = board_content.upsert_item(
            self.table,
            {
                "channel": "facebook",
                "slotAt": board_store.now_iso(),
                "copyEn": "Veto me",
                "template": "news",
                "fields": {"title": "Veto"},
            },
        )
        doc = board_content.render_item(self.table, doc)
        waiting = board_content.schedule_publish(self.table, self.settings, doc)
        self.assertFalse(waiting.get("holdId"))
        future = (datetime.now(board_hk.HKT) + timedelta(days=2)).replace(hour=12, minute=0, second=0, microsecond=0)
        board_tools.decide_approval(
            self.table,
            self.settings,
            str(waiting["approvalId"]),
            approve=True,
            owner_sub="owner-sub",
            arguments_override={"slotAt": future.isoformat()},
        )
        scheduled = board_store.get_content(self.table, doc["contentId"]) or {}
        hold_id = str(scheduled.get("holdId") or "")
        self.assertTrue(hold_id)
        with patch("board_budget.board_completion", side_effect=RuntimeError("no model")):
            board_holds.veto(self.table, hold_id, "owner", "not this one")
        latest = board_store.get_content(self.table, doc["contentId"])
        assert latest is not None
        self.assertEqual(latest["status"], "vetoed")
        lessons = board_store.list_lessons(self.table)
        self.assertTrue(lessons)

    def test_hashtags_string_is_split_not_spelled(self) -> None:
        self.assertEqual(
            board_content.coerce_hashtags("#小天地 #赤柱, Stanley"),
            ["#小天地", "#赤柱", "#Stanley"],
        )
        self.assertEqual(board_content.coerce_hashtags(["a", "#b"]), ["#a", "#b"])
        self.assertEqual(board_content.coerce_hashtags(None), [])
        doc = board_content.upsert_item(
            self.table,
            {"slotAt": "2026-11-11T02:00:00Z", "channel": "instagram", "hashtags": "#小天地 #赤柱"},
            status="drafted",
        )
        self.assertEqual(doc["hashtags"], ["#小天地", "#赤柱"])

    def test_delete_post_removes_facebook_post_and_refuses_instagram(self) -> None:
        fb = board_content.upsert_item(
            self.table,
            {"channel": "facebook", "slotAt": board_store.now_iso(), "copyZh": "赤柱", "fields": {"title": "赤柱"}},
        )
        board_content.publish(self.table, self.settings, fb["contentId"])
        deleted = board_content.delete_post(self.table, fb["contentId"])
        self.assertIn(("DELETE", "fb-post-1", {}), self.graph.calls)
        self.assertEqual(deleted["status"], "vetoed")
        self.assertEqual(deleted["deletedPostId"], "fb-post-1")
        self.assertEqual(deleted["platformPostId"], "")
        self.assertTrue(deleted["deletedAt"])
        with self.assertRaises(board_content.ContentError):
            board_content.delete_post(self.table, fb["contentId"])
        ig = board_content.upsert_item(
            self.table,
            {"channel": "instagram", "slotAt": board_store.now_iso(), "copyZh": "IG", "fields": {"title": "IG"}},
        )
        board_content.publish(self.table, self.settings, ig["contentId"])
        with self.assertRaises(board_content.ContentError) as ctx:
            board_content.delete_post(self.table, ig["contentId"])
        self.assertIn("Instagram", str(ctx.exception))
        self.assertEqual(_nn(board_store.get_content(self.table, ig["contentId"]))["status"], "published")

    def test_remove_item_keeps_a_live_published_post(self) -> None:
        import board_content_remove

        quiet = board_content.upsert_item(
            self.table,
            {"channel": "facebook", "slotAt": "2026-11-05T02:00:00Z", "copyEn": "Old"},
            status="published",
        )
        manual = board_content.upsert_item(
            self.table,
            {"channel": "instagram", "slotAt": "2026-11-06T02:00:00Z", "copyEn": "By hand"},
            status="published",
        )
        manual["platformPostId"] = "manual"
        board_store.put_content(self.table, manual)
        live = board_content.upsert_item(
            self.table,
            {"channel": "facebook", "slotAt": "2026-11-07T02:00:00Z", "copyEn": "Live"},
            status="published",
        )
        live["platformPostId"] = "fb-live"
        board_store.put_content(self.table, live)
        vetoed = board_content.upsert_item(
            self.table,
            {"channel": "instagram", "slotAt": "2026-11-08T02:00:00Z", "copyEn": "No"},
            status="vetoed",
        )
        vetoed["platformPostId"] = "ig-gone"
        board_store.put_content(self.table, vetoed)
        waiting = board_content.upsert_item(
            self.table,
            {"channel": "instagram_story", "slotAt": "2026-12-02T06:00:00Z", "copyEn": "Keep"},
            status="scheduled",
        )
        board_content_remove.remove_item(self.table, quiet["contentId"])
        board_content_remove.remove_item(self.table, manual["contentId"])
        board_content_remove.remove_item(self.table, vetoed["contentId"])
        self.assertIsNone(board_store.get_content(self.table, quiet["contentId"]))
        self.assertIsNone(board_store.get_content(self.table, manual["contentId"]))
        self.assertIsNone(board_store.get_content(self.table, vetoed["contentId"]))
        with self.assertRaises(board_content.ContentError):
            board_content_remove.remove_item(self.table, live["contentId"])
        self.assertEqual(_nn(board_store.get_content(self.table, live["contentId"]))["platformPostId"], "fb-live")
        with self.assertRaises(board_content.ContentError):
            board_content_remove.remove_item(self.table, waiting["contentId"])
        with self.assertRaises(KeyError):
            board_content_remove.remove_item(self.table, "missing")

    def test_remove_item_refuses_when_the_row_changes(self) -> None:
        import board_content_remove

        doc = board_content.upsert_item(
            self.table,
            {"channel": "facebook", "slotAt": "2026-11-05T02:00:00Z", "copyEn": "Old"},
            status="published",
        )
        original = self.table.delete_item

        def delete_item(
            Key: dict[str, Any],
            ConditionExpression: str | None = None,
            ExpressionAttributeNames: dict[str, str] | None = None,
            ExpressionAttributeValues: dict[str, Any] | None = None,
            **_: Any,
        ) -> dict[Any, Any]:
            row = self.table.items[self.table._key(Key)]
            row["status"] = "published"
            row["platformPostId"] = "fb-live"
            return original(
                Key,
                ConditionExpression=ConditionExpression,
                ExpressionAttributeNames=ExpressionAttributeNames,
                ExpressionAttributeValues=ExpressionAttributeValues,
            )

        self.table.delete_item = delete_item  # type: ignore[assignment]
        with self.assertRaises(board_content.ContentError) as ctx:
            board_content_remove.remove_item(self.table, doc["contentId"])
        self.assertIn("changed", str(ctx.exception))
        self.assertEqual(_nn(board_store.get_content(self.table, doc["contentId"]))["platformPostId"], "fb-live")

    def test_owner_jwt_removes_a_vetoed_row(self) -> None:
        doc = board_content.upsert_item(
            self.table,
            {"channel": "facebook", "slotAt": "2026-11-05T02:00:00Z", "copyEn": "Old"},
            status="vetoed",
        )
        status, body = self.call(f"/v1/admin/siutindei/board/content/{doc['contentId']}", "DELETE")
        self.assertEqual(status, 200, msg=body)
        self.assertEqual(body["ok"], True)
        self.assertIsNone(board_store.get_content(self.table, doc["contentId"]))

    def test_stage_items_are_merged_into_task_finish(self) -> None:
        task = board_staff.create_task(
            self.table,
            self.settings,
            assignee="content-marketer",
            origin="duty",
            brief="Plan the week in batches.",
            deliverable_type="json",
            event_ref={"kind": "duty", "id": "content-plan:2026-09-23"},
            created_by="test",
        )
        task["status"] = "running"
        board_store.put_task(self.table, task)
        board_store.claim_task_step(self.table, task["taskId"], 0)
        ctx = board_tools.ToolContext(
            table=self.table,
            settings=self.settings,
            persona_id="cmo",
            kind="task",
            task_id=task["taskId"],
            seat_id="content-marketer",
            actor="persona",
        )
        outcome = board_tools.execute_call(
            ctx,
            board_tools.REGISTRY["content_stage_items"],
            {
                "items": [
                    {
                        "slotAt": "2026-09-24T02:00:00Z",
                        "channel": "facebook",
                        "copyEn": "Play at the park",
                        "copyZh": "公園玩耍",
                        "fields": {"title": "Park day"},
                    }
                ]
            },
        )
        self.assertEqual(outcome.status, "ok", outcome.result)
        self.assertEqual(outcome.result["slots"][0]["channel"], "facebook")
        staged = board_content.load_staged_items(task["taskId"])
        self.assertEqual(staged[0]["fields"]["title"], "Park day")
        as_string = board_content.op_stage_items(
            ctx,
            {
                "items": [
                    {
                        "slotAt": "2026-09-25T02:00:00Z",
                        "channel": "instagram",
                        "copyEn": "Second slot",
                        "fields": '{"title": "From string"}',
                    }
                ]
            },
        )
        self.assertEqual(as_string["slots"][-1]["channel"], "instagram")
        staged = board_content.load_staged_items(task["taskId"])
        second = next(item for item in staged if item["channel"] == "instagram")
        self.assertEqual(second["fields"]["title"], "From string")
        with patch.object(board_async, "invoke_async", lambda payload, fallback=None: None):
            finished = board_staff.op_task_finish(
                ctx,
                {
                    "summary": "Week staged",
                    "deliverableType": "json",
                    "deliverable": '{"items":[]}',
                    "evidence": [],
                    "confidence": "medium",
                },
            )
        self.assertEqual(finished["status"], "review")
        raw = board_staff.read_deliverable(_nn(board_store.get_task(self.table, task["taskId"])))
        self.assertIn("Play at the park", raw)
        self.assertIn("facebook", raw)

    def test_plan_sentence_follows_per_week_and_a_pause_skips_the_duty(self) -> None:
        import board_content_pause

        sentence = board_content_pause.social_sentence(board_content.content_cfg(self.settings))
        self.assertEqual(
            sentence,
            "Social week is 21 items (7 facebook, 7 instagram, 7 instagram_story); seo items are extra.",
        )
        bounds = dict(self.settings["boundaries"])
        content = dict(bounds["content"])
        content["perWeek"] = {"facebook": 0, "instagram": 0, "instagram_story": 0, "seo": 0}
        bounds["content"] = content
        paused = {**self.settings, "boundaries": bounds}
        self.assertIsNone(board_content.plan_week(self.table, paused))

    def test_readout_skips_a_week_with_nothing_published(self) -> None:
        board_store.save_staff_override(self.table, "growth-specialist", {"isActive": True})
        self.assertIsNone(board_content.weekly_readout(self.table, self.settings))
        updates = board_store.list_updates(self.table, limit=20)
        self.assertFalse(any("content-readout" in str(row.get("text") or "") for row in updates))
        board_store.put_content(
            self.table,
            {
                "contentId": "published-1",
                "status": "published",
                "channel": "facebook",
                "slotAt": "2026-11-20T02:00:00Z",
                "publishedAt": board_store.now_iso(),
            },
        )
        self.assertIsNone(board_content.weekly_readout(self.table, self.settings))
        updates = board_store.list_updates(self.table, limit=20)
        self.assertTrue(any("content-readout" in str(row.get("text") or "") for row in updates))

    def test_a_new_post_is_visible_behind_a_long_archive(self) -> None:
        import board_content_pause

        for index in range(90):
            board_store.put_content(
                self.table,
                {
                    "contentId": f"old-{index}",
                    "status": "published",
                    "channel": "facebook",
                    "slotAt": f"2020-01-01T00:{index // 60:02d}:{index % 60:02d}Z",
                    "publishedAt": "2020-01-01T00:00:00Z",
                },
            )
        board_store.put_content(
            self.table,
            {
                "contentId": "new-post",
                "status": "published",
                "channel": "facebook",
                "slotAt": board_store.now_iso(),
                "publishedAt": board_store.now_iso(),
            },
        )
        self.assertTrue(board_content_pause.published_recently(self.table))


if __name__ == "__main__":
    unittest.main()

from typing import TypeVar

_T = TypeVar("_T")


def _nn(value: _T | None) -> _T:
    assert value is not None
    return value
