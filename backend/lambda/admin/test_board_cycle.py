"""Monday strategy review, memo model, directory personas, and operators."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone

import board_budget
import board_cycle
import board_operators
import board_phase2
import board_staff
import board_store
from contract_constants import BOARD_STAFF_SEATS, EXECUTIVE_BOARD_CONTRACT
from test_board import BoardTestCase


class CycleShapeTests(unittest.TestCase):
    def test_only_monday_morning_is_strategy(self) -> None:
        monday = datetime(2026, 12, 14, 6, 0, tzinfo=timezone(timedelta(hours=8)))
        tuesday = datetime(2026, 12, 15, 6, 0, tzinfo=timezone(timedelta(hours=8)))
        settings = {"defaultMode": "standup"}
        self.assertEqual(
            board_cycle.scheduled_shape("morning", settings, monday),
            ("deepDive", board_cycle.STRATEGY_TOPIC, "strategy"),
        )
        self.assertEqual(board_cycle.scheduled_shape("evening", settings, monday), ("standup", "", ""))
        self.assertEqual(board_cycle.scheduled_shape("morning", settings, tuesday), ("standup", "", ""))

    def test_strategy_and_memo_use_the_deep_dive_model_and_think(self) -> None:
        self.assertEqual(board_budget.model_for("strategy", {}), "anthropic/claude-sonnet-4")
        self.assertEqual(board_budget.model_for("memo", {}), "anthropic/claude-sonnet-4")
        self.assertEqual(board_budget.model_for("deepDive", {}), "anthropic/claude-sonnet-4")
        self.assertTrue(board_budget.phase_thinks("deepDive", "agenda", "strategy"))
        self.assertFalse(board_budget.phase_budget("deepDive", "agenda", 900)["think"])
        self.assertTrue(board_budget.phase_budget("deepDive", "synthesis", 900, "strategy")["think"])
        self.assertIn("strategy", board_budget.public_models({}))
        self.assertIn("memo", board_budget.public_models({}))


class DirectoryTests(unittest.TestCase):
    def test_persona_defaults_describe_a_directory(self) -> None:
        personas = EXECUTIVE_BOARD_CONTRACT["personas"]
        self.assertEqual([row["id"] for row in personas], ["ceo", "cfo", "coo", "cpo", "cto", "cio", "ciso", "cmo"])
        text = json.dumps(personas).lower()
        self.assertNotIn("book", text)
        self.assertNotIn("flutter", text)
        self.assertIn("directory", text)
        self.assertIn("saturday", text)


class OperatorTests(BoardTestCase):
    def test_every_seat_names_an_operator_and_an_active_member_accepts_that_id(self) -> None:
        self.assertEqual(len(BOARD_STAFF_SEATS), 15)
        self.assertEqual(
            {str(seat["operator"]) for seat in BOARD_STAFF_SEATS},
            {"growth", "catalog", "analyst", "engineer", "trust", "support"},
        )
        self.assertEqual(board_operators.operator_of("security-analyst"), "trust")
        self.assertTrue(board_staff.is_seat_id("prospector"))
        self.assertTrue(board_staff.is_seat_id("growth"))
        settings = board_store.load_settings(self.table)
        board_store.save_staff_override(self.table, "prospector", {"isActive": True})
        assignee, kind, manager, _tier = board_staff._resolve_assignee(self.table, settings, "growth")
        self.assertEqual((assignee, kind, manager), ("growth", "seat", "coo"))
        self.assertIn("mail", board_staff.seats_by_id(self.table, settings)["growth"]["tools"])
        with self.assertRaises(board_staff.StaffError):
            board_staff._resolve_assignee(self.table, settings, "trust")
        board_store.save_staff_override(self.table, "security-analyst", {"isActive": True})
        trust, trust_kind, trust_manager, _tier = board_staff._resolve_assignee(self.table, settings, "trust")
        self.assertEqual((trust, trust_kind, trust_manager), ("trust", "seat", "ciso"))


class MemoModelTests(BoardTestCase):
    def test_the_model_draft_stays_off_and_a_failure_falls_back(self) -> None:
        from unittest.mock import patch

        import board_memo

        self.assertFalse(board_phase2.memo_model({}))
        self.assertFalse(board_phase2.memo_model({"phase2": {"memoModel": False}}))
        review = {"scoreboard": "Web sessions, last 7 days: 4.", "openAsks": []}
        with patch("board_budget.board_completion", side_effect=AssertionError("model off")):
            text = board_memo.attach(dict(review), self.table)
        self.assertIn("Web sessions", text)

        settings = board_store.load_settings(self.table)
        settings["phase2"] = board_phase2.apply_patch(settings.get("phase2"), {"memoModel": True})

        class _Fake:
            text = "Parents found a Saturday activity."

        with patch("board_budget.board_completion", return_value=_Fake()) as call:
            drafted = board_cycle.model_memo(review, self.table, settings)
        self.assertTrue(call.called)
        self.assertTrue(call.call_args.kwargs["think"])
        self.assertEqual(call.call_args.kwargs["timeout"], 100)
        self.assertEqual(call.call_args.kwargs["model"], "anthropic/claude-sonnet-4")
        self.assertEqual(drafted, "Parents found a Saturday activity.")

        with patch("board_budget.board_completion", side_effect=RuntimeError("down")):
            self.assertEqual(board_cycle.model_memo(review, self.table, settings), "")
            fallback = board_memo.attach(dict(review), self.table, settings)
        self.assertIn("Web sessions", fallback)
