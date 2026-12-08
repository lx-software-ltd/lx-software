"""The picture library: photographs the board may put on a card.

A picture goes in with a record of whose it is and how they agreed, and with
a statement that no child can be recognised in it. Without that record it is
refused, so "in the library" means "someone recorded a yes". The stored copy
is re-encoded: no camera data, no location, upright, at most ``MAX_SIDE``
wide. An id always points at the same bytes, which is what lets an approval
fingerprint a post by the picture ids it uses.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from datetime import date, timedelta
from io import BytesIO
from typing import Any

import board_hk
import board_staff
import board_store
from contract_constants import BOARD_KEY
from PIL import Image, ImageOps, UnidentifiedImageError

# A Lambda request is capped at 6 MB and the picture travels as base64.
MAX_UPLOAD_BYTES = 4_000_000
MAX_PIXELS = 24_000_000
# Three 1080 slides side by side, so a panorama can be cut across a carousel.
MAX_SIDE = 3240
MIN_SIDE = 320
LIBRARY_MAX = 400
ID_LENGTH = 10
FORMATS = ("JPEG", "PNG", "WEBP")
# Rows that could still be posted. A picture they use stays in the library.
_LIVE_STATUSES = ("drafted", "creative", "scheduled")
_PUBLIC = (
    "pictureId",
    "place",
    "shows",
    "owner",
    "consent",
    "noChildren",
    "width",
    "height",
    "bytes",
    "createdAt",
    "createdBy",
)


class PictureError(ValueError):
    """An upload that may not go in, or a picture that is not there."""


def picture_key(picture_id: str) -> dict[str, str]:
    return {"pk": board_store.board_pk(f"picture#{picture_id}"), "sk": "META"}


def blob_key(picture_id: str) -> str:
    return f"board/{BOARD_KEY}/pictures/{picture_id}.jpg"


def public_row(doc: dict[str, Any]) -> dict[str, Any]:
    """The record without the bytes, the storage key or the upload's fingerprint."""
    return {key: doc.get(key) for key in _PUBLIC}


def _text(body: dict[str, Any], key: str, cap: int) -> str:
    return " ".join(str(body.get(key) or "").split())[:cap]


def _record(body: dict[str, Any]) -> dict[str, Any]:
    owner = _text(body, "owner", 120)
    if not owner:
        raise PictureError("owner is required: whose picture it is, an organisation or Siu Tin Dei")
    shows = _text(body, "shows", 200)
    if not shows:
        raise PictureError("shows is required: one line on what the picture shows")
    given = body.get("consent")
    consent: dict[str, Any] = given if isinstance(given, dict) else {}
    how = _text(consent, "how", 300)
    if not how:
        raise PictureError("consent.how is required: how the owner said the picture may be used")
    try:
        day = date.fromisoformat(str(consent.get("on") or "").strip())
    except ValueError as exc:
        raise PictureError("consent.on is required: the date of the yes, as YYYY-MM-DD") from exc
    if day > board_hk.now_hkt().date() + timedelta(days=1):
        raise PictureError("consent.on is in the future")
    if body.get("noChildren") is not True:
        raise PictureError("noChildren must be true: no child can be recognised in a picture the board uses")
    return {
        "place": _text(body, "place", 120),
        "shows": shows,
        "owner": owner,
        "consent": {"how": how, "on": day.isoformat()},
        "noChildren": True,
    }


def _raw(body: dict[str, Any]) -> bytes:
    data = str(body.get("data") or "").strip()
    if data.startswith("data:"):
        data = data.partition(",")[2]
    if not data:
        raise PictureError("data is required: the picture as base64")
    # Checked on the text, so an oversized upload is never decoded.
    if len(data) * 3 // 4 > MAX_UPLOAD_BYTES:
        raise PictureError("the picture is over 4 MB; make it smaller and upload it again")
    try:
        return base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise PictureError("data is not valid base64") from exc


def _jpeg(raw: bytes) -> tuple[bytes, tuple[int, int]]:
    """Upright RGB JPEG with no metadata, scaled to fit ``MAX_SIDE``."""
    try:
        with Image.open(BytesIO(raw)) as im:
            if im.format not in FORMATS:
                raise PictureError("the picture must be a JPEG, PNG or WebP")
            if im.width * im.height > MAX_PIXELS:
                raise PictureError(f"the picture is over {MAX_PIXELS // 1_000_000} megapixels; make it smaller")
            upright = ImageOps.exif_transpose(im)
            if upright.mode in ("RGBA", "LA", "P"):
                layer = upright.convert("RGBA")
                flat = Image.new("RGB", layer.size, (255, 255, 255))
                flat.paste(layer, mask=layer.getchannel("A"))
            else:
                flat = upright.convert("RGB")
    except PictureError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise PictureError("the picture must be a JPEG, PNG or WebP") from exc
    if min(flat.size) < MIN_SIDE:
        raise PictureError(f"the picture is too small: each side must be at least {MIN_SIDE} pixels")
    if max(flat.size) > MAX_SIDE:
        flat.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    out = BytesIO()
    flat.save(out, format="JPEG", quality=90, optimize=True)
    return out.getvalue(), flat.size


def list_pictures(table: Any, *, limit: int = LIBRARY_MAX) -> list[dict[str, Any]]:
    """Newest first."""
    rows = board_store._query_all(  # noqa: SLF001
        table,
        IndexName="gsi1",
        KeyConditionExpression="gsi1pk = :pk",
        ExpressionAttributeValues={":pk": board_store.board_pk("pictures")},
        ScanIndexForward=False,
        Limit=limit,
    )
    return [board_store._strip_keys(row) for row in rows[:limit]]  # noqa: SLF001


def library(table: Any) -> dict[str, dict[str, Any]]:
    """Every picture's record by id, for the checks that run before a card is drawn."""
    return {str(row.get("pictureId") or ""): row for row in list_pictures(table)}


def get(table: Any, picture_id: str) -> dict[str, Any] | None:
    if not picture_id:
        return None
    res = table.get_item(Key=picture_key(picture_id))
    item = res.get("Item") if isinstance(res, dict) else None
    if not item:
        return None
    doc = board_store._from_ddb_nested(board_store._strip_keys(item))  # noqa: SLF001
    return doc if isinstance(doc, dict) else None


def add(table: Any, body: dict[str, Any], *, actor: str) -> dict[str, Any]:
    """Store one picture with its record. The same file uploaded again is the same picture."""
    record = _record(body)
    raw = _raw(body)
    source = hashlib.sha256(raw).hexdigest()
    rows = list_pictures(table)
    for row in rows:
        if row.get("sourceSha256") == source:
            return row
    if len(rows) >= LIBRARY_MAX:
        raise PictureError(f"the library holds {LIBRARY_MAX} pictures; remove some before adding more")
    jpeg, (width, height) = _jpeg(raw)
    # Short, because the weekly brief lists ids and the seat types them back.
    picture_id = next(pid for pid in (board_store.new_id()[:ID_LENGTH] for _ in range(8)) if not get(table, pid))
    now = board_store.now_iso()
    doc = {
        "pictureId": picture_id,
        **record,
        "width": width,
        "height": height,
        "bytes": len(jpeg),
        "sourceSha256": source,
        "createdAt": now,
        "createdBy": str(actor or "")[:120],
    }
    # The file first: a row never names a picture that is not there.
    board_staff._blob_put(blob_key(picture_id), jpeg)  # noqa: SLF001
    table.put_item(
        Item={
            **picture_key(picture_id),
            "gsi1pk": board_store.board_pk("pictures"),
            "gsi1sk": f"{now}#{picture_id}",
            **board_store._to_ddb_nested(doc),  # noqa: SLF001
        }
    )
    return doc


def users(table: Any, picture_id: str) -> list[str]:
    """Calendar items that could still be posted and that show this picture."""
    import board_content_render

    return [
        str(row.get("contentId") or "")
        for status in _LIVE_STATUSES
        for row in board_store.list_content(table, status, limit=400)
        if picture_id in board_content_render.picture_ids(row)
    ]


def remove(table: Any, picture_id: str) -> None:
    """Take a picture out. Refused while an item that could still be posted shows it."""
    if not get(table, picture_id):
        raise KeyError(picture_id)
    in_use = users(table, picture_id)
    if in_use:
        raise PictureError(f"veto the items that show this picture first: {', '.join(in_use[:8])}")
    table.delete_item(Key=picture_key(picture_id))
    board_staff._blob_delete(blob_key(picture_id))  # noqa: SLF001


def load(table: Any, picture_id: str) -> Image.Image:
    """The stored picture, ready to draw. Raises when it is not in the library."""
    if not get(table, picture_id):
        raise PictureError(f"picture {picture_id[:40]} is not in the library")
    raw = board_staff._blob_get(blob_key(picture_id))  # noqa: SLF001
    if not raw:
        raise PictureError(f"picture {picture_id[:40]} could not be read")
    with Image.open(BytesIO(raw)) as im:
        return im.convert("RGB")
