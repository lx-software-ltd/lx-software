"""Founder's calendar: buckets, recurrence, validation, and the seed."""

from __future__ import annotations

from datetime import date
from unittest.mock import patch

import board_calendar
import board_context
import board_store
from board_calendar_rules import CONTACT_MESSAGE
from test_board import BoardTestCase

DAY = date(2026, 12, 10)


def _body(**overrides: object) -> dict:
    body: dict = {
        "title": "Read the Monday pack",
        "detail": "Approve the outreach batch.",
        "dueDate": "2026-12-10",
        "category": "approve",
    }
    body.update(overrides)
    return body


class CalendarHttpTests(BoardTestCase):
    def test_create_list_and_bucket_order(self) -> None:
        with patch("board_calendar.today_hkt", return_value=DAY.isoformat()):
            created, made = self.call("/v1/admin/siutindei/board/calendar", "POST", _body(dueDate="2026-12-08"))
            self.assertEqual(created, 201, msg=made)
            self.assertEqual(made["item"]["bucket"], "overdue")
            self.assertEqual(made["item"]["addedBy"], "owner")
            status, listed = self.call("/v1/admin/siutindei/board/calendar", "GET")
        self.assertEqual(status, 200, msg=listed)
        self.assertEqual(listed["counts"]["overdue"], 1)
        self.assertEqual(listed["items"][0]["itemId"], made["item"]["itemId"])
        self.assertIn("approve", listed["options"]["categories"])
        self.assertGreater(listed["seed"]["pending"], 0)

    def test_rejects_unknown_fields_contact_details_and_a_bad_date(self) -> None:
        status, body = self.call("/v1/admin/siutindei/board/calendar", "POST", _body(extra=True))
        self.assertEqual(status, 400, msg=body)
        self.assertIn("Unknown field", body["message"])
        status, body = self.call(
            "/v1/admin/siutindei/board/calendar", "POST", _body(title="Email ada@example.com today please")
        )
        self.assertEqual(status, 400, msg=body)
        self.assertEqual(body["message"], CONTACT_MESSAGE)
        status, body = self.call(
            "/v1/admin/siutindei/board/calendar", "POST", _body(detail="Call 9123 4567 about the table")
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["message"], CONTACT_MESSAGE)
        status, body = self.call("/v1/admin/siutindei/board/calendar", "POST", _body(dueDate="05/12/2026"))
        self.assertEqual(status, 400)
        self.assertIn("dueDate", body["message"])
        status, body = self.call("/v1/admin/siutindei/board/calendar", "POST", _body(startDate="2026-12-12"))
        self.assertEqual(status, 400)
        self.assertIn("startDate", body["message"])
        status, body = self.call(
            "/v1/admin/siutindei/board/calendar", "POST", _body(repeat="weekly", startDate="2026-12-01")
        )
        self.assertEqual(status, 400)
        self.assertIn("repeating", body["message"])

    def test_tick_skip_undo_and_a_stale_date(self) -> None:
        with patch("board_calendar.today_hkt", return_value="2026-12-06"):
            _, made = self.call(
                "/v1/admin/siutindei/board/calendar",
                "POST",
                _body(dueDate="2026-12-06", repeat="weekly", repeatUntil="2026-12-27"),
            )
            item_id = made["item"]["itemId"]
            status, moved = self.call(
                f"/v1/admin/siutindei/board/calendar/{item_id}",
                "PUT",
                {"occurrence": "done", "expectedDueDate": "2026-12-06"},
            )
            self.assertEqual(status, 200, msg=moved)
            self.assertEqual(moved["item"]["dueDate"], "2026-12-13")
            self.assertEqual(moved["item"]["status"], "open")
            self.assertEqual(moved["item"]["history"][0]["outcome"], "done")
            status, stale = self.call(
                f"/v1/admin/siutindei/board/calendar/{item_id}",
                "PUT",
                {"occurrence": "done", "expectedDueDate": "2026-12-06"},
            )
            self.assertEqual(status, 409, msg=stale)
            status, skipped = self.call(
                f"/v1/admin/siutindei/board/calendar/{item_id}",
                "PUT",
                {"occurrence": "skip", "expectedDueDate": "2026-12-13"},
            )
            self.assertEqual(status, 200, msg=skipped)
            self.assertEqual(skipped["item"]["dueDate"], "2026-12-20")
            self.assertEqual(skipped["item"]["history"][-1]["outcome"], "skipped")
            status, undone = self.call(
                f"/v1/admin/siutindei/board/calendar/{item_id}",
                "PUT",
                {"occurrence": "undo"},
            )
            self.assertEqual(status, 200, msg=undone)
            self.assertEqual(undone["item"]["dueDate"], "2026-12-13")

    def test_monthly_keeps_the_day_and_catches_up(self) -> None:
        with patch("board_calendar.today_hkt", return_value="2027-03-02"):
            _, made = self.call(
                "/v1/admin/siutindei/board/calendar",
                "POST",
                _body(dueDate="2027-01-31", repeat="monthly", repeatUntil="2027-12-31"),
            )
            item_id = made["item"]["itemId"]
            self.assertEqual(made["item"]["repeatDay"], 31)
            status, moved = self.call(
                f"/v1/admin/siutindei/board/calendar/{item_id}",
                "PUT",
                {"occurrence": "done"},
            )
        self.assertEqual(status, 200, msg=moved)
        self.assertEqual(moved["item"]["dueDate"], "2027-03-31")
        self.assertEqual(moved["item"]["repeatDay"], 31)

    def test_repeat_until_closes_the_series_and_done_is_refused(self) -> None:
        with patch("board_calendar.today_hkt", return_value="2026-12-06"):
            _, made = self.call(
                "/v1/admin/siutindei/board/calendar",
                "POST",
                _body(dueDate="2026-12-06", repeat="weekly", repeatUntil="2026-12-08"),
            )
            item_id = made["item"]["itemId"]
            status, refused = self.call(f"/v1/admin/siutindei/board/calendar/{item_id}", "PUT", {"status": "done"})
            self.assertEqual(status, 400, msg=refused)
            self.assertIn("repeats", refused["message"])
            status, closed = self.call(f"/v1/admin/siutindei/board/calendar/{item_id}", "PUT", {"occurrence": "done"})
        self.assertEqual(status, 200, msg=closed)
        self.assertEqual(closed["item"]["status"], "done")
        self.assertEqual(closed["item"]["dueDate"], "2026-12-06")

    def test_one_off_tick_and_undo(self) -> None:
        _, made = self.call("/v1/admin/siutindei/board/calendar", "POST", _body())
        item_id = made["item"]["itemId"]
        status, done = self.call(f"/v1/admin/siutindei/board/calendar/{item_id}", "PUT", {"occurrence": "done"})
        self.assertEqual(status, 200, msg=done)
        self.assertEqual(done["item"]["status"], "done")
        self.assertTrue(done["item"]["doneAt"])
        status, body = self.call(f"/v1/admin/siutindei/board/calendar/{item_id}", "PUT", {"occurrence": "skip"})
        self.assertEqual(status, 400, msg=body)
        status, opened = self.call(f"/v1/admin/siutindei/board/calendar/{item_id}", "PUT", {"occurrence": "undo"})
        self.assertEqual(status, 200, msg=opened)
        self.assertEqual(opened["item"]["status"], "open")

    def test_cap_and_delete(self) -> None:
        with patch("board_calendar.MAX_ITEMS", 1):
            status, _ = self.call("/v1/admin/siutindei/board/calendar", "POST", _body())
            self.assertEqual(status, 201)
            status, body = self.call("/v1/admin/siutindei/board/calendar", "POST", _body(title="Second activity"))
        self.assertEqual(status, 409, msg=body)
        self.assertIn("500", body["message"])

    def test_seed_is_idempotent_and_does_not_restore_a_deleted_row(self) -> None:
        status, body = self.call("/v1/admin/siutindei/board/calendar/seed", "POST", {})
        self.assertEqual(status, 200, msg=body)
        self.assertEqual(body["added"], 117)
        self.assertEqual(body["skipped"], 0)
        derived = board_calendar.get_item(board_store.records_table(), "vis-microbatch")
        assert derived is not None
        self.assertIn("date suggested", derived["source"])
        status, again = self.call("/v1/admin/siutindei/board/calendar/seed", "POST", {})
        self.assertEqual(again["added"], 0)
        status, _ = self.call("/v1/admin/siutindei/board/calendar/vis-microbatch", "DELETE")
        self.assertEqual(status, 200)
        self.call("/v1/admin/siutindei/board/calendar/seed", "POST", {})
        self.assertIsNone(board_calendar.get_item(board_store.records_table(), "vis-microbatch"))
        _, listed = self.call("/v1/admin/siutindei/board/calendar")
        self.assertEqual(listed["seed"]["pending"], 0)

    def test_from_and_to_filter_the_list(self) -> None:
        self.call("/v1/admin/siutindei/board/calendar", "POST", _body(dueDate="2026-12-01", title="Early activity"))
        self.call("/v1/admin/siutindei/board/calendar", "POST", _body(dueDate="2026-12-20", title="Later activity"))
        status, listed = self.call("/v1/admin/siutindei/board/calendar", "GET", query="from=2026-12-15&to=2026-12-31")
        self.assertEqual(status, 200, msg=listed)
        self.assertEqual([item["title"] for item in listed["items"]], ["Later activity"])

    def test_context_pack_keeps_the_calendar_block(self) -> None:
        with patch("board_calendar.today_hkt", return_value=DAY.isoformat()):
            for index in range(13):
                self.call(
                    "/v1/admin/siutindei/board/calendar",
                    "POST",
                    _body(title=f"Overdue task number {index:02d}", dueDate="2026-12-01"),
                )
            self.call(
                "/v1/admin/siutindei/board/calendar", "POST", _body(title="Due today task", dueDate=DAY.isoformat())
            )
            with patch("board_crawl.fetch", side_effect=OSError("offline")):
                pack = board_context.build_context_pack(self.table, board_store.load_settings(self.table), roster=[])
        text = pack["founderCalendar"]["text"]
        self.assertIn("Founder's calendar", text)
        self.assertIn(text, pack["text"])
        self.assertLessEqual(len(text), 3000)
        overdue = text.split("Today:")[0]
        self.assertEqual(overdue.count("\n- "), 12)
