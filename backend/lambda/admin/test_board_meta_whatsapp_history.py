"""History import when Meta does not treat the number as onboarded."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import board_meta
import board_meta_whatsapp
from board_meta_error import graph_http_error
from test_board_meta_inbox_fixes import InboxCase


class HistoryRefusalTests(InboxCase):
    def numbers(self, **extra: Any) -> dict[str, Any]:
        return {
            "data": [
                {"id": "222", "display_phone_number": "+852 5000 1111", "verified_name": "Example Listings", **extra}
            ]
        }

    def test_a_number_meta_does_not_treat_as_onboarded_is_explained(self) -> None:
        self.graph.queue.extend([self.numbers(is_on_biz_app=True, platform_type="CLOUD_API"), {"success": True}])
        board_meta_whatsapp.connect(self.table, {"wabaId": "111", "phoneNumberId": "222"})
        body = (
            '{"error":{"message":"This API is only available to WhatsApp Business App phone numbers '
            'onboarded on to WhatsApp Business Platform","code":131000,"type":"OAuthException",'
            '"error_subcode":10,"fbtrace_id":"trace-1"}}'
        )

        def graph(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
            raise graph_http_error(400, body)

        with patch.object(board_meta, "graph", side_effect=graph):
            with self.assertRaises(board_meta.MetaError) as raised:
                board_meta_whatsapp.sync_history(self.table)
        self.assertIn("Offboard it in WhatsApp Manager", str(raised.exception))
        self.assertNotIn("fbtrace", str(raised.exception))
        self.assertNotIn("OAuthException", str(raised.exception))
        saved = board_meta_whatsapp.status(self.table)["sync"]
        self.assertFalse(saved["done"])
        self.assertIn("Offboard it in WhatsApp Manager", saved["contacts"]["error"])
        self.assertNotIn("only available to WhatsApp Business App", saved["contacts"]["error"])

    def test_a_number_not_on_the_business_app_is_refused_before_meta(self) -> None:
        self.graph.queue.extend([self.numbers(is_on_biz_app=False), {"success": True}])
        board_meta_whatsapp.connect(self.table, {"wabaId": "111", "phoneNumberId": "222"})

        def graph(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
            raise AssertionError("smb_app_data must not be called")

        with patch.object(board_meta, "graph", side_effect=graph):
            with self.assertRaises(board_meta.MetaError) as raised:
                board_meta_whatsapp.sync_history(self.table)
        self.assertIn("Offboard it in WhatsApp Manager", str(raised.exception))
        saved = board_meta_whatsapp.status(self.table)["sync"]
        self.assertFalse(saved["done"])
        self.assertIn("accept history sharing", saved["contacts"]["error"])
