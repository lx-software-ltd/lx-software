"""Scoreboard rows: target, actual and pace, in the metric the board can read."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import board_calendar
import board_context
import board_hk
import board_product
import board_review_gate
import board_routes
import board_scoreboard
import board_sheet
import board_store
import board_web
from test_board import BoardTestCase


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
        self.assertEqual(thursday["pace"], "behind")

    def test_a_missing_reading_is_unread_and_search_needs_the_tool(self) -> None:
        rows = board_scoreboard.build({"conversions": None}, goals={}, weekday=3)
        by_id = {row["id"]: row for row in rows}
        self.assertEqual(by_id["conversions"]["pace"], "unread")
        self.assertEqual(by_id["searchClicks"]["note"], "needs D5")
        self.assertEqual(by_id["sitemapUrls"]["note"], "needs D5")
        text = board_scoreboard.render(rows)
        self.assertIn("Search clicks: needs D5.", text)
        self.assertIn("URLs in sitemap: needs D5.", text)

    def test_sitemap_urls_are_a_stock_and_the_weekday_does_not_change_the_pace(self) -> None:
        clicks = board_scoreboard.build({"searchClicks": 14}, goals={}, weekday=3)
        text = board_scoreboard.render(clicks)
        self.assertIn("Search clicks: 14. Target: none. Pace: no target.", text)
        self.assertIn("URLs in sitemap: needs D5.", text)
        early = _row(board_scoreboard.build({"sitemapUrls": 40}, goals={"sitemapUrls": 100}, weekday=0), "sitemapUrls")
        late = _row(board_scoreboard.build({"sitemapUrls": 40}, goals={"sitemapUrls": 100}, weekday=6), "sitemapUrls")
        self.assertEqual(early["pace"], "below target")
        self.assertEqual(late["pace"], early["pace"])
        shown = board_scoreboard.render(
            board_scoreboard.build({"sitemapUrls": 40}, goals={"sitemapUrls": 100}, weekday=3)
        )
        self.assertIn("URLs in sitemap: 40. Target: 100. Pace: below target.", shown)
        self.assertNotIn("on pace", shown)

    def test_founder_minutes_are_a_cap(self) -> None:
        empty = board_scoreboard.render(
            board_scoreboard.build({"founderMinutes": 0}, goals={"founderMinutes": 600}, weekday=3)
        )
        self.assertIn("Founder minutes used this week: 0. Cap: 600. Room: 600.", empty)
        self.assertNotIn("behind", empty)
        over = board_scoreboard.render(
            board_scoreboard.build({"founderMinutes": 700}, goals={"founderMinutes": 600}, weekday=3)
        )
        self.assertIn("Founder minutes used this week: 700. Cap: 600. Over by 100.", over)
        cleared = board_scoreboard.render(
            board_scoreboard.build({"founderMinutes": 10}, goals={"founderMinutes": None}, weekday=3)
        )
        self.assertIn("Cap: none.", cleared)

    def test_a_completeness_goal_stays_a_fraction(self) -> None:
        text = board_scoreboard.render(
            board_scoreboard.build({"completeness": 0.45}, goals={"completeness": 0.8}, weekday=3)
        )
        self.assertIn("Listing completeness: 45%. Target: 80%. Pace: behind (45% of 80%).", text)
        self.assertNotIn("completeness", board_scoreboard.goals_from({"completeness": 2}))
        self.assertEqual(board_scoreboard.goals_from({"completeness": 0.8, "searchClicks": 9}), {"completeness": 0.8})

    def test_the_pack_opens_with_the_scoreboard(self) -> None:
        text = board_context.render_context_pack(
            {
                "roster": [],
                "brief": "",
                "scoreboard": "Web sessions, last 7 days: 32. Target: none. Pace: no target.",
            }
        )
        self.assertLess(text.index("SCOREBOARD"), text.index("--- Board members ---"))

    def test_the_fact_sheet_does_not_repeat_sessions(self) -> None:
        text = board_sheet.render(
            {
                "signals": {},
                "scoreboard": "Web sessions, last 7 days: 32. Target: none. Pace: no target.",
                "web": {"sessions": 32, "users": 3},
            }
        )
        self.assertTrue(text.startswith("FACT SHEET\nSCOREBOARD\nWeb sessions"))
        self.assertNotIn("32 sessions", text.split("SCOREBOARD", 1)[1].split("Web last 7 days", 1)[-1])
        self.assertIn("Web last 7 days: 3 users.", text)
        self.assertEqual(text.count("32"), 1)

    def test_the_digest_names_the_scoreboard_after_the_asks(self) -> None:
        lines = board_review_gate.front(
            {
                "openAsks": [{"ask": "Draft the pricing note"}],
                "scoreboard": "Web sessions, last 7 days: 32. Target: none. Pace: no target.",
                "dutyYield": {"weekly-kpi-pack": {"delivered": 1, "returned": 0, "blocked": 0, "spendUsd": 0}},
            }
        )
        self.assertEqual(lines[0], "Draft the pricing note")
        self.assertEqual(lines[1], "Scoreboard")
        self.assertLess(
            lines.index("Scoreboard"), lines.index("weekly-kpi-pack: delivered 1, returned 0, blocked 0, spend USD 0")
        )

    def test_the_report_asks_ga4_for_totals(self) -> None:
        with patch.object(board_web, "_google", return_value={"rows": []}) as google:
            board_web._run_report("properties/1", dimensions=[], metrics=["sessions"], limit=1)
        body = google.call_args.kwargs["body"]
        self.assertEqual(body["metricAggregations"], ["TOTAL"])


class StoredScoreboardTests(BoardTestCase):
    def test_goals_survive_a_reload_and_a_settings_write(self) -> None:
        current = board_store.load_settings(self.table)
        current["goals"] = {"sessions": 500, "completeness": 0.8}
        board_store.save_settings(self.table, current)
        loaded = board_store.load_settings(self.table)
        self.assertEqual(loaded["goals"], {"sessions": 500, "completeness": 0.8})
        saved = board_routes.validate_settings(
            {"goals": {"sessions": 40, "completeness": 0.8, "searchClicks": 9, "completenessExtra": 1}},
            loaded,
        )
        self.assertEqual(saved["goals"], {"sessions": 40, "completeness": 0.8})
        board_store.save_settings(self.table, saved)
        self.assertEqual(board_store.load_settings(self.table)["goals"]["sessions"], 40)

    def test_a_configured_site_reads_clicks_from_the_search_cache(self) -> None:
        os.environ["SEARCH_CONSOLE_SITE"] = "sc-domain:siutindei.com"
        os.environ["GOOGLE_ANALYTICS_ACCESS_TOKEN"] = "ga-test-token"  # nosec B105
        self.addCleanup(lambda: os.environ.pop("SEARCH_CONSOLE_SITE", None))
        self.addCleanup(lambda: os.environ.pop("GOOGLE_ANALYTICS_ACCESS_TOKEN", None))
        board_store.put_cache(
            self.table,
            "web:search",
            {"site": "sc-domain:siutindei.com", "clicks": 14, "sitemapUrls": 40},
        )
        text = board_scoreboard.for_pack(self.table, board_store.load_settings(self.table))
        self.assertIn("Search clicks: 14. Target: none. Pace: no target.", text)
        self.assertIn("URLs in sitemap: 40. Target: none. Pace: no target.", text)
        self.assertNotIn("needs D5", text)

    def test_a_configured_site_without_a_reading_stays_needs_d5(self) -> None:
        os.environ["SEARCH_CONSOLE_SITE"] = "sc-domain:siutindei.com"
        os.environ["GOOGLE_ANALYTICS_ACCESS_TOKEN"] = "ga-test-token"  # nosec B105
        self.addCleanup(lambda: os.environ.pop("SEARCH_CONSOLE_SITE", None))
        self.addCleanup(lambda: os.environ.pop("GOOGLE_ANALYTICS_ACCESS_TOKEN", None))
        board_store.put_cache(
            self.table,
            "web:search",
            {"site": "https://other.example", "clicks": 9, "sitemapUrls": 4},
        )
        text = board_scoreboard.for_pack(self.table, board_store.load_settings(self.table))
        self.assertIn("Search clicks: needs D5.", text)
        self.assertIn("URLs in sitemap: needs D5.", text)

    def test_a_scoreboard_cached_under_the_old_page_metric_is_recomputed(self) -> None:
        board_store.put_cache(
            self.table,
            f"scoreboard:{board_hk.today_hkt()}",
            {
                "text": "Pages indexed: 0.",
                "rows": [{"id": "indexedPages", "label": "Pages indexed", "note": "needs D5"}],
            },
        )
        text = board_scoreboard.for_pack(self.table, board_store.load_settings(self.table))
        self.assertIn("URLs in sitemap: needs D5.", text)
        self.assertNotIn("Pages indexed", text)

    def test_a_sessions_cache_without_totals_is_unread(self) -> None:
        board_store.put_cache(
            self.table,
            board_web.SESSIONS_CACHE,
            {"properties": [{"totals": {}}]},
        )
        board_store.put_cache(
            self.table,
            board_web.CONVERSIONS_CACHE,
            {"properties": [{"totals": {"eventCount": 900}}]},
        )
        text = board_scoreboard.for_pack(self.table, board_store.load_settings(self.table))
        self.assertIn("Web sessions, last 7 days: unread.", text)
        self.assertIn("Web conversions, last 7 days: unread.", text)
        self.assertNotIn("900", text)

    def test_listings_come_from_the_cache_and_qualified_means_qualified_at(self) -> None:
        board_store.put_cache(
            self.table,
            board_product.CATALOG_CACHE,
            {
                "rows": [
                    {"activities": 12, "completeness": 0.8},
                    {"activities": 0, "completeness": 0.1},
                ]
            },
        )
        now = datetime.now(timezone.utc)
        board_store.put_prospect(
            self.table,
            {
                "prospectId": "touched",
                "name": "Touched Hall",
                "stage": "contacted",
                "updatedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "createdAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )
        board_store.put_prospect(
            self.table,
            {
                "prospectId": "marked",
                "name": "Marked Hall",
                "stage": "qualified",
                "qualifiedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "updatedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )
        with patch("board_progress.snapshot") as snapshot:
            text = board_scoreboard.for_pack(self.table, board_store.load_settings(self.table))
        self.assertFalse(snapshot.called)
        self.assertIn("Listings: 12.", text)
        self.assertIn("Listing completeness: 45%.", text)
        self.assertIn("Partnerships qualified this week: 1.", text)

    def test_reach_is_the_last_seven_days_and_facebook_views_count(self) -> None:
        now = datetime.now(timezone.utc)
        old = (now - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        fresh = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        board_store.put_content(
            self.table,
            {
                "contentId": "fb-new",
                "status": "published",
                "channel": "facebook",
                "publishedAt": fresh,
                "performance": {"metrics": {"post_media_view": 120}},
            },
        )
        board_store.put_content(
            self.table,
            {
                "contentId": "ig-old",
                "status": "published",
                "channel": "instagram",
                "publishedAt": old,
                "performance": {"metrics": {"reach": 999}},
            },
        )
        text = board_scoreboard.for_pack(self.table, board_store.load_settings(self.table))
        self.assertIn("Posts published, last 7 days: 1.", text)
        self.assertIn("Post reach, last 7 days: 120.", text)
        self.assertNotIn("999", text)

    def test_founder_minutes_follow_when_the_work_was_finished(self) -> None:
        today = date_today()
        past = (today - timedelta(days=10)).isoformat()
        done_early = board_calendar.create_item(
            self.table,
            {"title": "Done last week", "dueDate": today.isoformat(), "minutes": 15},
            added_by="founder",
        )
        stored = board_calendar.get_item(self.table, done_early["itemId"])
        assert stored is not None
        stored["status"] = "done"
        stored["doneAt"] = (datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        board_calendar._put(self.table, stored)  # noqa: SLF001
        board_calendar.create_item(
            self.table,
            {"title": "Done this week", "dueDate": past, "minutes": 40},
            added_by="founder",
        )
        created = board_calendar.list_items(self.table)
        this_week = next(item for item in created if item["title"] == "Done this week")
        board_calendar.update_item(self.table, this_week["itemId"], {"status": "done"}, actor="founder")
        repeating = board_calendar.create_item(
            self.table,
            {"title": "Weekly", "dueDate": today.isoformat(), "minutes": 25, "repeat": "weekly"},
            added_by="founder",
        )
        series = board_calendar.get_item(self.table, repeating["itemId"])
        assert series is not None
        series["status"] = "open"
        series["history"] = [
            {"occurrence": today.isoformat(), "outcome": "done", "at": board_store.now_iso(), "by": "founder"}
        ]
        board_calendar._put(self.table, series)  # noqa: SLF001
        text = board_scoreboard.for_pack(self.table, board_store.load_settings(self.table))
        self.assertIn("Founder minutes used this week: 65. Cap: 600. Room: 535.", text)

    def test_the_first_reading_of_the_day_sticks(self) -> None:
        first = board_scoreboard.for_pack(self.table, board_store.load_settings(self.table))
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        board_store.put_prospect(
            self.table,
            {"prospectId": "later", "name": "Later Hall", "stage": "qualified", "qualifiedAt": now},
        )
        second = board_scoreboard.for_pack(self.table, board_store.load_settings(self.table))
        self.assertEqual(first, second)
        self.assertIn("Partnerships qualified this week: 0.", first)

    def test_an_old_review_gains_a_scoreboard_on_read(self) -> None:
        shown = board_scoreboard.present(self.table, {"date": board_hk.today_hkt(), "openAsks": []})
        self.assertIn("Web sessions, last 7 days:", shown.get("scoreboard") or "")
        self.assertIn("Scoreboard", shown.get("digestHtml") or "")
        stored = board_store.get_review_snapshot(self.table, board_hk.today_hkt())
        self.assertIsNone(stored)


def _row(rows: list[dict], metric_id: str) -> dict:
    return next(row for row in rows if row["id"] == metric_id)


def date_today():
    return datetime.fromisoformat(board_hk.today_hkt()).date()


if __name__ == "__main__":
    unittest.main()
