"""Meeting actions the seat cannot finish, and a rejected inbound reply."""

from __future__ import annotations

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
