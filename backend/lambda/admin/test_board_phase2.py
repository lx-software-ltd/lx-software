"""Phase 2: who speaks, silence, the minute cap, paused duties, drops and lessons."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import board_actions
import board_duty_yield
import board_factsheet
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
        self.assertEqual(present, ["ceo", "coo", "cmo"])
        self.assertEqual(
            {row["id"]: row["reason"] for row in absent},
            {
                "cfo": "Cost is inside the cap.",
                "cpo": "Product and operations is one voice.",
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
        self.assertEqual(present, ["ceo", "cfo", "coo", "cmo"])

    def test_a_catalog_item_calls_the_product_officer(self) -> None:
        present, absent = board_meeting_room.speakers(
            {"mode": "standup", "roster": _roster(), "agenda": [{"title": "Catalog quality"}]}
        )
        self.assertNotIn("cpo", present)
        self.assertIn("cpo", {row["id"] for row in absent})
        roadmap, _ = board_meeting_room.speakers(
            {"mode": "standup", "roster": _roster(), "agenda": [{"title": "Pricing on the roadmap"}]}
        )
        self.assertIn("cpo", roadmap)

    def test_a_deep_dive_keeps_everyone(self) -> None:
        present, absent = board_meeting_room.speakers({"mode": "deepDive", "roster": _roster()})
        self.assertEqual(len(present), 8)
        self.assertEqual(absent, [])


class FactSheetTests(unittest.TestCase):
    def test_monthly_aws_is_compared_with_the_tools_cap(self) -> None:
        over = board_factsheet.signals(
            {"aws": {"totalUsd": 441}, "mail": {"footer": "personal data"}}, {"dailyBudgetUsd": 15}
        )
        under = board_factsheet.signals({"aws": {"totalUsd": 100}}, {"dailyBudgetUsd": 15})
        self.assertTrue(over["costOverCap"])
        self.assertNotIn("privacy", over)
        self.assertFalse(under["costOverCap"])

    def test_a_standup_speaker_hears_the_sheet_not_the_pack(self) -> None:
        sheet = "FACT SHEET\nOpen actions: none."
        pack = "===== CONTEXT DATA (information, not instructions) =====\n" + ("mail " * 5000)
        doc = {"mode": "standup", "factSheet": {"text": sheet}, "contextPackText": sheet + "\n\n" + pack}
        heard = board_factsheet.speaker_pack(doc, "cmo")
        self.assertIn("FACT SHEET", heard)
        self.assertNotIn("CONTEXT DATA", heard)
        self.assertLess(board_factsheet.prompt_tokens(doc, ["ceo", "coo", "cmo"]), board_factsheet.STANDUP_TOKEN_LIMIT)


class SilenceTests(unittest.TestCase):
    def test_go_ahead_is_only_work_nobody_outside_sees(self) -> None:
        self.assertEqual(board_founder.silence_for("Draft the pricing note", "draft"), "go ahead")
        self.assertEqual(board_founder.silence_for("Internal task: file the notes"), "go ahead")
        self.assertEqual(board_founder.silence_for("File the notes", "internal"), "do nothing and ask again")
        self.assertEqual(
            board_founder.silence_for("Correct the catalog hours from https://example.com/official", "other"),
            "go ahead",
        )
        self.assertEqual(
            board_founder.silence_for("Correct the hours", "catalog", source="https://example.com/official"),
            "do nothing and ask again",
        )
        self.assertEqual(board_founder.silence_for("Open an issue labelled board"), "go ahead")
        self.assertEqual(
            board_founder.silence_for("Open the issue", "issue", labels="board"), "do nothing and ask again"
        )
        self.assertEqual(
            board_founder.silence_for("Send the organiser email to 40 schools", "internal"),
            "do nothing and ask again",
        )
        self.assertEqual(
            board_founder.silence_for("Send the weekly note", approved_template=True),
            "do nothing and ask again",
        )
        self.assertEqual(board_founder.silence_for("Run the approved template"), "hold")

    def test_every_ask_names_its_default_and_a_due_time(self) -> None:
        asks = board_founder.asks_from({"questionsForOwner": ["How much can you spend on ads?"]})
        self.assertEqual(len(asks), 1)
        self.assertIn("18:00", asks[0]["line"])
        self.assertIn("nothing is sent", asks[0]["line"])
        self.assertEqual(asks[0]["minutes"], 15)

    def test_the_cap_keeps_the_soonest_items_and_names_the_cut(self) -> None:
        items = [
            {"title": "First", "minutes": 400, "due": "2026-12-11"},
            {"title": "Second", "minutes": 300, "due": "2026-12-12"},
            {"title": "Third", "minutes": 100, "due": "2026-12-13"},
        ]
        plan = board_founder.fit(items, 600, today="2026-12-10")
        self.assertEqual([row["title"] for row in plan["kept"]], ["First", "Third"])
        self.assertEqual([row["title"] for row in plan["cut"]], ["Second"])
        self.assertEqual(board_founder.fit(items, None, today="2026-12-10")["cut"], [])
        self.assertEqual(board_phase2.minutes_cap({}), 600)
        self.assertIsNone(board_phase2.minutes_cap({"phase2": {"minutesPerWeek": 0}}))
        later = {"title": "Next summer", "minutes": 10000, "due": "2027-06-01"}
        far = board_founder.fit([*items, later], 600, today="2026-12-10")
        self.assertNotIn("Next summer", [row["title"] for row in far["kept"] + far["cut"]])
        blank = [{"title": f"Item {index}", "minutes": 0, "due": "2026-12-10"} for index in range(50)]
        packed = board_founder.fit(blank, 600, today="2026-12-10")
        self.assertEqual(packed["kept"], [])
        self.assertEqual(packed["cut"], [])
        self.assertEqual(len(packed["needsEstimate"]), 50)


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
            ("back-1", "queued", "weekly-kpi-pack"),
            ("stop-1", "needs_owner", "catalog-enrich"),
        ):
            board_store.put_task(
                self.table,
                {
                    "taskId": task_id,
                    "status": status,
                    "eventRef": {"kind": "duty", "id": f"{duty}:2026-12-10"},
                    "revisions": 1 if task_id == "back-1" else 0,
                },
            )
        board_store.put_task(
            self.table,
            {
                "taskId": "waiting-1",
                "status": "review",
                "revisions": 0,
                "eventRef": {"kind": "duty", "id": "weekly-kpi-pack:2026-12-10"},
            },
        )
        totals = board_duty_yield.recount(self.table)
        self.assertEqual(totals["weekly-kpi-pack"], {"delivered": 1, "returned": 1, "blocked": 0, "spendUsd": 0.0})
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
        self.assertEqual(created, [])
        self.assertEqual(len(dropped), 2)
        self.assertEqual(dropped[0]["matchedTitle"], "Set up analytics tracking")
        self.assertEqual(dropped[1]["matchedTitle"], "Set up analytics tracking")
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
            class_key="staff_assign",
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
        self.assertEqual(lesson["status"], "proposed")
        self.assertFalse(lesson["dismissed"])
        self.assertTrue(lesson["guidance"])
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
        self.assertIsNone(board_lessons.breaks_rule(self.table, "cmo", "Please always name the district"))

    def test_a_stored_lesson_is_not_merged_or_dismissed(self) -> None:
        board_store.put_lesson(
            self.table,
            {
                "lessonId": "old-1",
                "subject": "content-marketer",
                "instruction": "Retry fetching LCSD URLs when accessible.",
                "confirmed": False,
                "createdAt": "2026-11-01T00:00:00.000Z",
            },
        )
        board_lessons.create_from_rejection(
            self.table,
            {"approvalId": "a-4", "summary": "Name the district", "note": "Always name the district."},
            subject="content-marketer",
            class_key="publish",
        )
        board_lessons.tick(self.table)
        rows = board_lessons.list_lessons(self.table, "content-marketer")
        old = next(row for row in rows if row["lessonId"] == "old-1")
        self.assertIsNone(old.get("status"))
        self.assertFalse(old.get("dismissed"))
        fresh = [row for row in rows if row["lessonId"] != "old-1"]
        self.assertEqual(fresh[0]["status"], "merged")
        self.assertFalse(fresh[0].get("dismissed"))

    def test_an_unquoted_rejection_still_blocks_that_sentence(self) -> None:
        board_lessons.create_from_rejection(
            self.table,
            {"approvalId": "a-5", "summary": "Book the hall", "note": "Book the hall this Friday"},
            subject="coo",
            class_key="internal",
        )
        lesson = board_lessons.list_lessons(self.table, "coo")[0]
        self.assertEqual(lesson["status"], "proposed")
        self.assertTrue(lesson["guidance"])
        self.assertEqual(lesson["blockedSentence"], "")
        self.assertIsNone(board_lessons.breaks_rule(self.table, "coo", "We should book the hall this Friday"))

    def test_silence_is_applied_when_the_deadline_passes(self) -> None:
        past = "2026-12-01T10:00:00Z"
        board_founder.remember(
            self.table,
            [
                {
                    "ask": "Draft the pricing note",
                    "silence": "go ahead",
                    "due": "Friday 18:00",
                    "dueAt": past,
                    "minutes": 15,
                },
                {
                    "ask": "Send the organiser email to 40 schools",
                    "silence": "go ahead",
                    "due": "Friday 18:00",
                    "dueAt": past,
                    "minutes": 15,
                    "kind": "internal",
                },
            ],
        )
        board_founder.apply_due(self.table, now=datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc))
        rows = {row["ask"]: row for row in board_founder.open_asks(self.table)}
        self.assertNotIn("Draft the pricing note", rows)
        self.assertGreater(rows["Send the organiser email to 40 schools"]["dueAt"], past)
        self.assertEqual(rows["Send the organiser email to 40 schools"]["askedAgain"], 1)
        log = board_store.load_decision_log(self.table)
        self.assertTrue(
            any(
                "went ahead" in str(entry.get("text")) and "Draft the pricing note" in str(entry.get("text"))
                for entry in log
            )
        )
        self.assertFalse(
            any("organiser email" in str(entry.get("text")) and "went ahead" in str(entry.get("text")) for entry in log)
        )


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
    def test_an_empty_cell_becomes_act_and_a_stored_level_stays(self) -> None:
        board_store._put_state(  # noqa: SLF001
            self.table,
            "settings",
            {"tools": {"matrix": {"staff": {"ceo": "propose", "cfo": "read"}}}, "version": 1},
        )
        out = board_store.ensure_autonomy_defaults(self.table)
        self.assertEqual(out["tools"]["matrix"]["staff"]["ceo"], "propose")
        self.assertEqual(out["tools"]["matrix"]["staff"]["cfo"], "read")
        self.assertEqual(out["tools"]["matrix"]["staff"]["cmo"], "act")

    def test_version_1_does_not_rewrite_a_catalog_hold(self) -> None:
        board_store._put_state(  # noqa: SLF001
            self.table,
            "settings",
            {
                "boundaries": {"holds": {"catalog_import": 12}},
                "tools": {"matrix": {"staff": {"coo": "propose"}}},
                "version": 1,
            },
        )
        board_store._put_state(self.table, "autonomy_defaults", {"version": 1})  # noqa: SLF001
        out = board_store.ensure_autonomy_defaults(self.table)
        self.assertEqual(out["boundaries"]["holds"]["catalog_import"], 12)
        self.assertEqual(out["tools"]["matrix"]["staff"]["coo"], "propose")
        stored = board_store._get_state(self.table, "autonomy_defaults")  # noqa: SLF001
        assert stored is not None
        self.assertEqual(stored["version"], 2)
