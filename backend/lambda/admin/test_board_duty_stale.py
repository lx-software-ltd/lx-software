"""Duty tasks parked for three days close themselves and show on the daily review."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import board_duty_stale
import board_hk
import board_review
import board_staff_tick
import board_store
from test_board import BoardTestCase


def _ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class StaleDutyTests(BoardTestCase):
    def test_a_parked_duty_closes_and_a_collision_or_owner_task_stays(self) -> None:
        board_store.put_task(
            self.table,
            {
                "taskId": "old-duty",
                "status": "needs_owner",
                "origin": "duty",
                "createdAt": _ago(4),
            },
        )
        board_store.put_task(
            self.table,
            {
                "taskId": "collision",
                "status": "needs_owner",
                "origin": "duty",
                "importPhase": "collision",
                "createdAt": _ago(4),
            },
        )
        board_store.put_task(
            self.table,
            {
                "taskId": "owner-task",
                "status": "needs_owner",
                "origin": "owner",
                "createdAt": _ago(4),
            },
        )
        board_store.put_task(
            self.table,
            {
                "taskId": "just-parked",
                "status": "needs_owner",
                "origin": "duty",
                "brief": "Freshly parked duty",
                "createdAt": _ago(4),
                "updatedAt": _ago(0),
            },
        )
        self.assertEqual(board_duty_stale.close_stale(self.table), 1)
        closed = board_store.get_task(self.table, "old-duty")
        kept = board_store.get_task(self.table, "collision")
        owner = board_store.get_task(self.table, "owner-task")
        assert closed is not None and kept is not None and owner is not None
        self.assertEqual(closed["status"], "cancelled")
        self.assertEqual(kept["status"], "needs_owner")
        self.assertEqual(owner["status"], "needs_owner")
        fresh = board_store.get_task(self.table, "just-parked")
        assert fresh is not None
        self.assertEqual(fresh["status"], "needs_owner")
        self.assertEqual(board_duty_stale.closed_today(self.table), 1)
        pack = board_review.headline_pack(self.table, board_store.load_settings(self.table), board_hk.today_hkt())
        self.assertEqual(pack["tasks"]["staleDutiesClosed"], 1)
        self.assertEqual(pack["market"], {})
        self.assertTrue(pack["tasks"]["staleDutyBriefs"])
        tags = [tag for tag, _stage in board_staff_tick._continue_tick_stages(self.table, {})]
        self.assertLess(tags.index("board_duty_stale_failed"), tags.index("board_duties_tick_failed"))
