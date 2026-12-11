"""The gate that has to pass before phase 3: asks, lessons, the week, lenses, repeats, stuck items."""

from __future__ import annotations

import time
import unittest
from datetime import datetime, timezone
from unittest import mock

import board_actions
import board_asks
import board_calendar
import board_calendar_rules
import board_duty_yield
import board_factsheet
import board_founder
import board_lessons
import board_meeting_json
import board_meeting_positions
import board_meeting_room
import board_minutes
import board_personas
import board_review
import board_review_gate
import board_sheet
import board_store
import board_stuck
import board_week
from test_board import BoardTestCase


def _chair() -> dict[str, str]:
    return {
        "displayName": "Ada",
        "title": "Chair",
        "shortName": "ADA",
        "vision": "A clear week.",
        "mission": "Decide.",
        "mandate": "Keep the stand-up short.",
    }


class MinutesFirstReplyTests(unittest.TestCase):
    def test_a_tool_shaped_reply_is_asked_again_and_is_not_an_object(self) -> None:
        text = '{"name": "github_search", "arguments": {"q": "board"}}'
        self.assertIsNone(board_meeting_json.as_object(text, list_key=None))
        prompt = board_meeting_json.retry_prompt(text, list_key=None)
        self.assertIn("no tools", prompt)
        self.assertIn("JSON object", prompt)

    def test_the_minutes_prompt_is_the_sheet_and_says_there_are_no_tools(self) -> None:
        messages = board_minutes.synthesis_messages(
            {"mode": "standup", "factSheet": {"text": "FACT SHEET\nWeb sessions: 12"}, "agenda": []},
            chair=_chair(),
            charter={"vision": "v", "mission": "m", "mandate": "n"},
            discussion="Growth said the week is light.",
            open_actions=[],
            roster_text="coo",
            open_task_text="(none)",
        )
        blob = "\n".join(row["content"] for row in messages)
        self.assertNotIn("CONTEXT DATA", messages[1]["content"])
        self.assertIn("FACT SHEET", blob)
        self.assertIn(board_minutes.NO_TOOLS, messages[0]["content"])
        self.assertIn("compact JSON", blob)
        deep = board_personas.render_system_prompt(_chair(), {}, meeting_role="member", meeting_mode="deepDive")
        self.assertNotIn(board_minutes.NO_TOOLS, deep)

    def test_a_failed_phase_keeps_usage_and_how_long_it_ran(self) -> None:
        started = time.monotonic() - 1.5
        stored = board_minutes.phase_usage(
            {"meetingId": "m-1", "usage": {}},
            phase="synthesis",
            started=started,
            usage={"promptTokens": 10, "completionTokens": 4, "cost": 0.01},
        )
        self.assertGreater(stored["phaseSeconds"]["synthesis"], 0)
        self.assertEqual(stored["usage"]["promptTokens"], 10)


class FactSheetTests(BoardTestCase):
    def test_unknowns_are_named_and_the_sheet_stays_inside_the_cap(self) -> None:
        text = board_sheet.render({"web": {"sessions7d": 40}})
        self.assertIn("sessions", text.lower())
        self.assertIn("Unknown to the board", text)
        self.assertLessEqual(len(text), board_sheet.SHEET_CAP)
        pack = "--- Repository snapshot\nfile: README.md\n===== END CONTEXT DATA"
        heard = board_factsheet.speaker_pack(
            {"mode": "standup", "factSheet": {"text": "FACT SHEET\nOk"}, "contextPackText": pack},
            "cto",
        )
        self.assertIn("Repository snapshot", heard)
        other = board_factsheet.speaker_pack(
            {"mode": "standup", "factSheet": {"text": "FACT SHEET\nOk"}, "contextPackText": pack},
            "cmo",
        )
        self.assertNotIn("Repository snapshot", other)

    def test_the_position_prompt_states_an_assumption_instead_of_asking(self) -> None:
        prompt = board_meeting_positions.member_user_prompt("1. The week")
        self.assertIn("state the assumption", prompt)
        self.assertIn("Do not ask for the fact", prompt)


class AskTests(BoardTestCase):
    def test_a_paraphrase_updates_the_open_ask_and_a_fourth_is_refused(self) -> None:
        board_founder.remember(self.table, [{"ask": "Publish the WhatsApp post", "kind": "decision"}])
        first = board_founder.open_asks(self.table)
        self.assertEqual(len(first), 1)
        due = first[0]["dueAt"]
        board_founder.remember(self.table, [{"ask": "Post the WhatsApp update", "kind": "decision"}])
        again = board_founder.open_asks(self.table)
        self.assertEqual(len(again), 1)
        self.assertEqual(again[0]["dueAt"], due)
        self.assertEqual(again[0]["ask"], "Post the WhatsApp update")
        board_founder.remember(
            self.table,
            [
                {"ask": "Draft the pricing note"},
                {"ask": "Open an issue labelled board"},
                {"ask": "Fix the footer link"},
            ],
        )
        self.assertEqual(len(board_founder.open_asks(self.table)), 3)

    def test_remove_never_goes_ahead_on_silence(self) -> None:
        self.assertEqual(board_founder.resolve_silence("Please remove a listing"), board_founder.ASK_AGAIN)
        self.assertEqual(board_founder.resolve_silence("Take down the old page"), board_founder.ASK_AGAIN)
        self.assertEqual(board_founder.resolve_silence("Draft the note", "remove"), board_founder.ASK_AGAIN)
        self.assertEqual(board_founder.resolve_silence("Draft the note", "draft"), board_founder.GO_AHEAD)

    def test_an_answer_leaves_the_ask_and_go_ahead_creates_one_task(self) -> None:
        board_founder.remember(self.table, [{"id": "ask-1", "ask": "Draft the pricing note", "kind": "decision"}])
        saved = board_asks.answer(self.table, "ask-1", "yes")
        self.assertIsNotNone(saved)
        self.assertEqual(board_founder.open_asks(self.table), [])
        past = "2026-12-01T10:00:00Z"
        board_founder.remember(
            self.table,
            [{"ask": "Draft the follow-up note", "silence": "go ahead", "dueAt": past, "actionClass": "draft"}],
        )
        settings = board_store.load_settings(self.table)
        settings.setdefault("staff", {})["enabled"] = True
        board_store.save_settings(self.table, settings)
        with mock.patch.dict("os.environ", {"BOARD_STAFF_ENABLED": "true"}):
            board_founder.apply_due(self.table, now=datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc))
        tasks = board_store.list_tasks(self.table, "queued", limit=20)
        drafts = [task for task in tasks if "follow-up" in str(task.get("brief") or "")]
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0].get("assignee"), "coo")


class LessonGateTests(BoardTestCase):
    def test_a_quoted_sentence_matches_the_whole_phrase_and_only_that_class(self) -> None:
        board_lessons.create_from_rejection(
            self.table,
            {
                "approvalId": "q-1",
                "summary": "Name the district",
                "note": 'Please always say "Please always name the district".',
            },
            subject="cmo",
            class_key="publish",
        )
        self.assertIsNotNone(
            board_lessons.breaks_rule(self.table, "cmo", "Please always name the district.", "publish")
        )
        self.assertIsNone(board_lessons.breaks_rule(self.table, "cmo", "Please name the always district", "publish"))
        self.assertIsNone(
            board_lessons.breaks_rule(self.table, "cmo", "Please always name the district", "staff_assign")
        )

    def test_an_unquoted_note_does_not_block_the_corrected_sentence(self) -> None:
        board_lessons.create_from_rejection(
            self.table,
            {
                "approvalId": "q-2",
                "summary": "Block the sender",
                "note": "Blocked a spam sender. The link in the email was English.",
            },
            subject="coo",
            class_key="mail",
        )
        self.assertIsNone(
            board_lessons.breaks_rule(
                self.table, "coo", "Blocked a spam sender. The link in the email was English.", "mail"
            )
        )

    def test_a_founder_rejection_writes_a_proposed_lesson_and_expiry_does_not(self) -> None:
        board_store.put_approval(
            self.table,
            {
                "approvalId": "gh-1",
                "status": "pending",
                "op": "github_create_issue",
                "personaId": "cto",
                "arguments": {},
                "summary": "Open an issue",
            },
        )
        board_tools_decide = __import__("board_tools").decide_approval
        board_tools_decide(
            self.table,
            board_store.load_settings(self.table),
            "gh-1",
            approve=False,
            owner_sub="owner-1",
            note='Drop the line "Open a duplicate issue" from the draft.',
        )
        lessons = board_lessons.list_lessons(self.table, "cto")
        self.assertEqual(lessons[0]["status"], "proposed")
        self.assertEqual(lessons[0]["blockedSentence"], "Open a duplicate issue")
        before = len(board_lessons.list_lessons(self.table, "cto"))
        board_lessons.note_rejection(
            self.table,
            {"decidedBySub": "system:expiry", "note": "Expired.", "op": "github_create_issue", "personaId": "cto"},
        )
        self.assertEqual(len(board_lessons.list_lessons(self.table, "cto")), before)

    def test_a_veto_is_proposed_and_merges_when_the_veto_window_passes(self) -> None:
        with mock.patch.object(board_lessons, "_desk_instruction", return_value="Name the district."):
            lesson = board_lessons.create_from_veto(
                self.table,
                {"holdId": "h-1", "seatId": "cmo", "classKey": "publish", "vetoReason": "Name the district."},
            )
        self.assertEqual(lesson["status"], "proposed")
        board_lessons.tick(self.table)
        self.assertEqual(board_lessons.list_lessons(self.table, "cmo")[0]["status"], "merged")


class WeekAndLensTests(unittest.TestCase):
    def test_overdue_items_leave_the_cap_and_priority_beats_an_earlier_date(self) -> None:
        overdue = board_week.fit(
            [{"title": "Old", "minutes": 30, "due": "2026-12-01"}],
            600,
            today="2026-12-11",
        )
        self.assertEqual([row["title"] for row in overdue["overdue"]], ["Old"])
        self.assertEqual(overdue["kept"], [])
        ranked = board_week.fit(
            [
                {"title": "Soon", "minutes": 400, "due": "2026-12-11", "priority": 3},
                {"title": "Partner pitch", "minutes": 400, "due": "2026-12-13", "priority": 2},
            ],
            600,
            today="2026-12-11",
        )
        self.assertEqual([row["title"] for row in ranked["kept"]], ["Partner pitch"])
        self.assertEqual([row["title"] for row in ranked["cut"]], ["Soon"])

    def test_a_new_activity_without_minutes_is_refused(self) -> None:
        with self.assertRaises(board_calendar_rules.CalendarError):
            board_calendar_rules.checked_item(
                {"title": "Visit", "dueDate": "2026-12-12"}, item_id="c-1", require_minutes=True
            )
        kept = board_calendar_rules.checked_item(
            {"title": "Visit", "dueDate": "2026-12-12", "minutes": 0}, item_id="c-2"
        )
        self.assertEqual(kept["minutes"], 0)

    def test_finance_speaks_on_the_day_the_cap_is_crossed_and_not_the_next(self) -> None:
        roster = [{"id": persona_id, "displayName": persona_id.upper()} for persona_id in ("ceo", "cfo", "coo", "cmo")]
        doc = {
            "mode": "standup",
            "roster": roster,
            "agenda": [],
            "factSheet": {"signals": {"costOverCap": True}, "aws": {"totalUsd": 441}},
        }
        first, _ = board_meeting_room.speakers(doc)
        self.assertIn("cfo", first)
        second, absent = board_meeting_room.speakers(doc)
        self.assertNotIn("cfo", second)
        self.assertEqual(
            next(row["reason"] for row in absent if row["id"] == "cfo"),
            "Cost is unchanged since yesterday.",
        )
        room = board_factsheet.signals({"aws": {"totalUsd": 441}}, {"phase2": {"toolsCapHkd": 3500}})
        self.assertFalse(room["costOverCap"])

    def test_five_reasons_to_speak_still_leave_four_people_in_the_room(self) -> None:
        roster = [
            {"id": persona_id, "displayName": persona_id.upper()}
            for persona_id in ("ceo", "cfo", "coo", "cpo", "cto", "cio", "ciso", "cmo")
        ]
        present, _absent = board_meeting_room.speakers(
            {
                "mode": "standup",
                "roster": roster,
                "agenda": [{"title": "A privacy bug in the pricing feature"}],
                "factSheet": {"signals": {"costOverCap": True, "securityFinding": True}},
            }
        )
        self.assertEqual(len(present), 4)
        self.assertIn("cfo", present)
        self.assertNotIn("cto", present)


class RepeatAndStuckTests(BoardTestCase):
    def test_three_paraphrases_are_one_action_and_two_different_ones_are_kept(self) -> None:
        self.assertTrue(board_actions.repeats("Publish the WhatsApp post", "Post the WhatsApp update", "cmo", "cmo"))
        self.assertFalse(board_actions.repeats("Publish the WhatsApp post", "Post the WhatsApp update", "cmo", "coo"))
        created, _reaffirmed, dropped = board_actions.create_actions_from_minutes(
            self.table,
            minutes={
                "actions": [
                    {"title": "Publish the WhatsApp post", "assignee": "cmo", "priority": "next"},
                    {"title": "Post the WhatsApp update", "assignee": "cmo", "priority": "next"},
                    {"title": "Write the parent email", "assignee": "cmo", "priority": "next"},
                ]
            },
            meeting_id="m-2",
        )
        self.assertEqual(len(created), 2)
        self.assertEqual(len(dropped), 1)
        self.assertEqual(
            board_review_gate.gate_fields(self.table)["actionDrops"][0]["title"], "Post the WhatsApp update"
        )

    def test_a_stuck_item_is_not_offered_until_the_minutes_cover_it(self) -> None:
        board_store.put_action(
            self.table,
            {
                "actionId": "stuck-1",
                "title": "Chase the venue",
                "status": "open",
                "reaffirmedByMeetingIds": ["a", "b", "c"],
            },
        )
        self.assertEqual(board_stuck.offered(board_store.list_actions(self.table)), [])
        self.assertFalse(board_stuck.covered(self.table, {"actions": [], "founderAsks": []}))
        self.assertTrue(
            board_stuck.covered(
                self.table,
                {"founderAsks": [{"actionId": "stuck-1", "ask": "Close this?"}]},
            )
        )

    def test_a_delivered_task_with_three_revisions_counts_three_returns(self) -> None:
        board_store.put_task(
            self.table,
            {
                "taskId": "done-revisions",
                "status": "delivered",
                "revisions": 3,
                "usage": {"cost": 1.25},
                "eventRef": {"kind": "duty", "id": "weekly-kpi-pack:2026-12-10"},
            },
        )
        totals = board_duty_yield.recount(self.table)
        self.assertEqual(totals["weekly-kpi-pack"]["delivered"], 1)
        self.assertEqual(totals["weekly-kpi-pack"]["returned"], 3)
        self.assertEqual(totals["weekly-kpi-pack"]["spendUsd"], 1.25)

    def test_the_review_lists_open_asks_ahead_of_the_headline(self) -> None:
        board_founder.remember(self.table, [{"ask": "Draft the pricing note"}])
        fields = board_review_gate.gate_fields(self.table)
        self.assertEqual(fields["openAsks"][0]["ask"], "Draft the pricing note")
        lines = board_review_gate.front({"openAsks": fields["openAsks"], "dutyYield": {}})
        self.assertIn("Draft the pricing note", lines[0])
        doc = board_review.compile(self.table, board_store.load_settings(self.table), "2026-12-11")
        self.assertEqual(doc["openAsks"][0]["ask"], "Draft the pricing note")


class CalendarCreateTests(BoardTestCase):
    def test_create_refuses_a_blank_estimate_and_the_list_names_the_third_group(self) -> None:
        with self.assertRaises(board_calendar.CalendarError):
            board_calendar.create_item(
                self.table, {"title": "Visit the hall", "dueDate": "2026-12-12"}, added_by="owner"
            )
        board_calendar.create_item(
            self.table,
            {"title": "Old visit", "dueDate": "2026-12-01", "minutes": 20},
            added_by="owner",
        )
        view = board_calendar.list_view(self.table, today=datetime(2026, 12, 11).date())
        self.assertIn("Old visit", view["overdueGiveDate"])
