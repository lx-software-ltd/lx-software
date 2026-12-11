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
        "minutes": 30,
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
        refused, missing = self.call(
            "/v1/admin/siutindei/board/calendar", "POST", {k: v for k, v in _body().items() if k != "minutes"}
        )
        self.assertEqual(refused, 400, msg=missing)
        self.assertIn("minutes", missing["message"])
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
        status, body = self.call(
            "/v1/admin/siutindei/board/calendar", "POST", _body(detail="Call 91234567 about the table")
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["message"], CONTACT_MESSAGE)
        status, body = self.call(
            "/v1/admin/siutindei/board/calendar", "POST", _body(detail="Call 85291234567 about the table")
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["message"], CONTACT_MESSAGE)
        status, made = self.call(
            "/v1/admin/siutindei/board/calendar", "POST", _body(title="Review the 2026 2027 school year plan")
        )
        self.assertEqual(status, 201, msg=made)
        status, made = self.call(
            "/v1/admin/siutindei/board/calendar", "POST", _body(title="Reference 20262027 in the pack")
        )
        self.assertEqual(status, 201, msg=made)
        status, made = self.call(
            "/v1/admin/siutindei/board/calendar", "POST", _body(detail="The batch number is 123456789 today")
        )
        self.assertEqual(status, 201, msg=made)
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

    def test_a_note_keeps_the_monthly_day_and_a_new_date_sets_it(self) -> None:
        with patch("board_calendar.today_hkt", return_value="2027-02-01"):
            _, made = self.call(
                "/v1/admin/siutindei/board/calendar",
                "POST",
                _body(dueDate="2027-01-31", repeat="monthly", repeatUntil="2027-12-31"),
            )
            item_id = made["item"]["itemId"]
            _, moved = self.call(
                f"/v1/admin/siutindei/board/calendar/{item_id}",
                "PUT",
                {"occurrence": "done", "expectedDueDate": "2027-01-31"},
            )
            self.assertEqual(moved["item"]["dueDate"], "2027-02-28")
            self.assertEqual(moved["item"]["repeatDay"], 31)
            status, noted = self.call(
                f"/v1/admin/siutindei/board/calendar/{item_id}",
                "PUT",
                {"note": "Booked the room.", "expectedDueDate": "2027-02-28"},
            )
            self.assertEqual(status, 200, msg=noted)
            self.assertEqual(noted["item"]["dueDate"], "2027-02-28")
            self.assertEqual(noted["item"]["repeatDay"], 31)
            self.assertEqual(noted["item"]["note"], "Booked the room.")
        with patch("board_calendar.today_hkt", return_value="2027-03-01"):
            status, nxt = self.call(
                f"/v1/admin/siutindei/board/calendar/{item_id}",
                "PUT",
                {"occurrence": "done", "expectedDueDate": "2027-02-28"},
            )
        self.assertEqual(status, 200, msg=nxt)
        self.assertEqual(nxt["item"]["dueDate"], "2027-03-31")
        status, shifted = self.call(
            f"/v1/admin/siutindei/board/calendar/{item_id}",
            "PUT",
            {"dueDate": "2027-04-15", "expectedDueDate": "2027-03-31"},
        )
        self.assertEqual(status, 200, msg=shifted)
        self.assertEqual(shifted["item"]["repeatDay"], 15)
        self.assertEqual(shifted["item"]["dueDate"], "2027-04-15")

    def test_a_finished_or_dismissed_row_does_not_tick_again(self) -> None:
        with patch("board_calendar.today_hkt", return_value="2026-12-06"):
            _, made = self.call(
                "/v1/admin/siutindei/board/calendar",
                "POST",
                _body(dueDate="2026-12-06", repeat="weekly", repeatUntil="2026-12-08"),
            )
            item_id = made["item"]["itemId"]
            closed = self.call(f"/v1/admin/siutindei/board/calendar/{item_id}", "PUT", {"occurrence": "done"})
            self.assertEqual(closed[0], 200, msg=closed[1])
            status, again = self.call(
                f"/v1/admin/siutindei/board/calendar/{item_id}",
                "PUT",
                {"occurrence": "done", "expectedDueDate": "2026-12-06"},
            )
            self.assertEqual(status, 400, msg=again)
            self.assertIn("ended", again["message"])
            stored = board_calendar.get_item(board_store.records_table(), item_id)
            assert stored is not None
            self.assertEqual(len(stored["history"]), 1)
            _, other = self.call("/v1/admin/siutindei/board/calendar", "POST", _body(title="One visit to drop"))
            other_id = other["item"]["itemId"]
            self.call(f"/v1/admin/siutindei/board/calendar/{other_id}", "PUT", {"status": "dismissed"})
            status, ticked = self.call(f"/v1/admin/siutindei/board/calendar/{other_id}", "PUT", {"occurrence": "done"})
        self.assertEqual(status, 400, msg=ticked)
        self.assertIn("dismissed", ticked["message"])
        stored = board_calendar.get_item(board_store.records_table(), other_id)
        assert stored is not None
        self.assertEqual(stored["status"], "dismissed")

    def test_board_notes_stay_apart_from_the_founder_note(self) -> None:
        _, made = self.call("/v1/admin/siutindei/board/calendar", "POST", _body(note="Founder wrote this."))
        item_id = made["item"]["itemId"]
        for index in range(21):
            board_calendar.append_board_note(self.table, item_id, f"Note number {index:02d}", actor="persona:cmo")
        stored = board_calendar.get_item(self.table, item_id)
        assert stored is not None
        self.assertEqual(stored["note"], "Founder wrote this.")
        self.assertEqual(len(stored["boardNotes"]), 20)
        self.assertEqual(stored["boardNotes"][0]["text"], "Note number 01")
        self.assertEqual(stored["boardNotes"][-1]["text"], "Note number 20")
        self.assertEqual(stored["boardNotes"][-1]["by"], "persona:cmo")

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
