"""Naming of Evolve Sprouts rows the mirror skips."""

from __future__ import annotations

import unittest

import evolvesprouts_finance_rejects as rejects


class TestClassifyIncomplete(unittest.TestCase):
    def test_complete_row_is_not_recorded(self) -> None:
        rows: list[dict] = []
        self.assertEqual(
            rejects.classify_incomplete(rows, "expense", "e1", "Example Vendor", True, True, True),
            0,
        )
        self.assertEqual(rows, [])

    def test_missing_id_is_ignored(self) -> None:
        rows: list[dict] = []
        self.assertEqual(
            rejects.classify_incomplete(rows, "invoice", "  ", "INV-1", False, False, False, True),
            0,
        )
        self.assertEqual(rows, [])

    def test_names_every_missing_field_and_a_second_count(self) -> None:
        rows: list[dict] = []
        self.assertEqual(
            rejects.classify_incomplete(
                rows, "invoice", "inv-1", "  INV-1   Example Family  ", False, False, False, True
            ),
            1,
        )
        self.assertEqual(
            rows,
            [
                {
                    "kind": "invoice",
                    "id": "inv-1",
                    "label": "INV-1 Example Family",
                    "missing": ["amount", "currency", "date"],
                    "countedTwice": True,
                }
            ],
        )

    def test_open_balance_with_a_currency_is_counted_once(self) -> None:
        rows: list[dict] = []
        rejects.classify_incomplete(rows, "invoice", "inv-2", "INV-2", True, True, False, True)
        self.assertEqual(rows[0]["missing"], ["date"])
        self.assertNotIn("countedTwice", rows[0])

    def test_list_stops_at_the_limit_while_the_count_continues(self) -> None:
        rows: list[dict] = []
        for index in range(rejects.ROW_LIMIT + 3):
            self.assertEqual(
                rejects.classify_incomplete(rows, "expense", f"e{index}", f"e{index}", False, True, True),
                1,
            )
        self.assertEqual(len(rows), rejects.ROW_LIMIT)
        self.assertEqual(rows[-1]["id"], f"e{rejects.ROW_LIMIT - 1}")


class TestStoredRejects(unittest.TestCase):
    def test_drops_corrupt_entries(self) -> None:
        self.assertEqual(rejects.stored_rejects(None), [])
        self.assertEqual(
            rejects.stored_rejects(
                [
                    {"kind": "nope", "id": "x", "missing": ["amount"]},
                    {"kind": "refund", "id": " ", "missing": ["date"]},
                    {"kind": "expense", "id": "e1", "missing": ["amount", "nope"], "countedTwice": False},
                    "row",
                ]
            ),
            [{"kind": "expense", "id": "e1", "label": "", "missing": ["amount"]}],
        )
