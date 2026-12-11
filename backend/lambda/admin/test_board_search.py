"""Search Console reads: site, window, clicks, and indexed pages."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

import board_hk
import board_search
import board_store
import board_web
from test_board import BoardTestCase


class SearchSiteTests(unittest.TestCase):
    def tearDown(self) -> None:
        os.environ.pop("SEARCH_CONSOLE_SITE", None)
        os.environ.pop("GOOGLE_ANALYTICS_ACCESS_TOKEN", None)

    def test_a_domain_property_and_an_https_origin_are_kept(self) -> None:
        os.environ["SEARCH_CONSOLE_SITE"] = "sc-domain:siutindei.com"
        self.assertEqual(board_search.site(), "sc-domain:siutindei.com")
        os.environ["SEARCH_CONSOLE_SITE"] = "https://siutindei.com/"
        self.assertEqual(board_search.site(), "https://siutindei.com")

    def test_a_rejected_site_is_unset(self) -> None:
        os.environ["SEARCH_CONSOLE_SITE"] = "http://siutindei.com/path"
        self.assertEqual(board_search.site(), "")
        self.assertFalse(board_search.configured())

    def test_configured_needs_the_analytics_account(self) -> None:
        os.environ["SEARCH_CONSOLE_SITE"] = "sc-domain:siutindei.com"
        self.assertFalse(board_search.configured())
        os.environ["GOOGLE_ANALYTICS_ACCESS_TOKEN"] = "ga-test-token"  # nosec B105
        self.assertTrue(board_search.configured())


class SearchFetchTests(unittest.TestCase):
    def tearDown(self) -> None:
        os.environ.pop("SEARCH_CONSOLE_SITE", None)

    def test_the_window_ends_yesterday_and_an_index_is_not_added_to_its_children(self) -> None:
        os.environ["SEARCH_CONSOLE_SITE"] = "sc-domain:siutindei.com"
        calls: list[tuple[str, str]] = []

        def google(method: str, url: str, *, body: dict | None = None) -> dict:
            calls.append((method, url))
            if url.endswith("/searchAnalytics/query"):
                assert body is not None
                self.assertEqual(body["startDate"], "2026-12-04")
                self.assertEqual(body["endDate"], "2026-12-10")
                self.assertEqual(body["dataState"], "all")
                self.assertIn("/sites/sc-domain%3Asiutindei.com/", url)
                return {"rows": [{"clicks": 14, "impressions": 200.0}]}
            return {
                "sitemap": [
                    {"isSitemapsIndex": True, "contents": [{"indexed": "40"}]},
                    {"contents": [{"indexed": "40"}]},
                ]
            }

        with (
            patch.object(board_hk, "today_hkt", return_value="2026-12-11"),
            patch.object(board_web, "_google", google),
        ):
            payload = board_search.fetch()
        self.assertEqual(payload["clicks"], 14)
        self.assertEqual(payload["impressions"], 200)
        self.assertEqual(payload["indexed"], 40)
        self.assertEqual(calls[0][0], "POST")

    def test_no_rows_are_zero_clicks_and_a_sitemap_failure_leaves_indexed_unread(self) -> None:
        os.environ["SEARCH_CONSOLE_SITE"] = "sc-domain:siutindei.com"

        def google(method: str, url: str, *, body: dict | None = None) -> dict:
            del method, body
            if url.endswith("/sitemaps"):
                raise board_web.WebError("403")
            return {"rows": []}

        with patch.object(board_web, "_google", google):
            payload = board_search.fetch()
        self.assertEqual(payload["clicks"], 0)
        self.assertIsNone(payload["indexed"])

    def test_two_sitemaps_without_an_index_are_added(self) -> None:
        os.environ["SEARCH_CONSOLE_SITE"] = "https://siutindei.com"
        urls: list[str] = []

        def google(method: str, url: str, *, body: dict | None = None) -> dict:
            del method, body
            urls.append(url)
            if url.endswith("/sitemaps"):
                return {"sitemap": [{"contents": [{"indexed": "10"}]}, {"contents": [{"indexed": "5"}]}]}
            return {"rows": [{"clicks": 1, "impressions": 2}]}

        with patch.object(board_web, "_google", google):
            payload = board_search.fetch()
        self.assertEqual(payload["indexed"], 15)
        self.assertTrue(any("https%3A%2F%2Fsiutindei.com" in url for url in urls))


class SearchCacheTests(BoardTestCase):
    def tearDown(self) -> None:
        os.environ.pop("SEARCH_CONSOLE_SITE", None)

    def test_a_cached_read_does_not_call_google_again(self) -> None:
        os.environ["SEARCH_CONSOLE_SITE"] = "sc-domain:siutindei.com"
        calls = {"n": 0}

        def google(method: str, url: str, *, body: dict | None = None) -> dict:
            del method, url, body
            calls["n"] += 1
            return {"rows": [{"clicks": 3, "impressions": 8}], "sitemap": [{"contents": [{"indexed": "9"}]}]}

        class _Ctx:
            table = self.table

        with patch.object(board_web, "_google", google):
            first = board_search.op_search(_Ctx(), {})
            second = board_search.op_search(_Ctx(), {})
        self.assertEqual(first["clicks"], 3)
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(calls["n"], 2)
        self.assertEqual(board_search.cached_totals(self.table), (3, 9))
        self.assertIsNotNone(board_store.get_cache(self.table, board_search.CACHE))
