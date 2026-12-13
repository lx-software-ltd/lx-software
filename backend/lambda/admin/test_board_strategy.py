"""Strategy memory (D2) and bet read-back (D9)."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

import board_context
import board_hk
import board_review
import board_store
import board_strategy
import board_tools
from board_tools_core import ToolContext, ToolPermissionError
from test_board import BoardTestCase


def _enable_staff(table) -> dict:
    os.environ["BOARD_STAFF_ENABLED"] = "true"
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True})
    return board_store.save_settings(table, settings)


class StrategyMemoryTests(BoardTestCase):
    def test_empty_strategy_is_not_invented(self) -> None:
        doc = board_strategy.load(self.table)
        self.assertEqual(doc["thesis"], "")
        self.assertEqual(doc["bets"], [])
        self.assertEqual(board_strategy.for_pack(self.table), "")

    def test_founder_put_survives_a_reload_and_shows_on_overview(self) -> None:
        payload = {
            "thesis": "Parents find a Saturday activity in one search.",
            "bets": [
                {
                    "id": "bet-search",
                    "hypothesis": "Search Console clicks move listing views.",
                    "metric": "searchClicks",
                    "target": "unread until D5",
                    "readOn": "2026-12-18",
                    "kill": "No click growth in four weeks",
                    "owner": "cmo",
                    "next": "Connect Search Console",
                }
            ],
        }
        before = board_store.load_settings(self.table)["version"]
        status, body = self.call("/v1/admin/siutindei/board/settings", "PUT", {"strategy": {**payload, "version": 0}})
        self.assertEqual(status, 200)
        self.assertEqual(body["strategy"]["thesis"], payload["thesis"])
        self.assertEqual(len(body["strategy"]["bets"]), 1)
        self.assertEqual(body["strategy"]["version"], 1)
        self.assertEqual(body["strategy"]["updatedBy"], "owner")
        self.assertEqual(board_store.load_settings(self.table)["version"], before)
        self.assertLessEqual(len(body["strategy"]["compact"]), board_strategy.COMPACT_MAX)
        _, overview = self.call("/v1/admin/siutindei/board")
        self.assertEqual(overview["strategy"]["bets"][0]["id"], "bet-search")
        packed = board_strategy.for_pack(self.table)
        self.assertIn("Parents find a Saturday activity", packed)
        text = board_context.render_context_pack(
            {"roster": [], "brief": "", "scoreboard": "Sessions: unread.", "strategy": packed}
        )
        self.assertLess(text.index("SCOREBOARD"), text.index("STRATEGY"))
        self.assertIn("Parents find a Saturday activity", text)

    def test_a_sixth_bet_is_refused(self) -> None:
        bets = [
            {
                "id": f"bet-{i}",
                "hypothesis": f"H{i}",
                "metric": "sessions",
                "target": "1",
                "readOn": "2026-12-18",
                "kill": "stop",
                "owner": "ceo",
                "next": "read",
            }
            for i in range(6)
        ]
        with self.assertRaises(ValueError):
            board_strategy.save(self.table, {"thesis": "x", "bets": bets})

    def test_only_the_chair_in_a_stored_strategy_meeting_updates_via_the_tool(self) -> None:
        settings = board_store.load_settings(self.table)
        board_store.put_meeting(
            self.table,
            {"meetingId": "weekly", "status": "running", "purpose": "strategy", "mode": "deepDive"},
        )
        board_store.put_meeting(
            self.table, {"meetingId": "standup", "status": "running", "purpose": "", "mode": "standup"}
        )
        chair = ToolContext(table=self.table, settings=settings, persona_id="ceo", kind="meeting", meeting_id="weekly")
        growth = ToolContext(table=self.table, settings=settings, persona_id="cmo", kind="meeting", meeting_id="weekly")
        chat = ToolContext(table=self.table, settings=settings, persona_id="ceo", kind="chat")
        other = ToolContext(table=self.table, settings=settings, persona_id="ceo", kind="meeting", meeting_id="standup")
        board_strategy.update_from_tool(chair, {"source": "weekly-review", "thesis": "Directory first.", "bets": []})
        self.assertEqual(board_strategy.load(self.table)["thesis"], "Directory first.")
        with self.assertRaises(ToolPermissionError):
            board_strategy.update_from_tool(growth, {"source": "weekly-review", "thesis": "Ads.", "bets": []})
        with self.assertRaises(ToolPermissionError):
            board_strategy.update_from_tool(chat, {"source": "weekly-review", "thesis": "Chat rewrite.", "bets": []})
        with self.assertRaises(ToolPermissionError):
            board_strategy.update_from_tool(other, {"thesis": "Standup rewrite.", "bets": []})

    def test_a_thesis_save_keeps_bets_and_a_stale_version_is_refused(self) -> None:
        board_strategy.save(
            self.table,
            {
                "thesis": "Directory first.",
                "bets": [{"id": "bet-1", "hypothesis": "Clicks move views.", "readOn": "2026-12-18"}],
            },
        )
        stored = board_strategy.load(self.table)
        status, body = self.call(
            "/v1/admin/siutindei/board/settings",
            "PUT",
            {"strategy": {"thesis": "Directory first. One search.", "version": stored["version"]}},
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["strategy"]["bets"][0]["id"], "bet-1")
        self.assertEqual(body["strategy"]["thesis"], "Directory first. One search.")
        stale, _stale_body = self.call(
            "/v1/admin/siutindei/board/settings",
            "PUT",
            {"strategy": {"thesis": "Replaced.", "version": stored["version"]}},
        )
        self.assertEqual(stale, 409)
        self.assertEqual(board_strategy.load(self.table)["thesis"], "Directory first. One search.")
        added, added_body = self.call(
            "/v1/admin/siutindei/board/settings",
            "PUT",
            {
                "strategy": {
                    "addBet": {"hypothesis": "A second bet.", "readOn": "2026-12-20"},
                    "version": body["strategy"]["version"],
                }
            },
        )
        self.assertEqual(added, 200)
        self.assertEqual(
            [bet["id"] for bet in added_body["strategy"]["bets"]], ["bet-1", added_body["strategy"]["bets"][1]["id"]]
        )
        self.assertEqual(added_body["strategy"]["bets"][0]["hypothesis"], "Clicks move views.")

    def test_a_bet_needs_a_real_date_and_a_unique_id(self) -> None:
        with self.assertRaises(ValueError):
            board_strategy.save(self.table, {"thesis": "x", "bets": [{"hypothesis": "H", "readOn": "next week"}]})
        with self.assertRaises(ValueError):
            board_strategy.save(
                self.table,
                {"thesis": "x", "bets": [{"id": "same", "hypothesis": "A"}, {"id": "same", "hypothesis": "B"}]},
            )

    def test_a_finished_bet_read_writes_only_the_result(self) -> None:
        board_strategy.save(
            self.table,
            {
                "thesis": "Search.",
                "bets": [{"id": "bet-due", "hypothesis": "Clicks move views.", "readOn": "2026-12-18"}],
            },
        )
        board_strategy.accept_deliverable(
            self.table,
            {"assignee": "data-analyst", "eventRef": {"kind": "bet-read", "id": "bet-due"}},
            'Notes before. {"result": "Clicks were 14."}',
        )
        stored = board_strategy.load(self.table)
        self.assertEqual(stored["thesis"], "Search.")
        self.assertEqual(stored["bets"][0]["result"], "Clicks were 14.")
        self.assertEqual(stored["version"], 1)
        status, body = self.call(
            "/v1/admin/siutindei/board/settings",
            "PUT",
            {"strategy": {"thesis": "Search. Directory first.", "version": stored["version"]}},
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["strategy"]["bets"][0]["result"], "Clicks were 14.")
        self.assertEqual(body["strategy"]["version"], 2)
        board_strategy.accept_deliverable(
            self.table,
            {"assignee": "data-analyst", "eventRef": {"kind": "bet-read", "id": "bet-due"}},
            "No JSON result here.",
        )
        self.assertEqual(board_strategy.load(self.table)["bets"][0]["result"], "Clicks were 14.")


class BetReadTests(BoardTestCase):
    def test_a_due_bet_creates_one_task_once(self) -> None:
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = _enable_staff(self.table)
        board_store.save_staff_override(self.table, "data-analyst", {"isActive": True})
        today = board_hk.today_hkt()
        board_strategy.save(
            self.table,
            {
                "thesis": "Search.",
                "bets": [
                    {
                        "id": "bet-due",
                        "hypothesis": "Clicks move views.",
                        "metric": "searchClicks",
                        "target": "unread",
                        "readOn": today,
                        "kill": "four weeks",
                        "owner": "cmo",
                        "next": "read",
                    }
                ],
            },
        )
        first = board_strategy.maybe_schedule_reads(self.table, settings)
        second = board_strategy.maybe_schedule_reads(self.table, settings)
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])
        tasks = board_store.list_tasks(self.table)
        self.assertEqual(sum(1 for row in tasks if "bet-due" in str(row.get("brief") or "")), 1)

    def test_compile_schedules_a_due_bet(self) -> None:
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = _enable_staff(self.table)
        board_store.save_staff_override(self.table, "data-analyst", {"isActive": True})
        today = board_hk.today_hkt()
        board_strategy.save(
            self.table,
            {
                "thesis": "Search.",
                "bets": [
                    {
                        "id": "bet-compile",
                        "hypothesis": "Clicks move views.",
                        "metric": "searchClicks",
                        "target": "unread",
                        "readOn": today,
                        "kill": "four weeks",
                        "owner": "cmo",
                        "next": "read",
                    }
                ],
            },
        )
        with (
            patch.object(board_review, "_narrative", return_value=""),
            patch("board_github._request", side_effect=AssertionError("compile must not call GitHub")),
        ):
            board_review.compile(self.table, settings, today, duties=True)
        self.assertTrue(any("bet-compile" in str(row.get("brief") or "") for row in board_store.list_tasks(self.table)))
        self.assertTrue(
            any(
                "Do not call a strategy tool" in str(row.get("brief") or "")
                for row in board_store.list_tasks(self.table)
            )
        )

    def test_opening_another_days_review_does_not_create_a_task(self) -> None:
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        settings = _enable_staff(self.table)
        board_store.save_staff_override(self.table, "data-analyst", {"isActive": True})
        board_strategy.save(
            self.table,
            {
                "thesis": "Search.",
                "bets": [
                    {
                        "id": "bet-old",
                        "hypothesis": "Clicks move views.",
                        "readOn": "2020-01-01",
                        "metric": "searchClicks",
                        "target": "1",
                    }
                ],
            },
        )
        status, body = self.call("/v1/admin/siutindei/board/review", query="date=2020-01-01")
        self.assertEqual(status, 200)
        self.assertEqual(body["review"]["date"], "2020-01-01")
        self.assertFalse(any("bet-old" in str(row.get("brief") or "") for row in board_store.list_tasks(self.table)))
        with (
            patch.object(board_review, "_narrative", return_value=""),
            patch("board_github._request", side_effect=AssertionError("compile must not call GitHub")),
        ):
            board_review.compile(self.table, settings, board_hk.today_hkt())
        self.assertFalse(any("bet-old" in str(row.get("brief") or "") for row in board_store.list_tasks(self.table)))


class StrategyToolRegistryTests(unittest.TestCase):
    def test_board_tool_exposes_get_and_update(self) -> None:
        names = {op.name for op in board_tools.REGISTRY.values() if op.tool_id == "board"}
        self.assertIn("board_get_strategy", names)
        self.assertIn("board_update_strategy", names)
