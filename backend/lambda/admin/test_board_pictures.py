"""The picture library: a picture goes in only with a recorded yes."""

from __future__ import annotations

import base64
import os
from io import BytesIO
from typing import Any

import board_content
import board_pictures
import board_staff
import board_store
from PIL import Image
from test_board import BoardTestCase

BASE = "/v1/admin/siutindei/board/content/pictures"


def picture_bytes(size: tuple[int, int] = (1600, 1200), *, fmt: str = "JPEG", exif: bool = False) -> bytes:
    """A drawn test picture: a gradient, so a crop of the left differs from a crop of the right."""
    ramp = Image.linear_gradient("L")
    im = Image.merge("RGB", (ramp.rotate(90).resize(size), ramp.resize(size), Image.new("L", size, 120)))
    buf = BytesIO()
    extra: dict[str, Any] = {}
    if exif:
        tags = Image.Exif()
        tags[0x010F] = "Example Camera Co"
        tags[0x0112] = 6
        extra["exif"] = tags
    im.save(buf, format=fmt, **extra)
    return buf.getvalue()


def upload_body(raw: bytes | None = None, **changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "data": base64.b64encode(raw if raw is not None else picture_bytes()).decode("ascii"),
        "place": "Stanley Main Beach",
        "shows": "The beach at low tide, looking east",
        "owner": "Example Sailing Club",
        "consent": {"how": "Email from the club office", "on": "2026-12-01"},
        "noChildren": True,
    }
    body.update(changes)
    return body


class LibraryTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))

    def test_a_picture_is_stored_as_a_plain_jpeg_with_its_record(self) -> None:
        doc = board_pictures.add(self.table, upload_body(picture_bytes(exif=True)), actor="owner-sub")
        self.assertEqual(doc["owner"], "Example Sailing Club")
        self.assertEqual(doc["consent"], {"how": "Email from the club office", "on": "2026-12-01"})
        self.assertIs(doc["noChildren"], True)
        self.assertEqual(doc["createdBy"], "owner-sub")
        stored = board_staff._blob_get(board_pictures.blob_key(doc["pictureId"]))  # noqa: SLF001
        with Image.open(BytesIO(stored)) as im:
            self.assertEqual(im.format, "JPEG")
            self.assertEqual(len(im.getexif()), 0)
            # Orientation 6 means the camera was turned: the stored copy is upright.
            self.assertEqual(im.size, (1200, 1600))
        self.assertEqual((doc["width"], doc["height"]), (1200, 1600))
        self.assertEqual(board_pictures.load(self.table, doc["pictureId"]).size, (1200, 1600))

    def test_the_record_is_required(self) -> None:
        cases: tuple[tuple[dict[str, Any], str], ...] = (
            ({"owner": ""}, "owner"),
            ({"consent": {}}, "consent.how"),
            ({"consent": {"how": "Email", "on": ""}}, "consent.on"),
            ({"consent": {"how": "Email", "on": "last week"}}, "consent.on"),
            ({"consent": {"how": "Email", "on": "2999-01-01"}}, "future"),
            ({"noChildren": False}, "child"),
            ({"noChildren": "yes"}, "child"),
            ({"shows": ""}, "shows"),
        )
        for changes, word in cases:
            with self.subTest(changes=changes):
                with self.assertRaises(board_pictures.PictureError) as caught:
                    board_pictures.add(self.table, upload_body(**changes), actor="owner-sub")
                self.assertIn(word, str(caught.exception))
        self.assertEqual(board_pictures.list_pictures(self.table), [])

    def test_only_a_real_picture_of_a_sane_size_goes_in(self) -> None:
        text = base64.b64encode(b"not a picture at all").decode("ascii")
        cases: tuple[tuple[dict[str, Any], str], ...] = (
            ({"data": ""}, "data"),
            ({"data": "%%%"}, "base64"),
            ({"data": text}, "JPEG, PNG or WebP"),
            ({"data": base64.b64encode(picture_bytes((200, 200))).decode("ascii")}, "at least"),
            ({"data": base64.b64encode(picture_bytes(fmt="GIF")).decode("ascii")}, "JPEG, PNG or WebP"),
        )
        for changes, word in cases:
            with self.subTest(word=word):
                with self.assertRaises(board_pictures.PictureError) as caught:
                    board_pictures.add(self.table, upload_body(**changes), actor="owner-sub")
                self.assertIn(word, str(caught.exception))
        big = base64.b64encode(b"\xff\xd8" + b"0" * board_pictures.MAX_UPLOAD_BYTES).decode("ascii")
        with self.assertRaises(board_pictures.PictureError) as caught:
            board_pictures.add(self.table, upload_body(data=big), actor="owner-sub")
        self.assertIn("4 MB", str(caught.exception))

    def test_too_many_pixels_are_refused_before_the_picture_is_decoded(self) -> None:
        raw = picture_bytes((400, 400))
        limit = board_pictures.MAX_PIXELS
        board_pictures.MAX_PIXELS = 100_000
        self.addCleanup(lambda: setattr(board_pictures, "MAX_PIXELS", limit))
        with self.assertRaises(board_pictures.PictureError) as caught:
            board_pictures.add(self.table, upload_body(raw), actor="owner-sub")
        self.assertIn("megapixels", str(caught.exception))

    def test_a_wide_picture_is_scaled_down_and_a_png_loses_its_transparency(self) -> None:
        wide = board_pictures.add(self.table, upload_body(picture_bytes((4000, 1000))), actor="owner-sub")
        self.assertEqual((wide["width"], wide["height"]), (board_pictures.MAX_SIDE, board_pictures.MAX_SIDE // 4))
        clear = Image.new("RGBA", (700, 700), (0, 0, 0, 0))
        buf = BytesIO()
        clear.save(buf, format="PNG")
        doc = board_pictures.add(self.table, upload_body(buf.getvalue()), actor="owner-sub")
        self.assertEqual(board_pictures.load(self.table, doc["pictureId"]).getpixel((10, 10)), (255, 255, 255))

    def test_the_same_file_twice_is_one_picture(self) -> None:
        raw = picture_bytes()
        first = board_pictures.add(self.table, upload_body(raw), actor="owner-sub")
        again = board_pictures.add(self.table, upload_body(raw, owner="Someone else"), actor="owner-sub")
        self.assertEqual(again["pictureId"], first["pictureId"])
        self.assertEqual(again["owner"], "Example Sailing Club")
        self.assertEqual(len(board_pictures.list_pictures(self.table)), 1)

    def test_a_picture_in_use_cannot_be_removed(self) -> None:
        doc = board_pictures.add(self.table, upload_body(), actor="owner-sub")
        row = board_content.upsert_item(
            self.table,
            {
                "channel": "instagram",
                "copyEn": "The beach at low tide",
                "template": "photo",
                "fields": {"title": "Low tide", "picture": doc["pictureId"]},
            },
        )
        board_content.render_item(self.table, row)
        with self.assertRaises(board_pictures.PictureError) as caught:
            board_pictures.remove(self.table, doc["pictureId"])
        self.assertIn(row["contentId"], str(caught.exception))
        stored = board_store.get_content(self.table, row["contentId"])
        assert stored is not None
        stored["status"] = "vetoed"
        board_store.put_content(self.table, stored)
        board_pictures.remove(self.table, doc["pictureId"])
        self.assertEqual(board_pictures.list_pictures(self.table), [])
        self.assertEqual(board_staff._blob_get(board_pictures.blob_key(doc["pictureId"])), b"")  # noqa: SLF001
        with self.assertRaises(board_pictures.PictureError):
            board_pictures.load(self.table, doc["pictureId"])


class RouteTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))

    def test_upload_list_read_and_remove(self) -> None:
        status, body = self.call(BASE, "POST", upload_body())
        self.assertEqual(status, 201)
        item = body["item"]
        self.assertEqual(item["place"], "Stanley Main Beach")
        self.assertEqual(item["createdBy"], "admin-sub")
        for hidden in ("data", "url", "dataUrl", "key", "sourceSha256"):
            self.assertNotIn(hidden, item)
        status, body = self.call(BASE)
        self.assertEqual(status, 200)
        self.assertEqual([row["pictureId"] for row in body["items"]], [item["pictureId"]])
        status, body = self.call(f"{BASE}/{item['pictureId']}")
        self.assertEqual((status, body["item"]["shows"]), (200, "The beach at low tide, looking east"))
        status, _ = self.call(f"{BASE}/{item['pictureId']}", "DELETE")
        self.assertEqual(status, 200)
        status, _ = self.call(f"{BASE}/{item['pictureId']}")
        self.assertEqual(status, 404)
        status, _ = self.call(f"{BASE}/{item['pictureId']}", "DELETE")
        self.assertEqual(status, 404)

    def test_a_refused_upload_says_why(self) -> None:
        status, body = self.call(BASE, "POST", upload_body(noChildren=False))
        self.assertEqual(status, 400)
        self.assertIn("child", body["message"])
        status, _ = self.call(BASE, "PUT", upload_body())
        self.assertEqual(status, 405)

    def test_the_calendar_routes_still_answer(self) -> None:
        status, body = self.call("/v1/admin/siutindei/board/content")
        self.assertEqual(status, 200)
        self.assertEqual(body["items"], [])
        status, _ = self.call("/v1/admin/siutindei/board/content/nope")
        self.assertEqual(status, 404)
