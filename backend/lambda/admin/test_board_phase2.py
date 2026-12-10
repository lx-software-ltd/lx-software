"""Phase 2: who speaks, silence, the minute cap, paused duties, drops and lessons."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import board_actions
import board_duty_yield
import board_founder
import board_headline
import board_lessons
import board_meeting_room
import board_phase2
import board_store
import board_tools
from board_tools import ToolPermissionError
from test_board import BoardTestCase


def _roster() -> list[dict[str, str]]:
    return [
        {"id": persona_id, "displayName": persona_id.upper()}
        for persona_id in ("ceo", "cfo", "coo", "cpo", "cto", "cio", "ciso", "cmo")
    ]


class SpeakersTests(unittest.TestCase):
    def test_standup_keeps_the_three_voices_and_names_the_rest(self) -> None:
        present, absent = board_meeting_room.speakers({"mode": "standup", "roster": _roster(), "agenda": []})
        self.assertEqual(present, ["ceo", "coo", "cpo", "cmo"])
        self.assertEqual(
            {row["id"]: row["reason"] for row in absent},
            {
                "cfo": "Cost is inside the cap.",
                "cto": "No agenda item is about code.",
                "cio": "No privacy question.",
                "ciso": "No security finding.",
            },
        )

    def test_a_code_item_and_a_cost_breach_bring_those_lenses_in(self) -> None:
        present, _absent = board_meeting_room.speakers(
            {
                "mode": "standup",
                "roster": _roster(),
                "agenda": [{"title": "Fix the deploy bug"}],
                "factSheet": {"signals": {"costOverCap": True}},
            }
        )
        self.assertEqual(present, ["ceo", "cfo", "coo", "cpo", "cto", "cmo"])

    def test_a_deep_dive_keeps_everyone(self) -> None:
        present, absent = board_meeting_room.speakers({"mode": "deepDive", "roster": _roster()})
        self.assertEqual(len(present), 8)
        self.assertEqual(absent, [])


class SilenceTests(unittest.TestCase):
    def test_go_ahead_is_only_work_nobody_outside_sees(self) -> None:
        self.assertEqual(board_founder.silence_for("Draft the pricing note", "draft"), "go ahead")
        self.assertEqual(board_founder.silence_for("File the notes", "internal"), "go ahead")
        self.assertEqual(
            board_founder.silence_for("Correct the hours", "catalog", source="https://example.com/official"),
            "go ahead",
        )
        self.assertEqual(board_founder.silence_for("Correct the hours", "catalog"), "do nothing and ask again")
        self.assertEqual(board_founder.silence_for("Open the issue", "issue", labels="board"), "go ahead")
        self.assertEqual(board_founder.silence_for("Send the intro", "other"), "do nothing and ask again")
        self.assertEqual(
            board_founder.silence_for("Send the weekly note", approved_template=True),
            "hold",
        )

    def test_every_ask_names_its_default_and_a_due_time(self) -> None:
        asks = board_founder.asks_from({"questionsForOwner": ["How much can you spend on ads?"]})
        self.assertEqual(len(asks), 1)
        self.assertIn("Silence by Friday 18:00: nothing is sent.", asks[0]["line"])
        self.assertEqual(asks[0]["minutes"], 15)

    def test_the_cap_keeps_the_soonest_items_and_names_the_cut(self) -> None:
        items = [
            {"title": "First", "minutes": 400, "due": "2026-12-11"},
            {"title": "Second", "minutes": 300, "due": "2026-12-12"},
            {"title": "Third", "minutes": 100, "due": "2026-12-13"},
        ]
        plan = board_founder.fit(items, 600)
        self.assertEqual([row["title"] for row in plan["kept"]], ["First", "Third"])
        self.assertEqual([row["title"] for row in plan["cut"]], ["Second"])
        self.assertEqual(board_founder.fit(items, None)["cut"], [])
        self.assertEqual(board_phase2.minutes_cap({}), 600)
        self.assertIsNone(board_phase2.minutes_cap({"phase2": {"minutesPerWeek": 0}}))


class DutyAndDropTests(BoardTestCase):
    def test_prospect_qualify_is_paused_and_other_duties_are_not(self) -> None:
        settings = board_store.load_settings(self.table)
        self.assertTrue(board_duty_yield.is_paused(settings, "target-qualify"))
        self.assertFalse(board_duty_yield.is_paused(settings, "weekly-kpi-pack"))
        settings["phase2"]["pausedDuties"] = []
        self.assertFalse(board_duty_yield.is_paused(settings, "target-qualify"))

    def test_yield_counts_delivered_returned_and_blocked(self) -> None:
        for task_id, status, duty in (
            ("done-1", "delivered", "weekly-kpi-pack"),
            ("back-1", "review", "weekly-kpi-pack"),
            ("stop-1", "needs_owner", "catalog-enrich"),
        ):
            board_store.put_task(
                self.table,
                {
                    "taskId": task_id,
                    "status": status,
                    "eventRef": {"kind": "duty", "id": f"{duty}:2026-12-10"},
                },
            )
        totals = board_duty_yield.recount(self.table)
        self.assertEqual(totals["weekly-kpi-pack"], {"delivered": 1, "returned": 1, "blocked": 0})
        self.assertEqual(totals["catalog-enrich"]["blocked"], 1)

    def test_a_similar_closed_title_is_dropped_and_recorded(self) -> None:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        board_store.put_action(
            self.table,
            {
                "actionId": "closed-1",
                "title": "Set up analytics tracking",
                "status": "dismissed",
                "statusChangedAt": now,
                "updatedAt": now,
            },
        )
        created, _reaffirmed, dropped = board_actions.create_actions_from_minutes(
            self.table,
            minutes={
                "actions": [
                    {"title": "Set up tracking for analytics", "detail": "Same work.", "priority": "next"},
                    {"title": "Add analytics tracking", "detail": "Different enough.", "priority": "next"},
                ]
            },
            meeting_id="m-1",
        )
        self.assertEqual(len(created), 1)
        self.assertEqual(dropped[0]["matchedTitle"], "Set up analytics tracking")
        self.assertEqual(board_actions.recent_drops(self.table)[0]["title"], "Set up tracking for analytics")
        self.assertLess(
            board_actions.similarity("Add analytics tracking", "Add the analytics tracking"),
            board_actions.SIMILARITY_THRESHOLD,
        )


class LessonTests(BoardTestCase):
    def test_a_rejected_sentence_cannot_be_proposed_again(self) -> None:
        lesson = board_lessons.create_from_rejection(
            self.table,
            {
                "approvalId": "a-1",
                "summary": "Draft the mail",
                "note": 'Drop the line "Book the hall this Friday" from the draft.',
            },
            subject="cmo",
            class_key="mail",
        )
        self.assertEqual(lesson["status"], "proposed")
        self.assertEqual(lesson["blockedSentence"], "Book the hall this Friday")
        ctx = board_tools.ToolContext(table=self.table, settings={}, persona_id="cmo", kind="chat")
        with self.assertRaises(ToolPermissionError):
            board_tools.create_approval(
                ctx,
                board_tools.REGISTRY["staff_assign"],
                {"text": "Book the hall this Friday"},
                summary="Book the hall this Friday",
            )

    def test_a_one_off_note_does_not_become_a_rule_against_checking(self) -> None:
        lesson = board_lessons.create_from_rejection(
            self.table,
            {"approvalId": "a-2", "summary": "Check the listing", "note": "Not needed, the check was done directly"},
            subject="coo",
            class_key="internal",
        )
        self.assertEqual(lesson["status"], "noted")
        self.assertTrue(lesson["dismissed"])
        self.assertEqual(lesson["instruction"], "")
        self.assertIsNone(board_lessons.breaks_rule(self.table, "coo", "Please check the listing"))

    def test_a_merged_rule_goes_live_after_48_hours_and_can_be_undone_for_a_week(self) -> None:
        board_lessons.create_from_rejection(
            self.table,
            {"approvalId": "a-3", "summary": "Name the district", "note": "Always name the district."},
            subject="cmo",
            class_key="publish",
        )
        board_lessons.tick(self.table)
        merged = board_lessons.list_lessons(self.table, "cmo")[0]
        self.assertEqual(merged["status"], "merged")
        self.assertFalse(merged["confirmed"])
        self.assertTrue(board_lessons.memo_lines(self.table)[0].startswith("New rule for cmo, veto by "))
        later = (datetime.now(timezone.utc) + timedelta(hours=49)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        with mock.patch.object(board_store, "now_iso", return_value=later):
            board_lessons.tick(self.table)
        live = board_lessons.list_lessons(self.table, "cmo")[0]
        self.assertEqual(live["status"], "live")
        self.assertTrue(live["confirmed"])
        self.assertGreater(live["undoUntil"], later)


class HeadlineTests(unittest.TestCase):
    def test_the_template_is_stored_and_stays_off(self) -> None:
        text = board_headline.three(
            {
                "tasks": {"delivered": 2, "running": 1, "blocked": 0},
                "holds": {},
                "spend": {"staffUsd": 1.2, "budgetUsd": 20},
            }
        )
        self.assertEqual(len(text.split(". ")), 3)
        doc = {"headline": {"tasks": {"delivered": 2}, "holds": {}, "spend": {}}, "narrative": "Written by the seat."}
        board_headline.attach(object(), doc, {"phase2": {"headlineFromTemplate": False}})
        self.assertEqual(doc["narrative"], "Written by the seat.")
        self.assertIn("Delivered 2", doc["headlineTemplate"])
        self.assertFalse(board_phase2.headline_from_template({}))


class StaffDefaultTests(BoardTestCase):
    def test_propose_cells_become_act_and_other_levels_stay(self) -> None:
        board_store._put_state(  # noqa: SLF001
            self.table,
            "settings",
            {"tools": {"matrix": {"staff": {"ceo": "propose", "cfo": "read"}}}, "version": 1},
        )
        out = board_store.ensure_autonomy_defaults(self.table)
        self.assertEqual(out["tools"]["matrix"]["staff"]["ceo"], "act")
        self.assertEqual(out["tools"]["matrix"]["staff"]["cfo"], "read")
        self.assertEqual(out["tools"]["matrix"]["staff"]["cmo"], "act")
