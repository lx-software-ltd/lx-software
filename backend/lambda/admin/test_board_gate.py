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
import board_tools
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
        self.assertFalse(board_meeting_json._tool_shaped("The name of the arguments is the point."))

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
        self.assertIn("no change of state", blob)
        self.assertNotIn("Context pack:", messages[1]["content"])
        deep = board_personas.render_system_prompt(_chair(), {}, meeting_role="member", meeting_mode="deepDive")
        self.assertNotIn(board_minutes.NO_TOOLS, deep)
        deep_minutes = board_minutes.synthesis_messages(
            {
                "mode": "deepDive",
                "factSheet": {"text": "FACT SHEET"},
                "agenda": [],
                "contextPackText": "CONTEXT DATA full pack",
            },
            chair=_chair(),
            charter={"vision": "v", "mission": "m", "mandate": "n"},
            discussion="The room stayed with the pack.",
            open_actions=[],
            roster_text="coo",
            open_task_text="(none)",
        )
        self.assertIn("CONTEXT DATA", deep_minutes[1]["content"])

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
        text = board_sheet.render({"web": {"sessions": 40}})
        self.assertIn("40", text)
        self.assertNotIn("Unknown to the board", text)
        self.assertNotIn("outreach", text.lower())
        named = board_sheet.render({"unknowns": ["whether the founder sent the school email by hand"]})
        self.assertIn("school email", named)
        calendar = board_sheet.render({"founderCalendar": {"text": "--- Founder's calendar ---\nOpen 1, overdue 0."}})
        self.assertNotIn("--- Founder's calendar ---", calendar)
        self.assertIn("Open 1", calendar)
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
            [{"ask": "Draft the printer card", "silence": "go ahead", "dueAt": past, "actionClass": "draft"}],
        )
        settings = board_store.load_settings(self.table)
        settings.setdefault("staff", {})["enabled"] = True
        board_store.save_settings(self.table, settings)
        with mock.patch.dict("os.environ", {"BOARD_STAFF_ENABLED": "true"}):
            board_founder.apply_due(self.table, now=datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc))
        tasks = board_store.list_tasks(self.table, "queued", limit=20)
        drafts = [task for task in tasks if "printer" in str(task.get("brief") or "")]
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0].get("assignee"), "coo")

    def test_yes_releases_a_held_action_and_a_second_answer_is_refused(self) -> None:
        board_store.put_action(
            self.table,
            {
                "actionId": "act-1",
                "title": "Draft the pricing note",
                "status": "open",
                "assignee": "coo",
                "waitingOn": "founder",
            },
        )
        board_founder.remember(
            self.table, [{"id": "ask-yes", "ask": "Draft the pricing note", "kind": "decision", "actionId": "act-1"}]
        )
        settings = board_store.load_settings(self.table)
        settings.setdefault("staff", {})["enabled"] = True
        board_store.save_settings(self.table, settings)
        with mock.patch.dict("os.environ", {"BOARD_STAFF_ENABLED": "true"}):
            saved = board_asks.answer(self.table, "ask-yes", "yes")
        self.assertIsNotNone(saved)
        assert saved is not None
        self.assertEqual(saved["applied"], "went ahead")
        released = board_store.get_action(self.table, "act-1")
        self.assertIsNotNone(released)
        assert released is not None
        self.assertEqual(released.get("waitingOn"), "")
        tasks = board_store.list_tasks(self.table, "queued", limit=20)
        self.assertTrue(any("pricing" in str(task.get("brief") or "") for task in tasks))
        again = board_asks.answer(self.table, "ask-yes", "yes")
        self.assertIsNotNone(again)
        assert again is not None
        self.assertTrue(again["duplicate"])
        board_store.put_action(
            self.table,
            {"actionId": "act-2", "title": "Hold the draft", "status": "open", "assignee": "coo"},
        )
        board_founder.remember(self.table, [{"id": "ask-no", "ask": "Hold the draft", "actionId": "act-2"}])
        board_asks.answer(self.table, "ask-no", "no")
        held = board_store.get_action(self.table, "act-2")
        self.assertIsNotNone(held)
        assert held is not None
        self.assertEqual(held.get("waitingOn"), "founder")

    def test_yes_on_a_fact_ask_records_the_answer_and_creates_no_task(self) -> None:
        board_store.put_action(
            self.table, {"actionId": "act-fact", "title": "Send batch one", "status": "open", "assignee": "coo"}
        )
        board_founder.remember(
            self.table,
            [
                {
                    "id": "ask-fact",
                    "ask": "Did you send batch one by hand?",
                    "kind": "fact",
                    "actionId": "act-fact",
                }
            ],
        )
        settings = board_store.load_settings(self.table)
        settings.setdefault("staff", {})["enabled"] = True
        board_store.save_settings(self.table, settings)
        with mock.patch.dict("os.environ", {"BOARD_STAFF_ENABLED": "true"}):
            saved = board_asks.answer(self.table, "ask-fact", "yes")
        self.assertIsNotNone(saved)
        assert saved is not None
        self.assertEqual(saved["applied"], "answered")
        self.assertEqual(board_store.list_tasks(self.table, "queued", limit=20), [])
        sent = board_store.get_action(self.table, "act-fact")
        self.assertIsNotNone(sent)
        assert sent is not None
        self.assertEqual(sent.get("waitingOn") or "", "")

    def test_an_answered_decision_is_not_raised_again_for_14_days(self) -> None:
        board_founder.remember(self.table, [{"id": "ask-hall", "ask": "Book the school hall", "kind": "decision"}])
        board_asks.answer(self.table, "ask-hall", "yes")
        board_founder.remember(self.table, [{"ask": "Book the school hall", "kind": "decision"}])
        self.assertEqual(board_founder.open_asks(self.table), [])
        board_founder.remember(self.table, [{"ask": "Call the printer about the cards", "kind": "decision"}])
        self.assertEqual(board_founder.open_asks(self.table)[0]["ask"], "Call the printer about the cards")

    def test_an_answered_fact_is_not_raised_again_and_keeps_its_wording(self) -> None:
        board_asks.raise_facts(self.table, ["whether the founder sent the school email by hand"])
        row = board_founder.open_asks(self.table)[0]
        self.assertIn("the board assumes", row["line"])
        self.assertNotIn("What is the figure", row["ask"])
        board_founder.remember(self.table, [{"ask": row["ask"], "kind": "fact", "assumption": row["assumption"]}])
        updated = board_founder.open_asks(self.table)[0]
        self.assertIn("the board assumes", updated["line"])
        import board_hk

        day = board_hk.today_hkt()
        board_store.put_review_snapshot(
            self.table, day, {"date": day, "openAsks": [{"id": row["id"], "ask": row["ask"]}]}
        )
        board_asks.answer(self.table, row["id"], "Yes, it was sent.")
        review = board_store.get_review_snapshot(self.table, day)
        self.assertIsNotNone(review)
        assert review is not None
        self.assertEqual(review["openAsks"], [])
        board_asks.raise_facts(self.table, ["whether the founder sent the school email by hand"])
        self.assertEqual(board_founder.open_asks(self.table), [])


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
        lesson = board_lessons.list_lessons(self.table, "coo")[0]
        self.assertEqual(lesson["status"], "proposed")
        self.assertTrue(lesson["guidance"])

    def test_a_quoted_lesson_stored_on_the_seat_blocks_that_seat(self) -> None:
        board_lessons.create_from_rejection(
            self.table,
            {
                "approvalId": "q-seat",
                "summary": "Book the hall",
                "note": 'Drop the line "Book the hall this Friday" from the draft.',
            },
            subject="seat-content",
            class_key="staff_assign",
        )
        ctx = board_tools.ToolContext(
            table=self.table, settings={}, persona_id="cmo", seat_id="seat-content", kind="chat"
        )
        with self.assertRaises(board_tools.ToolPermissionError):
            board_tools.create_approval(
                ctx,
                board_tools.REGISTRY["staff_assign"],
                {"text": "Book the hall this Friday"},
                summary="Book the hall this Friday",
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


class WeekAndLensTests(BoardTestCase):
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
        roster_next = [
            {"id": persona_id, "displayName": persona_id.upper()} for persona_id in ("ceo", "cfo", "coo", "cmo")
        ]
        sheet = {
            "signals": {"costOverCap": True},
            "aws": {"totalUsd": 20},
            "toolsCapHkd": 2000,
            "usdToHkd": 7.8,
        }
        morning = {"mode": "standup", "roster": roster_next, "agenda": [], "factSheet": sheet}
        present, _absent_first = board_meeting_room.speakers(morning, table=self.table)
        self.assertIn("cfo", present)
        retry = {
            "mode": "standup",
            "roster": roster_next,
            "agenda": [],
            "factSheet": sheet,
        }
        again, _absent_retry = board_meeting_room.speakers(retry, table=self.table)
        self.assertIn("cfo", again)
        board_meeting_room.remember_lenses(self.table, morning)
        next_morning = {
            "mode": "standup",
            "roster": roster_next,
            "agenda": [],
            "factSheet": {**sheet, "aws": {"totalUsd": 40}},
        }
        quiet, _absent_next = board_meeting_room.speakers(next_morning, table=self.table)
        self.assertNotIn("cfo", quiet)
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
        self.assertFalse(
            board_actions.repeats("Send batch one organiser emails", "Send batch two organiser emails", "cmo", "cmo")
        )
        self.assertFalse(
            board_actions.repeats(
                "Post Instagram squares for Southern", "Post Instagram squares for Islands", "cmo", "cmo"
            )
        )
        self.assertFalse(
            board_actions.repeats("Fix Repulse Bay listing photos", "Fix Stanley listing photos", "coo", "coo")
        )
        self.assertFalse(
            board_actions.repeats("Draft Kowloon City organiser list", "Draft Kwun Tong organiser list", "coo", "coo")
        )
        self.assertTrue(
            board_actions.repeats("Send batch one organiser emails", "Send batch 1 organiser emails", "cmo", "cmo")
        )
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
        listed = board_review_gate.front({"actionDrops": [{"title": "Post the WhatsApp update"}]})
        self.assertIn("Post the WhatsApp update", listed[-1])

    def test_a_stuck_item_is_not_offered_until_the_minutes_cover_it(self) -> None:
        board_store.put_action(
            self.table,
            {
                "actionId": "stuck-1",
                "title": "Chase the venue",
                "status": "open",
                "reaffirmedByMeetingIds": ["a", "b", "c"],
                "carriedUnchanged": 3,
            },
        )
        self.assertFalse(board_stuck.is_stuck({"status": "open", "reaffirmedByMeetingIds": ["a", "b", "c"]}))
        self.assertEqual(board_stuck.offered(board_store.list_actions(self.table)), [])
        self.assertEqual(board_stuck.without(self.table, [{"title": "Chase the venue", "question": "Now?"}]), [])
        self.assertFalse(board_stuck.covered(self.table, {"actions": [], "founderAsks": []}))
        self.assertTrue(
            board_stuck.covered(
                self.table,
                {"founderAsks": [{"actionId": "stuck-1", "ask": "Close this?"}]},
            )
        )
        for text in ("Draft one note", "Draft two notes", "Draft three notes"):
            board_founder.remember(self.table, [{"ask": text}])
        self.assertFalse(
            board_stuck.covered(
                self.table,
                {"founderAsks": [{"actionId": "stuck-1", "ask": "What should happen to the venue?"}]},
            )
        )

    def test_a_close_and_a_task_clear_the_unchanged_streak(self) -> None:
        board_store.put_action(
            self.table,
            {
                "actionId": "stuck-2",
                "title": "Chase the venue",
                "status": "open",
                "assignee": "coo",
                "carriedUnchanged": 3,
            },
        )
        board_actions.create_actions_from_minutes(
            self.table,
            minutes={
                "actions": [
                    {
                        "title": "Chase the venue",
                        "sameAs": "stuck-2",
                        "outcome": "close",
                        "reason": "The hall is booked.",
                    }
                ]
            },
            meeting_id="m-9",
        )
        closed = board_store.get_action(self.table, "stuck-2")
        self.assertIsNotNone(closed)
        assert closed is not None
        self.assertEqual(closed["status"], "done")
        self.assertEqual(closed["carriedUnchanged"], 0)
        self.assertIn("booked", closed["note"])
        board_store.put_action(
            self.table,
            {"actionId": "stuck-3", "title": "Write the parent email", "status": "open", "carriedUnchanged": 3},
        )
        settings = board_store.load_settings(self.table)
        settings.setdefault("staff", {})["enabled"] = True
        board_store.save_settings(self.table, settings)
        with mock.patch.dict("os.environ", {"BOARD_STAFF_ENABLED": "true"}):
            board_actions.create_actions_from_minutes(
                self.table,
                minutes={
                    "actions": [
                        {
                            "title": "Write the parent email",
                            "sameAs": "stuck-3",
                            "outcome": "task",
                            "assignee": "coo",
                            "dueInDays": 2,
                            "detail": "Write the parent email",
                        }
                    ]
                },
                meeting_id="m-10",
            )
            self.assertTrue(
                board_stuck.covered(
                    self.table,
                    {"actions": [{"sameAs": "stuck-3", "outcome": "task", "assignee": "coo", "dueInDays": 2}]},
                )
            )
        tasked = board_store.get_action(self.table, "stuck-3")
        self.assertIsNotNone(tasked)
        assert tasked is not None
        self.assertEqual(tasked["status"], "open")
        self.assertEqual(tasked["carriedUnchanged"], 0)
        self.assertFalse(board_stuck.is_stuck(tasked))

    def test_a_stuck_item_stays_when_the_minutes_omit_outcome_or_staff_is_off(self) -> None:
        board_store.put_action(
            self.table,
            {"actionId": "stuck-4", "title": "Chase the venue", "status": "open", "carriedUnchanged": 3},
        )
        named = {"actions": [{"sameAs": "stuck-4", "assignee": "coo", "dueInDays": 2, "title": "Chase the venue"}]}
        self.assertFalse(board_stuck.covered(self.table, named))
        board_actions.create_actions_from_minutes(self.table, minutes=named, meeting_id="m-11")
        carried = board_store.get_action(self.table, "stuck-4")
        self.assertIsNotNone(carried)
        assert carried is not None
        self.assertEqual(carried["carriedUnchanged"], 4)
        board_store.put_action(
            self.table,
            {"actionId": "stuck-5", "title": "Write the parent email", "status": "open", "carriedUnchanged": 3},
        )
        tasked = {
            "actions": [
                {
                    "sameAs": "stuck-5",
                    "outcome": "task",
                    "assignee": "coo",
                    "dueInDays": 2,
                    "title": "Write the parent email",
                }
            ]
        }
        self.assertFalse(board_stuck.covered(self.table, tasked))
        board_actions.create_actions_from_minutes(self.table, minutes=tasked, meeting_id="m-12")
        stayed = board_store.get_action(self.table, "stuck-5")
        self.assertIsNotNone(stayed)
        assert stayed is not None
        self.assertEqual(stayed["carriedUnchanged"], 3)
        settings = board_store.load_settings(self.table)
        settings.setdefault("staff", {})["enabled"] = True
        board_store.save_settings(self.table, settings)
        with mock.patch.dict("os.environ", {"BOARD_STAFF_ENABLED": "true"}):
            with mock.patch("board_staff.create_task", side_effect=RuntimeError("staff down")):
                board_actions.create_actions_from_minutes(self.table, minutes=tasked, meeting_id="m-13")
        failed = board_store.get_action(self.table, "stuck-5")
        self.assertIsNotNone(failed)
        assert failed is not None
        self.assertEqual(failed["carriedUnchanged"], 3)

    def test_reading_the_week_does_not_create_a_staff_task(self) -> None:
        with mock.patch("board_staff.create_task") as create:
            board_founder.week_lists(self.table)
        create.assert_not_called()

    def test_an_uncovered_stuck_item_is_asked_again_once(self) -> None:
        board_store.put_action(
            self.table,
            {"actionId": "stuck-1", "title": "Chase the venue", "status": "open", "carriedUnchanged": 3},
        )
        payload = {"headline": "Done", "founderAsks": [{"actionId": "stuck-1", "ask": "Close the venue chase?"}]}
        with mock.patch.object(
            board_meeting_json, "chair_object", return_value=(payload, type("C", (), {"usage": {}, "model": "test"})())
        ) as chair:
            minutes = board_minutes.ensure_stuck(
                self.table, {"agenda": []}, {"actions": []}, [], {"ceo": {}}, "ceo", set(), lambda **_kw: None
            )
        chair.assert_called_once()
        self.assertEqual(minutes["founderAsks"][0]["actionId"], "stuck-1")
        self.assertIn("actionId", chair.call_args.args[2][-1]["content"])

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
