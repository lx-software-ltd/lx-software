"""Inbound ignore list: mail archive, Meta triage skip, shipped JSON."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

import board_inbound_ignore
import board_meta_profile
import board_meta_triage
import board_store
import board_triage
from test_board import BoardTestCase


def _enable_staff(table: Any, *, enabled: bool = True) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    settings["staff"] = board_store.normalize_staff_config({**(settings.get("staff") or {}), "enabled": enabled})
    return board_store.save_settings(table, settings)


class InboundIgnoreUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        board_inbound_ignore.reload_for_tests()

    def test_shipped_json_parses_and_seeds_evolvesprouts(self) -> None:
        path = board_inbound_ignore.document_path()
        self.assertTrue(path.is_file(), f"missing {path}")
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.assertIsInstance(raw, dict)
        self.assertIsInstance(raw.get("entries"), list)
        self.assertEqual(board_inbound_ignore.match_email("hello@evolvesprouts.com"), "evolvesprouts")
        self.assertEqual(board_inbound_ignore.match_email("BOARD@EvolveSprouts.COM"), "evolvesprouts")
        self.assertEqual(board_inbound_ignore.match_meta(handle="@evolvesprouts"), "evolvesprouts")
        self.assertEqual(board_inbound_ignore.match_meta(handle="EvolveSprouts"), "evolvesprouts")
        self.assertEqual(board_inbound_ignore.match_meta(display_name="Evolve Sprouts"), "evolvesprouts")
        self.assertEqual(board_inbound_ignore.match_email("parent@example.com"), "")
        self.assertEqual(board_inbound_ignore.match_meta(handle="someone_else"), "")
        self.assertEqual(board_inbound_ignore.match_email("hello@mail.evolvesprouts.com"), "")

    def test_angle_bracket_from_and_exact_email(self) -> None:
        fake = {
            "version": 1,
            "entries": [
                {
                    "id": "noise",
                    "emails": ["alerts@partner.example"],
                    "handles": [],
                    "names": [],
                    "phones": ["+85291234567"],
                    "senderIds": ["ig-user-9"],
                }
            ],
        }
        with patch.object(board_inbound_ignore, "_document", return_value=fake):
            self.assertEqual(board_inbound_ignore.match_email("alerts@partner.example"), "noise")
            self.assertEqual(board_inbound_ignore.match_email("Noise Bot <alerts@partner.example>"), "noise")
            self.assertEqual(board_inbound_ignore.match_email("other@partner.example"), "")
            self.assertEqual(board_inbound_ignore.match_meta(phone="+852 9123 4567"), "noise")
            self.assertEqual(board_inbound_ignore.match_meta(phone="91234567"), "noise")
            self.assertEqual(board_inbound_ignore.match_meta(phone="852"), "")
            self.assertEqual(board_inbound_ignore.match_meta(phone="7"), "")
            self.assertEqual(board_inbound_ignore.match_meta(sender_id="ig-user-9"), "noise")
            self.assertEqual(board_inbound_ignore.match_meta(sender_id="other"), "")

    def test_missing_json_logs_and_returns_empty(self) -> None:
        missing = Path(tempfile.mkdtemp()) / "missing.json"
        logged: list[dict[str, Any]] = []

        def capture(level: str, **fields: Any) -> None:
            logged.append({"level": level, **fields})

        with (
            patch.object(board_inbound_ignore, "_PATH", missing),
            patch.object(board_inbound_ignore, "_log_event", side_effect=capture),
        ):
            board_inbound_ignore.reload_for_tests()
            self.assertEqual(board_inbound_ignore.entries(), [])
            self.assertEqual(board_inbound_ignore.match_email("hello@evolvesprouts.com"), "")
        self.assertTrue(any(row.get("tag") == "board_inbound_ignore_missing" for row in logged))

    def test_broken_json_logs_and_returns_empty(self) -> None:
        broken = Path(tempfile.mkdtemp()) / "broken.json"
        broken.write_text("{not-json", encoding="utf-8")
        logged: list[dict[str, Any]] = []

        def capture(level: str, **fields: Any) -> None:
            logged.append({"level": level, **fields})

        with (
            patch.object(board_inbound_ignore, "_PATH", broken),
            patch.object(board_inbound_ignore, "_log_event", side_effect=capture),
        ):
            board_inbound_ignore.reload_for_tests()
            self.assertEqual(board_inbound_ignore.entries(), [])
        self.assertTrue(any(row.get("tag") == "board_inbound_ignore_invalid_json" for row in logged))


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

    def test_a_settings_entry_skips_triage(self) -> None:
        settings = board_store.load_settings(self.table)
        bounds = dict(settings["boundaries"])
        bounds["inboundIgnore"] = [{"id": "console", "handles": ["sample_family"], "emails": ["desk@example.com"]}]
        settings["boundaries"] = board_store.normalize_boundaries(bounds)
        settings = board_store.save_settings(self.table, settings)
        self.assertEqual(board_inbound_ignore.match_meta(handle="@sample_family", settings=settings), "console")
        thread = {
            "threadId": "meta-sample",
            "channel": "instagram",
            "senderId": "ig-sample",
            "handle": "sample_family",
            "unread": True,
            "unreadCount": 1,
        }
        board_store.put_meta_thread(self.table, thread)
        msg = {"direction": "in", "channel": "instagram", "senderId": "ig-sample", "text": "hello"}
        out = board_meta_triage.on_message(self.table, settings, thread, msg)
        self.assertIsNone(out)
        stored = board_store.get_meta_thread(self.table, "meta-sample")
        assert stored is not None
        self.assertEqual(stored.get("ignoredReason"), "ignored sender console")
        self.assertEqual(
            board_triage.archive_reason({}, {"from": {"address": "desk@example.com"}}, settings),
            "ignored sender console",
        )
        self.assertEqual(board_inbound_ignore.match_email("hello@evolvesprouts.com"), "evolvesprouts")

    def test_a_message_with_no_text_opens_no_task(self) -> None:
        thread = {
            "threadId": "meta-share",
            "channel": "instagram",
            "senderId": "ig-share",
            "handle": "a_parent",
            "unread": True,
            "unreadCount": 1,
        }
        board_store.put_meta_thread(self.table, thread)
        msg = {"direction": "in", "channel": "instagram", "senderId": "ig-share", "text": "  ", "attachments": [{}]}
        out = board_meta_triage.on_message(self.table, board_store.load_settings(self.table), thread, msg)
        self.assertIsNone(out)
        self.assertEqual(board_store.list_tasks(self.table, None), [])
        stored = board_store.get_meta_thread(self.table, "meta-share")
        assert stored is not None
        self.assertTrue(stored.get("unread"))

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

    def test_page_channel_matches_display_name_without_handle(self) -> None:
        thread = {
            "threadId": "meta-page",
            "channel": "page",
            "senderId": "page-user-9",
            "displayName": "Evolve Sprouts",
            "unread": True,
            "unreadCount": 1,
        }
        board_store.put_meta_thread(self.table, thread)
        msg = {
            "direction": "in",
            "channel": "page",
            "senderId": "page-user-9",
            "senderName": "Evolve Sprouts",
            "text": "promo",
        }
        out = board_meta_triage.on_message(self.table, board_store.load_settings(self.table), thread, msg)
        self.assertIsNone(out)
        stored = board_store.get_meta_thread(self.table, "meta-page")
        assert stored is not None
        self.assertEqual(stored.get("ignoredReason"), "ignored sender evolvesprouts")
        self.assertEqual(board_store.list_tasks(self.table, None), [])

    def test_staff_disabled_does_not_mutate_meta_thread(self) -> None:
        os.environ["BOARD_STAFF_ENABLED"] = "false"
        settings = _enable_staff(self.table, enabled=False)
        thread = {
            "threadId": "meta-staff-off",
            "channel": "instagram",
            "senderId": "178414000",
            "handle": "evolvesprouts",
            "unread": True,
            "unreadCount": 3,
        }
        board_store.put_meta_thread(self.table, thread)
        msg = {"direction": "in", "channel": "instagram", "senderId": "178414000", "text": "hi"}
        out = board_meta_triage.on_message(self.table, settings, thread, msg)
        self.assertIsNone(out)
        stored = board_store.get_meta_thread(self.table, "meta-staff-off")
        assert stored is not None
        self.assertTrue(stored.get("unread"))
        self.assertEqual(stored.get("unreadCount"), 3)
        self.assertNotIn("ignoredReason", stored)

    def test_history_import_does_not_ignore(self) -> None:
        thread = {
            "threadId": "meta-hist",
            "channel": "instagram",
            "senderId": "178414000",
            "handle": "evolvesprouts",
            "unread": False,
            "unreadCount": 0,
        }
        board_store.put_meta_thread(self.table, thread)
        msg = {"direction": "in", "channel": "instagram", "senderId": "178414000", "text": "old"}
        out = board_meta_triage.on_message(
            self.table, board_store.load_settings(self.table), thread, msg, route_customers=False
        )
        self.assertIsNone(out)
        stored = board_store.get_meta_thread(self.table, "meta-hist")
        assert stored is not None
        self.assertNotIn("ignoredReason", stored)

    def test_stale_ignored_reason_is_cleared(self) -> None:
        thread = {
            "threadId": "meta-stale",
            "channel": "page",
            "senderId": "parent-1",
            "handle": "a_parent",
            "displayName": "A Parent",
            "ignoredReason": "ignored sender evolvesprouts",
            "unread": True,
            "unreadCount": 1,
        }
        board_store.put_meta_thread(self.table, thread)
        msg = {"direction": "in", "channel": "page", "senderId": "parent-1", "text": "booking question"}
        with patch.object(
            board_triage,
            "classify_text",
            return_value={"audience": "parent", "intent": "question", "escalate": False, "reason": ""},
        ):
            out = board_meta_triage.on_message(self.table, board_store.load_settings(self.table), thread, msg)
        self.assertIsNotNone(out)
        stored = board_store.get_meta_thread(self.table, "meta-stale")
        assert stored is not None
        self.assertNotIn("ignoredReason", stored)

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

    def test_fill_name_requests_username_for_page_even_with_display_name(self) -> None:
        thread = {
            "threadId": "meta-fill",
            "channel": "page",
            "senderId": "page-user-22",
            "displayName": "Some Label",
            "kind": "message",
        }
        board_store.put_meta_thread(self.table, thread)
        with (
            patch.object(board_meta_profile.board_meta_token, "page_token", return_value="tok"),
            patch.object(board_meta_profile.board_meta, "page_id", return_value="page-1"),
            patch.object(
                board_meta_profile.board_meta,
                "graph",
                return_value={"name": "Evolve Sprouts", "username": "evolvesprouts"},
            ) as graph,
        ):
            out = board_meta_profile.fill_name(self.table, thread)
        graph.assert_called_once()
        self.assertEqual(graph.call_args.kwargs["params"]["fields"], "name,username")
        self.assertEqual(out.get("handle"), "evolvesprouts")
        self.assertEqual(out.get("displayName"), "Some Label")


if __name__ == "__main__":
    unittest.main()
