"""Facebook and Instagram posts go out only from a founder decision."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import patch

import board_breakers
import board_content
import board_hk
import board_holds
import board_lessons
import board_publish_gate
import board_store
import board_tools
from test_board import BoardTestCase, freeze_board_daytime
from test_board_content import FakeGraph

PAST = "2020-01-01T00:00:00Z"
FAR = "2099-01-01T00:00:00Z"


def _settings(table: Any, *, staff: bool = True) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": staff})
    settings["tools"]["globalMode"] = "act"
    return board_store.save_settings(table, settings)


def _pending(table: Any) -> list[dict[str, Any]]:
    return [a for a in board_store.list_approvals(table) if a.get("status") == "pending"]


class GateTestCase(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        freeze_board_daytime(self)
        env = {
            "BOARD_STAFF_ENABLED": "true",
            "META_PAGE_ID": "page-1",
            "META_IG_USER_ID": "ig-1",
            "META_BOARD_TOKEN": "token",  # nosec B105
        }
        env_patch = patch.dict("os.environ", env, clear=False)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        self.settings = _settings(self.table)
        board_store.save_staff_override(self.table, "content-marketer", {"isActive": True})
        self.graph = FakeGraph()
        for target, value in (
            ("board_meta.graph", self.graph),
            ("board_meta.page_id", lambda: "page-1"),
            ("board_meta.ig_user_id", lambda: "ig-1"),
        ):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _slot(self, days: int) -> str:
        when = datetime.now(board_hk.HKT) + timedelta(days=days)
        return when.replace(hour=12, minute=0, second=0, microsecond=0).isoformat()

    def _item(
        self, *, channel: str = "facebook", days: int = 3, copy: str = "Pottery on Stanley Main Street"
    ) -> dict[str, Any]:
        doc = board_content.upsert_item(
            self.table,
            {
                "channel": channel,
                "slotAt": self._slot(days),
                "copyEn": copy,
                "copyZh": "赤柱大街陶藝班",
                "template": "spotlight",
                "fields": {"title": "Pottery for ages 4 to 8"},
                "linkPath": "/activities",
            },
        )
        doc = board_content.render_item(self.table, doc)
        return board_content.schedule_publish(self.table, self.settings, doc)

    def _approve(self, approval_id: str, **kwargs: Any) -> dict[str, Any]:
        return board_tools.decide_approval(
            self.table, self.settings, approval_id, approve=True, owner_sub="owner-sub", **kwargs
        )

    def _run_due(self) -> int:
        for hold in board_store.list_holds(self.table, "scheduled"):
            hold["executeAt"] = PAST
            board_store.put_hold(self.table, hold)
        return board_holds.execute_due(self.table, board_store.load_settings(self.table), FAR)

    def _published(self) -> list[str]:
        return [path for method, path, _ in self.graph.calls if method == "POST"]


class RequestTests(GateTestCase):
    def test_a_calendar_item_waits_in_approvals_with_its_preview(self) -> None:
        doc = self._item()
        self.assertEqual(board_store.list_holds(self.table, "scheduled"), [])
        self.assertEqual(self._published(), [])
        pending = _pending(self.table)
        self.assertEqual(len(pending), 1)
        approval = pending[0]
        self.assertEqual(approval["op"], "content_publish")
        preview = approval["preview"]
        self.assertEqual(preview["kind"], "social")
        self.assertEqual(preview["contentId"], doc["contentId"])
        self.assertEqual(preview["channel"], "facebook")
        self.assertIn("Pottery on Stanley Main Street", preview["caption"])
        self.assertEqual(preview["slotAt"], doc["slotAt"])
        self.assertEqual(preview["creativeCount"], 2)
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "creative")
        self.assertEqual(row["approvalId"], approval["approvalId"])
        self.assertEqual(board_content.public_row(row)["approvalId"], approval["approvalId"])

    def test_ad_hoc_posts_and_stories_are_approvals_with_staff_on(self) -> None:
        ctx = board_tools.ToolContext(table=self.table, settings=self.settings, persona_id="cmo", display_name="CMO")
        for name, args in (
            ("meta_propose_post", {"message": "Saturday at Stanley Plaza", "reason": "spotlight"}),
            ("meta_propose_story", {"imageUrl": "https://assets.example/a.png", "reason": "story"}),
        ):
            outcome = board_tools.execute_call(ctx, board_tools.REGISTRY[name], args)
            self.assertEqual(outcome.status, "pending_approval", name)
        self.assertEqual(board_store.list_holds(self.table, "scheduled"), [])
        self.assertEqual(self._published(), [])

    def test_a_hold_setting_of_zero_does_not_open_the_gate(self) -> None:
        self.settings["boundaries"]["holds"]["publish"] = 0
        self.settings["boundaries"]["holdOverrides"]["publish:facebook"] = 0
        self.settings = board_store.save_settings(self.table, self.settings)
        self._item()
        self.assertEqual(len(_pending(self.table)), 1)
        self.assertEqual(self._published(), [])

    def test_the_publish_functions_refuse_anyone_but_the_founder(self) -> None:
        doc = self._item()
        for actor in ("persona", "hold"):
            ctx = board_tools.ToolContext(
                table=self.table, settings=self.settings, persona_id="cmo", actor=actor, internal=True
            )
            for name, args in (
                ("content_publish", {"contentId": doc["contentId"]}),
                ("meta_propose_post", {"message": "x"}),
                ("meta_propose_story", {"imageUrl": "https://assets.example/a.png"}),
            ):
                result = board_tools.REGISTRY[name].run(ctx, args)
                self.assertEqual(result, {"error": board_publish_gate.NEEDS_APPROVAL}, f"{actor} {name}")
        self.assertEqual(self._published(), [])

    def test_a_full_approval_queue_is_recorded_on_the_item(self) -> None:
        with patch.object(
            board_tools, "create_approval", side_effect=board_tools.ToolPermissionError("Too many pending approvals")
        ):
            doc = self._item()
        self.assertEqual(doc["status"], "creative")
        self.assertIn("Too many pending approvals", doc["lastError"])


class DecisionTests(GateTestCase):
    def test_approving_before_the_slot_schedules_it_and_the_slot_publishes(self) -> None:
        doc = self._item()
        approval = _pending(self.table)[0]
        decided = self._approve(approval["approvalId"])
        self.assertEqual(decided["status"], "executed")
        self.assertTrue(decided["result"]["scheduled"])
        self.assertEqual(self._published(), [])
        holds = board_store.list_holds(self.table, "scheduled")
        self.assertEqual(len(holds), 1)
        hold = holds[0]
        self.assertEqual(hold["approvedBy"], "owner-sub")
        self.assertEqual(hold["approvalId"], approval["approvalId"])
        self.assertEqual(hold["classKey"], "publish:facebook")
        self.assertEqual(board_hk.parse_iso(hold["executeAt"]), board_hk.parse_iso(doc["slotAt"]))
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "scheduled")
        self.assertEqual(row["holdId"], hold["holdId"])
        self.assertEqual(self._run_due(), 1)
        self.assertEqual(self._published(), ["page-1/photos"])
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "published")
        stored = board_store.get_hold(self.table, hold["holdId"])
        assert stored is not None
        self.assertEqual(stored["status"], "executed")

    def test_approving_after_the_slot_publishes_now(self) -> None:
        doc = self._item(channel="instagram", days=0)
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        approval = _pending(self.table)[0]
        past = board_hk.to_iso(datetime.now(board_hk.HKT) - timedelta(hours=2))
        decided = self._approve(approval["approvalId"], arguments_override={"slotAt": past})
        self.assertEqual(decided["status"], "executed")
        self.assertEqual(self._published(), ["ig-1/media", "ig-1/media_publish"])
        self.assertEqual(board_store.list_holds(self.table, "scheduled"), [])
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "published")

    def test_rejecting_vetoes_the_item_and_keeps_the_note_as_a_lesson(self) -> None:
        doc = self._item()
        approval = _pending(self.table)[0]
        with patch("board_budget.board_completion", side_effect=AssertionError("no model call in a decision")):
            board_tools.decide_approval(
                self.table,
                self.settings,
                approval["approvalId"],
                approve=False,
                owner_sub="owner-sub",
                note="Name the real studio and its price.",
            )
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "vetoed")
        self.assertIn("Name the real studio", row["lastError"])
        self.assertEqual(self._run_due(), 0)
        self.assertEqual(self._published(), [])
        lessons = [
            row for row in board_lessons.list_lessons(self.table) if row.get("sourceRef") == approval["approvalId"]
        ]
        self.assertEqual(len(lessons), 1)
        self.assertEqual(lessons[0]["instruction"], "Name the real studio and its price.")
        self.assertEqual(lessons[0]["subject"], "content-marketer")
        self.assertFalse(lessons[0]["confirmed"])

    def test_an_expired_approval_vetoes_the_item_without_a_lesson(self) -> None:
        doc = self._item()
        expired = board_tools.expire_stale_approvals(self.table, self.settings, FAR)
        self.assertEqual(expired, 1)
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "vetoed")
        self.assertEqual(board_lessons.list_lessons(self.table), [])

    def test_content_rewritten_before_approval_is_refused_and_the_card_redrawn(self) -> None:
        doc = self._item()
        first = _pending(self.table)[0]
        board_content.upsert_item(self.table, {"contentId": doc["contentId"], "copyEn": "Free trial at Harbour Studio"})
        decided = self._approve(first["approvalId"])
        self.assertEqual(decided["status"], "failed")
        self.assertIn("changed after it was proposed", decided["errorMessage"])
        self.assertEqual(board_store.list_holds(self.table, "scheduled"), [])
        self.assertEqual(self._published(), [])
        pending = _pending(self.table)
        self.assertEqual(len(pending), 1)
        self.assertNotEqual(pending[0]["approvalId"], first["approvalId"])
        self.assertIn("Free trial at Harbour Studio", pending[0]["preview"]["caption"])
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "creative")
        self.assertEqual(row["approvalId"], pending[0]["approvalId"])
        self.assertIn("changed after it was proposed", row["lastError"])
        self.assertEqual(self._approve(pending[0]["approvalId"])["status"], "executed")
        self.assertEqual(len(board_store.list_holds(self.table, "scheduled")), 1)

    def test_the_founders_edit_before_approval_redraws_the_card(self) -> None:
        doc = self._item()
        approval = _pending(self.table)[0]
        board_content.owner_put(self.table, doc["contentId"], {"copyEn": "Pottery, ages 4 to 8, HK$280"})
        redrawn = board_store.get_approval(self.table, approval["approvalId"])
        assert redrawn is not None
        self.assertEqual(redrawn["status"], "pending")
        self.assertIn("HK$280", redrawn["preview"]["caption"])
        self.assertNotEqual(redrawn["preview"]["digest"], approval["preview"]["digest"])
        self.assertEqual(self._approve(approval["approvalId"])["status"], "executed")
        self.assertEqual(len(board_store.list_holds(self.table, "scheduled")), 1)

    def test_the_card_shows_the_channel_the_item_will_be_posted_to(self) -> None:
        doc = self._item(channel="facebook")
        ctx = board_tools.ToolContext(table=self.table, settings=self.settings, persona_id="cmo")
        card = board_publish_gate.preview(ctx, {"contentId": doc["contentId"], "channel": "instagram_story"})
        assert card is not None
        self.assertEqual(card["channel"], "facebook")

    def test_the_digest_follows_what_the_post_shows_and_nothing_else(self) -> None:
        row = {"channel": "facebook", "pillar": "neighbourhood", "copyEn": "a", "fields": {"title": "t"}}
        base = board_publish_gate.content_digest(row)
        for key, value in (
            ("channel", "instagram"),
            ("pillar", "offer"),
            ("copyEn", "b"),
            ("copyZh", "赤柱"),
            ("hashtags", ["stanley"]),
            ("template", "list"),
            ("fields", {"title": "u"}),
            ("linkPath", "/en/activities"),
        ):
            self.assertNotEqual(board_publish_gate.content_digest({**row, key: value}), base, key)
        for key, value in (("slotAt", FAR), ("status", "scheduled"), ("lastError", "x")):
            self.assertEqual(board_publish_gate.content_digest({**row, key: value}), base, key)

    def test_a_veto_after_approval_still_stops_the_post(self) -> None:
        doc = self._item()
        self._approve(_pending(self.table)[0]["approvalId"])
        hold = board_store.list_holds(self.table, "scheduled")[0]
        with patch("board_budget.board_completion", side_effect=RuntimeError("no model")):
            board_holds.veto(self.table, hold["holdId"], "owner-sub", "changed my mind")
        self.assertEqual(self._run_due(), 0)
        self.assertEqual(self._published(), [])
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "vetoed")


class SlotTests(GateTestCase):
    def test_a_hold_nobody_approved_goes_to_approvals_instead_of_out(self) -> None:
        doc = board_content.render_item(
            self.table,
            board_content.upsert_item(
                self.table, {"channel": "facebook", "slotAt": board_store.now_iso(), "copyEn": "Old plan"}
            ),
        )
        ctx = board_tools.ToolContext(
            table=self.table,
            settings=self.settings,
            persona_id="cmo",
            display_name="CMO",
            kind="task",
            seat_id="content-marketer",
        )
        legacy = board_holds.create_hold(
            ctx,
            board_tools.REGISTRY["content_publish"],
            {"contentId": doc["contentId"], "slotAt": doc["slotAt"], "channel": "facebook", "reason": "calendar slot"},
            action_class="publish",
            class_key="publish:facebook",
            hours=24,
            summary="Published a calendar item",
        )
        story = board_holds.create_hold(
            ctx,
            board_tools.REGISTRY["meta_propose_story"],
            {"imageUrl": "https://assets.example/a.png", "reason": "story"},
            action_class="publish",
            class_key="publish:instagram",
            hours=24,
            summary="Propose Instagram story",
        )
        self.assertEqual(self._run_due(), 2)
        self.assertEqual(self._published(), [])
        for hold in (legacy, story):
            stored = board_store.get_hold(self.table, hold["holdId"])
            assert stored is not None
            self.assertEqual(stored["status"], "failed")
            self.assertIn("approval", stored["result"]["error"])
        self.assertEqual(sorted(a["op"] for a in _pending(self.table)), ["content_publish", "meta_propose_story"])
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "creative")
        self.assertTrue(row["approvalId"])

    def test_content_rewritten_after_approval_goes_back_to_approvals(self) -> None:
        doc = self._item()
        self._approve(_pending(self.table)[0]["approvalId"])
        board_content.upsert_item(
            self.table, {"contentId": doc["contentId"], "copyEn": "Stanley's best coding class"}, status="scheduled"
        )
        self.assertEqual(self._run_due(), 1)
        self.assertEqual(self._published(), [])
        pending = _pending(self.table)
        self.assertEqual(len(pending), 1)
        self.assertIn("Stanley's best coding class", pending[0]["preview"]["caption"])
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "creative")
        self.assertIn("changed after", row["lastError"])

    def test_the_founders_own_edit_after_approval_still_publishes(self) -> None:
        doc = self._item()
        self._approve(_pending(self.table)[0]["approvalId"])
        board_content.owner_put(self.table, doc["contentId"], {"copyEn": "Pottery, ages 4 to 8, HK$280"})
        self.assertEqual(self._run_due(), 1)
        self.assertEqual(self._published(), ["page-1/photos"])
        message = self.graph.calls[-1][2]["body"]["message"]
        self.assertIn("HK$280", message)

    def test_a_founder_edit_does_not_revive_an_approval_someone_else_broke(self) -> None:
        doc = self._item()
        self._approve(_pending(self.table)[0]["approvalId"])
        board_content.upsert_item(
            self.table,
            {"contentId": doc["contentId"], "fields": {"title": "Voted best in Hong Kong"}},
            status="scheduled",
        )
        board_content.owner_put(self.table, doc["contentId"], {"copyEn": "Pottery, ages 4 to 8, HK$280"})
        self.assertEqual(self._run_due(), 1)
        self.assertEqual(self._published(), [])
        self.assertEqual(len(_pending(self.table)), 1)

    def test_a_lower_level_keeps_an_approved_post_but_a_switch_stops_it(self) -> None:
        self._item()
        self._approve(_pending(self.table)[0]["approvalId"])
        self.settings["tools"]["matrix"]["content"]["cmo"] = "propose"
        self.settings = board_store.save_settings(self.table, self.settings)
        self.assertEqual(self._run_due(), 1)
        self.assertEqual(self._published(), ["page-1/photos"])

        for label, change in (
            ("read-only", lambda s: s["tools"].update(globalMode="readOnly")),
            ("tools off", lambda s: s["tools"].update(enabled=False)),
            ("breaker", lambda s: board_breakers.trip(self.table, "channel:content", "paused")),
        ):
            self.settings = _settings(self.table)
            self.settings["tools"]["enabled"] = True
            self.settings = board_store.save_settings(self.table, self.settings)
            board_breakers.reset(self.table, "channel:content", "test")
            self.graph.calls.clear()
            doc = self._item(copy=f"Second post {label}")
            pending = [a for a in _pending(self.table) if a["arguments"]["contentId"] == doc["contentId"]]
            self._approve(pending[0]["approvalId"])
            change(self.settings)
            board_store.save_settings(self.table, self.settings)
            self.assertEqual(self._run_due(), 1, label)
            self.assertEqual(self._published(), [], label)
            row = board_store.get_content(self.table, doc["contentId"])
            assert row is not None
            self.assertEqual(row["status"], "failed", label)
            self.assertTrue(row["lastError"], label)

    def test_a_publish_error_at_the_slot_is_shown_on_the_item(self) -> None:
        doc = self._item()
        self._approve(_pending(self.table)[0]["approvalId"])
        import board_meta

        with patch("board_meta.graph", side_effect=board_meta.MetaError("(#100) Invalid parameter")):
            self.assertEqual(self._run_due(), 1)
        row = board_store.get_content(self.table, doc["contentId"])
        assert row is not None
        self.assertEqual(row["status"], "failed")
        self.assertIn("Invalid parameter", row["lastError"])


if __name__ == "__main__":
    unittest.main()
