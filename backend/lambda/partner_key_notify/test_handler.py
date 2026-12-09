"""The forwarder keeps a partner-key report and drops every other event."""

from __future__ import annotations

import os
import unittest
from typing import Any
from unittest.mock import patch

import handler


class PartnerKeyNotifyTests(unittest.TestCase):
    def test_missing_key_and_missing_function_do_not_invoke(self) -> None:
        calls: list[tuple[str, dict[str, Any]]] = []

        def invoke(name: str, payload: dict[str, Any]) -> None:
            calls.append((name, payload))

        os.environ["ADMIN_API_FUNCTION_NAME"] = "admin-fn"
        self.addCleanup(os.environ.pop, "ADMIN_API_FUNCTION_NAME", None)
        self.assertFalse(handler.forward_partner_key_use({}, invoke))
        self.assertFalse(handler.forward_partner_key_use({"internal": "board_staff_tick"}, invoke))
        os.environ.pop("ADMIN_API_FUNCTION_NAME")
        self.assertFalse(handler.forward_partner_key_use({"keyId": "k1"}, invoke))
        self.assertEqual(calls, [])

    def test_report_overwrites_internal_and_folds_the_product(self) -> None:
        calls: list[tuple[str, dict[str, Any]]] = []

        def invoke(name: str, payload: dict[str, Any]) -> None:
            calls.append((name, payload))

        os.environ["ADMIN_API_FUNCTION_NAME"] = "admin-fn"
        self.addCleanup(os.environ.pop, "ADMIN_API_FUNCTION_NAME", None)
        self.assertTrue(
            handler.forward_partner_key_use(
                {
                    "internal": "board_staff_tick",
                    "keyId": "k1",
                    "kind": "write",
                    "product": "findingalpha\nextra",
                    "scopes": "finance, board",
                    "method": "POST",
                    "path": "/v1/partner/orders",
                    "sourceIp": "203.0.113.9",
                    "userAgent": "monitor",
                    "requestId": "req-1",
                    "label": "desk",
                },
                invoke,
            )
        )
        name, payload = calls[0]
        self.assertEqual(name, "admin-fn")
        self.assertEqual(payload["internal"], "public_api_key_notify")
        self.assertEqual(payload["product"], "findingalpha extra")
        self.assertEqual(payload["scopes"], ["finance", "board"])
        self.assertEqual(payload["kind"], "write")
        self.assertEqual(payload["requestContext"]["http"]["sourceIp"], "203.0.113.9")
        self.assertNotIn("board_staff_tick", str(payload))

    def test_handler_swallows_an_invoke_error(self) -> None:
        os.environ["ADMIN_API_FUNCTION_NAME"] = "admin-fn"
        self.addCleanup(os.environ.pop, "ADMIN_API_FUNCTION_NAME", None)

        def explode(name: str, payload: dict[str, Any]) -> None:
            del name, payload
            raise RuntimeError("unreachable")

        with patch.object(handler, "_default_invoke", explode):
            self.assertEqual(handler.lambda_handler({"keyId": "k1"}, None), {})
