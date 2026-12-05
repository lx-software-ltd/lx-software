"""Catalog stops: non-family rows, paired page names, and cancelled sheets."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import board_catalog_pause
import board_store
from contract_constants import BOARD_CATALOG_DESCRIBE_BATCH_SIZE, BOARD_CATALOG_FETCH_CAP
from test_board import BoardTestCase


class CatalogPauseTests(BoardTestCase):
    def test_describe_batch_is_capped_at_the_fetch_cap(self) -> None:
        self.assertEqual(
            board_catalog_pause.describe_limit(),
            min(int(BOARD_CATALOG_DESCRIBE_BATCH_SIZE), int(BOARD_CATALOG_FETCH_CAP)),
        )
        self.assertLessEqual(board_catalog_pause.describe_limit(), int(BOARD_CATALOG_FETCH_CAP))

    def test_missing_describe_switch_stays_on(self) -> None:
        self.assertTrue(board_catalog_pause.enrich_enabled({}))
        self.assertTrue(board_catalog_pause.enrich_enabled({"catalog": {}}))
        self.assertFalse(board_catalog_pause.enrich_enabled({"catalog": {"enrichEnabled": False}}))

    def test_drop_row_rejects_facilities_and_a_link_for_another_place(self) -> None:
        self.assertTrue(board_catalog_pause.drop_row("Public toilet, Stanley"))
        self.assertTrue(board_catalog_pause.drop_row("Stanley Sports Centre", "https://lcsd.example/aberdeen"))
        self.assertFalse(board_catalog_pause.drop_row("Stanley Sports Centre", "https://lcsd.example/stanley"))
        self.assertFalse(board_catalog_pause.drop_row("Harbour Club", "https://harbour.example/about"))

    def test_page_rejected_uses_the_name_paired_with_the_url(self) -> None:
        rules = {
            "urls": ["https://lcsd.example/a"],
            "names": ["Aberdeen Sports Centre"],
            "pairs": [("https://lcsd.example/a", "Stanley Sports Centre")],
        }
        self.assertTrue(
            board_catalog_pause.page_rejected("Welcome to Aberdeen Sports Centre", "https://lcsd.example/a", rules)
        )
        self.assertFalse(
            board_catalog_pause.page_rejected("Stanley Sports Centre hours", "https://lcsd.example/a", rules)
        )
        unpaired = {"urls": ["https://lcsd.example/a"], "names": ["Stanley Sports Centre"], "pairs": []}
        self.assertFalse(
            board_catalog_pause.page_rejected("Aberdeen Sports Centre", "https://lcsd.example/a", unpaired)
        )
        unnamed = {"urls": [], "names": ["Stanley Sports Centre"], "pairs": []}
        self.assertTrue(
            board_catalog_pause.page_rejected("Aberdeen Sports Centre", "https://lcsd.example/other", unnamed)
        )

    def test_held_claims_and_failed_count_include_recent_cancels(self) -> None:
        recent = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        old = (datetime.now(timezone.utc) - timedelta(days=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
        week = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        board_store.put_task(
            self.table,
            {
                "taskId": "hold-recent",
                "status": "cancelled",
                "eventRef": {"kind": "catalog-micro-batch", "districtId": "southern"},
                "createdAt": recent,
            },
        )
        board_store.put_task(
            self.table,
            {
                "taskId": "hold-old",
                "status": "cancelled",
                "eventRef": {"kind": "catalog-micro-batch", "districtId": "eastern"},
                "createdAt": old,
            },
        )
        for index in range(3):
            board_store.put_task(
                self.table,
                {
                    "taskId": f"hold-week-{index}",
                    "status": "cancelled",
                    "eventRef": {"kind": "catalog-micro-batch", "districtId": "wan-chai"},
                    "createdAt": week,
                },
            )
        held = board_catalog_pause.held_claims(self.table)
        self.assertIn("southern", held)
        self.assertNotIn("eastern", held)
        self.assertIn("wan-chai", held)
        board_store.put_task(
            self.table,
            {
                "taskId": "enrich-recent",
                "status": "cancelled",
                "eventRef": {"kind": "catalog-enrich", "districtId": "southern"},
                "createdAt": recent,
            },
        )
        board_store.put_task(
            self.table,
            {
                "taskId": "enrich-old",
                "status": "cancelled",
                "eventRef": {"kind": "catalog-enrich", "districtId": "southern"},
                "createdAt": old,
            },
        )
        board_store.put_task(
            self.table,
            {
                "taskId": "enrich-parked",
                "status": "needs_owner",
                "eventRef": {"kind": "catalog-enrich", "districtId": "southern"},
                "createdAt": old,
            },
        )
        self.assertEqual(board_catalog_pause.failed_count(self.table, "southern"), 2)
