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

    def test_an_activity_address_drops_counts_from_the_previous_id(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        posted = linkedin_store.mark_posted(self.table, doc["postId"], _SHARE)
        posted["metrics"] = {"reactions": 4, "comments": 1, "impressions": 12}
        linkedin_store.put_post(self.table, posted)
        again = linkedin_store.mark_posted(self.table, doc["postId"], _ACTIVITY)
        self.assertNotIn("metrics", again)
        self.assertNotIn("urn", again["platform"])
        self.assertEqual(again["platform"]["url"], _ACTIVITY)

    def test_an_archived_post_stays_archived(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        linkedin_store.archive_post(self.table, doc["postId"])
        with self.assertRaises(LinkedInError):
            linkedin_store.mark_posted(self.table, doc["postId"], _SHARE)

    def test_a_non_linkedin_address_is_refused(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nDone."})
        with self.assertRaises(LinkedInError):
            linkedin_relink.mark_posted(self.table, doc["postId"], "https://example.com/post")
