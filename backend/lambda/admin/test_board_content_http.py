"""The creative route returns a picture the admin page is allowed to paint."""

from __future__ import annotations

import base64
import io
import os
from unittest.mock import patch

import board_content
import board_content_http
import board_store
from test_board import BoardTestCase

_PNG = b"\x89PNG\r\n\x1a\nstored"


def _row_with_key(case: BoardTestCase, key: str) -> str:
    doc = board_content.upsert_item(
        case.table,
        {"channel": "facebook", "copyEn": "Hello", "template": "quote", "fields": {"title": "Hello"}},
    )
    doc["creativeKeys"] = [key]
    doc["status"] = "creative"
    board_store.put_content(case.table, doc)
    return str(doc["contentId"])


class CreativeRouteTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"

    def test_creative_get_inlines_the_png(self) -> None:
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        doc = board_content.upsert_item(
            self.table,
            {"channel": "instagram", "copyEn": "Hello", "template": "quote", "fields": {"title": "Hello"}},
        )
        rendered = board_content.render_item(self.table, doc)
        status, body = self.call(f"/v1/admin/siutindei/board/content/{rendered['contentId']}/creative/0")
        self.assertEqual(status, 200)
        data_url = str(body["dataUrl"])
        self.assertTrue(data_url.startswith("data:image/png;base64,"))
        self.assertEqual(body["url"], data_url)
        raw = base64.b64decode(data_url.split(",", 1)[1])
        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertLess(len(raw), board_content_http.INLINE_CREATIVE_MAX_BYTES)
        self.assertNotIn("error", body)
        missing, _ = self.call(f"/v1/admin/siutindei/board/content/{rendered['contentId']}/creative/9")
        self.assertEqual(missing, 404)

    def test_s3_bytes_are_inlined_for_the_console_already_live(self) -> None:
        os.environ["ASSETS_BUCKET_NAME"] = "assets-test"
        content_id = _row_with_key(self, "board/siuTinDei/content/stored/0.png")
        with patch("runtime._s3.get_object", return_value={"Body": io.BytesIO(_PNG)}):
            status, body = self.call(f"/v1/admin/siutindei/board/content/{content_id}/creative/0")
        self.assertEqual(status, 200)
        self.assertEqual(base64.b64decode(str(body["dataUrl"]).split(",", 1)[1]), _PNG)
        self.assertEqual(body["url"], body["dataUrl"])
        self.assertNotIn("error", body)

    def test_a_store_failure_is_reported(self) -> None:
        os.environ["ASSETS_BUCKET_NAME"] = "assets-test"
        content_id = _row_with_key(self, "board/siuTinDei/content/missing/0.png")
        with patch("runtime._s3.get_object", side_effect=RuntimeError("denied")):
            status, body = self.call(f"/v1/admin/siutindei/board/content/{content_id}/creative/0")
        self.assertEqual(status, 200)
        self.assertEqual(body["error"], board_content_http.CREATIVE_UNREADABLE)
        self.assertNotIn("url", body)
        self.assertNotIn("dataUrl", body)

    def test_an_oversized_png_stays_a_link(self) -> None:
        os.environ["ASSETS_BUCKET_NAME"] = "assets-test"
        content_id = _row_with_key(self, "board/siuTinDei/content/big/0.png")
        blob = b"x" * (board_content_http.INLINE_CREATIVE_MAX_BYTES + 1)
        with (
            patch("runtime._s3.get_object", return_value={"Body": io.BytesIO(blob)}),
            patch("board_content.presigned_url", return_value="https://assets.example/big.png"),
        ):
            status, body = self.call(f"/v1/admin/siutindei/board/content/{content_id}/creative/0")
        self.assertEqual(status, 200)
        self.assertEqual(body["url"], "https://assets.example/big.png")
        self.assertNotIn("dataUrl", body)
        self.assertNotIn("error", body)
