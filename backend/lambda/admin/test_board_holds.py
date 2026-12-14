"""Unit tests for Executive Board hold windows (WP2)."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from typing import Any
from unittest.mock import patch

import board_holds
import board_store
import board_tools
from contract_constants import (
    BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS,
    BOARD_STAFF_RAMP_MIN_ACTIONS,
)
from test_board import BoardTestCase, freeze_board_daytime
from test_board_tools import ToolsTestCase


def _enable_staff(table: Any, **staff: Any) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True, **staff})
    settings["tools"]["globalMode"] = "act"
    return board_store.save_settings(table, settings)


def _ctx(table: Any, settings: dict[str, Any], persona: str = "cmo") -> board_tools.ToolContext:
    return board_tools.ToolContext(
        table=table,
        settings=settings,
        persona_id=persona,
        display_name=persona.upper(),
        kind="chat",
        actor="persona",
    )


def _op(name: str) -> board_tools.ToolOp:
    return board_tools.REGISTRY[name]


class ClassifyTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.settings = board_store.default_settings()
        self.ctx = board_tools.ToolContext(
            table=self.table,
            settings=self.settings,
            persona_id="cmo",
            display_name="CMO",
        )

    def _cls(self, name: str, args: dict[str, Any] | None = None) -> tuple[str, str]:
        return board_holds.classify(_op(name), self.ctx, args or {}, self.settings)

    def test_classification_table(self) -> None:
        self.assertEqual(self._cls("staff_assign"), ("internal", "internal"))
        self.assertEqual(self._cls("task_note"), ("internal", "internal"))
        self.assertEqual(self._cls("board_add_action"), ("internal", "internal"))
        self.assertEqual(self._cls("github_create_issue"), ("internal", "internal"))
        self.assertEqual(self._cls("github_comment_issue"), ("internal", "internal"))
        self.assertEqual(self._cls("github_set_labels"), ("internal", "internal"))
        self.assertEqual(self._cls("code_close_pr", {"prNumber": 7, "reason": "Veto."}), ("code_close", "code_close"))
        self.assertEqual(self._cls("product_flag_listing"), ("internal", "internal"))
        self.assertEqual(self._cls("security_open_remediation"), ("internal", "internal"))
        self.assertEqual(self._cls("aws_propose_budget_alert"), ("internal", "internal"))
        self.assertEqual(self._cls("finance_draft_invoice"), ("internal", "internal"))
        self.assertEqual(self._cls("finance_propose_price_change"), ("internal", "internal"))
        self.assertEqual(self._cls("finance_record_manual_payment"), ("internal", "internal"))
        self.assertEqual(self._cls("finance_match_payment"), ("internal", "internal"))
        self.assertEqual(self._cls("mail_reply"), ("inbound_reply", "inbound_reply:mail"))
        self.assertEqual(self._cls("meta_reply_comment"), ("inbound_reply", "inbound_reply:meta"))
        self.assertEqual(self._cls("meta_reply_dm"), ("inbound_reply", "inbound_reply:meta"))
        self.assertEqual(self._cls("meta_reply_whatsapp"), ("inbound_reply", "inbound_reply:whatsapp"))
        self.assertEqual(self._cls("stores_reply_review"), ("inbound_reply", "inbound_reply:stores"))
        self.assertEqual(
            self._cls("mail_send", {"to": "stranger@example.com"}), ("cold_outreach", "cold_outreach:unknown")
        )
        self.assertEqual(
            self._cls("mail_forward", {"to": "stranger@example.com"}), ("cold_outreach", "cold_outreach:unknown")
        )
        self.assertEqual(
            self._cls("finance_send_invoice", {"to": "stranger@example.com"}),
            ("cold_outreach", "cold_outreach:unknown"),
        )
        self.assertEqual(
            self._cls("finance_send_reminder", {"to": "stranger@example.com"}),
            ("cold_outreach", "cold_outreach:unknown"),
        )
        self.assertEqual(
            self._cls("meta_relay_lead", {"to": "stranger@example.com"}), ("cold_outreach", "cold_outreach:unknown")
        )
        self.assertEqual(self._cls("meta_propose_post"), ("publish", "publish:facebook"))
        self.assertEqual(self._cls("meta_propose_story"), ("publish", "publish:instagram"))
        self.assertEqual(self._cls("stores_draft_release_notes"), ("publish", "publish:stores"))
        self.assertEqual(self._cls("meta_create_ad_set"), ("spend", "spend:meta"))
        self.assertEqual(self._cls("meta_boost_post"), ("spend", "spend:meta"))
        self.assertEqual(
            self._cls("catalog_import", {"taskId": "task-1", "reason": "import Eastern"}),
            ("catalog_import", "catalog_import"),
        )
        self.assertEqual(
            self._cls("catalog_bulk_import", {"source": "lcsd", "reason": "Import the batch."}),
            ("catalog_import", "catalog_import"),
        )


class HoldHoursTests(BoardTestCase):
    def test_override_and_breaker_default(self) -> None:
        settings = _enable_staff(self.table)
        settings["boundaries"]["holdOverrides"]["publish:facebook"] = 0
        board_store.save_settings(self.table, settings)
        self.assertEqual(board_holds.hold_hours(self.table, settings, "publish", "publish:facebook"), 0)
        board_store.put_breaker(self.table, "publish", {"tripped": True, "reason": "test"})
        self.assertEqual(board_holds.hold_hours(self.table, settings, "publish", "publish:facebook"), 24)


class ExecuteCallHoldTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))

    def test_act_write_with_hold_hours_is_held_not_approval(self) -> None:
        settings = _enable_staff(self.table)
        settings["boundaries"]["holds"]["internal"] = 24
        settings = board_store.save_settings(self.table, settings)
        outcome = board_tools.execute_call(
            _ctx(self.table, settings, "ceo"),
            _op("board_add_action"),
            {"title": "Call ten providers", "detail": "Book the calls.", "priority": "now", "reason": "pipeline"},
        )
        self.assertEqual(outcome.status, "held")
        self.assertTrue(outcome.result.get("holdId"))
        self.assertIn("unless vetoed", outcome.summary)
        holds = board_store.list_holds(self.table, "scheduled")
        self.assertEqual(len(holds), 1)
        self.assertEqual(holds[0]["op"], "board_add_action")
        self.assertEqual(holds[0]["actionClass"], "internal")
        approvals = [a for a in board_store.list_approvals(self.table) if a.get("status") == "pending"]
        self.assertEqual(approvals, [])

    def test_a_social_post_is_an_approval_even_at_act_with_staff_on(self) -> None:
        settings = _enable_staff(self.table)
        outcome = board_tools.execute_call(
            _ctx(self.table, settings, "cmo"),
            _op("meta_propose_post"),
            {"message": "Saturday swim at Stanley Main Beach", "reason": "weekly spotlight"},
        )
        self.assertEqual(outcome.status, "pending_approval")
        self.assertEqual(board_store.list_holds(self.table, "scheduled"), [])

    def test_mail_to_an_unknown_alias_errors_before_a_hold_is_created(self) -> None:
        settings = _enable_staff(self.table)
        settings["boundaries"]["holds"]["outbound_mail"] = 2
        settings["tools"]["allowList"] = ["@example.com"]
        board_store.save_settings(self.table, settings)
        outcome = board_tools.execute_call(
            _ctx(self.table, settings, "cmo"),
            _op("mail_send"),
            {
                "fromMailbox": "hello@siutindei.com",
                "to": ["contact#12345"],
                "subject": "Partnership",
                "body": "Hello",
                "reason": "outreach",
            },
        )
        self.assertEqual(outcome.status, "error")
        self.assertIn("Unknown contact", str(outcome.result.get("error") or ""))
        self.assertEqual(board_store.list_holds(self.table, "scheduled"), [])
        approvals = [a for a in board_store.list_approvals(self.table) if a.get("status") == "pending"]
        self.assertEqual(approvals, [])

    def test_staff_off_keeps_always_propose_as_approval(self) -> None:
        settings = board_store.load_settings(self.table)
        settings["tools"]["globalMode"] = "act"
        board_store.save_settings(self.table, settings)
        outcome = board_tools.execute_call(
            _ctx(self.table, settings, "cmo"),
            _op("meta_propose_post"),
            {"message": "x", "reason": "test"},
        )
        self.assertEqual(outcome.status, "pending_approval")

    def test_hold_zero_still_executes_or_approves(self) -> None:
        settings = _enable_staff(self.table)
        settings["boundaries"]["holds"]["internal"] = 0
        board_store.save_settings(self.table, settings)
        outcome = board_tools.execute_call(
            _ctx(self.table, settings, "ceo"),
            _op("board_add_action"),
            {
                "title": "Pick a launch date",
                "detail": "Calendar it.",
                "priority": "now",
                "reason": "needed",
            },
        )
        self.assertEqual(outcome.status, "ok")
        self.assertEqual(board_store.list_holds(self.table, "scheduled"), [])

    def test_quiet_hours_shift_to_next_morning(self) -> None:
        settings = _enable_staff(self.table)
        settings["boundaries"]["holds"]["publish"] = 24
        board_store.save_settings(self.table, settings)
        frozen = datetime(2026, 9, 10, 15, 0, tzinfo=timezone.utc)  # 23:00 HKT
        with patch("board_holds.datetime") as dt:
            dt.now.return_value = frozen
            dt.side_effect = lambda *a, **k: datetime(*a, **k)
            doc = board_holds.create_hold(
                _ctx(self.table, settings, "cmo"),
                _op("meta_propose_post"),
                {"message": "x", "reason": "t"},
                action_class="publish",
                class_key="publish:facebook",
                hours=24,
                summary="Propose Page post",
            )
        # 15:00 UTC + 24h = 23:00 HKT next day → quiet → 08:00 HKT after that = 00:00 UTC Sep 12
        self.assertTrue(doc["executeAt"].startswith("2026-09-12T00:00:00"))


class ExecuteDueAndVetoTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))

    def _scheduled_action(self) -> dict[str, Any]:
        settings = _enable_staff(self.table)
        settings["boundaries"]["holds"]["internal"] = 24
        settings = board_store.save_settings(self.table, settings)
        outcome = board_tools.execute_call(
            _ctx(self.table, settings, "ceo"),
            _op("board_add_action"),
            {
                "title": "Call ten providers",
                "detail": "Book the calls.",
                "priority": "now",
                "reason": "pipeline",
            },
        )
        self.assertEqual(outcome.status, "held")
        hold = board_store.get_hold(self.table, outcome.result["holdId"])
        assert hold is not None
        hold["executeAt"] = "2020-01-01T00:00:00Z"
        board_store.put_hold(self.table, hold)
        return hold

    def test_execute_due_fails_closed_code_merge(self) -> None:
        settings = _enable_staff(self.table)
        hold = {
            "holdId": "h-merge-closed",
            "status": "scheduled",
            "op": "code_merge_staging",
            "actionClass": "code_staging",
            "classKey": "code_staging",
            "arguments": {"prNumber": 7, "kind": "feature"},
            "executeAt": "2020-01-01T00:00:00Z",
            "personaId": "cto",
            "createdAt": board_store.now_iso(),
        }
        board_store.put_hold(self.table, hold)
        with patch("board_code._get_pr", return_value={"number": 7, "state": "closed", "merged": False}):
            ran = board_holds.execute_due(self.table, settings, "2026-09-16T00:00:00Z")
        self.assertEqual(ran, 1)
        stored = board_store.get_hold(self.table, "h-merge-closed")
        assert stored is not None
        self.assertEqual(stored["status"], "failed")
        self.assertIn("not open", str((stored.get("result") or {}).get("error") or ""))

    def test_execute_due_runs_through_execute_call(self) -> None:
        hold = self._scheduled_action()
        settings = board_store.load_settings(self.table)
        ran = board_holds.execute_due(self.table, settings, "2026-09-10T00:00:00Z")
        self.assertEqual(ran, 1)
        stored = board_store.get_hold(self.table, hold["holdId"])
        assert stored is not None
        self.assertEqual(stored["status"], "executed")
        actions = board_store.list_actions(self.table)
        self.assertTrue(any("Call ten providers" in str(a.get("title") or "") for a in actions))

    def test_veto_prevents_execution(self) -> None:
        hold = self._scheduled_action()
        board_holds.veto(self.table, hold["holdId"], "owner", "not this week")
        settings = board_store.load_settings(self.table)
        ran = board_holds.execute_due(self.table, settings, "2026-09-10T00:00:00Z")
        self.assertEqual(ran, 0)
        stored = board_store.get_hold(self.table, hold["holdId"])
        assert stored is not None
        self.assertEqual(stored["status"], "vetoed")
        self.assertEqual(board_store.list_actions(self.table), [])

    def test_veto_class_today(self) -> None:
        hold = self._scheduled_action()
        vetoed = board_holds.veto_class_today(self.table, hold["classKey"], "owner")
        self.assertEqual(len(vetoed), 1)
        self.assertEqual(vetoed[0]["status"], "vetoed")

    def test_mail_reply_thread_changed_fails(self) -> None:
        settings = _enable_staff(self.table)
        settings["boundaries"]["holds"]["inbound_reply"] = 24
        settings = board_store.save_settings(self.table, settings)
        board_store.put_mail_thread(
            self.table,
            {
                "threadId": "th-1",
                "subject": "swim",
                "lastInboundAt": "2026-09-10T10:00:00Z",
                "updatedAt": "2026-09-10T10:00:00Z",
            },
        )
        hold = board_holds.create_hold(
            _ctx(self.table, settings, "coo"),
            _op("mail_reply"),
            {"threadId": "th-1", "body": "Thanks", "reason": "reply"},
            action_class="inbound_reply",
            class_key="inbound_reply:mail",
            hours=24,
            summary="Reply",
        )
        hold["executeAt"] = "2020-01-01T00:00:00Z"
        board_store.put_hold(self.table, hold)
        thread = board_store.get_mail_thread(self.table, "th-1") or {}
        thread["lastInboundAt"] = "2026-09-10T12:00:00Z"
        board_store.put_mail_thread(self.table, thread)
        ran = board_holds.execute_due(self.table, settings, "2026-09-10T13:00:00Z")
        self.assertEqual(ran, 1)
        stored = board_store.get_hold(self.table, hold["holdId"])
        assert stored is not None
        self.assertEqual(stored["status"], "failed")
        self.assertIn("thread changed", str(stored.get("result") or ""))

    def test_class_veto_drafts_one_lesson(self) -> None:
        import board_budget
        import board_lessons

        self._scheduled_action()
        self._scheduled_action()

        class Fake:
            text = '{"instruction":"One lesson for the class."}'

        with (
            patch.object(board_budget, "board_completion", return_value=Fake()),
            patch.object(board_budget, "model_for", return_value="desk"),
        ):
            vetoed = board_holds.veto_class_today(self.table, "internal", "owner")
        self.assertGreaterEqual(len(vetoed), 2)
        drafts = [row for row in board_lessons.list_lessons(self.table) if row.get("kind") == "veto"]
        self.assertEqual(len(drafts), 1)


class RampTests(BoardTestCase):
    def test_promotion_and_demotion_thresholds(self) -> None:
        settings = _enable_staff(self.table)
        key = "publish:facebook"
        for _ in range(BOARD_STAFF_RAMP_MIN_ACTIONS):
            board_holds.record_ramp(self.table, settings, key, vetoed=False)
        state = board_holds.ramp_state(self.table, key)
        self.assertTrue(state["eligibleForPromotion"])
        self.assertFalse(state["shouldDemote"])
        settings["boundaries"]["holdOverrides"][key] = 0
        board_store.save_settings(self.table, settings)
        for _ in range(BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS):
            board_holds.record_ramp(self.table, settings, key, vetoed=True)
        settings = board_store.load_settings(self.table)
        self.assertNotIn(key, settings["boundaries"].get("holdOverrides") or {})

    def test_nine_clean_actions_are_not_enough_and_one_veto_sends_a_class_back(self) -> None:
        settings = _enable_staff(self.table)
        key = "spend:meta"
        for _ in range(BOARD_STAFF_RAMP_MIN_ACTIONS - 1):
            board_holds.record_ramp(self.table, settings, key, vetoed=False)
        self.assertFalse(board_holds.ramp_state(self.table, key)["eligibleForPromotion"])
        settings["boundaries"]["holdOverrides"][key] = 0
        settings["phase2"] = {"decisionRights": {"spend": "do"}}
        settings = board_store.save_settings(self.table, settings)
        self.assertEqual(board_holds.hold_hours(self.table, settings, "spend", key), 0)
        board_holds.record_ramp(self.table, settings, key, vetoed=True)
        saved = board_store.load_settings(self.table)
        self.assertNotIn(key, saved["boundaries"].get("holdOverrides") or {})
        self.assertEqual((saved.get("phase2") or {}).get("decisionRights"), {"spend": "do"})
        self.assertGreater(board_holds.hold_hours(self.table, saved, "spend", key), 0)
        self.assertGreater(board_holds.hold_hours(self.table, saved, "publish", "publish:facebook"), 0)

    def test_do_waits_for_the_streak_and_hold_keeps_the_class_window(self) -> None:
        import board_ramp

        settings = _enable_staff(self.table)
        settings["phase2"] = {"decisionRights": {"spend": "do", "catalog_import": "hold", "publish": "do"}}
        settings["boundaries"]["holdOverrides"]["catalog_import"] = 0
        settings = board_store.save_settings(self.table, settings)
        self.assertEqual(
            board_ramp.keep_rights(settings["phase2"]["decisionRights"]),
            {
                "spend": "do",
                "catalog_import": "hold",
            },
        )
        self.assertEqual(board_holds.hold_hours(self.table, settings, "spend", "spend:meta"), 24)
        self.assertEqual(board_holds.hold_hours(self.table, settings, "catalog_import", "catalog_import"), 2)
        for _ in range(BOARD_STAFF_RAMP_MIN_ACTIONS):
            board_holds.record_ramp(self.table, settings, "spend:meta", vetoed=False)
        self.assertEqual(board_holds.hold_hours(self.table, settings, "spend", "spend:meta"), 0)
        before = board_holds.ramp_state(self.table, "spend:meta")
        board_holds.record_ramp(self.table, settings, "spend:meta", vetoed=False, edited=True)
        after = board_holds.ramp_state(self.table, "spend:meta")
        self.assertEqual(after["vetoes"], before["vetoes"])
        self.assertFalse(after["eligibleForPromotion"])
        self.assertGreater(board_holds.hold_hours(self.table, settings, "spend", "spend:meta"), 0)

    def test_hold_hours_skips_the_ramp_when_no_right_is_set(self) -> None:
        settings = _enable_staff(self.table)
        with patch.object(board_holds, "ramp_state", side_effect=AssertionError("ramp")):
            hours = board_holds.hold_hours(self.table, settings, "spend", "spend:meta")
        self.assertEqual(hours, 24)

    def test_an_edited_approval_records_edit_and_a_plain_one_does_not(self) -> None:
        settings = _enable_staff(self.table)
        edited = _ctx(self.table, settings, "cmo")
        edited.actor = "owner"
        edited.edited = True
        board_holds.note_clean_action(edited, "spend:meta", "spend")
        recent = board_holds.ramp_state(self.table, "spend:meta")
        self.assertEqual(board_store.load_ramp(self.table, "spend:meta").get("recent"), ["edit"])
        self.assertEqual(recent["actions"], 0)
        plain = _ctx(self.table, settings, "cmo")
        plain.actor = "owner"
        board_holds.note_clean_action(plain, "spend:meta", "spend")
        self.assertEqual(board_store.load_ramp(self.table, "spend:meta").get("recent"), ["edit"])

    def test_a_veto_before_do_takes_effect_does_not_trip_the_breaker(self) -> None:
        import board_breakers

        settings = _enable_staff(self.table)
        settings["phase2"] = {"decisionRights": {"spend": "do"}}
        settings = board_store.save_settings(self.table, settings)
        board_holds.record_ramp(self.table, settings, "spend:meta", vetoed=True)
        self.assertFalse(board_breakers.is_tripped(self.table, "class:spend:meta"))
        saved = board_store.load_settings(self.table)
        self.assertEqual((saved.get("phase2") or {}).get("decisionRights"), {"spend": "do"})
        self.assertEqual(board_holds.hold_hours(self.table, saved, "spend", "spend:meta"), 24)

    def test_do_returns_after_a_real_veto_once_the_key_is_eligible_again(self) -> None:
        import board_breakers

        settings = _enable_staff(self.table)
        key = "spend:meta"
        for _ in range(40):
            board_holds.record_ramp(self.table, settings, key, vetoed=False)
        settings["phase2"] = {"decisionRights": {"spend": "do"}}
        settings = board_store.save_settings(self.table, settings)
        self.assertEqual(board_holds.hold_hours(self.table, settings, "spend", key), 0)
        board_holds.record_ramp(self.table, settings, key, vetoed=True)
        saved = board_store.load_settings(self.table)
        self.assertEqual((saved.get("phase2") or {}).get("decisionRights"), {"spend": "do"})
        self.assertTrue(board_breakers.is_tripped(self.table, f"class:{key}"))
        self.assertGreater(board_holds.hold_hours(self.table, saved, "spend", key), 0)
        for _ in range(10):
            board_holds.record_ramp(self.table, saved, key, vetoed=False)
        self.assertFalse(board_breakers.is_tripped(self.table, f"class:{key}"))
        self.assertEqual(board_holds.hold_hours(self.table, saved, "spend", key), 0)

    def test_code_and_listing_rights_change_the_approval(self) -> None:
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = _enable_staff(self.table)
        settings["tools"]["matrix"].setdefault("code", {})["cto"] = "act"
        settings["tools"]["matrix"].setdefault("catalog", {})["coo"] = "act"
        settings["phase2"] = {"decisionRights": {"code_close": "hold", "code_production": "hold"}}
        settings = board_store.save_settings(self.table, settings)
        from dataclasses import replace

        close_op = replace(
            _op("code_close_pr"),
            act_guard=lambda _ctx, _args: "",
            validate=lambda _ctx, _args: "",
            preview=lambda _ctx, _args: {},
        )
        close = board_tools.execute_call(
            _ctx(self.table, settings, "cto"),
            close_op,
            {"prNumber": 12, "reason": "The founder dropped this slice."},
        )
        self.assertEqual(close.status, "held")
        promote = board_tools.execute_call(
            _ctx(self.table, settings, "cto"),
            _op("code_promote"),
            {"reason": "Open the promotion pull request."},
        )
        self.assertEqual(promote.status, "pending_approval")
        settings["phase2"] = {"decisionRights": {"code_production": "do", "catalog_import": "ask"}}
        settings = board_store.save_settings(self.table, settings)
        promote_op = replace(
            _op("code_promote"),
            act_guard=lambda _ctx, _args: "",
            validate=lambda _ctx, _args: "",
            preview=lambda _ctx, _args: {},
            run=lambda _ctx, _args: {"ok": True},
        )
        with patch.dict(board_tools.REGISTRY, {"code_promote": promote_op}):
            for index in range(BOARD_STAFF_RAMP_MIN_ACTIONS):
                pending = board_tools.execute_call(
                    _ctx(self.table, settings, "cto"),
                    promote_op,
                    {"reason": f"Open promotion {index}."},
                )
                self.assertEqual(pending.status, "pending_approval")
                board_tools.decide_approval(
                    self.table,
                    settings,
                    str(pending.result["approvalId"]),
                    approve=True,
                    owner_sub="owner",
                )
            self.assertTrue(board_holds.ramp_state(self.table, "code_production")["eligibleForPromotion"])
            ran = board_tools.execute_call(
                _ctx(self.table, settings, "cto"),
                promote_op,
                {"reason": "Open the promotion pull request."},
            )
        self.assertEqual(ran.status, "ok")
        ask_ctx = _ctx(self.table, settings, "coo")
        early = board_tools.execute_call(
            ask_ctx,
            _op("catalog_import"),
            {"taskId": "task-1", "reason": "Import the Eastern sheet."},
        )
        self.assertTrue(ask_ctx.ask)
        self.assertEqual(early.status, "pending_approval")

    def test_listing_ask_does_not_schedule_and_do_does_not_wait_a_day(self) -> None:
        import board_catalog_import

        settings = _enable_staff(self.table)
        settings["phase2"] = {"decisionRights": {"catalog_import": "ask"}}
        settings = board_store.save_settings(self.table, settings)
        task = {"taskId": "task-ask", "eventRef": {"district": "Eastern"}}
        self.assertEqual(board_catalog_import._schedule_or_run(self.table, settings, task), "ask")
        self.assertEqual(board_store.list_holds(self.table, "scheduled"), [])
        approvals = [row for row in board_store.list_approvals(self.table) if row.get("status") == "pending"]
        self.assertEqual(len(approvals), 1)
        for _ in range(BOARD_STAFF_RAMP_MIN_ACTIONS):
            board_holds.record_ramp(self.table, settings, "catalog_import", vetoed=False)
        settings["phase2"] = {"decisionRights": {"catalog_import": "do"}}
        settings = board_store.save_settings(self.table, settings)
        with patch.object(board_holds, "create_hold", return_value={"holdId": "h"}) as held:
            result = board_catalog_import._schedule_or_run(
                self.table, settings, {"taskId": "task-do", "eventRef": {"district": "Eastern"}}
            )
        self.assertEqual(result, "scheduled")
        self.assertEqual(held.call_args.kwargs["hours"], 0)

    def test_an_eligible_staging_do_merges_and_todays_rule_holds(self) -> None:
        from dataclasses import replace

        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = _enable_staff(self.table)
        settings["tools"]["matrix"]["code"]["cto"] = "act"
        settings = board_store.save_settings(self.table, settings)
        op = replace(
            _op("code_merge_staging"),
            act_guard=lambda _ctx, _args: "",
            validate=lambda _ctx, _args: "",
            preview=lambda _ctx, _args: {},
            run=lambda _ctx, _args: {"ok": True},
        )
        blank = board_tools.execute_call(_ctx(self.table, settings, "cto"), op, {"prNumber": 5, "reason": "Ship it."})
        self.assertEqual(blank.status, "held")
        settings["phase2"] = {"decisionRights": {"code_staging": "do"}}
        settings = board_store.save_settings(self.table, settings)
        waiting = board_tools.execute_call(_ctx(self.table, settings, "cto"), op, {"prNumber": 6, "reason": "Ship it."})
        self.assertEqual(waiting.status, "held")
        for _ in range(BOARD_STAFF_RAMP_MIN_ACTIONS):
            board_holds.record_ramp(self.table, settings, "code_staging", vetoed=False)
        done = board_tools.execute_call(_ctx(self.table, settings, "cto"), op, {"prNumber": 7, "reason": "Ship it."})
        self.assertEqual(done.status, "ok")

    def test_a_rejected_listing_ask_does_not_return_until_the_sheet_changes(self) -> None:
        import board_catalog_import
        import board_ramp

        settings = _enable_staff(self.table)
        settings["phase2"] = {"decisionRights": {"catalog_import": "ask"}}
        settings = board_store.save_settings(self.table, settings)
        task = {"taskId": "task-ask", "eventRef": {"district": "Eastern"}}
        self.assertEqual(board_ramp.schedule_sheet(self.table, settings, task, lambda *_args: None), "ask")
        pending = [row for row in board_store.list_approvals(self.table) if row.get("status") == "pending"]
        board_tools.decide_approval(self.table, settings, pending[0]["approvalId"], approve=False, owner_sub="owner")
        self.assertEqual(board_ramp.schedule_sheet(self.table, settings, task, lambda *_args: None), "skip")
        self.assertEqual(
            [row for row in board_store.list_approvals(self.table) if row.get("status") == "pending"],
            [],
        )
        task["lastValidatedAt"] = "2999-01-01T00:00:00Z"
        self.assertEqual(board_catalog_import._schedule_or_run(self.table, settings, task), "ask")

    def test_one_bulk_ask_covers_a_growing_source_and_a_full_queue_skips(self) -> None:
        import board_ramp

        settings = _enable_staff(self.table)
        settings["phase2"] = {"decisionRights": {"catalog_import": "ask"}}
        settings = board_store.save_settings(self.table, settings)

        def queue(*_args: object, **_kwargs: object) -> dict[str, bool]:
            return {"queued": True}

        for approved in (30, 35, 41):
            board_ramp.schedule_bulk(
                self.table, settings, "lcsd", approved=approved, limit=approved, queue_action=queue
            )
        pending = [
            row
            for row in board_store.list_approvals(self.table)
            if row.get("status") == "pending" and row.get("op") == "catalog_bulk_import"
        ]
        self.assertEqual(len(pending), 1)
        self.assertEqual(int((pending[0].get("arguments") or {}).get("limit") or 0), 41)
        board_tools.decide_approval(self.table, settings, pending[0]["approvalId"], approve=False, owner_sub="owner")
        again = board_ramp.schedule_bulk(self.table, settings, "lcsd", approved=41, limit=41, queue_action=queue)
        self.assertFalse(again.get("ask"))
        grown = board_ramp.schedule_bulk(self.table, settings, "lcsd", approved=42, limit=42, queue_action=queue)
        self.assertTrue(grown.get("ask"))
        with patch.object(board_tools, "BOARD_MAX_PENDING_APPROVALS", 0):
            blocked = board_ramp.schedule_sheet(
                self.table, settings, {"taskId": "task-full", "eventRef": {}}, lambda *_args: None
            )
        self.assertEqual(blocked, "skip")

    def test_edits_do_not_dilute_or_evict_the_demote_window(self) -> None:
        settings = _enable_staff(self.table)
        key = "spend:meta"
        for _ in range(BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS - 1):
            board_holds.record_ramp(self.table, settings, key, vetoed=False)
        board_holds.record_ramp(self.table, settings, key, vetoed=True)
        for _ in range(BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS):
            board_holds.record_ramp(self.table, settings, key, vetoed=False, edited=True)
        self.assertFalse(board_holds.ramp_state(self.table, key)["shouldDemote"])
        for _ in range(2):
            board_holds.record_ramp(self.table, settings, key, vetoed=True)
        for _ in range(BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS):
            board_holds.record_ramp(self.table, settings, key, vetoed=False, edited=True)
        self.assertTrue(board_holds.ramp_state(self.table, key)["shouldDemote"])

    def test_ask_approval_stays_off_the_ramp_and_a_do_approval_counts(self) -> None:
        settings = _enable_staff(self.table)
        settings["phase2"] = {"decisionRights": {"code_production": "do", "catalog_import": "ask"}}
        settings = board_store.save_settings(self.table, settings)
        owner = _ctx(self.table, settings, "cto")
        owner.actor = "owner"
        board_holds.note_clean_action(owner, "code_production", "code_production")
        self.assertEqual(board_store.load_ramp(self.table, "code_production").get("recent"), ["action"])
        board_holds.note_clean_action(owner, "catalog_import", "catalog_import")
        self.assertFalse(board_store.load_ramp(self.table, "catalog_import").get("recent"))

    def test_demotion_clears_do_and_keeps_ask_and_hold(self) -> None:
        settings = _enable_staff(self.table)
        settings["phase2"] = {"decisionRights": {"catalog_import": "ask", "code_close": "hold", "code_staging": "do"}}
        settings["boundaries"] = {
            **(settings.get("boundaries") or {}),
            "holdOverrides": {"catalog_import": 0, "code_close": 0, "code_staging": 0},
        }
        settings = board_store.save_settings(self.table, settings)
        for key in ("catalog_import", "code_close", "code_staging"):
            for _ in range(17):
                board_holds.record_ramp(self.table, settings, key, vetoed=False)
            for _ in range(3):
                board_holds.record_ramp(self.table, settings, key, vetoed=True)
            settings = board_store.load_settings(self.table)
        self.assertEqual(
            (settings.get("phase2") or {}).get("decisionRights"),
            {"catalog_import": "ask", "code_close": "hold"},
        )
        self.assertFalse((settings.get("boundaries") or {}).get("holdOverrides"))
        self.assertTrue(board_holds.ramp_state(self.table, "catalog_import")["shouldDemote"])
        import board_breakers

        self.assertTrue(board_breakers.is_tripped(self.table, "class:catalog_import"))
        self.assertTrue(board_breakers.is_tripped(self.table, "class:code_close"))

    def test_an_expired_listing_ask_opens_again_and_a_founder_rejection_sticks(self) -> None:
        import board_ramp

        settings = _enable_staff(self.table)
        settings["phase2"] = {"decisionRights": {"catalog_import": "ask"}}
        settings = board_store.save_settings(self.table, settings)
        task = {"taskId": "task-expire", "eventRef": {"district": "Eastern"}}
        self.assertEqual(board_ramp.schedule_sheet(self.table, settings, task, lambda *_args: None), "ask")
        pending = [row for row in board_store.list_approvals(self.table) if row.get("status") == "pending"]
        pending[0]["autoRejectAt"] = "2000-01-01T00:00:00Z"
        board_store.put_approval(self.table, pending[0])
        self.assertEqual(board_tools.expire_stale_approvals(self.table, settings), 1)
        self.assertEqual(board_ramp.schedule_sheet(self.table, settings, task, lambda *_args: None), "ask")
        pending = [row for row in board_store.list_approvals(self.table) if row.get("status") == "pending"]
        board_tools.decide_approval(self.table, settings, pending[0]["approvalId"], approve=False, owner_sub="owner")
        self.assertEqual(board_ramp.schedule_sheet(self.table, settings, task, lambda *_args: None), "skip")

    def test_a_pending_bulk_ask_tracks_the_grown_count(self) -> None:
        import board_ramp

        settings = _enable_staff(self.table)
        settings["phase2"] = {"decisionRights": {"catalog_import": "ask"}}
        settings = board_store.save_settings(self.table, settings)

        def queue(*_args: object, **_kwargs: object) -> dict[str, bool]:
            return {"queued": True}

        board_ramp.schedule_bulk(self.table, settings, "lcsd", approved=30, limit=30, queue_action=queue)
        pending = [
            row
            for row in board_store.list_approvals(self.table)
            if row.get("status") == "pending" and row.get("op") == "catalog_bulk_import"
        ]
        stale = dict(pending[0])
        stale["arguments"] = dict(pending[0].get("arguments") or {})
        board_tools.decide_approval(self.table, settings, pending[0]["approvalId"], approve=False, owner_sub="owner")
        board_ramp._raise_bulk_limit(self.table, settings, stale, "lcsd", approved=41, limit=41)
        stored = board_store.get_approval(self.table, str(pending[0]["approvalId"])) or {}
        self.assertEqual(stored.get("status"), "rejected")
        self.assertEqual(int((stored.get("arguments") or {}).get("limit") or 0), 30)
        opened = board_ramp.schedule_bulk(self.table, settings, "lcsd", approved=41, limit=41, queue_action=queue)
        self.assertTrue(opened.get("ask"))
        board_ramp.schedule_bulk(self.table, settings, "lcsd", approved=55, limit=55, queue_action=queue)
        pending = [
            row
            for row in board_store.list_approvals(self.table)
            if row.get("status") == "pending" and row.get("op") == "catalog_bulk_import"
        ]
        self.assertEqual(len(pending), 1)
        self.assertEqual(int((pending[0].get("arguments") or {}).get("limit") or 0), 55)
        pending[0]["autoRejectAt"] = "2000-01-01T00:00:00Z"
        board_store.put_approval(self.table, pending[0])
        self.assertEqual(board_tools.expire_stale_approvals(self.table, settings), 1)
        again = board_ramp.schedule_bulk(self.table, settings, "lcsd", approved=55, limit=55, queue_action=queue)
        self.assertTrue(again.get("ask"))

    def test_one_sweep_reads_approvals_once(self) -> None:
        import board_ramp

        settings = _enable_staff(self.table)
        tasks = [
            {"taskId": "sheet-1", "importPhase": "validated"},
            {"taskId": "sheet-2", "importPhase": "validated"},
            {"taskId": "sheet-3", "importPhase": "pending"},
        ]
        with patch.object(board_store, "list_approvals", wraps=board_store.list_approvals) as listed:
            board_ramp.schedule_sheets(self.table, settings, tasks, lambda *_args: None)
        self.assertEqual(listed.call_count, 0)
        settings["phase2"] = {"decisionRights": {"catalog_import": "ask"}}
        settings = board_store.save_settings(self.table, settings)
        board_ramp.schedule_sheets(self.table, settings, tasks, lambda *_args: None)
        with patch.object(board_store, "list_approvals", wraps=board_store.list_approvals) as listed:
            board_ramp.schedule_sheets(self.table, settings, tasks, lambda *_args: None)
        self.assertEqual(listed.call_count, 1)

    def test_review_page_promotion_does_not_count_and_a_member_one_does(self) -> None:
        from dataclasses import replace

        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = _enable_staff(self.table)
        settings["tools"]["matrix"].setdefault("code", {})["cto"] = "act"
        settings["phase2"] = {"decisionRights": {"code_production": "do"}}
        settings = board_store.save_settings(self.table, settings)
        promote_op = replace(
            _op("code_promote"),
            act_guard=lambda _ctx, _args: "",
            validate=lambda _ctx, _args: "",
            preview=lambda _ctx, _args: {},
            run=lambda _ctx, _args: {"ok": True},
        )
        with patch.dict(board_tools.REGISTRY, {"code_promote": promote_op}):
            founder = _ctx(self.table, settings, "cto")
            founder.kind = "schedule"
            opened = board_tools.create_approval(
                founder,
                promote_op,
                {"kind": "production", "reason": "Owner requested promote from the review page."},
                summary="Promote staging to main",
            )
            board_tools.decide_approval(self.table, settings, opened["approvalId"], approve=True, owner_sub="owner")
            self.assertFalse(board_store.load_ramp(self.table, "code_production").get("recent"))
            member = board_tools.execute_call(
                _ctx(self.table, settings, "cto"),
                promote_op,
                {"kind": "production", "reason": "Ship the member's slice."},
            )
            self.assertEqual(member.status, "pending_approval")
            board_tools.decide_approval(
                self.table, settings, str(member.result["approvalId"]), approve=True, owner_sub="owner"
            )
        self.assertEqual(board_store.load_ramp(self.table, "code_production").get("recent"), ["action"])

    def test_a_member_bulk_import_uses_the_listing_right(self) -> None:
        from dataclasses import replace

        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = _enable_staff(self.table)
        settings["tools"]["matrix"].setdefault("catalog", {})["coo"] = "act"
        settings["phase2"] = {"decisionRights": {"catalog_import": "hold"}}
        settings = board_store.save_settings(self.table, settings)
        op = replace(_op("catalog_bulk_import"), run=lambda _ctx, _args: {"ok": True})
        held = board_tools.execute_call(
            _ctx(self.table, settings, "coo"), op, {"source": "lcsd", "reason": "Import the batch."}
        )
        self.assertEqual(held.status, "held")
        holds = board_store.list_holds(self.table, "scheduled")
        self.assertEqual(holds[0].get("classKey"), "catalog_import")
        self.assertGreater(str(holds[0].get("executeAt") or ""), str(holds[0].get("createdAt") or ""))

    def test_ask_becomes_an_approval_instead_of_a_hold(self) -> None:
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = _enable_staff(self.table)
        settings["phase2"] = {"decisionRights": {"spend": "ask"}}
        settings["tools"]["spendCaps"] = {"metaAdsDailyUsd": 50, "metaAdsMonthlyUsd": 500}
        settings = board_store.save_settings(self.table, settings)
        ctx = _ctx(self.table, settings, "cmo")
        with patch.object(board_tools, "_validate_world", return_value=""):
            outcome = board_tools.execute_call(
                ctx,
                _op("meta_create_ad_set"),
                {"name": "Saturday boost", "dailyBudgetUsd": 10, "reason": "Parents asked for Saturday."},
            )
        self.assertTrue(ctx.ask)
        self.assertEqual(outcome.status, "pending_approval")


class HoldRouteTests(ToolsTestCase):
    def setUp(self) -> None:
        super().setUp()
        freeze_board_daytime(self)
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        _enable_staff(self.table)

    def _held_action(self) -> str:
        settings = board_store.load_settings(self.table)
        settings["boundaries"]["holds"]["internal"] = 24
        settings = board_store.save_settings(self.table, settings)
        outcome = board_tools.execute_call(
            _ctx(self.table, settings, "ceo"),
            _op("board_add_action"),
            {"title": "Call ten providers", "detail": "Book the calls.", "priority": "now", "reason": "pipeline"},
        )
        return str(outcome.result["holdId"])

    def test_holds_and_veto_routes(self) -> None:
        hold_id = self._held_action()
        status, body = self.call("/v1/admin/siutindei/board/holds")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["holds"]), 1)
        status, body = self.call(f"/v1/admin/siutindei/board/holds/{hold_id}/veto", "POST", {"reason": "no"})
        self.assertEqual(status, 200)
        self.assertEqual(body["hold"]["status"], "vetoed")
        status, body = self.call("/v1/admin/siutindei/board/holds/missing/veto", "POST", {"reason": "x"})
        self.assertEqual(status, 404)

    def test_veto_class_and_boundaries_and_ramp(self) -> None:
        self._held_action()
        status, body = self.call("/v1/admin/siutindei/board/holds/veto-class", "POST", {"classKey": "internal"})
        self.assertEqual(status, 200)
        self.assertEqual(len(body["holds"]), 1)
        status, body = self.call("/v1/admin/siutindei/board/holds/veto-class", "POST", {})
        self.assertEqual(status, 400)
        status, body = self.call(
            "/v1/admin/siutindei/board/boundaries",
            "PUT",
            {"holds": {"publish": 12}, "reply": {"quietHoursHkt": [23, 7]}},
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["boundaries"]["holds"]["publish"], 12)
        status, body = self.call("/v1/admin/siutindei/board/ramp")
        self.assertEqual(status, 200)
        self.assertTrue(any(r["classKey"] == "internal" for r in body["ramp"]))

    def test_disabled_env_returns_409(self) -> None:
        os.environ["BOARD_STAFF_ENABLED"] = "false"
        status, body = self.call("/v1/admin/siutindei/board/holds")
        self.assertEqual(status, 409)
        self.assertEqual(body["message"], "Staff is disabled")


class PreambleTests(unittest.TestCase):
    def test_held_is_explained_to_the_model(self) -> None:
        settings = board_store.default_settings()
        settings["tools"]["globalMode"] = "act"
        ops = board_tools.available_ops(settings, "cmo", context="chat")
        text = board_tools.tools_preamble(ops)
        self.assertIn("held", text)
        self.assertIn("I have scheduled", text)
        self.assertIn("read_github", text)
        self.assertIn("complete list", text)


class HoldSafetyTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))

    def test_hold_fails_when_breaker_tripped(self) -> None:
        settings = _enable_staff(self.table)
        settings["tools"]["globalMode"] = "act"
        settings["tools"]["matrix"]["newsletter"]["cmo"] = "act"
        settings = board_store.save_settings(self.table, settings)
        hold = board_holds.create_hold(
            _ctx(self.table, settings, "cmo"),
            _op("newsletter_send"),
            {"issueId": "issue-1", "list": "parents", "reason": "monthly issue"},
            action_class="publish",
            class_key="publish:newsletter",
            hours=24,
            summary="Sent a newsletter issue",
        )
        hold["executeAt"] = "2020-01-01T00:00:00Z"
        board_store.put_hold(self.table, hold)
        import board_breakers

        board_breakers.trip(self.table, "channel:newsletter", "paused")
        ran = board_holds.execute_due(self.table, settings, "2026-09-10T00:00:00Z")
        self.assertEqual(ran, 1)
        stored = board_store.get_hold(self.table, hold["holdId"])
        assert stored is not None
        self.assertEqual(stored["status"], "failed")
        self.assertIn("breaker", str(stored.get("result") or "").lower())

    def test_hold_fails_when_persona_downgraded(self) -> None:
        settings = _enable_staff(self.table)
        settings["tools"]["globalMode"] = "act"
        settings["boundaries"]["holds"]["internal"] = 24
        settings = board_store.save_settings(self.table, settings)
        outcome = board_tools.execute_call(
            _ctx(self.table, settings, "ceo"),
            _op("board_add_action"),
            {"title": "Call ten providers", "detail": "Book the calls.", "priority": "now", "reason": "pipeline"},
        )
        self.assertEqual(outcome.status, "held")
        hold = board_store.get_hold(self.table, outcome.result["holdId"])
        assert hold is not None
        hold["executeAt"] = "2020-01-01T00:00:00Z"
        board_store.put_hold(self.table, hold)
        settings["tools"]["matrix"]["board"]["ceo"] = "propose"
        settings = board_store.save_settings(self.table, settings)
        ran = board_holds.execute_due(self.table, settings, "2026-09-10T00:00:00Z")
        self.assertEqual(ran, 1)
        stored = board_store.get_hold(self.table, hold["holdId"])
        assert stored is not None
        self.assertEqual(stored["status"], "failed")
        self.assertIn("level changed", str(stored.get("result") or ""))

    def test_maybe_hold_exception_downgrades_to_approval(self) -> None:
        settings = _enable_staff(self.table)
        settings["tools"]["globalMode"] = "act"
        settings = board_store.save_settings(self.table, settings)

        def boom(*_a: Any, **_k: Any) -> None:
            raise RuntimeError("dynamo down")

        with patch.object(board_holds, "maybe_hold", side_effect=boom):
            outcome = board_tools.execute_call(
                _ctx(self.table, settings, "cmo"),
                _op("meta_propose_post"),
                {"message": "Hi", "reason": "test"},
            )
        self.assertEqual(outcome.status, "pending_approval")

    def test_breaker_check_exception_downgrades_to_approval(self) -> None:
        settings = _enable_staff(self.table)
        settings["tools"]["globalMode"] = "act"
        settings = board_store.save_settings(self.table, settings)
        import board_breakers

        def boom(*_a: Any, **_k: Any) -> None:
            raise RuntimeError("breaker store down")

        with patch.object(board_breakers, "write_blocked", side_effect=boom):
            outcome = board_tools.execute_call(
                _ctx(self.table, settings, "cmo"),
                _op("meta_propose_post"),
                {"message": "Hi", "reason": "test"},
            )
        self.assertEqual(outcome.status, "pending_approval")

    def test_promoted_class_records_ramp_and_wrong_demotes(self) -> None:
        settings = _enable_staff(self.table)
        settings["tools"]["globalMode"] = "act"
        settings["boundaries"]["holdOverrides"]["internal"] = 0
        settings = board_store.save_settings(self.table, settings)
        for _ in range(3):
            out = board_tools.execute_call(
                _ctx(self.table, settings, "ceo"),
                _op("board_add_action"),
                {"title": "Call ten providers", "detail": "Book the calls.", "priority": "now", "reason": "pipeline"},
            )
            self.assertEqual(out.status, "ok")
        calls = board_store.list_tool_calls(self.table, limit=10)
        self.assertTrue(calls)
        import board_lessons

        board_lessons.create_from_correction(self.table, str(calls[0]["callId"]), "Tone was wrong")
        state = board_holds.ramp_state(self.table, "internal")
        self.assertGreaterEqual(state["actions"], 3)
        self.assertGreaterEqual(state["vetoes"], 1)
        for _ in range(BOARD_STAFF_RAMP_DEMOTE_WINDOW_ACTIONS - 1):
            board_holds.record_ramp(self.table, settings, "internal", vetoed=True)
        settings = board_store.load_settings(self.table)
        self.assertNotIn("internal", settings["boundaries"].get("holdOverrides") or {})


if __name__ == "__main__":
    unittest.main()
