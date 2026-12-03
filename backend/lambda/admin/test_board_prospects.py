"""Prospect dedupe, scoring, qualification and contact filter (WP6)."""

from __future__ import annotations

import json
import os
import unittest
from typing import Any
from unittest.mock import patch

import board_hk
import board_prospects
import board_store
from test_board import BoardTestCase


def _enable_staff(table: Any) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True})
    return board_store.save_settings(table, settings)


class DedupeTests(unittest.TestCase):
    def test_domain_normalises_www_and_slash(self) -> None:
        self.assertEqual(board_prospects.dedupe_key("https://www.Play.example/", "", ""), "play.example")
        self.assertEqual(board_prospects.dedupe_key("http://play.example/path", "", ""), "play.example")

    def test_phone_formats(self) -> None:
        self.assertEqual(board_prospects.dedupe_key("", "2345 6789", ""), "+85223456789")
        self.assertEqual(board_prospects.dedupe_key("", "+852-2345-6789", ""), "+85223456789")

    def test_place_id_fallback(self) -> None:
        self.assertEqual(board_prospects.dedupe_key("", "", "ChIJabc"), "ChIJabc")


class QualifyTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        self.settings = _enable_staff(self.table)

    def test_qualify_by_type_and_score(self) -> None:
        venue, _ = board_prospects.upsert(self.table, name="Hall", type="venue", district="Sha Tin")
        venue["score"] = 70
        self.assertEqual(board_prospects.qualify(self.table, self.settings, venue)["stage"], "qualified")
        resto, _ = board_prospects.upsert(self.table, name="Cafe", type="restaurant", district="Sha Tin")
        resto["score"] = 80
        self.assertEqual(board_prospects.qualify(self.table, self.settings, resto)["stage"], "parked")
        low, _ = board_prospects.upsert(self.table, name="Tiny", type="venue", district="Tai Po")
        low["score"] = 40
        self.assertEqual(board_prospects.qualify(self.table, self.settings, low)["stage"], "discovered")

    def test_unmapped_district_is_unknown(self) -> None:
        row, _ = board_prospects.upsert(self.table, name="X", type="venue", district="Narnia")
        self.assertEqual(row["district"], "unknown")
        self.assertEqual(board_hk.district_from_address("12 North Point Road"), "Eastern")
        self.assertEqual(board_hk.district_from_address("Somewhere else"), "unknown")
        self.assertEqual(board_hk.canonical_district("tai-po"), "Tai Po")
        self.assertEqual(board_hk.canonical_district("Causeway Bay"), "Wan Chai")
        self.assertEqual(board_hk.district_from_url("https://classbee.hk/activities/area/tung_chung"), "Islands")
        self.assertEqual(board_hk.district_from_url("https://classbee.hk/activities/area/causeway_bay"), "Wan Chai")
        self.assertEqual(board_hk.district_from_url("https://classbee.hk/activities"), "unknown")

    def test_business_address_filter(self) -> None:
        allow = {"boundaries": {"outreach": {"personalAddressesAllowed": False}}}
        self.assertTrue(board_prospects._is_business_address("info@hall.example", allow_personal=False))
        self.assertFalse(board_prospects._is_business_address("wendy.chan@gmail.com", allow_personal=False))
        self.assertTrue(board_prospects._is_business_address("wendy.chan@gmail.com", allow_personal=True))
        row, _ = board_prospects.upsert(
            self.table, name="Hall", type="venue", website="https://hall.example", email="wendy.chan@gmail.com"
        )
        found = board_prospects.find_contact(self.table, allow, row)
        self.assertIsNone(found)
        self.assertIsNone(_nn(board_store.get_prospect(self.table, row["prospectId"])).get("contact") or None)

    def test_score_uses_fake_desk(self) -> None:
        row, _ = board_prospects.upsert(self.table, name="Hall", type="venue", website="https://hall.example")

        class Fake:
            text = '{"score": 66, "note": "Has a Saturday schedule."}'

        import board_crawl

        fetched = board_crawl.FetchResult(
            status=200,
            final_url="https://hall.example",
            content_type="text/html",
            text="<html><body>" + ("play " * 40) + "</body></html>",
            hash="abc",
        )
        with (
            patch("board_crawl.fetch", return_value=fetched),
            patch("board_budget.board_completion", return_value=Fake()),
            patch("board_budget.model_for", return_value="desk"),
        ):
            score, note = board_prospects.score(self.table, self.settings, row)
        self.assertEqual(score, 66)
        self.assertIn("Saturday", note)

    def test_score_prompt_gives_a_range_and_labels_an_unfetched_homepage(self) -> None:
        row, _ = board_prospects.upsert(self.table, name="Hall", type="venue", website="https://hall.example")
        seen: dict[str, Any] = {}

        class Fake:
            text = '{"score": 70, "note": "Runs classes for children."}'

        def fake_completion(**kwargs: Any) -> Fake:
            seen.update(kwargs)
            return Fake()

        with (
            patch("board_crawl.fetch", side_effect=RuntimeError("blocked")),
            patch("board_budget.board_completion", side_effect=fake_completion),
            patch("board_budget.model_for", return_value="desk"),
        ):
            score, _ = board_prospects.score(self.table, self.settings, row)
        self.assertEqual(score, 70)
        system = seen["messages"][0]["content"]
        self.assertNotIn('"score":0', system.replace(" ", ""))
        self.assertIn("0-100", system)
        self.assertIn("start at 50", system)
        self.assertIn("could not be fetched", json.loads(seen["messages"][1]["content"])["homepage"])

    def test_upsert_dedupes_and_intel_helper(self) -> None:
        first, created = board_prospects.upsert(self.table, name="A", type="venue", website="https://www.hall.example/")
        self.assertTrue(created)
        second, created2 = board_prospects.upsert(self.table, name="A2", type="venue", website="https://hall.example")
        self.assertFalse(created2)
        self.assertEqual(first["prospectId"], second["prospectId"])
        row, _ = board_prospects.upsert_prospect(
            self.table, {"name": "Intel Hall", "type": "provider", "website": "https://intel.example"}
        )
        self.assertEqual(row["source"], "intel")

    def test_import_merge_and_routes(self) -> None:
        csv_text = "name,type,district,website,email\nHall,venue,Sha Tin,https://hall.example,info@hall.example\n"
        out = board_prospects.import_csv(self.table, csv_text)
        self.assertEqual(out["created"], 1)
        a, created_a = board_prospects.upsert(
            self.table, name="Art Venture", type="venue", district="Sha Tin", website="https://a.example"
        )
        b, created_b = board_prospects.upsert(
            self.table, name="ArtVenture", type="venue", district="Sha Tin", website="https://b.example"
        )
        self.assertTrue(created_a)
        self.assertFalse(created_b)
        self.assertEqual(a["prospectId"], b["prospectId"])
        self.assertEqual(b["website"], "https://b.example")
        self.assertEqual(b["raw"]["otherWebsites"], ["https://a.example"])
        self.assertIsNotNone(board_store.get_prospect_by_dedupe(self.table, "b.example"))
        other, _ = board_prospects.upsert(
            self.table, name="Other Hall", type="venue", district="Sha Tin", website="https://other.example"
        )
        dest = board_prospects.merge(self.table, a["prospectId"], other["prospectId"])
        self.assertEqual(dest["prospectId"], other["prospectId"])
        self.assertEqual(_nn(board_store.get_prospect(self.table, a["prospectId"]))["stage"], "suppressed")
        status, body = self.call("/v1/admin/siutindei/board/prospects")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(body["prospects"]), 2)
        status, body = self.call(
            f"/v1/admin/siutindei/board/prospects/{other['prospectId']}", "PUT", {"stage": "parked", "note": "owner"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["prospect"]["stage"], "parked")
        status, _ = self.call(
            f"/v1/admin/siutindei/board/prospects/{a['prospectId']}/merge",
            "POST",
            {"into": other["prospectId"]},
        )
        self.assertEqual(status, 200)

    def test_personal_email_not_promoted_to_contact(self) -> None:
        row, _ = board_prospects.upsert(
            self.table,
            name="Hall",
            type="venue",
            website="https://hall.example",
            email="peter.chan.1984@gmail.com",
        )
        self.assertNotEqual(row.get("contact"), "peter.chan.1984@gmail.com")
        self.assertEqual(row.get("contactRejected"), "personal")
        self.assertIsNone(board_store.get_prospect_by_dedupe(self.table, "gmail.com"))

    def test_type_rewrite_refused_unless_owner(self) -> None:
        row, _ = board_prospects.upsert(self.table, name="Cafe", type="restaurant", website="https://cafe.example")
        again, _ = board_prospects.upsert(
            self.table, name="Cafe", type="venue", website="https://cafe.example", source="intel"
        )
        self.assertEqual(again["type"], "restaurant")
        owner, _ = board_prospects.upsert(
            self.table, name="Cafe", type="venue", website="https://cafe.example", source="owner"
        )
        self.assertEqual(owner["type"], "venue")

    def test_prospect_list_paginates_a_stage(self) -> None:
        for i in range(30):
            board_prospects.upsert(self.table, name=f"Hall {i:02d}", type="venue", website=f"https://hall{i}.example")
        first = board_prospects.list_for_api(self.table, stage="discovered", limit=20)
        self.assertEqual(len(first["prospects"]), 20)
        self.assertTrue(first["nextCursor"])
        second = board_prospects.list_for_api(self.table, stage="discovered", limit=20, cursor=first["nextCursor"])
        self.assertEqual(len(second["prospects"]), 10)
        ids = {r["prospectId"] for r in first["prospects"] + second["prospects"]}
        self.assertEqual(len(ids), 30)

    def test_score_payload_includes_places_rating_without_a_website(self) -> None:
        row, _created = board_prospects.upsert(
            self.table,
            name="Harbour Hall",
            type="venue",
            district="Southern",
            source="places",
            raw={"rating": 4.6, "userRatingCount": 18, "types": ["school"], "category": "playgroup"},
        )
        seen: dict[str, Any] = {}

        class Fake:
            text = '{"score": 62, "note": "Rating stands in for a homepage."}'

        def fake_completion(**kwargs: Any) -> Fake:
            seen.update(kwargs)
            return Fake()

        with (
            patch("board_budget.board_completion", side_effect=fake_completion),
            patch("board_budget.model_for", return_value="desk"),
        ):
            score, _note = board_prospects.score(self.table, self.settings, row)
        self.assertEqual(score, 62)
        public = json.loads(seen["messages"][1]["content"])["prospect"]
        self.assertEqual(public["rating"], 4.6)
        self.assertEqual(public["reviewCount"], 18)
        self.assertEqual(public["placesTypes"], ["school"])
        self.assertEqual(public["source"], "places")
        self.assertEqual(public["category"], "playgroup")
        self.assertIn("stored facts", seen["messages"][0]["content"])

    def test_same_name_in_another_district_stays_a_second_prospect(self) -> None:
        first, _ = board_prospects.upsert(
            self.table, name="Twin Hall", type="venue", district="Sha Tin", website="https://twin-a.example"
        )
        second, created = board_prospects.upsert(
            self.table, name="Twin Hall", type="venue", district="Tai Po", website="https://twin-b.example"
        )
        self.assertTrue(created)
        self.assertNotEqual(first["prospectId"], second["prospectId"])

    def test_listing_mirror_skips_a_new_prospect(self) -> None:
        import board_catalog_candidates

        board_store.put_listing_mirror(
            self.table,
            board_catalog_candidates.listing_key("Mirror Hall", "Sha Tin"),
            {"name": "Mirror Hall"},
        )
        outcome = board_prospects.upsert(
            self.table, name="Mirror Hall", type="venue", district="Sha Tin", website="https://mirror.example"
        )
        row, created = outcome
        self.assertFalse(created)
        self.assertIsNone(row)
        self.assertEqual(outcome.reason, "already in siutindei")
        self.assertIsNone(board_store.get_prospect_by_dedupe(self.table, "mirror.example"))

    def test_geo_mirror_skips_a_new_prospect(self) -> None:
        import board_catalog_candidates

        geo = board_catalog_candidates.geohash_approx(22.2, 114.2)
        board_store.put_listing_mirror(self.table, f"geo|{geo}", {"name": "Beach Hall"})
        outcome = board_prospects.upsert(
            self.table,
            name="Beach Hall",
            type="venue",
            district="Southern",
            website="https://beach.example",
            raw={"lat": 22.2, "lng": 114.2},
        )
        row, created = outcome
        self.assertFalse(created)
        self.assertIsNone(row)
        self.assertEqual(outcome.reason, "already in siutindei")
        with self.assertRaises(TypeError):
            row["prospectId"]
        self.assertIsNone(board_store.get_prospect_by_dedupe(self.table, "beach.example"))

    def test_known_organisation_in_the_same_district_is_not_created(self) -> None:
        with patch(
            "board_product.load_organisations",
            return_value=[
                {"organization_id": "org-1", "name": "North Hall", "district": "Stanley", "has_listing": True},
            ],
        ):
            outcome = board_prospects.upsert(
                self.table, name="North Hall", type="venue", district="Southern", website="https://north.example"
            )
        self.assertFalse(outcome.created)
        self.assertIsNone(outcome.row)
        self.assertEqual(outcome.reason, "already in siutindei")
        self.assertEqual(outcome.organization_id, "org-1")
        self.assertIsNone(board_store.get_prospect_by_dedupe(self.table, "north.example"))

    def test_an_organisation_without_a_listing_does_not_skip(self) -> None:
        with patch(
            "board_product.load_organisations",
            return_value=[{"organization_id": "org-2", "name": "Kite Club", "district": "", "has_listing": False}],
        ):
            row, created = board_prospects.upsert(
                self.table, name="Kite Club", type="community", website="https://kite.example"
            )
        self.assertTrue(created)
        self.assertEqual(row["name"], "Kite Club")

    def test_an_unapproved_organisation_does_not_skip(self) -> None:
        with patch(
            "board_product.load_organisations",
            return_value=[
                {
                    "organization_id": "org-3",
                    "name": "Draft Club",
                    "district": "Sha Tin",
                    "review_status": "pending_review",
                }
            ],
        ):
            row, created = board_prospects.upsert(
                self.table, name="Draft Club", type="venue", district="Sha Tin", website="https://draft.example"
            )
        self.assertTrue(created)
        self.assertEqual(row["name"], "Draft Club")

    def test_a_second_branch_district_is_skipped(self) -> None:
        with patch(
            "board_product.load_organisations",
            return_value=[
                {"organization_id": "org-1", "name": "Branch Club", "district": "Sha Tin"},
                {"organization_id": "org-1", "name": "Branch Club", "district": "Wan Chai"},
            ],
        ):
            outcome = board_prospects.upsert(
                self.table, name="Branch Club", type="venue", district="Wan Chai", website="https://branch.example"
            )
        self.assertFalse(outcome.created)
        self.assertEqual(outcome.organization_id, "org-1")

    def test_several_organisations_with_the_same_name_do_not_skip_an_unknown_district(self) -> None:
        with patch(
            "board_product.load_organisations",
            return_value=[
                {"organization_id": "org-1", "name": "Play Room", "district": "Sha Tin"},
                {"organization_id": "org-2", "name": "Play Room", "district": "Tai Po"},
            ],
        ):
            row, created = board_prospects.upsert(
                self.table, name="Play Room", type="venue", website="https://playroom.example"
            )
        self.assertTrue(created)
        self.assertEqual(row["name"], "Play Room")

    def test_a_venue_suffix_matches_the_ingested_brand_in_that_district(self) -> None:
        with patch(
            "board_product.load_organisations",
            return_value=[
                {
                    "organization_id": "org-art",
                    "name": "Harbour Art House (Stanley Plaza Studio)",
                    "district": "Southern",
                }
            ],
        ):
            outcome = board_prospects.upsert(
                self.table,
                name="Harbour Art House (Stanley Plaza)",
                type="provider",
                district="Southern",
                website="https://harbour-art.example",
            )
            other, created = board_prospects.upsert(
                self.table,
                name="Harbour Art House (Sai Kung)",
                type="provider",
                district="Sai Kung",
                website="https://harbour-art-sk.example",
            )
        self.assertFalse(outcome.created)
        self.assertIsNone(outcome.row)
        self.assertEqual(outcome.organization_id, "org-art")
        self.assertTrue(created)
        self.assertEqual(other["district"], "Sai Kung")

    def test_a_different_district_in_siutindei_does_not_skip(self) -> None:
        with patch(
            "board_product.load_organisations",
            return_value=[{"organization_id": "org-9", "name": "South Room", "district": "Sha Tin"}],
        ):
            row, created = board_prospects.upsert(
                self.table, name="South Room", type="school", district="Yuen Long", website="https://south.example"
            )
        self.assertTrue(created)
        self.assertIn("prospectId", row)

    def test_org_lookup_failure_still_creates_when_the_mirror_misses(self) -> None:
        import board_product

        with patch("board_product.load_organisations", side_effect=board_product.ProductError("down")):
            row, created = board_prospects.upsert(
                self.table, name="New Hall", type="venue", district="Sha Tin", website="https://newhall.example"
            )
        self.assertTrue(created)
        self.assertEqual(row["name"], "New Hall")

    def test_an_existing_prospect_stays_when_the_mirror_later_has_its_name(self) -> None:
        import board_catalog_candidates

        first, created = board_prospects.upsert(
            self.table, name="Kept Hall", type="venue", district="Sha Tin", website="https://kept.example"
        )
        self.assertTrue(created)
        board_store.put_listing_mirror(
            self.table,
            board_catalog_candidates.listing_key("Kept Hall", "Sha Tin"),
            {"name": "Kept Hall"},
        )
        second, created2 = board_prospects.upsert(
            self.table, name="Kept Hall", type="venue", district="Sha Tin", website="https://kept.example"
        )
        self.assertFalse(created2)
        self.assertEqual(second["prospectId"], first["prospectId"])
        self.assertNotIn("reason", second)

    def test_csv_import_counts_a_known_organisation_as_skipped(self) -> None:
        with patch(
            "board_product.load_organisations",
            return_value=[{"organization_id": "org-1", "name": "Import Hall", "district": "Sha Tin"}],
        ):
            out = board_prospects.import_csv(
                self.table,
                "name,type,district,website,email\nImport Hall,venue,Sha Tin,https://import.example,info@import.example\n",
            )
            forced = board_prospects.import_csv(
                self.table,
                "name,type,district,website,email,force\n"
                "Import Hall,venue,Sha Tin,https://import.example,info@import.example,yes\n",
                force=False,
            )
        self.assertEqual(out["created"], 0)
        self.assertEqual(out["updated"], 0)
        self.assertEqual(out["skipped"], 1)
        self.assertEqual(out["skippedNames"], ["Import Hall"])
        self.assertEqual(forced["created"], 1)
        self.assertEqual(forced["skippedNames"], [])

    def test_same_name_without_a_district_stays_two_prospects(self) -> None:
        first, created = board_prospects.upsert(
            self.table, name="No District Hall", type="venue", website="https://nod-a.example"
        )
        second, created2 = board_prospects.upsert(
            self.table, name="No District Hall", type="venue", website="https://nod-b.example"
        )
        self.assertTrue(created)
        self.assertTrue(created2)
        self.assertNotEqual(first["prospectId"], second["prospectId"])

    def test_org_cache_write_failure_still_creates_and_refresh_continues(self) -> None:
        import board_data_api
        import board_product
        from test_board_t4 import FakeAurora

        db = FakeAurora()
        board_data_api.set_executor_for_tests(db)
        self.addCleanup(lambda: board_data_api.set_executor_for_tests(None))
        too_big = board_product.ClientError(
            {"Error": {"Code": "ValidationException", "Message": "Item size has exceeded the maximum allowed size"}},
            "PutItem",
        )
        real = board_store.put_cache

        def put(table: Any, name: str, payload: Any, ttl_seconds: int | None = None) -> Any:
            if str(name).startswith(board_product.ORGANISATIONS_CACHE):
                raise too_big
            return real(table, name, payload, ttl_seconds=ttl_seconds)

        with patch("board_store.put_cache", side_effect=put):
            row, created = board_prospects.upsert(
                self.table, name="Cache Hall", type="venue", district="Sha Tin", website="https://cache.example"
            )
            notes = board_product.refresh_caches(self.table)
        self.assertTrue(created)
        self.assertEqual(row["name"], "Cache Hall")
        self.assertEqual(notes[board_product.PROVIDER_COUNTS_CACHE], "ok")
        self.assertNotEqual(notes[board_product.ORGANISATIONS_CACHE], "ok")

    def test_a_failed_org_lookup_is_cached(self) -> None:
        import board_data_api
        import board_product
        from test_board_t4 import FakeAurora

        db = FakeAurora()
        board_data_api.set_executor_for_tests(db)
        self.addCleanup(lambda: board_data_api.set_executor_for_tests(None))
        calls = {"n": 0}
        real = board_data_api.execute

        def execute(sql: str, parameters: Any = None) -> list[dict[str, Any]]:
            if "v_board_organisations" in sql:
                calls["n"] += 1
                raise board_data_api.DataApiError("relation v_board_organisations does not exist")
            return real(sql, parameters)

        with patch("board_data_api.execute", side_effect=execute):
            first, created = board_prospects.upsert(
                self.table, name="Gap Hall", type="venue", district="Sha Tin", website="https://gap-a.example"
            )
            second, created2 = board_prospects.upsert(
                self.table, name="Gap Hall Two", type="venue", district="Sha Tin", website="https://gap-b.example"
            )
        self.assertTrue(created)
        self.assertTrue(created2)
        self.assertEqual(first["name"], "Gap Hall")
        self.assertEqual(second["name"], "Gap Hall Two")
        self.assertEqual(calls["n"], 1)
        hit = board_store.get_cache(self.table, board_product.ORGANISATIONS_CACHE)
        self.assertTrue((hit or {}).get("payload", {}).get("unavailable"))

    def test_organisation_cache_is_split_under_the_item_cap(self) -> None:
        import board_data_api
        import board_product
        from test_board_t4 import FakeAurora

        db = FakeAurora()
        db.organisations = [
            {"organization_id": f"org-{i}", "name": f"Hall {i:02d} name", "district": "Sha Tin"} for i in range(12)
        ]
        board_data_api.set_executor_for_tests(db)
        self.addCleanup(lambda: board_data_api.set_executor_for_tests(None))
        with patch.object(board_product, "_ORG_PART_BYTES", 180):
            first = board_product.load_organisations(self.table)
            before = len(db.sqls)
            second = board_product.load_organisations(self.table)
        self.assertEqual([row["name"] for row in first], [row["name"] for row in second])
        self.assertEqual(len(second), 12)
        self.assertEqual(len(db.sqls), before)
        keys = [str(item.get("sk") or "") for item in self.table.items.values()]
        self.assertTrue(any(key.endswith("product:organisations:v2:1") for key in keys))

    def test_outreach_upsert_reports_an_organisation_already_in_siutindei(self) -> None:
        import board_outreach
        import board_tools

        ctx = board_tools.ToolContext(table=self.table, settings=self.settings, persona_id="coo", kind="task")
        with patch(
            "board_product.load_organisations",
            return_value=[{"organization_id": "org-4", "name": "Tool Hall", "district": "Eastern"}],
        ):
            out = board_outreach.op_upsert_prospect(
                ctx, {"name": "Tool Hall", "type": "venue", "district": "Eastern", "website": "https://tool.example"}
            )
        self.assertEqual(out["created"], False)
        self.assertEqual(out["reason"], "already in siutindei")
        self.assertEqual(out["organizationId"], "org-4")
        self.assertNotIn("prospect", out)


if __name__ == "__main__":
    unittest.main()

from typing import TypeVar

_T = TypeVar("_T")


def _nn(value: _T | None) -> _T:
    assert value is not None
    return value
