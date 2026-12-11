"""A full-scope partner key can create, read, update, and delete calendar rows."""

from __future__ import annotations

import json
import os
from typing import Any
from unittest.mock import patch

import board_async
import board_public_api
from test_board import BoardTestCase


class CalendarPublicTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["PUBLIC_API_WRITES_ENABLED"] = "true"
        self.addCleanup(lambda: os.environ.pop("PUBLIC_API_WRITES_ENABLED", None))
        patcher = patch.object(board_async, "invoke_async", lambda payload, fallback=None: None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def public_call(
        self,
        path: str,
        method: str = "GET",
        *,
        body: dict | None = None,
        query: str = "",
        write: str = "1",
        scopes: str = "siutindei-board-full",
        key_id: str = "k123",
    ) -> tuple[int, Any]:
        ev = self.event(path, method, body=body, query=query)
        ev["requestContext"]["authorizer"] = {
            "lambda": {"keyId": key_id, "label": "test", "scope": "read", "scopes": scopes, "write": write}
        }
        from http_call import http_call

        out = http_call(ev, None)
        return out["statusCode"], json.loads(out["body"])

    def test_full_key_creates_reads_updates_and_deletes(self) -> None:
        status, made = self.public_call(
            "/v1/partner/siutindei/board/calendar",
            "POST",
            body={
                "title": "Visit the Caritas centre",
                "detail": "Ask about the listings.",
                "dueDate": "2026-12-12",
                "minutes": 30,
            },
        )
        self.assertEqual(status, 201, msg=made)
        self.assertEqual(made["item"]["addedBy"], "apikey:k123")
        item_id = made["item"]["itemId"]
        status, one = self.public_call(f"/v1/partner/siutindei/board/calendar/{item_id}")
        self.assertEqual(status, 200, msg=one)
        self.assertEqual(one["item"]["title"], "Visit the Caritas centre")
        status, listed = self.public_call(
            "/v1/partner/siutindei/board/calendar", query="status=open&from=2026-12-01&to=2026-12-31"
        )
        self.assertEqual(status, 200, msg=listed)
        self.assertEqual(listed["items"][0]["itemId"], item_id)
        status, updated = self.public_call(
            f"/v1/partner/siutindei/board/calendar/{item_id}",
            "PUT",
            body={"occurrence": "done"},
        )
        self.assertEqual(status, 200, msg=updated)
        self.assertEqual(updated["item"]["status"], "done")
        status, seeded = self.public_call("/v1/partner/siutindei/board/calendar/seed", "POST", body={})
        self.assertEqual(status, 200, msg=seeded)
        self.assertGreater(seeded["added"], 0)
        status, removed = self.public_call(f"/v1/partner/siutindei/board/calendar/{item_id}", "DELETE")
        self.assertEqual(status, 200, msg=removed)
        self.assertTrue(removed["deleted"])
        redacted = board_public_api.redact_board_response(
            "/v1/partner/siutindei/board/calendar",
            {"statusCode": 200, "body": json.dumps(listed)},
            ["siutindei-board-full"],
        )
        self.assertEqual(json.loads(redacted["body"])["items"][0]["title"], "Visit the Caritas centre")

    def test_ops_delegate_and_read_only_keys_are_refused(self) -> None:
        body = {"title": "Visit the centre", "detail": "Ask.", "dueDate": "2026-12-12"}
        for scopes in ("siutindei-board-ops", "siutindei-board-delegate"):
            status, denied = self.public_call("/v1/partner/siutindei/board/calendar", "POST", body=body, scopes=scopes)
            self.assertEqual(status, 403, msg=denied)
            self.assertEqual(denied["reason"], "scope")
            status, missing = self.public_call("/v1/partner/siutindei/board/calendar", scopes=scopes)
            self.assertEqual(status, 404, msg=missing)
        status, read_only = self.public_call(
            "/v1/partner/siutindei/board/calendar", "POST", body=body, scopes="siutindei-board-full", write="0"
        )
        self.assertEqual(status, 403, msg=read_only)
        self.assertEqual(read_only["reason"], "key_read_only")
        status, allowed = self.public_call(
            "/v1/partner/siutindei/board/calendar", scopes="siutindei-board-full", write="0"
        )
        self.assertEqual(status, 200, msg=allowed)
