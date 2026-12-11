"""Scoreboard rows: target, actual and pace, in the metric the board can read."""

from __future__ import annotations

import unittest

import board_context
import board_scoreboard
import board_sheet


class ScoreboardTests(unittest.TestCase):
    def test_a_reading_with_no_goal_does_not_invent_a_target(self) -> None:
        rows = board_scoreboard.build({"sessions": 32}, goals={}, weekday=3)
        text = board_scoreboard.render(rows)
        self.assertIn("Web sessions, last 7 days: 32. Target: none. Pace: no target.", text)

    def test_pace_uses_the_part_of_the_week_that_has_passed(self) -> None:
        monday = _row(board_scoreboard.build({"qualified": 5}, goals={"qualified": 10}, weekday=0), "qualified")
        self.assertEqual(monday["pace"], "on pace")
        thursday_rows = board_scoreboard.build({"qualified": 5}, goals={"qualified": 10}, weekday=3)
        thursday = _row(thursday_rows, "qualified")
        self.assertEqual(thursday["pace"], "behind")
        self.assertIn("5 of 10", board_scoreboard.render(thursday_rows))

    def test_a_missing_reading_is_unread_and_search_needs_the_tool(self) -> None:
        rows = board_scoreboard.build({"conversions": None}, goals={}, weekday=3)
        by_id = {row["id"]: row for row in rows}
        self.assertEqual(by_id["conversions"]["pace"], "unread")
        self.assertEqual(by_id["searchClicks"]["note"], "needs D5")
        self.assertEqual(by_id["indexedPages"]["note"], "needs D5")
        text = board_scoreboard.render(rows)
        self.assertIn("Search clicks: needs D5.", text)
        self.assertIn("Pages indexed: needs D5.", text)

    def test_the_pack_opens_with_the_scoreboard(self) -> None:
        text = board_context.render_context_pack(
            {
                "roster": [],
                "brief": "",
                "scoreboard": "Web sessions, last 7 days: 32. Target: none. Pace: no target.",
            }
        )
        self.assertLess(text.index("SCOREBOARD"), text.index("--- Board members ---"))

    def test_the_fact_sheet_carries_the_same_lines(self) -> None:
        text = board_sheet.render(
            {
                "signals": {},
                "scoreboard": "Web sessions, last 7 days: 32. Target: none. Pace: no target.",
            }
        )
        self.assertTrue(text.startswith("FACT SHEET\nSCOREBOARD\nWeb sessions"))


def _row(rows: list[dict], metric_id: str) -> dict:
    return next(row for row in rows if row["id"] == metric_id)


if __name__ == "__main__":
    unittest.main()
