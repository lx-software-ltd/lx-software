"""Pipeline neighbour column and partial district filter."""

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

    def test_a_stored_neighbour_wins(self) -> None:
        self.assertEqual(
            board_prospect_neighbour.neighbour_label({"district": "Sha Tin", "neighbour": "Stanley"}),
            "Stanley",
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

    def test_district_filter_matches_a_partial_name(self) -> None:
        board_prospects.upsert(
            self.table,
            name="Stanley Swim Club",
            type="provider",
            district="Southern",
            website="https://swim.example",
        )
        board_prospects.upsert(
            self.table, name="Sha Tin Playhouse", type="venue", district="Sha Tin", website="https://play.example"
        )
        southern = [row["name"] for row in board_prospects.list_for_api(self.table, district="Sou")["prospects"]]
        sha = [row["name"] for row in board_prospects.list_for_api(self.table, district="sha")["prospects"]]
        self.assertEqual(southern, ["Stanley Swim Club"])
        self.assertEqual(sha, ["Sha Tin Playhouse"])
