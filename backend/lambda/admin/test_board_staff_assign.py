"""Meeting actions the seat cannot finish, and a rejected inbound reply."""

from __future__ import annotations

from unittest.mock import patch

import board_staff_assign
import board_store
from test_board import BoardTestCase


def _ctx(table: object, kind: str) -> object:
    return type("Ctx", (), {"table": table, "settings": {"staff": {"maxRunningTasks": 4}}, "kind": kind})()


class StaffAssignTests(BoardTestCase):
    def test_a_meeting_action_for_a_group_post_is_refused(self) -> None:
        meeting = _ctx(self.table, "meeting")
        refused = board_staff_assign.refuse(
            meeting, {"brief": "Post the note in the facebook groups.", "assignee": "cmo"}
        )
        self.assertIn("minutes", refused or "")
        owner = _ctx(self.table, "chat")
        self.assertIsNone(
            board_staff_assign.refuse(owner, {"brief": "Post the note in the facebook groups.", "assignee": "cmo"})
        )

    def test_queue_full_still_refuses(self) -> None:
        for index in range(8):
            board_store.put_task(self.table, {"taskId": f"run-{index}", "status": "running", "assignee": "cmo"})
        ctx = _ctx(self.table, "task")
        self.assertEqual(board_staff_assign.refuse(ctx, {"brief": "Write a note.", "assignee": "cmo"}), "queue full")

    def test_a_draft_email_is_allowed_and_sending_one_is_not(self) -> None:
        meeting = _ctx(self.table, "meeting")
        draft = "Done looks like: draft an email for the founder to send."
        send = "Done looks like: send the email to the school."
        self.assertIsNone(board_staff_assign.refuse(meeting, {"brief": draft, "assignee": "cmo"}))
        self.assertIn("minutes", board_staff_assign.refuse(meeting, {"brief": send, "assignee": "cmo"}) or "")
        notes = "Summarise feedback from in-person sessions."
        self.assertIsNone(board_staff_assign.refuse(meeting, {"brief": notes, "assignee": "cmo"}))
        visit = "Meet the school in person and collect the form."
        self.assertIn("minutes", board_staff_assign.refuse(meeting, {"brief": visit, "assignee": "cmo"}) or "")

    def test_a_persona_assignee_is_checked_against_that_persona(self) -> None:
        seen: dict[str, str] = {}

        def fake(_settings: object, persona: str, **kwargs: object) -> list[object]:
            seen["persona"] = persona
            seen["seat"] = str(kwargs.get("seat_id") or "")
            return []

        meeting = _ctx(self.table, "meeting")
        meeting.persona_id = "chair"  # type: ignore[attr-defined]
        with patch("board_tools.available_ops", fake):
            board_staff_assign.refuse(meeting, {"brief": "Done looks like: send the note.", "assignee": "cmo"})
        self.assertEqual(seen.get("persona"), "cmo")
        self.assertEqual(seen.get("seat"), "")

    def test_a_rejected_inbound_reply_cancels_the_task(self) -> None:
        board_store.put_task(
            self.table,
            {"taskId": "reply-1", "status": "waiting_approval", "origin": "event", "assignee": "cmo"},
        )
        closed = board_staff_assign.rejected_inbound(
            self.table,
            {"taskId": "reply-1", "origin": "event"},
            {"status": "rejected", "op": "meta_reply_dm", "note": "wrong thread"},
        )
        self.assertTrue(closed)
        saved = board_store.get_task(self.table, "reply-1")
        assert saved is not None
        self.assertEqual(saved["status"], "cancelled")
        self.assertIn("wrong thread", saved.get("failureReason") or "")
