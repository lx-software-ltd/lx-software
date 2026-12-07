"""Several pictures, or one video, on a LinkedIn draft.

The drawn picture stays the first slot. Further files are ``media`` on the
post. LinkedIn publishes 2 to 20 pictures as one multi-image post. A video
is posted on its own.
"""

from __future__ import annotations

import re
from typing import Any

import linkedin_api
import linkedin_bytes
import linkedin_media
import linkedin_store
import linkedin_video
from linkedin_api import LinkedInApiError
from linkedin_store import LinkedInError, PostConflict

_MEDIA_ID = re.compile(r"^med_[0-9a-f]{12}$")
_LOCKED = ("published", "archived")
_ATTEMPTS = 5
_SAVE_RACE = "That picture was changed while it was being saved. Try again."


def clear_memory_for_tests() -> None:
    linkedin_bytes.clear_memory_for_tests()


def load_post_media(post_id: str, media_id: str) -> tuple[str, bytes] | None:
    return linkedin_bytes.load_post_media(post_id, media_id)


def _extras(doc: dict[str, Any]) -> list[dict[str, Any]]:
    rows = doc.get("media")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def _primary_kind(image: dict[str, Any]) -> str:
    """``video``, ``image``, ``drawing`` (a picture with no bytes yet), or empty."""
    content = str(image.get("contentType") or "")
    if content == "video/mp4":
        return "video"
    if content:
        return "image"
    if str(image.get("status") or "") == "pending":
        return "drawing"
    return ""


def _picture_count(kind: str, extras: list[dict[str, Any]]) -> int:
    count = 1 if kind in ("image", "drawing") else 0
    for row in extras:
        if str(row.get("contentType") or "") not in ("", "video/mp4"):
            count += 1
    return count


def _video_count(kind: str, extras: list[dict[str, Any]]) -> int:
    count = 1 if kind == "video" else 0
    return count + sum(1 for row in extras if str(row.get("contentType") or "") == "video/mp4")


def _locked(doc: dict[str, Any]) -> None:
    if str(doc.get("status") or "") in _LOCKED:
        raise LinkedInError("That post can no longer be edited.")


def _read(table: Any, post_id: str) -> tuple[dict[str, Any], str]:
    doc = linkedin_store.get_post(table, post_id, consistent=True)
    if not doc:
        raise LinkedInError("post not found")
    _locked(doc)
    return doc, str(doc.get("revision") or "")


def _append(table: Any, doc: dict[str, Any], content_type: str, data: bytes, expected: str) -> dict[str, Any]:
    post_id = str(doc["postId"])
    media_id = linkedin_store._new_id("med_")
    linkedin_bytes.store_extra(post_id, media_id, content_type, data)
    doc["media"] = [
        *_extras(doc),
        {"mediaId": media_id, "contentType": content_type, "bytes": len(data), "status": "ready", "caption": ""},
    ]
    try:
        return linkedin_store.put_post(table, doc, expected_revision=expected)
    except PostConflict:
        linkedin_bytes.drop_extra(post_id, media_id)
        raise


def attach_post_media(table: Any, post_id: str, content_type: str, data: bytes) -> dict[str, Any]:
    """Add a picture, or set the only video. The first picture fills an empty drawn slot."""
    linkedin_media.check_post_media(content_type, data)
    incoming_video = content_type == "video/mp4"
    for _attempt in range(_ATTEMPTS):
        doc, expected = _read(table, post_id)
        image = _g if isinstance(_g := doc.get("image"), dict) else {}
        kind = _primary_kind(image)
        extras = _extras(doc)
        pictures = _picture_count(kind, extras)
        videos = _video_count(kind, extras)
        if incoming_video and (pictures or videos):
            raise LinkedInError(linkedin_media.MIXED_MEDIA_ERROR)
        if not incoming_video and videos:
            raise LinkedInError(linkedin_media.MIXED_MEDIA_ERROR)
        if not incoming_video and pictures >= linkedin_media.POST_MEDIA_MAX:
            raise LinkedInError(linkedin_media.TOO_MANY_PICTURES_ERROR)
        try:
            # An empty first slot is filled only when nothing else is there yet.
            # After that slot is removed, the next file follows the pictures that remain.
            if incoming_video or (kind == "" and not extras):
                return linkedin_store.save_post_image(table, post_id, content_type, data, empty_slot=True)
            return _append(table, doc, content_type, data, expected)
        except PostConflict:
            continue
    raise LinkedInError(_SAVE_RACE)


def delete_post_media(table: Any, post_id: str, media_id: str) -> dict[str, Any]:
    if not _MEDIA_ID.fullmatch(media_id):
        raise LinkedInError("That picture is not on this post.")
    for _attempt in range(_ATTEMPTS):
        doc, expected = _read(table, post_id)
        kept = [row for row in _extras(doc) if str(row.get("mediaId") or "") != media_id]
        if len(kept) == len(_extras(doc)):
            raise LinkedInError("That picture is not on this post.")
        doc["media"] = kept
        try:
            saved = linkedin_store.put_post(table, doc, expected_revision=expected)
        except PostConflict:
            continue
        linkedin_bytes.drop_extra(post_id, media_id)
        return saved
    raise LinkedInError(_SAVE_RACE)


def mark_image(table: Any, post_id: str, *, clear_held: bool = False, **fields: Any) -> None:
    """Update the drawn-picture row without putting an older media list back."""
    for _attempt in range(_ATTEMPTS):
        doc = linkedin_store.get_post(table, post_id, consistent=True)
        if not doc:
            return
        expected = str(doc.get("revision") or "")
        image = dict(doc.get("image") or {}) if isinstance(doc.get("image"), dict) else {}
        image.update(fields)
        image.setdefault("status", "none")
        if clear_held:
            image.pop("held", None)
        doc["image"] = image
        try:
            linkedin_store.put_post(table, doc, expected_revision=expected)
            return
        except PostConflict:
            continue


def _publishable_items(doc: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    image = doc.get("image") if isinstance(doc.get("image"), dict) else None
    chosen = linkedin_store.publishable_image(image)
    if chosen:
        items.append({"source": "primary", "meta": chosen})
    for row in _extras(doc):
        media_id = str(row.get("mediaId") or "")
        content = str(row.get("contentType") or "")
        if media_id and content and str(row.get("status") or "ready") in ("", "ready"):
            items.append({"source": media_id, "meta": row})
    return items


def _primary_skipped(doc: dict[str, Any]) -> bool:
    """The drawn picture is pending or failed and nothing earlier can go out in its place."""
    image = doc.get("image") if isinstance(doc.get("image"), dict) else None
    if not image or linkedin_store.publishable_image(image):
        return False
    return str(image.get("status") or "") in ("pending", "failed")


def _load_item(post_id: str, item: dict[str, Any]) -> tuple[str, bytes] | None:
    if item["source"] == "primary":
        return linkedin_bytes.load_post_image(post_id)
    return linkedin_bytes.load_post_media(post_id, str(item["source"]))


def _cached_urn(meta: dict[str, Any], author: str) -> str:
    urn = str(meta.get("mediaUrn") or "")
    if urn and str(meta.get("mediaOwner") or "") == author:
        return urn
    return ""


def _remember_picture(table: Any, post_id: str, source: str, urn: str, author: str) -> None:
    """Keep a LinkedIn image id so a retry does not upload the same bytes again."""
    for _attempt in range(_ATTEMPTS):
        doc = linkedin_store.get_post(table, post_id, consistent=True)
        if not doc:
            return
        expected = str(doc.get("revision") or "")
        if source == "primary":
            image = dict(doc.get("image") or {}) if isinstance(doc.get("image"), dict) else {}
            chosen = linkedin_store.publishable_image(image) or image
            chosen["mediaUrn"] = urn
            chosen["mediaOwner"] = author
            doc["image"] = image
        else:
            media: list[dict[str, Any]] = []
            for row in _extras(doc):
                if str(row.get("mediaId") or "") == source:
                    row = {**row, "mediaUrn": urn, "mediaOwner": author}
                media.append(row)
            doc["media"] = media
        try:
            linkedin_store.put_post(table, doc, expected_revision=expected)
            return
        except PostConflict:
            continue


def multi_image_content(images: list[tuple[str, str]]) -> dict[str, Any] | None:
    """LinkedIn multi-image body. JPEG, PNG, and GIF are all accepted. One picture stays on ``content.media``."""
    if len(images) < 2:
        return None
    rows: list[dict[str, Any]] = []
    for urn, alt_text in images:
        row: dict[str, Any] = {"id": urn}
        alt = str(alt_text or "").strip()
        if alt:
            row["altText"] = alt[:300]
        rows.append(row)
    return {"multiImage": {"images": rows}}


def attachments_for_publish(
    table: Any, doc: dict[str, Any], token: str, author: str
) -> tuple[str, str, bool, list[tuple[str, str]]]:
    """URN and alt for one file, plus the list when several pictures go out together."""
    items = _publishable_items(doc)
    if len(items) <= 1 and all(item["source"] == "primary" for item in items):
        urn, alt, skipped = linkedin_video.attachment_for_publish(table, doc, token, author)
        return urn, alt, skipped, []
    if any(str(item["meta"].get("contentType") or "") == "video/mp4" for item in items):
        raise LinkedInApiError(linkedin_media.MIXED_MEDIA_ERROR)
    skipped = _primary_skipped(doc)
    post_id = str(doc["postId"])
    uploaded: list[tuple[str, str]] = []
    for item in items:
        urn = _cached_urn(item["meta"], author)
        if not urn:
            loaded = _load_item(post_id, item)
            if not loaded:
                raise LinkedInApiError("An attached image could not be loaded.")
            urn = linkedin_api.upload_image(token, author, loaded[1])
            _remember_picture(table, post_id, str(item["source"]), urn, author)
        uploaded.append((urn, linkedin_store.caption_alt(str(item["meta"].get("caption") or ""))))
    if len(uploaded) == 1:
        return uploaded[0][0], uploaded[0][1], skipped, []
    return "", "", skipped, uploaded


def handle_image(event: dict[str, Any], method: str, parts: list[str], user_sub: str | None) -> dict[str, Any]:
    from linkedin_image_route import handle_image as _handle

    return _handle(event, method, parts, user_sub)
