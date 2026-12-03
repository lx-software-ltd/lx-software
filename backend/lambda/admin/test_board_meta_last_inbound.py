"""Status reads a received time recorded at write time, and does not write."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from unittest.mock import patch

import board_meta
import board_meta_backfill
import board_meta_inbox
import board_meta_whatsapp
import board_store
from test_board_meta_inbox_fixes import InboxCase, dm, graph_time, wa, wa_history, wa_messages


class LastInboundTests(InboxCase):
    def test_instagram_catch_up_records_the_message_time_without_a_webhook_note(self) -> None:
        moment = datetime(2026, 11, 2, 4, 5, tzinfo=timezone.utc)
        rows = [
            {
                "id": "t_ig",
                "participants": {
                    "data": [{"id": "igsid-9", "username": "tidepool"}, {"id": "ig-1", "username": "siutindei"}]
                },
                "messages": {
                    "data": [
                        {
                            "id": "igm-1",
                            "message": "hello from instagram",
                            "from": {"id": "igsid-9"},
                            "created_time": graph_time(moment),
                        }
                    ]
                },
            }
        ]

        def pages(_method: str, _path: str, params: dict[str, Any], **_kwargs: Any) -> list[dict[str, Any]]:
            return rows if params.get("platform") == "instagram" else []

        with (
            patch.object(board_meta, "graph_pages", side_effect=pages),
            patch.object(board_meta_backfill.board_meta_token, "linked_ig_user_id", return_value=""),
            self.quiet(),
        ):
            self.assertEqual(board_meta_backfill.backfill(self.table)["inserted"], 1)
        self.assertIsNone(board_store.get_cache(self.table, "meta:webhook:instagram"))
        thread = self.only_thread()
        status = board_meta_inbox.status(self.table)
        self.assertEqual(status["lastDelivery"]["instagram"], "2026-11-02T04:05:00.000Z")
        self.assertEqual(status["lastDelivery"]["instagram"], thread["lastInboundAt"])

    def test_a_deleted_webhook_note_keeps_the_received_time(self) -> None:
        self.ingest(dm("ig-1", "hello from instagram", 1_700_000_000_000, obj="instagram"))
        self.table.delete_item(Key=board_store.cache_key("meta:webhook:instagram"))
        thread = self.only_thread()
        status = board_meta_inbox.status(self.table)
        self.assertEqual(status["lastDelivery"]["instagram"], thread["lastInboundAt"])
        self.assertTrue(status["lastDelivery"]["instagram"])

    def test_hourly_catch_up_records_a_thread_it_does_not_insert(self) -> None:
        self.ingest(dm("ig-1", "hello from instagram", 1_700_000_000_000, obj="instagram"))
        self.table.delete_item(Key=board_store.cache_key("meta:last-inbound"))
        self.table.delete_item(Key=board_store.cache_key("meta:webhook:instagram"))
        with (
            patch.object(board_meta, "graph_pages", return_value=[]),
            patch.object(board_meta_backfill.board_meta_token, "linked_ig_user_id", return_value=""),
            self.quiet(),
        ):
            self.assertEqual(board_meta_backfill.backfill(self.table), {"inserted": 0})
        thread = self.only_thread()
        self.assertEqual(board_meta_inbox.status(self.table)["lastDelivery"]["instagram"], thread["lastInboundAt"])

    def test_a_status_read_does_not_list_threads_again_for_the_received_time(self) -> None:
        self.ingest(dm("ig-1", "hello from instagram", 1_700_000_000_000, obj="instagram"))
        real = board_store.list_meta_threads
        with patch.object(board_store, "list_meta_threads", wraps=real) as listed:
            status = board_meta_inbox.status(self.table)
        # The unread count already lists threads once. The received time must not list them again.
        self.assertEqual(listed.call_count, 1)
        self.assertTrue(status["lastDelivery"]["instagram"])


class DisconnectTests(InboxCase):
    def test_a_status_read_hides_a_stale_disconnect_and_leaves_the_row(self) -> None:
        board_store.put_cache(
            self.table,
            "meta:last-inbound",
            {"page": "", "instagram": "", "whatsapp": "2026-11-02T00:00:00.000Z"},
            ttl_seconds=86400,
        )
        board_store.put_cache(
            self.table, "meta:whatsapp-disconnected", {"at": "2026-11-01T00:00:00.000Z"}, ttl_seconds=86400
        )
        status = board_meta_inbox.status(self.table)
        self.assertEqual(status["whatsapp"]["disconnectedAt"], "")
        kept = (board_store.get_cache(self.table, "meta:whatsapp-disconnected") or {}).get("payload") or {}
        self.assertEqual(kept.get("at"), "2026-11-01T00:00:00.000Z")

    def test_a_later_whatsapp_message_clears_the_disconnect_row(self) -> None:
        self.ingest(wa_messages(wa("w-old", "before", 1_700_000_000)))
        board_store.put_cache(
            self.table, "meta:whatsapp-disconnected", {"at": "2023-11-15T00:00:00.000Z"}, ttl_seconds=86400
        )
        self.assertEqual(board_meta_inbox.status(self.table)["whatsapp"]["disconnectedAt"], "2023-11-15T00:00:00.000Z")
        self.ingest(wa_messages(wa("w-new", "after", 1_730_000_000)))
        self.assertIsNone(board_store.get_cache(self.table, "meta:whatsapp-disconnected"))
        self.assertEqual(board_meta_inbox.status(self.table)["whatsapp"]["disconnectedAt"], "")

    def test_an_older_imported_message_leaves_the_disconnect_row(self) -> None:
        board_store.put_cache(
            self.table, "meta:whatsapp-disconnected", {"at": "2026-11-01T00:00:00.000Z"}, ttl_seconds=86400
        )
        self.ingest(wa_history(wa("old", "from last year", 1_690_000_000)))
        kept = (board_store.get_cache(self.table, "meta:whatsapp-disconnected") or {}).get("payload") or {}
        self.assertEqual(kept.get("at"), "2026-11-01T00:00:00.000Z")
        self.assertEqual(board_meta_inbox.status(self.table)["whatsapp"]["disconnectedAt"], "2026-11-01T00:00:00.000Z")

    def test_connecting_clears_an_earlier_disconnect_notice(self) -> None:
        board_store.put_cache(
            self.table, "meta:whatsapp-disconnected", {"at": "2026-11-01T00:00:00.000Z"}, ttl_seconds=86400
        )
        self.graph.queue.extend(
            [
                {
                    "data": [
                        {
                            "id": "222",
                            "display_phone_number": "+852 5000 1111",
                            "verified_name": "Siu Tin Dei",
                            "is_on_biz_app": True,
                        }
                    ]
                },
                {"success": True},
            ]
        )
        out = board_meta_whatsapp.connect(self.table, {"wabaId": "111", "phoneNumberId": "222"})
        self.assertEqual(out["disconnectedAt"], "")
        self.assertIsNone(board_store.get_cache(self.table, "meta:whatsapp-disconnected"))
        self.assertEqual(board_meta_inbox.status(self.table)["whatsapp"]["disconnectedAt"], "")
