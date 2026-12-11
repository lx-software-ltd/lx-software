"""Calendar tools: list, add in act, add in propose, and the limits."""

from __future__ import annotations

import board_calendar
import board_store
import board_tools
from board_hk import today_hkt
from board_tools_core import ToolContext
from test_board import BoardTestCase


def _add(title: str, due: str) -> dict[str, str | int]:
    return {
        "title": title,
        "detail": "What done looks like.",
        "dueDate": due,
        "minutes": 30,
        "reason": "The week needs it.",
    }


class CalendarToolTests(BoardTestCase):
    def _ctx(self, mode: str, persona_id: str = "cmo") -> ToolContext:
        settings = board_store.load_settings(self.table)
        settings.setdefault("tools", {})["globalMode"] = mode
        return ToolContext(
            table=self.table, settings=settings, persona_id=persona_id, actor="persona", display_name=persona_id.upper()
        )

    def _run(self, mode: str, name: str, args: dict, persona_id: str = "cmo") -> board_tools.ToolOutcome:
        op = board_tools.build_registry()[name]
        return board_tools.execute_call(self._ctx(mode, persona_id), op, args)

    def test_list_returns_open_rows_and_counts(self) -> None:
        due = today_hkt()
        board_calendar.create_item(
            self.table, {"title": "Read the guide", "detail": "", "dueDate": due, "minutes": 30}, added_by="owner"
        )
        outcome = self._run("act", "board_calendar_list", {})
        self.assertEqual(outcome.status, "ok")
        self.assertEqual(outcome.result["count"], 1)
        self.assertEqual(outcome.result["items"][0]["title"], "Read the guide")
        self.assertIn("open", outcome.result["counts"])

    def test_add_in_act_writes_and_propose_only_opens_an_approval(self) -> None:
        due = today_hkt()
        proposed = self._run("propose", "board_calendar_add", _add("Pitch one new editor", due))
        self.assertEqual(proposed.status, "pending_approval")
        self.assertEqual(board_calendar.list_items(self.table), [])
        acted = self._run("act", "board_calendar_add", _add("Pitch one new editor", due))
        self.assertEqual(acted.status, "ok", msg=acted.result)
        item = board_calendar.get_item(self.table, acted.result["itemId"])
        assert item is not None
        self.assertEqual(item["addedBy"], "persona:cmo")
        self.assertEqual(item["persona"], "cmo")

    def test_duplicate_and_daily_limit(self) -> None:
        due = today_hkt()
        first = self._run("act", "board_calendar_add", _add("Pitch one new editor", due))
        self.assertEqual(first.status, "ok", msg=first.result)
        duplicate = self._run("act", "board_calendar_add", _add("Pitch one new editor", due))
        self.assertEqual(duplicate.status, "error")
        self.assertIn("already covers", duplicate.result["error"])
        titles = [
            "File the typeface licence",
            "Walk the education expo",
            "Join the parents group",
            "Read the summer guide",
        ]
        for title in titles:
            outcome = self._run("act", "board_calendar_add", _add(title, due))
            self.assertEqual(outcome.status, "ok", msg=outcome.result)
        blocked = self._run("act", "board_calendar_add", _add("Send the sticker art", due))
        self.assertEqual(blocked.status, "error")
        self.assertIn("5 activities", blocked.result["error"])

    def test_update_cannot_finish_or_reschedule_a_founder_row(self) -> None:
        due = today_hkt()
        added = self._run("act", "board_calendar_add", _add("Pitch one new editor", due))
        persona_id = added.result["itemId"]
        finished = self._run(
            "act", "board_calendar_update", {"itemId": persona_id, "status": "done", "reason": "Done."}
        )
        self.assertEqual(finished.status, "error")
        self.assertIn("ticks", finished.result["error"])
        stored = board_calendar.get_item(self.table, persona_id)
        self.assertIsNotNone(stored)
        assert stored is not None
        self.assertEqual(stored["status"], "open")
        founder = board_calendar.create_item(
            self.table, {"title": "Founder keeps this", "detail": "", "dueDate": due, "minutes": 30}, added_by="owner"
        )
        moved = self._run(
            "act",
            "board_calendar_update",
            {"itemId": founder["itemId"], "dueDate": due, "reason": "Move it."},
        )
        self.assertEqual(moved.status, "error")
        self.assertIn("note", moved.result["error"].lower())
        noted = self._run(
            "act",
            "board_calendar_update",
            {"itemId": founder["itemId"], "note": "The draft is ready.", "reason": "Tell the founder."},
        )
        self.assertEqual(noted.status, "ok", msg=noted.result)
        self.assertEqual(noted.result["note"], "")
        self.assertEqual(noted.result["boardNotes"][-1]["text"], "The draft is ready.")
        self.assertEqual(noted.result["boardNotes"][-1]["by"], "persona:cmo")
        dismissed = self._run(
            "act", "board_calendar_update", {"itemId": persona_id, "status": "dismissed", "reason": "Drop it."}
        )
        self.assertEqual(dismissed.status, "ok", msg=dismissed.result)
        self.assertEqual(dismissed.result["status"], "dismissed")

    def test_only_the_author_edits_and_a_founder_tick_stays(self) -> None:
        due = today_hkt()
        added = self._run("act", "board_calendar_add", _add("Pitch one new editor", due))
        item_id = added.result["itemId"]
        other = self._run(
            "act",
            "board_calendar_update",
            {"itemId": item_id, "status": "dismissed", "reason": "Drop it."},
            persona_id="coo",
        )
        self.assertEqual(other.status, "error")
        self.assertIn("persona who added", other.result["error"])
        noted = self._run(
            "act",
            "board_calendar_update",
            {"itemId": item_id, "note": "Still worth a look.", "reason": "Comment."},
            persona_id="coo",
        )
        self.assertEqual(noted.status, "ok", msg=noted.result)
        self.assertEqual(noted.result["boardNotes"][-1]["text"], "Still worth a look.")
        board_calendar.update_item(self.table, item_id, {"occurrence": "done"}, actor="owner")
        reopened = self._run(
            "act",
            "board_calendar_update",
            {"itemId": item_id, "status": "open", "reason": "Bring it back."},
        )
        self.assertEqual(reopened.status, "error")
        self.assertIn("ticked", reopened.result["error"])
        stored = board_calendar.get_item(self.table, item_id)
        assert stored is not None
        self.assertEqual(stored["status"], "done")
        self.assertEqual(stored["note"], "")
