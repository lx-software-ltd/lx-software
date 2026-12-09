"""Unit tests for Executive Board market intelligence (WP5)."""

from __future__ import annotations

import os
import ssl
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal
from unittest.mock import patch

import board_crawl
import board_intel
import board_opendata
import board_research
import board_staff
import board_store
import board_watch
from contract_constants import BOARD_KEY
from test_board import BoardTestCase, FakeTable

FIXTURES = Path(__file__).resolve().parent / "test_fixtures"


def _enable_staff(table: Any, **staff: Any) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True, **staff})
    return board_store.save_settings(table, settings)


class SsrfTests(BoardTestCase):
    def test_fetch_retries_oserror_once(self) -> None:
        calls = {"n": 0}

        class _Ok:
            status = 200
            url = "https://example.com/page"
            headers = {"Content-Type": "text/plain"}

            def read(self, _n: int = -1) -> bytes:
                return b"hello"

            def __enter__(self) -> "_Ok":
                return self

            def __exit__(self, *_a: object) -> Literal[False]:
                return False

        def _open(req, timeout=None):  # noqa: ARG001
            calls["n"] += 1
            if calls["n"] == 1:
                raise urllib.error.URLError(OSError(16, "Device or resource busy"))
            return _Ok()

        import urllib.error

        with (
            patch.object(board_crawl, "host_is_blocked", return_value=False),
            patch.object(board_crawl.time, "sleep"),
            patch.object(board_crawl, "_opener") as opener,
        ):
            opener.return_value.open = _open
            result = board_crawl.fetch("https://example.com/page")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(result.status, 200)
        self.assertIn("hello", result.text)

    def test_fetch_follows_a_meta_refresh_stub_once(self) -> None:
        stub = (
            '<html><meta http-equiv="Refresh" content="0; '
            'url=https://www.lcsd.gov.hk/clpss/tc/webApp/Facility/Details.do?ftid=55&did=2"></html>'
        )
        seen: list[str] = []

        def _once(url, *, max_bytes, timeout):  # noqa: ARG001
            seen.append(url)
            if len(seen) == 1:
                return board_crawl.FetchResult(200, url, "text/html; charset=UTF-8", stub, "a")
            return board_crawl.FetchResult(200, url, "text/html", "<html><body>共融遊樂設施</body></html>", "b")

        with patch.object(board_crawl, "_fetch_once", side_effect=_once):
            result = board_crawl.fetch(
                "http://www.lcsd.gov.hk/tc/facilities/facilitieslist/facilities.php?ftid=55&did=2"
            )
        self.assertEqual(len(seen), 2)
        self.assertTrue(seen[1].startswith("https://www.lcsd.gov.hk/clpss/"))
        self.assertIn("共融遊樂設施", result.text)

    def test_meta_refresh_to_a_private_host_is_ignored(self) -> None:
        stub = '<meta http-equiv="refresh" content="0; url=http://127.0.0.1/admin">'
        self.assertEqual(board_crawl.meta_refresh_target(stub, "https://example.com/"), "")
        self.assertEqual(board_crawl.meta_refresh_target("<html><body>hi</body></html>", "https://example.com/"), "")
        self.assertEqual(
            board_crawl.meta_refresh_target(
                '<meta http-equiv="refresh" content="0;URL=/next">', "https://example.com/a"
            ),
            "https://example.com/next",
        )

    def test_fetch_does_not_retry_a_read_timeout(self) -> None:
        calls = {"n": 0}

        def _open(req, timeout=None):  # noqa: ARG001
            calls["n"] += 1
            raise TimeoutError("timed out")

        with (
            patch.object(board_crawl, "host_is_blocked", return_value=False),
            patch.object(board_crawl.time, "sleep") as slept,
            patch.object(board_crawl, "_opener") as opener,
        ):
            opener.return_value.open = _open
            with self.assertRaises(TimeoutError):
                board_crawl.fetch("https://example.com/slow")
        self.assertEqual(calls["n"], 1)
        slept.assert_not_called()

    def test_link_local_and_redirect_refused(self) -> None:
        with self.assertRaises(urllib.error.URLError):
            board_crawl.fetch("http://169.254.169.254/")
        self.assertTrue(board_crawl.host_is_blocked("127.0.0.1"))
        self.assertTrue(board_crawl.host_is_blocked("169.254.169.254"))

    def test_a_busy_resolver_is_retried_once(self) -> None:
        calls = {"n": 0}

        def lookup(host: str, port: object) -> list:
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError(16, "Device or resource busy")
            return [(board_crawl.socket.AF_INET, board_crawl.socket.SOCK_STREAM, 6, "", ("1.1.1.1", 0))]

        with patch.object(board_crawl.time, "sleep"), patch.object(board_crawl.socket, "getaddrinfo", lookup):
            self.assertFalse(board_crawl.host_is_blocked("example.com"))
        self.assertEqual(calls["n"], 2)
        with (
            patch.object(board_crawl.time, "sleep"),
            patch.object(board_crawl.socket, "getaddrinfo", side_effect=OSError(16, "busy")),
        ):
            self.assertTrue(board_crawl.host_is_blocked("example.com"))

    def test_fetch_page_requires_watchlist(self) -> None:
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        settings = _enable_staff(self.table)
        ctx = type("C", (), {"table": self.table, "settings": settings})()
        refused = board_intel.op_fetch_page(ctx, {"url": "https://evil.example/"})
        self.assertIn("watchlist", refused.get("error") or "")
        board_watch.add_watch(self.table, {"name": "Ok", "kind": "competitor", "urls": ["https://ok.example/home"]})
        fetched = board_crawl.FetchResult(
            status=200, final_url="https://ok.example/home", content_type="text/html", text="<p>hi</p>", hash="h"
        )
        with (
            patch.object(board_crawl, "fetch", return_value=fetched),
            patch.object(board_crawl, "robots_allows", return_value=True),
        ):
            allowed = board_intel.op_fetch_page(ctx, {"url": "https://ok.example/home"})
        self.assertEqual(allowed.get("status"), 200)

    def test_research_fetch_page_refuses_private_and_caps(self) -> None:
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        settings = _enable_staff(self.table)
        ctx = type("C", (), {"table": self.table, "settings": settings, "task_id": "t-fetch"})()
        refused = board_research.op_fetch_page(ctx, {"url": "http://127.0.0.1/"})
        self.assertIn("error", refused)
        fetched = board_crawl.FetchResult(
            status=200, final_url="https://ok.example/", content_type="text/html", text="<p>hi</p>", hash="h"
        )
        with patch.object(board_crawl, "fetch", return_value=fetched):
            first = board_research.op_fetch_page(ctx, {"url": "https://ok.example/"})
        self.assertEqual(first.get("status"), 200)
        for i in range(6):
            board_store.add_tool_call(
                self.table,
                {
                    "callId": f"rf-{i}",
                    "op": "research_fetch_page",
                    "toolId": "research",
                    "status": "ok",
                    "taskId": "t-fetch",
                    "context": {"taskId": "t-fetch"},
                },
            )
        capped = board_research.op_fetch_page(ctx, {"url": "https://ok.example/"})
        self.assertIn("cap", capped.get("error") or "")

    def test_fetch_does_not_retry_a_certificate_error(self) -> None:
        calls = {"n": 0}

        def _open(req, timeout=None):  # noqa: ARG001
            calls["n"] += 1
            raise urllib.error.URLError(ssl.SSLError("certificate verify failed: self-signed certificate"))

        with (
            patch.object(board_crawl, "host_is_blocked", return_value=False),
            patch.object(board_crawl, "_opener") as opener,
        ):
            opener.return_value.open = _open
            with self.assertRaises(TimeoutError):
                board_crawl.fetch("https://example.com/page")
        self.assertEqual(calls["n"], 1)


class CrawlHelperTests(unittest.TestCase):
    def test_normalise_strips_counters_dates_and_times(self) -> None:
        raw = "Price 88 updated 2026-09-09 at 14:30:01 visitors 1234567 stay"
        out = board_crawl.normalise(raw)
        self.assertNotIn("2026-09-09", out)
        self.assertNotIn("14:30", out)
        self.assertNotIn("1234567", out)
        self.assertIn("Price 88", out)
        self.assertIn("stay", out)

    def test_robots_denial(self) -> None:
        table = FakeTable()
        robots = "User-agent: *\nDisallow: /secret\n"
        board_store.put_cache(table, "crawl:robots:example.com", {"body": robots}, ttl_seconds=86400)
        self.assertFalse(board_crawl.robots_allows(table, "https://example.com/secret/page"))
        self.assertTrue(board_crawl.robots_allows(table, "https://example.com/public"))

    def test_put_digest_key_uses_board_key(self) -> None:
        os.environ["BOARD_BLOBS_IN_MEMORY"] = "1"
        self.addCleanup(lambda: os.environ.pop("BOARD_BLOBS_IN_MEMORY", None))
        key = board_crawl.put_digest("watch-1", "https://example.com/page", "2026-09-11", "hello")
        self.assertEqual(
            key,
            f"board/{BOARD_KEY}/intel/watch-1/{board_crawl.url_digest('https://example.com/page')}/2026-09-11.txt",
        )

    def test_pace_host_sleeps_when_last_fetch_is_recent(self) -> None:
        table = FakeTable()
        board_store.put_cache(
            table,
            "crawl:host:example.com",
            {"lastFetchAt": (datetime.now(timezone.utc) + timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%SZ")},
            ttl_seconds=86400,
        )
        with patch("board_crawl.time.sleep") as sleep:
            board_crawl.pace_host(table, "example.com")
        sleep.assert_called()


class ChangeDetectionTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        self.settings = _enable_staff(self.table)
        self.watch = board_watch.add_watch(
            self.table,
            {"name": "Kiztopia", "kind": "competitor", "urls": ["https://kiztopia.example/pricing"]},
        )

    def test_second_crawl_writes_change_when_hash_differs(self) -> None:
        first = board_crawl.FetchResult(
            status=200,
            final_url="https://kiztopia.example/pricing",
            content_type="text/html",
            text="<html><body>Price $100 for Saturday swimming classes in Sha Tin this weekend and more details for parents.</body></html>",
            hash="aaa",
        )
        second = board_crawl.FetchResult(
            status=200,
            final_url="https://kiztopia.example/pricing",
            content_type="text/html",
            text="<html><body>Price $120 for Saturday swimming classes in Sha Tin this weekend and more details for parents.</body></html>",
            hash="bbb",
        )
        with (
            patch("board_crawl.robots_allows", return_value=True),
            patch("board_crawl.pace_host"),
            patch("board_crawl.host_backed_off", return_value=False),
            patch("board_intel._desk_summary", return_value="Price went up."),
            patch("board_crawl.fetch", side_effect=[first, second]),
        ):
            board_intel.daily_crawl(self.table, self.settings)
            board_intel.daily_crawl(self.table, self.settings)
        changes = board_store.list_changes(self.table)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["kind"], "pricing")
        self.assertEqual(changes[0]["summary"], "Price went up.")
        self.assertEqual(changes[0]["watchName"], "Kiztopia")
        public = board_intel.list_changes(self.table, 7)
        self.assertIn("Price $100", public[0]["beforeDigest"])
        self.assertIn("Price $120", public[0]["afterDigest"])
        self.assertEqual(public[0]["watchName"], "Kiztopia")
        self.assertEqual(
            board_intel.change_brief_line(changes[0]),
            "- Kiztopia: Price went up. (https://kiztopia.example/pricing)",
        )

    def test_empty_desk_summary_skips_the_change_note(self) -> None:
        first = board_crawl.FetchResult(
            status=200,
            final_url="https://kiztopia.example/pricing",
            content_type="text/html",
            text="<html><body>Price $100 for Saturday swimming classes in Sha Tin this weekend and more details for parents.</body></html>",
            hash="aaa",
        )
        second = board_crawl.FetchResult(
            status=200,
            final_url="https://kiztopia.example/pricing",
            content_type="text/html",
            text="<html><body>Price $100 for Saturday swimming classes in Sha Tin this weekend and more details for parents!</body></html>",
            hash="bbb",
        )
        with (
            patch("board_crawl.robots_allows", return_value=True),
            patch("board_crawl.pace_host"),
            patch("board_crawl.host_backed_off", return_value=False),
            patch(
                "board_intel._desk_summary",
                return_value="No changes detected between the before and after content.",
            ),
            patch("board_crawl.fetch", side_effect=[first, second]),
        ):
            board_intel.daily_crawl(self.table, self.settings)
            board_intel.daily_crawl(self.table, self.settings)
        self.assertEqual(board_store.list_changes(self.table), [])
        page = board_store.get_watch_page(
            self.table, self.watch["watchId"], board_crawl.url_digest("https://kiztopia.example/pricing")
        )
        self.assertEqual((page or {}).get("lastHash"), "bbb")

    def test_empty_body_stops_after_two_fetches(self) -> None:
        empty = board_crawl.FetchResult(
            status=200,
            final_url="https://kiztopia.example/pricing",
            content_type="text/html",
            text="<html><body></body></html>",
            hash="empty",
        )
        with (
            patch("board_crawl.robots_allows", return_value=True),
            patch("board_crawl.pace_host"),
            patch("board_crawl.host_backed_off", return_value=False),
            patch("board_crawl.fetch", return_value=empty),
        ):
            board_intel.daily_crawl(self.table, self.settings)
            board_intel.daily_crawl(self.table, self.settings)
            board_intel.daily_crawl(self.table, self.settings)
        pages = board_store.list_watch_pages(self.table, self.watch["watchId"])
        self.assertTrue(pages[0].get("emptyBody"))
        self.assertGreaterEqual(int(pages[0].get("emptyFetches") or 0), 2)

    def test_certificate_failure_backs_the_host_off(self) -> None:
        with (
            patch("board_crawl.robots_allows", return_value=True),
            patch("board_crawl.pace_host"),
            patch("board_crawl.host_backed_off", return_value=False),
            patch("board_crawl.fetch", side_effect=TimeoutError("certificate verify failed: self-signed certificate")),
        ):
            board_intel.daily_crawl(self.table, self.settings)
        self.assertTrue(board_crawl.host_backed_off(self.table, "kiztopia.example"))

    def test_busy_fetch_backs_the_host_off_for_a_day(self) -> None:
        with (
            patch("board_crawl.robots_allows", return_value=True),
            patch("board_crawl.pace_host"),
            patch("board_crawl.host_backed_off", return_value=False),
            patch("board_crawl.fetch", side_effect=OSError(16, "Device or resource busy")),
        ):
            board_intel.daily_crawl(self.table, self.settings)
        self.assertTrue(board_crawl.host_backed_off(self.table, "kiztopia.example"))


class DiscoverTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.settings = board_store.default_settings()

    def test_candidate_promoted_after_two_weeks(self) -> None:
        payload = {
            "results": [
                {
                    "url": "https://newkids.example/classes",
                    "title": "New Kids — find activities and classes in Hong Kong",
                }
            ]
        }

        def _search(_ctx: Any, _args: dict[str, Any]) -> dict[str, Any]:
            return payload

        with (
            patch("board_research.op_search", side_effect=_search),
            patch("board_watch._utc_now") as now,
        ):
            now.return_value = datetime(2026, 9, 7, tzinfo=timezone.utc)
            first = board_watch.discover(self.table, self.settings)
            self.assertEqual(first["added"], 1)
            now.return_value = datetime(2026, 9, 14, tzinfo=timezone.utc)
            second = board_watch.discover(self.table, self.settings)
        self.assertEqual(second["promoted"], 1)
        watches = board_watch.list_watchlist(self.table)
        self.assertEqual(watches[0]["kind"], "competitor")
        self.assertEqual(len(watches[0]["seenWeeks"]), 2)

    def test_removed_watch_is_not_rediscovered(self) -> None:
        payload = {
            "results": [
                {
                    "url": "https://noisykids.example/blog",
                    "title": "Noisy Kids — Hong Kong's family activities directory",
                }
            ]
        }
        with patch("board_research.op_search", side_effect=lambda _c, _a: payload):
            first = board_watch.discover(self.table, self.settings)
        self.assertEqual(first["added"], 1)
        watch_id = board_watch.list_watchlist(self.table)[0]["watchId"]
        board_watch.remove_watch(self.table, watch_id)
        self.assertIn("noisykids.example", board_watch.suppressed_hosts(self.table))
        with patch("board_research.op_search", side_effect=lambda _c, _a: payload):
            second = board_watch.discover(self.table, self.settings)
        self.assertEqual(second["added"], 0)
        self.assertEqual(second["skippedSuppressed"], len(board_watch.TARGET_QUERIES))
        self.assertEqual(board_watch.list_watchlist(self.table), [])
        # An explicit owner add clears the suppression.
        board_watch.add_watch(self.table, {"name": "Noisy Kids", "urls": ["https://noisykids.example/"]})
        self.assertNotIn("noisykids.example", board_watch.suppressed_hosts(self.table))

    def test_discovery_skips_media_round_ups(self) -> None:
        payload = {
            "results": [
                {
                    "url": "https://roundup.example/kids",
                    "title": "23 Rainy Day Indoor Activities for Kids in Hong Kong",
                },
                {"url": "https://guide.example/hk", "title": "【親子好去處2026】30大香港週末放電推介"},
                {"url": "https://weekend.example/", "title": "Things to Do With Kids in Hong Kong This Weekend"},
                {
                    "url": "https://realbiz.example/classes",
                    "title": "Classbee — Find activities your child will love in Hong Kong",
                },
            ]
        }
        with patch("board_research.op_search", side_effect=lambda _c, _a: payload):
            out = board_watch.discover(self.table, self.settings)
        self.assertEqual(out["added"], 1)
        self.assertEqual(out["skippedMedia"], 3 * len(board_watch.TARGET_QUERIES))
        hosts = [w["urls"][0] for w in board_watch.list_watchlist(self.table)]
        self.assertEqual(hosts, ["https://realbiz.example/"])

    def test_looks_like_media(self) -> None:
        for title in (
            "7 coolest outdoor playgrounds in Hong Kong",
            "Best summer camps in Hong Kong for kids and teens",
            "Our Guide to the Top Things to do in Hong Kong with Kids",
            "親子好去處 2026推薦38個必看!",
            "2026兒童興趣班推薦｜16大熱門小朋友興趣班",
        ):
            self.assertTrue(board_watch.looks_like_media(title), title)
        for title in ("Classbee", "Acorn Playhouse, Wong Chuk Hang", "STEM WORK - 主頁 Home", "Tinytots Coaching HK"):
            self.assertFalse(board_watch.looks_like_media(title), title)

    def test_looks_like_competitor_is_a_directory_not_an_organiser(self) -> None:
        for title in (
            "Classbee — Find activities your child will love in Hong Kong",
            "Kids Activities in Hong Kong: Classes & Camps | KidsClub",
            "Kids Outing | Hong Kong's family activities directory",
            "Browse Kids' Activities & Classes in Hong Kong",
            "Browse 500 kids classes from top art studio and dance academy partners",
            "香港兒童活動目錄",
            "親子活動平台 — 搜尋興趣班",
        ):
            self.assertTrue(board_watch.looks_like_competitor(title), title)
        self.assertTrue(
            board_watch.looks_like_competitor(
                "KidsClub",
                "Browse 500 kids classes from top art studio and dance academy partners",
            )
        )
        for title in (
            "Classbee",
            "Baby & Toddler Classes in Hong Kong | Little",
            "Swimming classes in Hong Kong | Splash Swim School",
            "Swimming classes in Hong Kong | Harbour Kids",
            "Kids Camps in Hong Kong | Summer Camp Co",
            "English camp",
            "ABC Kids Workshops | activities and classes in Hong Kong",
            "Dance Academies directory",
            "Activity Centre Hong Kong",
            "ArtVenture · Children's Art Studio in Hong Kong",
            "STEM Class Hong Kong, Coding, Robotics - TechBob Academy",
            "Youth Camp | Mschky 香港青少年軍事夏令營 | Hong Kong",
            "紙想藝術、Wanna Art、觀塘畫室 | 兒童畫班",
            "英文暑期班 2026｜Mud Pies Education｜一對一英文補習",
            "親子創意工作坊 | 香港新一代文化協會科學創意中心",
            "青協・暑期活動 2026",
            "香港青年會推免費親子工作坊 | am730",
            "Acorn Playhouse, Wong Chuk Hang",
            "Tinytots Coaching HK",
            "New Kids Hong Kong",
            "kidsclub.com.hk",
        ):
            self.assertFalse(board_watch.looks_like_competitor(title), title)

    def test_discovery_skips_organisers(self) -> None:
        payload = {
            "results": [
                {"url": "https://artventurehk.example/", "title": "ArtVenture · Children's Art Studio in Hong Kong"},
                {"url": "https://techbob.example/", "title": "TechBob Academy STEM Class Hong Kong"},
                {"url": "https://directory.example/", "title": "Find activities and classes in Hong Kong"},
                {
                    "url": "https://kidsclub.example/",
                    "title": "KidsClub",
                    "snippet": "Browse 500 kids classes from top art studio and dance academy partners in Hong Kong",
                },
            ]
        }
        with patch("board_research.op_search", side_effect=lambda _c, _a: payload):
            out = board_watch.discover(self.table, self.settings)
        self.assertEqual(out["added"], 2)
        self.assertEqual(out["skippedNotCompetitor"], 2)
        hosts = [w["urls"][0] for w in board_watch.list_watchlist(self.table)]
        self.assertEqual(hosts, ["https://directory.example/", "https://kidsclub.example/"])

    def test_organiser_candidate_is_not_promoted(self) -> None:
        board_watch.add_watch(
            self.table,
            {
                "name": "ArtVenture · Children's Art Studio in Hong Kong",
                "kind": "candidate",
                "urls": ["https://artventurehk.example/"],
                "seenWeeks": ["2026-W36"],
            },
        )
        payload = {
            "results": [
                {"url": "https://artventurehk.example/", "title": "ArtVenture · Children's Art Studio in Hong Kong"}
            ]
        }
        with (
            patch("board_research.op_search", side_effect=lambda _c, _a: payload),
            patch("board_watch._utc_now", return_value=datetime(2026, 9, 14, tzinfo=timezone.utc)),
        ):
            out = board_watch.discover(self.table, self.settings)
        self.assertEqual(out["promoted"], 0)
        watch = board_watch.list_watchlist(self.table)[0]
        self.assertEqual(watch["kind"], "candidate")
        self.assertEqual(len(watch["seenWeeks"]), 2)

    def test_brand_name_promotes_from_stored_evidence(self) -> None:
        first_hit = {
            "url": "https://classbee.example/",
            "title": "Classbee",
            "snippet": "Hong Kong's family activities directory",
        }
        second_hit = {"url": "https://classbee.example/", "title": "Classbee", "snippet": "Hong Kong"}
        with (
            patch("board_research.op_search", side_effect=lambda _c, _a: {"results": [first_hit]}),
            patch("board_watch._utc_now", return_value=datetime(2026, 9, 7, tzinfo=timezone.utc)),
        ):
            added = board_watch.discover(self.table, self.settings)
        self.assertEqual(added["added"], 1)
        watch = board_watch.list_watchlist(self.table)[0]
        self.assertEqual(watch["name"], "Classbee")
        self.assertFalse(board_watch.looks_like_competitor(watch["name"]))
        with (
            patch("board_research.op_search", side_effect=lambda _c, _a: {"results": [second_hit]}),
            patch("board_watch._utc_now", return_value=datetime(2026, 9, 14, tzinfo=timezone.utc)),
        ):
            promoted = board_watch.discover(self.table, self.settings)
        self.assertEqual(promoted["promoted"], 1)
        watch = board_watch.list_watchlist(self.table)[0]
        self.assertEqual(watch["kind"], "competitor")
        self.assertEqual(watch["name"], "Classbee")

    def test_long_title_promotes_when_the_name_is_the_host(self) -> None:
        title = "Find activities and classes in Hong Kong — " + "family " * 8
        self.assertGreater(len(title), 80)
        payload = {"results": [{"url": "https://kidsclub.com.hk/classes", "title": title}]}
        with (
            patch("board_research.op_search", side_effect=lambda _c, _a: payload),
            patch("board_watch._utc_now") as now,
        ):
            now.return_value = datetime(2026, 9, 7, tzinfo=timezone.utc)
            first = board_watch.discover(self.table, self.settings)
            self.assertEqual(first["added"], 1)
            now.return_value = datetime(2026, 9, 14, tzinfo=timezone.utc)
            second = board_watch.discover(self.table, self.settings)
        self.assertEqual(second["promoted"], 1)
        watch = board_watch.list_watchlist(self.table)[0]
        self.assertEqual(watch["name"], "kidsclub.com.hk")
        self.assertEqual(watch["kind"], "competitor")
        self.assertFalse(board_watch.looks_like_competitor(watch["name"]))


class BriefTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        self.settings = _enable_staff(self.table)
        board_store.save_staff_override(self.table, "market-analyst", {"isActive": True})

    def test_change_brief_line_names_the_competitor(self) -> None:
        self.assertTrue(
            board_intel.summary_reports_no_change("No changes detected between the before and after content.")
        )
        self.assertFalse(board_intel.summary_reports_no_change("Price went up."))
        self.assertEqual(
            board_intel.change_brief_line(
                {
                    "watchName": "Kiztopia",
                    "summary": "Saturday class price rose.",
                    "url": "https://kiztopia.example/pricing",
                }
            ),
            "- Kiztopia: Saturday class price rose. (https://kiztopia.example/pricing)",
        )
        self.assertEqual(
            board_intel.change_brief_line({"summary": "Page content changed."}),
            "- Page content changed.",
        )
        watch = board_watch.add_watch(
            self.table,
            {"name": "Classbee", "kind": "competitor", "urls": ["https://classbee.example/"]},
        )
        # Live watchlist name wins over a stale stored watchName.
        self.assertEqual(
            board_intel.change_brief_line(
                {
                    "watchId": watch["watchId"],
                    "watchName": "Old Brand",
                    "summary": "New STEM camp listed.",
                    "url": "https://classbee.example/",
                },
                names={str(watch["watchId"]): "Classbee"},
            ),
            "- Classbee: New STEM camp listed. (https://classbee.example/)",
        )
        # A deleted watch keeps the stored name.
        self.assertEqual(
            board_intel.change_brief_line(
                {
                    "watchId": "gone",
                    "watchName": "Retired Lab",
                    "summary": "Page content changed.",
                    "url": "https://retired.example/",
                },
                names={},
            ),
            "- Retired Lab: Page content changed. (https://retired.example/)",
        )
        # Unknown watchId with no stored name: summary and URL only.
        self.assertEqual(
            board_intel.change_brief_line(
                {
                    "watchId": "gone",
                    "summary": "Page content changed.",
                    "url": "https://retired.example/",
                },
                names={},
            ),
            "- Page content changed. (https://retired.example/)",
        )

    def test_weekly_brief_bullets_include_competitor_names(self) -> None:
        watch = board_watch.add_watch(
            self.table,
            {"name": "Kiztopia", "kind": "competitor", "urls": ["https://kiztopia.example/pricing"]},
        )
        board_store.put_change(
            self.table,
            {
                "changeId": "chg-named",
                "watchId": watch["watchId"],
                "watchName": "Kiztopia",
                "url": "https://kiztopia.example/pricing",
                "kind": "pricing",
                "summary": "Saturday class price rose from $280 to $320.",
                "createdAt": board_store.now_iso(),
            },
        )
        board_store.put_change(
            self.table,
            {
                "changeId": "chg-legacy",
                "watchId": watch["watchId"],
                "url": "https://kiztopia.example/pricing",
                "kind": "other",
                "summary": "Page content changed.",
                "createdAt": board_store.now_iso(),
            },
        )
        captured: dict[str, Any] = {}

        def _capture(*_args: Any, **kwargs: Any) -> dict[str, Any]:
            captured.update(kwargs)
            return {"taskId": "task-brief"}

        with patch("board_staff.create_task", side_effect=_capture):
            task = board_intel.weekly_brief(self.table, self.settings)
        self.assertEqual((task or {}).get("taskId"), "task-brief")
        brief = str(captured.get("brief") or "")
        self.assertIn(
            "Kiztopia: Saturday class price rose from $280 to $320.",
            brief,
        )
        self.assertIn("Kiztopia: Page content changed.", brief)
        # Renamed watch: live name wins over the stored watchName on the note.
        board_watch.update_watch(self.table, watch["watchId"], {"name": "Kiztopia HK"})
        board_store.put_change(
            self.table,
            {
                "changeId": "chg-stale-name",
                "watchId": watch["watchId"],
                "watchName": "Kiztopia",
                "url": "https://kiztopia.example/pricing",
                "kind": "pricing",
                "summary": "Fees rose again.",
                "createdAt": board_store.now_iso(),
            },
        )
        captured.clear()
        with patch("board_staff.create_task", side_effect=_capture):
            board_intel.weekly_brief(self.table, self.settings)
        self.assertIn("Kiztopia HK: Fees rose again.", str(captured.get("brief") or ""))
        self.assertNotIn("Kiztopia: Fees rose again.", str(captured.get("brief") or ""))

    def test_brief_json_creates_later_action_and_dedupes(self) -> None:
        task = board_staff.create_task(
            self.table,
            self.settings,
            assignee="market-analyst",
            origin="duty",
            brief="Write the weekly market brief.",
            deliverable_type="markdown",
            event_ref={"kind": "duty", "id": "market-brief:2026-09-10"},
            created_by="test",
            status="review",
        )
        body = (
            "This week competitors raised prices in Sha Tin.\n\n"
            "```json\n"
            '{"gaps":[{"category":"STEM","district":"Sha Tin","competitorCount":3}],'
            '"ideas":[{"title":"STEM filter on search","why":"three competitors show it","effort":"S"}],'
            '"prospects":[{"name":"Kiztopia Sha Tin","type":"venue","url":"https://kiztopia.example"}]}\n'
            "```\n"
        )
        board_staff._blob_put(f"board/{BOARD_KEY}/staff/{task['taskId']}/deliverable.md", body.encode("utf-8"))  # noqa: SLF001
        task["deliverableKey"] = f"board/{BOARD_KEY}/staff/{task['taskId']}/deliverable.md"
        task["summary"] = "STEM gap in Sha Tin"
        board_store.put_task(self.table, task)
        first = board_intel.on_brief_delivered(self.table, task)
        second = board_intel.on_brief_delivered(self.table, task)
        self.assertEqual(first["ideas"], 1)
        self.assertEqual(second["ideas"], 0)
        actions = [a for a in board_store.list_actions(self.table) if a.get("status") == "open"]
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0]["priority"], "later")
        self.assertEqual(actions[0]["persona"], "cpo")
        gaps = board_store.get_cache(self.table, "intel:gaps")
        self.assertEqual(len((gaps or {}).get("payload", {}).get("gaps") or []), 1)
        stored = [p for p in board_store.list_prospects(self.table) if "Kiztopia" in str(p.get("name") or "")]
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0].get("source"), "intel")
        self.assertEqual(stored[0].get("website"), "https://kiztopia.example")

    def test_accept_task_runs_on_brief_delivered(self) -> None:
        task = board_staff.create_task(
            self.table,
            self.settings,
            assignee="market-analyst",
            origin="duty",
            brief="Write the weekly market brief.",
            deliverable_type="markdown",
            event_ref={"kind": "duty", "id": "market-brief:2026-09-10"},
            created_by="test",
            status="review",
        )
        body = 'Done.\n\n```json\n{"gaps":[],"ideas":[{"title":"Weekend camp pack","why":"season","effort":"M"}],"prospects":[]}\n```\n'
        board_staff._blob_put(f"board/{BOARD_KEY}/staff/{task['taskId']}/deliverable.md", body.encode("utf-8"))  # noqa: SLF001
        task["deliverableKey"] = f"board/{BOARD_KEY}/staff/{task['taskId']}/deliverable.md"
        board_store.put_task(self.table, task)
        board_staff.apply_review(self.table, self.settings, task, verdict="accept", notes="ok", by="manager")
        titles = [a.get("title") for a in board_store.list_actions(self.table)]
        self.assertIn("Weekend camp pack", titles)

    def test_latest_brief_survives_a_long_delivered_backlog(self) -> None:
        """The Market tile pointed at a 3-week-old brief because ``list_tasks``
        reads oldest-first and 80 delivered rows sat in front of the new one."""
        for index in range(90):
            board_store.put_task(
                self.table,
                {
                    "taskId": f"old-{index:03d}",
                    "status": "delivered",
                    "assignee": "support",
                    "createdAt": f"2026-08-{(index % 28) + 1:02d}T00:00:00Z",
                    "slaAt": f"2026-08-{(index % 28) + 1:02d}T12:00:00Z",
                    "eventRef": {"kind": "triage", "id": f"mail-{index}"},
                },
            )
        for day, task_id in (("13", "brief-sep"), ("05", "brief-oct")):
            month = "09" if task_id == "brief-sep" else "10"
            board_store.put_task(
                self.table,
                {
                    "taskId": task_id,
                    "status": "delivered",
                    "assignee": "market-analyst",
                    "createdAt": f"2026-{month}-{day}T04:00:00Z",
                    "slaAt": f"2026-{month}-{day}T16:00:00Z",
                    "summary": f"brief {month}",
                    "eventRef": {"kind": "duty", "id": f"market-brief:2026-{month}-{day}"},
                },
            )
        brief = board_intel.latest_brief(self.table)
        self.assertIsNotNone(brief)
        assert brief is not None
        self.assertEqual(brief["taskId"], "brief-oct")


class OpendataTests(unittest.TestCase):
    def test_fehd_csv_fixture_maps_districts(self) -> None:
        body = (FIXTURES / "fehd_sample.csv").read_text(encoding="utf-8")
        rows = board_opendata.parse_fehd_csv(body)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["district"], "Sha Tin")
        self.assertEqual(rows[1]["district"], "Islands")
        self.assertEqual(rows[0]["nameEn"], "Happy Kids Kitchen")

    def test_fehd_xml_maps_licence_rows(self) -> None:
        body = """<?xml version="1.0" encoding="UTF-8"?>
<LICENCELIST>
  <LP>
    <EN_NAME>Happy Kids Kitchen</EN_NAME>
    <TC_NAME>快樂小廚房</TC_NAME>
    <ADR>1 Sha Tin Centre Street</ADR>
    <DIST>Sha Tin</DIST>
  </LP>
</LICENCELIST>
"""
        rows = board_opendata.parse_fehd_xml(body)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["district"], "Sha Tin")
        self.assertEqual(rows[0]["nameEn"], "Happy Kids Kitchen")


class RouteTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        _enable_staff(self.table)

    def test_watchlist_crud_and_changes(self) -> None:
        status, body = self.call(
            "/v1/admin/siutindei/board/watchlist",
            "POST",
            {
                "name": "Kiztopia",
                "kind": "competitor",
                "urls": ["https://kiztopia.example/pricing"],
                "district": "Kwun Tong",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(body["watch"]["district"], "Kwun Tong")
        watch_id = body["watch"]["watchId"]
        status, body = self.call("/v1/admin/siutindei/board/watchlist")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["watches"]), 1)
        status, body = self.call(
            f"/v1/admin/siutindei/board/watchlist/{watch_id}",
            "PUT",
            {"kind": "listingsIndex", "district": "tung chung"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["watch"]["kind"], "listingsIndex")
        self.assertEqual(body["watch"]["district"], "Islands")
        status, body = self.call(
            f"/v1/admin/siutindei/board/watchlist/{watch_id}",
            "PUT",
            {"district": ""},
        )
        self.assertEqual(status, 200)
        self.assertNotIn("district", body["watch"])
        status, body = self.call(
            f"/v1/admin/siutindei/board/watchlist/{watch_id}",
            "PUT",
            {"district": "Narnia"},
        )
        self.assertEqual(status, 400)
        self.assertIn("district", body["message"].lower())
        status, body = self.call("/v1/admin/siutindei/board/changes", query="days=7")
        self.assertEqual(status, 200)
        self.assertEqual(body["changes"], [])
        status, _ = self.call(f"/v1/admin/siutindei/board/watchlist/{watch_id}", "DELETE")
        self.assertEqual(status, 200)
        status, body = self.call("/v1/admin/siutindei/board/watchlist")
        self.assertEqual(status, 200)
        self.assertIn("kiztopia.example", body["suppressedHosts"])
        status, body = self.call(
            "/v1/admin/siutindei/board/watchlist/suppressed", "DELETE", {"hosts": ["kiztopia.example"]}
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["suppressedHosts"], {})
        status, body = self.call("/v1/admin/siutindei/board/watchlist/suppressed", "POST", {"hosts": ["hk01.com"]})
        self.assertEqual(status, 200)
        self.assertIn("hk01.com", body["suppressedHosts"])
        status, _ = self.call("/v1/admin/siutindei/board/watchlist/suppressed", "POST", {"hosts": []})
        self.assertEqual(status, 400)

    def test_watchlist_409_when_env_off(self) -> None:
        os.environ["BOARD_STAFF_ENABLED"] = "false"
        status, body = self.call("/v1/admin/siutindei/board/watchlist")
        self.assertEqual(status, 409)
        self.assertIn("disabled", body["message"].lower())
