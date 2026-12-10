"""Replace the live URL on a published LinkedIn post."""

from __future__ import annotations

import unittest

from test_support import FakeTable, install_aws_stubs

install_aws_stubs()

import linkedin_relink  # noqa: E402
import linkedin_store  # noqa: E402
from linkedin_store import LinkedInError  # noqa: E402

_SHARE = "https://www.linkedin.com/feed/update/urn:li:share:1"
_UGC = "https://www.linkedin.com/feed/update/urn%3Ali%3AugcPost%3A9"
_ACTIVITY = "https://www.linkedin.com/posts/example-member_activity-7123456789012345678-Ab12"


class LinkedInRelinkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.table = FakeTable()

    def test_share_urn_reads_an_encoded_address(self) -> None:
        self.assertEqual(linkedin_relink.share_urn(_UGC), "urn:li:ugcPost:9")
        self.assertEqual(linkedin_relink.share_urn(_ACTIVITY), "")

    def test_a_new_id_replaces_the_address_and_drops_old_counts(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        posted = linkedin_store.mark_posted(self.table, doc["postId"], _SHARE)
        posted["metrics"] = {"reactions": 4, "comments": 1, "impressions": 12}
        linkedin_store.put_post(self.table, posted)
        again = linkedin_store.mark_posted(self.table, doc["postId"], _UGC)
        self.assertEqual(again["status"], "published")
        self.assertEqual(again["platform"]["urn"], "urn:li:ugcPost:9")
        self.assertEqual(again["platform"]["url"], _UGC)
        self.assertNotIn("metrics", again)
        self.assertEqual(again["manual"]["url"], _UGC)

    def test_the_same_id_keeps_counts_and_the_posted_time(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        posted = linkedin_store.mark_posted(self.table, doc["postId"], _SHARE)
        posted["metrics"] = {"reactions": 4, "comments": 1, "impressions": 12}
        linkedin_store.put_post(self.table, posted)
        stored = linkedin_store.get_post(self.table, doc["postId"])
        assert stored is not None
        again = linkedin_store.mark_posted(
            self.table,
            doc["postId"],
            "https://www.linkedin.com/feed/update/urn%3Ali%3Ashare%3A1",
        )
        self.assertEqual(again["metrics"]["reactions"], 4)
        self.assertEqual(again["platform"]["publishedAt"], stored["platform"]["publishedAt"])
        self.assertEqual(again["manual"]["postedAt"], stored["manual"]["postedAt"])

    def test_the_same_id_on_an_api_post_keeps_time_and_skips_manual(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        linkedin_store.put_post(
            self.table,
            {
                **doc,
                "status": "published",
                "channel": "page",
                "platform": {
                    "url": _SHARE,
                    "urn": "urn:li:share:1",
                    "publishedAt": "2026-09-01T01:00:00.000Z",
                    "organizationId": "99",
                },
                "metrics": {"reactions": 2, "comments": 0, "impressions": 40},
            },
        )
        linkedin_store.save_connection(
            self.table,
            {
                "accessToken": "token-1",
                "tokenExpiresAt": "2099-01-01T00:00:00.000Z",
                "memberId": "member1",
                "channel": "profile",
            },
        )
        again = linkedin_relink.mark_posted(self.table, doc["postId"], _SHARE)
        self.assertNotIn("manual", again)
        self.assertEqual(again["platform"]["publishedAt"], "2026-09-01T01:00:00.000Z")
        self.assertEqual(again["channel"], "page")
        self.assertEqual(again["platform"]["organizationId"], "99")
        self.assertEqual(again["metrics"]["reactions"], 2)

    def test_a_relink_keeps_the_posts_channel_and_page_id(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        linkedin_store.put_post(
            self.table,
            {
                **doc,
                "status": "published",
                "channel": "page",
                "platform": {
                    "url": _SHARE,
                    "urn": "urn:li:share:1",
                    "publishedAt": "2026-09-01T01:00:00.000Z",
                    "organizationId": "99",
                },
                "metrics": {"reactions": 2},
            },
        )
        linkedin_store.save_connection(
            self.table,
            {
                "accessToken": "token-1",
                "tokenExpiresAt": "2099-01-01T00:00:00.000Z",
                "memberId": "member1",
                "channel": "profile",
            },
        )
        again = linkedin_relink.mark_posted(self.table, doc["postId"], _UGC)
        self.assertEqual(again["channel"], "page")
        self.assertEqual(again["platform"]["organizationId"], "99")
        self.assertEqual(again["platform"]["publishedAt"], "2026-09-01T01:00:00.000Z")
        self.assertNotIn("manual", again)
        self.assertNotIn("metrics", again)

    def test_a_profile_post_stays_profile_when_settings_point_at_a_page(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        linkedin_store.put_post(
            self.table,
            {
                **doc,
                "status": "published",
                "channel": "profile",
                "platform": {
                    "url": _SHARE,
                    "urn": "urn:li:share:1",
                    "publishedAt": "2026-09-01T01:00:00.000Z",
                },
            },
        )
        linkedin_store.save_connection(
            self.table,
            {
                "accessToken": "token-1",
                "tokenExpiresAt": "2099-01-01T00:00:00.000Z",
                "memberId": "member1",
                "channel": "page",
                "organizationId": "99",
            },
        )
        again = linkedin_relink.mark_posted(self.table, doc["postId"], _UGC)
        self.assertEqual(again["channel"], "profile")
        self.assertNotIn("organizationId", again["platform"])

    def test_an_activity_address_on_a_published_row_is_refused(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        posted = linkedin_store.mark_posted(self.table, doc["postId"], _SHARE)
        posted["metrics"] = {"reactions": 4, "comments": 1, "impressions": 12}
        linkedin_store.put_post(self.table, posted)
        with self.assertRaises(LinkedInError) as raised:
            linkedin_store.mark_posted(self.table, doc["postId"], _ACTIVITY)
        self.assertIn("urn:li:share:", str(raised.exception))
        stored = linkedin_store.get_post(self.table, doc["postId"])
        assert stored is not None
        self.assertEqual(stored["metrics"]["reactions"], 4)
        self.assertEqual(stored["platform"]["urn"], "urn:li:share:1")

    def test_an_archived_post_stays_archived(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        linkedin_store.archive_post(self.table, doc["postId"])
        with self.assertRaises(LinkedInError):
            linkedin_store.mark_posted(self.table, doc["postId"], _SHARE)

    def test_a_non_linkedin_address_is_refused(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        with self.assertRaises(LinkedInError):
            linkedin_relink.mark_posted(self.table, doc["postId"], "https://example.com/post")


class LinkedInMetricsSaveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.table = FakeTable()

    def test_a_stale_metrics_write_does_not_restore_an_old_share_id(self) -> None:
        import linkedin_metrics

        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        linkedin_store.put_post(
            self.table,
            {
                **doc,
                "status": "published",
                "channel": "profile",
                "platform": {
                    "url": _SHARE,
                    "urn": "urn:li:share:1",
                    "publishedAt": "2026-09-01T01:00:00.000Z",
                },
            },
        )
        stale = linkedin_store.get_post(self.table, doc["postId"])
        assert stale is not None
        linkedin_relink.mark_posted(self.table, doc["postId"], _UGC)
        linkedin_metrics._save(
            self.table,
            stale,
            {"reactions": 9, "comments": 1, "impressions": 20},
            "urn:li:share:1",
        )
        stored = linkedin_store.get_post(self.table, doc["postId"])
        assert stored is not None
        self.assertEqual(stored["platform"]["urn"], "urn:li:ugcPost:9")
        self.assertNotIn("metrics", stored)

    def test_is_page_follows_the_row_channel_before_settings(self) -> None:
        import linkedin_metrics

        connection = {"channel": "page", "organizationId": "99"}
        page_row = {"channel": "page", "platform": {"organizationId": "99"}}
        profile_row = {"channel": "profile", "platform": {}}
        api_page = {
            "channel": "page",
            "platform": {"organizationId": "99"},
            "manual": {"url": _SHARE, "postedAt": "2026-09-01T01:00:00.000Z"},
        }
        self.assertTrue(linkedin_metrics._is_page(page_row, {"channel": "profile"}))
        self.assertFalse(linkedin_metrics._is_page(profile_row, connection))
        self.assertTrue(linkedin_metrics._is_page(api_page, connection))
        self.assertFalse(
            linkedin_metrics._is_page(
                {
                    "channel": "profile",
                    "manual": {"url": _SHARE, "postedAt": "2026-09-01T01:00:00.000Z"},
                },
                connection,
            )
        )
