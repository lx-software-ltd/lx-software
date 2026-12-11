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
        status, body = self.call("/v1/admin/siutindei/board/settings", "PUT", {"strategy": payload})
        self.assertEqual(status, 200)
        self.assertEqual(body["strategy"]["thesis"], payload["thesis"])
        self.assertEqual(len(body["strategy"]["bets"]), 1)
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

    def test_only_the_chair_in_a_weekly_review_updates_via_the_tool(self) -> None:
        settings = board_store.load_settings(self.table)
        chair = ToolContext(table=self.table, settings=settings, persona_id="ceo", kind="meeting")
        growth = ToolContext(table=self.table, settings=settings, persona_id="cmo", kind="meeting")
        board_strategy.update_from_tool(chair, {"source": "weekly-review", "thesis": "Directory first.", "bets": []})
        self.assertEqual(board_strategy.load(self.table)["thesis"], "Directory first.")
        with self.assertRaises(ToolPermissionError):
            board_strategy.update_from_tool(growth, {"source": "weekly-review", "thesis": "Ads.", "bets": []})
        with self.assertRaises(ToolPermissionError):
            board_strategy.update_from_tool(chair, {"thesis": "Chat rewrite.", "bets": []})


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
            board_review.compile(self.table, settings, today)
        self.assertTrue(any("bet-compile" in str(row.get("brief") or "") for row in board_store.list_tasks(self.table)))


class StrategyToolRegistryTests(unittest.TestCase):
    def test_board_tool_exposes_get_and_update(self) -> None:
        names = {op.name for op in board_tools.REGISTRY.values() if op.tool_id == "board"}
        self.assertIn("board_get_strategy", names)
        self.assertIn("board_update_strategy", names)
