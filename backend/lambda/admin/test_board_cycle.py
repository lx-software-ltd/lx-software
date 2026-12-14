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
        self.assertFalse(board_staff.is_seat_id("growth"))
        settings = board_store.load_settings(self.table)
        board_store.save_staff_override(self.table, "prospector", {"isActive": True})
        assignee, kind, manager, _tier = board_staff._resolve_assignee(self.table, settings, "growth")
        self.assertEqual((assignee, kind, manager), ("growth", "seat", "coo"))
        seats = board_staff.seats_by_id(self.table, settings)
        self.assertEqual(seats["growth"]["tools"], seats["prospector"]["tools"])
        self.assertNotIn("stores", seats["growth"]["tools"])
        self.assertIsNot(seats["growth"], seats["prospector"])
        with self.assertRaises(board_staff.StaffError):
            board_staff._resolve_assignee(self.table, settings, "trust")
        board_store.save_staff_override(self.table, "security-analyst", {"isActive": True})
        trust, trust_kind, trust_manager, _tier = board_staff._resolve_assignee(self.table, settings, "trust")
        self.assertEqual((trust, trust_kind, trust_manager), ("trust", "seat", "ciso"))

    def test_an_inactive_seat_does_not_block_another_member_of_that_operator(self) -> None:
        seat = {
            "id": "support",
            "operator": "support",
            "isActive": False,
            "title": "Parent Support",
            "tools": {"mail": "act"},
            "brief": "Seat brief",
        }
        helper = {
            "id": "helper",
            "operator": "support",
            "isActive": True,
            "title": "Helper",
            "tools": {"web": "act"},
            "brief": "Helper brief",
            "reportsTo": "coo",
        }
        indexed = board_operators.index([seat, helper])
        self.assertFalse(indexed["support"]["isActive"])
        self.assertEqual(indexed["support"]["brief"], "Seat brief")
        chosen = board_operators.lookup([seat, helper], "support")
        self.assertIsNotNone(chosen)
        assert chosen is not None
        self.assertEqual(chosen["brief"], "Helper brief")
        self.assertEqual(chosen["tools"], {"web": "act"})
        self.assertIsNot(chosen, helper)
        self.assertEqual(seat["tools"], {"mail": "act"})
        active = {**seat, "isActive": True}
        kept = board_operators.index([active, helper])
        self.assertIs(kept["support"], active)
        self.assertEqual(kept["support"]["tools"], {"mail": "act"})

    def test_strategy_turns_think_and_a_stand_up_does_not(self) -> None:
        from unittest.mock import patch

        import board_meeting
        import board_meeting_json
        import board_tools

        seen: dict[str, object] = {}

        def call(**kwargs: object) -> object:
            seen.update(kwargs)

            class _Done:
                text = '{"items":[{"title":"Saturday","question":"Which listing?"}]}'
                usage: dict[str, int] = {}

            return _Done()

        board_meeting_json.chair_object(
            call,
            {"mode": "deepDive", "purpose": "strategy"},
            [],
            list_key="items",
            tag="board_meeting_agenda",
            tokens=900,
        )
        self.assertTrue(seen.get("think"))
        seen.clear()
        board_meeting_json.chair_object(
            call,
            {"mode": "deepDive", "purpose": ""},
            [],
            list_key="items",
            tag="board_meeting_agenda",
            tokens=900,
        )
        self.assertNotEqual(seen.get("think"), True)

        flagged: dict[str, object] = {}

        def loop(**kwargs: object) -> board_tools.ToolLoopResult:
            flagged["think"] = bool(board_budget.force_think.get())
            raw_tokens = kwargs.get("max_tokens")
            flagged["tokens"] = raw_tokens if isinstance(raw_tokens, int) else 0
            return board_tools.ToolLoopResult(text="ok", usage={}, model="m")

        doc = {"meetingId": "m1", "mode": "deepDive", "purpose": "strategy"}
        profile = {"id": "ceo", "displayName": "Ada", "title": "CEO"}
        with patch.object(board_meeting.board_tools, "run_tool_loop", side_effect=loop):
            board_meeting._member_call(
                self.table,
                doc,
                profile=profile,
                phase="positions",
                messages=[],
                json_mode=False,
                max_tokens=200,
                tag="t",
            )
        self.assertTrue(flagged["think"])
        self.assertEqual(flagged["tokens"], board_budget.completion_limit(True, 200))
        doc["purpose"] = ""
        with patch.object(board_meeting.board_tools, "run_tool_loop", side_effect=loop):
            board_meeting._member_call(
                self.table,
                doc,
                profile=profile,
                phase="positions",
                messages=[],
                json_mode=False,
                max_tokens=200,
                tag="t",
            )
        self.assertFalse(flagged["think"])
        self.assertEqual(flagged["tokens"], 200)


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

        stop = "Stop carrying items with no owner."

        class _Fake:
            text = f"Parents found a Saturday activity. {stop}"

        with patch("board_budget.board_completion", return_value=_Fake()) as call:
            drafted = board_cycle.model_memo(review, self.table, settings)
        self.assertTrue(call.called)
        self.assertTrue(call.call_args.kwargs["think"])
        self.assertEqual(call.call_args.kwargs["timeout"], 100)
        self.assertEqual(call.call_args.kwargs["model"], "anthropic/claude-sonnet-4")
        self.assertEqual(call.call_args.kwargs["max_tokens"], board_budget.completion_limit(True, 900))
        self.assertEqual(drafted, f"Parents found a Saturday activity. {stop}")

        class _Punctuated:
            text = f"Parents found a Saturday activity. {stop}."

        with patch("board_budget.board_completion", return_value=_Punctuated()):
            self.assertEqual(
                board_cycle.model_memo(review, self.table, settings), f"Parents found a Saturday activity. {stop}."
            )

        class _Bare:
            text = "Parents found a Saturday activity."

        class _Long:
            text = ("word " * 260).strip() + " " + stop

        with patch("board_budget.board_completion", return_value=_Bare()):
            self.assertEqual(board_cycle.model_memo(review, self.table, settings), "")
        with patch("board_budget.board_completion", return_value=_Long()):
            self.assertEqual(board_cycle.model_memo(review, self.table, settings), "")

        with patch("board_budget.board_completion", side_effect=RuntimeError("down")):
            self.assertEqual(board_cycle.model_memo(review, self.table, settings), "")
            fallback = board_memo.attach(dict(review), self.table, settings)
        self.assertIn("Web sessions", fallback)

    def test_opening_review_skips_the_model_and_stores_the_snapshot(self) -> None:
        from unittest.mock import patch

        import board_review

        settings = board_store.load_settings(self.table)
        settings["phase2"] = board_phase2.apply_patch(settings.get("phase2"), {"memoModel": True})
        with (
            patch("board_cycle.model_memo", side_effect=AssertionError("http")) as memo,
            patch("board_store.put_review_snapshot") as stored,
        ):
            board_review.compile(self.table, {**settings, "_skipMemoModel": True}, "2026-12-14")
        self.assertFalse(memo.called)
        self.assertTrue(stored.called)
        with (
            patch("board_cycle.model_memo", return_value="Parents found a Saturday activity.") as memo,
            patch("board_store.put_review_snapshot") as stored,
        ):
            board_review.compile(self.table, settings, "2026-12-14")
        self.assertTrue(memo.called)
        self.assertTrue(stored.called)
