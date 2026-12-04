"""The creative route returns a picture the admin page is allowed to paint."""

from __future__ import annotations

import base64
import os

import board_content
import board_content_http
from test_board import BoardTestCase


class CreativeRouteTests(BoardTestCase):
    def test_creative_get_inlines_the_png(self) -> None:
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        doc = board_content.upsert_item(
            self.table,
            {"channel": "instagram", "copyEn": "Hello", "template": "quote", "fields": {"title": "Hello"}},
        )
        rendered = board_content.render_item(self.table, doc)
        status, body = self.call(f"/v1/admin/siutindei/board/content/{rendered['contentId']}/creative/0")
        self.assertEqual(status, 200)
        self.assertTrue(str(body["url"]).startswith("https://"))
        data_url = str(body["dataUrl"])
        self.assertTrue(data_url.startswith("data:image/png;base64,"))
        raw = base64.b64decode(data_url.split(",", 1)[1])
        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertLess(len(raw), board_content_http.INLINE_CREATIVE_MAX_BYTES)
        missing, _ = self.call(f"/v1/admin/siutindei/board/content/{rendered['contentId']}/creative/9")
        self.assertEqual(missing, 404)
