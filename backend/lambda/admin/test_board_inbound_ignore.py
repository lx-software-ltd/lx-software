"""Inbound ignore list: mail archive and Meta triage skip."""

from __future__ import annotations

import os
import unittest
from typing import Any
from unittest.mock import patch

import board_inbound_ignore
import board_meta_triage
import board_store
import board_triage
from test_board import BoardTestCase


def _enable_staff(table: Any) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": True})
    return board_store.save_settings(table, settings)


class InboundIgnoreUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        board_inbound_ignore.reload_for_tests()

    def test_seed_matches_evolvesprouts_handle_and_domain(self) -> None:
        self.assertEqual(board_inbound_ignore.match_email("hello@evolvesprouts.com"), "evolvesprouts")
        self.assertEqual(board_inbound_ignore.match_email("BOARD@EvolveSprouts.COM"), "evolvesprouts")
        self.assertEqual(board_inbound_ignore.match_meta(handle="@evolvesprouts"), "evolvesprouts")
        self.assertEqual(board_inbound_ignore.match_meta(handle="EvolveSprouts"), "evolvesprouts")
        self.assertEqual(board_inbound_ignore.match_email("parent@example.com"), "")
        self.assertEqual(board_inbound_ignore.match_meta(handle="someone_else"), "")
        self.assertEqual(board_inbound_ignore.match_meta(handle=""), "")

    def test_exact_email_and_phone_and_sender_id(self) -> None:
        fake = {
            "version": 1,
            "entries": [
                {
                    "id": "noise",
                    "emails": ["alerts@partner.example"],
                    "handles": [],
                    "phones": ["+85291234567"],
                    "senderIds": ["ig-user-9"],
                }
            ],
        }
        with patch.object(board_inbound_ignore, "_document", return_value=fake):
            self.assertEqual(board_inbound_ignore.match_email("alerts@partner.example"), "noise")
            self.assertEqual(board_inbound_ignore.match_email("other@partner.example"), "")
            self.assertEqual(board_inbound_ignore.match_meta(phone="+852 9123 4567"), "noise")
            self.assertEqual(board_inbound_ignore.match_meta(sender_id="ig-user-9"), "noise")
            self.assertEqual(board_inbound_ignore.match_meta(sender_id="other"), "")


class InboundIgnoreTriageTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        _enable_staff(self.table)
        board_inbound_ignore.reload_for_tests()

    def test_archive_reason_for_ignored_mail(self) -> None:
        self.assertEqual(
            board_triage.archive_reason({}, {"from": {"address": "news@evolvesprouts.com"}}),
            "ignored sender evolvesprouts",
        )
        self.assertEqual(board_triage.archive_reason({}, {"from": {"address": "parent@example.com"}}), "")

    def test_on_mail_ingested_archives_ignored_sender(self) -> None:
        thread = {"threadId": "th-ign", "subject": "Cross-promo"}
        board_store.put_mail_thread(self.table, thread)
        out = board_triage.on_mail_ingested(
            self.table,
            board_store.load_settings(self.table),
            thread,
            {"direction": "in", "from": {"address": "hello@evolvesprouts.com"}, "text": "please share"},
        )
        self.assertIsNone(out)
        stored = board_store.get_mail_thread(self.table, "th-ign")
        assert stored is not None
        self.assertEqual(stored["disposition"], "archived")
        self.assertEqual(stored["archivedReason"], "ignored sender evolvesprouts")
        self.assertFalse(stored.get("unread"))
        self.assertEqual(board_store.list_tasks(self.table, None), [])

    def test_meta_ignored_handle_skips_task_and_clears_unread(self) -> None:
        thread = {
            "threadId": "meta-ign",
            "channel": "instagram",
            "senderId": "178414000",
            "handle": "evolvesprouts",
            "displayName": "Evolve Sprouts",
            "unread": True,
            "unreadCount": 2,
        }
        board_store.put_meta_thread(self.table, thread)
        msg = {"direction": "in", "channel": "instagram", "senderId": "178414000", "text": "hi from the brand"}
        out = board_meta_triage.on_message(self.table, board_store.load_settings(self.table), thread, msg)
        self.assertIsNone(out)
        stored = board_store.get_meta_thread(self.table, "meta-ign")
        assert stored is not None
        self.assertFalse(stored.get("unread"))
        self.assertEqual(stored.get("unreadCount"), 0)
        self.assertEqual(stored.get("ignoredReason"), "ignored sender evolvesprouts")
        self.assertEqual(board_store.list_tasks(self.table, None), [])

    def test_meta_unmatched_still_opens_task(self) -> None:
        thread = {
            "threadId": "meta-ok",
            "channel": "page",
            "senderId": "page-user-1",
            "handle": "a_parent",
            "unread": True,
            "unreadCount": 1,
        }
        board_store.put_meta_thread(self.table, thread)
        msg = {"direction": "in", "channel": "page", "senderId": "page-user-1", "text": "booking question"}
        with patch.object(
            board_triage,
            "classify_text",
            return_value={"audience": "parent", "intent": "question", "escalate": False, "reason": ""},
        ):
            out = board_meta_triage.on_message(self.table, board_store.load_settings(self.table), thread, msg)
        self.assertIsNotNone(out)
        self.assertTrue(board_store.list_tasks(self.table, None))


if __name__ == "__main__":
    unittest.main()
