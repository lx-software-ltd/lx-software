"""Pipeline neighbourhood column. The staff district filter is the full name."""

from __future__ import annotations

import os
import unittest

import board_prospect_neighbour
import board_prospects
from test_board import BoardTestCase


class NeighbourLabelTests(unittest.TestCase):
    def test_stanley_is_the_neighbour_of_southern(self) -> None:
        self.assertEqual(board_prospect_neighbour.neighbour_label({"district": "Stanley"}), "Stanley")
        self.assertEqual(
            board_prospect_neighbour.neighbour_label({"district": "Southern", "address": "Stanley Plaza, Stanley"}),
            "Stanley",
        )
        self.assertEqual(
            board_prospect_neighbour.neighbour_label({"district": "Southern", "raw": {"address": "赤柱佳美道"}}),
            "Stanley",
        )

    def test_a_district_name_alone_is_not_a_neighbour(self) -> None:
        self.assertEqual(board_prospect_neighbour.neighbour_label({"district": "Southern"}), "")
        self.assertEqual(board_prospect_neighbour.neighbour_label({"district": "Sha Tin"}), "")

    def test_stanley_street_in_central_is_not_stanley(self) -> None:
        self.assertEqual(
            board_prospect_neighbour.neighbour_label(
                {"district": "Central and Western", "address": "10 Stanley Street"}
            ),
            "",
        )
        self.assertEqual(
            board_prospect_neighbour.neighbour_label(
                {"district": "Central and Western", "address": "3/F, 10 Stanley Street, Central"}
            ),
            "Central",
        )

    def test_a_stored_neighbour_is_shown_only_when_it_fits_the_district(self) -> None:
        self.assertEqual(
            board_prospect_neighbour.neighbour_label({"district": "Southern", "neighbour": "Stanley"}),
            "Stanley",
        )
        self.assertEqual(
            board_prospect_neighbour.neighbour_label({"district": "Sha Tin", "neighbour": "Stanley"}),
            "",
        )
        self.assertEqual(
            board_prospect_neighbour.neighbour_label({"district": "Sha Tin", "neighbour": "Harbour Steps"}),
            "Harbour Steps",
        )

    def test_an_update_keeps_stanley_until_the_district_changes(self) -> None:
        self.assertEqual(board_prospect_neighbour.stored_neighbour("Southern", "Southern", None, "Stanley"), "Stanley")
        self.assertEqual(board_prospect_neighbour.stored_neighbour("", "Southern", None, "Stanley"), "Stanley")
        self.assertEqual(board_prospect_neighbour.stored_neighbour("Sha Tin", "Sha Tin", None, "Stanley"), "")
        self.assertEqual(
            board_prospect_neighbour.stored_neighbour("Repulse Bay", "Southern", None, "Stanley"),
            "Repulse Bay",
        )


class ProspectNeighbourTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))

    def test_upsert_stores_stanley_under_southern(self) -> None:
        row, created = board_prospects.upsert(
            self.table,
            name="Stanley Swim Club",
            type="provider",
            district="Stanley",
            website="https://swim.example",
        )
        self.assertTrue(created)
        self.assertEqual(row["district"], "Southern")
        self.assertEqual(row["neighbour"], "Stanley")
        shown = board_prospects.public_row(row)
        self.assertEqual(shown["neighbour"], "Stanley")
        self.assertNotIn("raw", shown)

    def test_a_legacy_row_shows_the_neighbour_from_its_address(self) -> None:
        shown = board_prospects.public_row(
            {"prospectId": "old", "name": "Bay", "district": "Southern", "raw": {"address": "Repulse Bay Road"}}
        )
        self.assertEqual(shown["neighbour"], "Repulse Bay")

    def test_a_moved_row_hides_the_old_neighbour(self) -> None:
        shown = board_prospects.public_row(
            {"prospectId": "moved", "name": "Club", "district": "Sha Tin", "neighbour": "Stanley"}
        )
        self.assertEqual(shown["neighbour"], "")

    def test_district_filter_is_the_full_name(self) -> None:
        rows = (
            ("Stanley Swim Club", "Southern", "https://swim.example"),
            ("Sha Tin Playhouse", "Sha Tin", "https://play.example"),
            ("Sham Shui Po Hall", "Sham Shui Po", "https://sham.example"),
            ("Wan Chai Centre", "Wan Chai", "https://wanchai.example"),
            ("Tsuen Wan Hall", "Tsuen Wan", "https://tsuenwan.example"),
        )
        for name, district, website in rows:
            board_prospects.upsert(self.table, name=name, type="venue", district=district, website=website)

        def names(district: str) -> set[str]:
            return {row["name"] for row in board_prospects.list_for_api(self.table, district=district)["prospects"]}

        self.assertEqual(names("Sha"), set())
        self.assertEqual(names("sha"), set())
        self.assertEqual(names("Sou"), set())
        self.assertEqual(names("Wan"), set())
        self.assertEqual(names("Sha Tin"), {"Sha Tin Playhouse"})
        self.assertEqual(names("Sham Shui Po"), {"Sham Shui Po Hall"})
        self.assertEqual(names("Wan Chai"), {"Wan Chai Centre"})
        self.assertEqual(names("Tsuen Wan"), {"Tsuen Wan Hall"})
        self.assertEqual(names("Southern"), {"Stanley Swim Club"})
