"""Bytes for a LinkedIn draft picture, and a save that does not drop other fields.

The gallery decides which slot a file fills. This module stores the bytes and
writes the post row only when ``updatedAt`` is still the value that was read.
"""

from __future__ import annotations

import os
import re
from typing import Any

_MEDIA_ID = re.compile(r"^med_[0-9a-f]{12}$")
_ATTEMPTS = 5
IMAGE_MEMORY: dict[str, tuple[str, bytes]] = {}
EXTRA_MEMORY: dict[tuple[str, str], tuple[str, bytes]] = {}


def clear_memory_for_tests() -> None:
    IMAGE_MEMORY.clear()
    EXTRA_MEMORY.clear()


def _image_key(post_id: str) -> str:
    return f"linkedin/posts/{post_id}/image"


def _extra_key(post_id: str, media_id: str) -> str:
    return f"linkedin/posts/{post_id}/media/{media_id}"


def _bucket() -> str:
    return (os.environ.get("ASSETS_BUCKET_NAME") or "").strip()


def _put_bytes(key: str, content_type: str, data: bytes) -> None:
    import boto3

    boto3.client("s3").put_object(Bucket=_bucket(), Key=key, Body=data, ContentType=content_type)


def _delete_bytes(key: str) -> None:
    import boto3

    boto3.client("s3").delete_object(Bucket=_bucket(), Key=key)


def _read_bytes(key: str) -> tuple[str, bytes] | None:
    import boto3

    try:
        response = boto3.client("s3").get_object(Bucket=_bucket(), Key=key)
    except Exception as exc:  # noqa: BLE001 — NoSuchKey is a missing file, anything else propagates
        response_payload = getattr(exc, "response", None)
        code = ""
        if isinstance(response_payload, dict):
            code = str(response_payload.get("Error", {}).get("Code") or "")
        if code in {"NoSuchKey", "404", "NotFound"}:
            return None
        raise
    body = response["Body"].read()
    return str(response.get("ContentType") or "image/png"), body


def _slot_taken(image: dict[str, Any]) -> bool:
    if str(image.get("contentType") or ""):
        return True
    return str(image.get("status") or "") == "pending"


def _commit(table: Any, doc: dict[str, Any], expected: str) -> dict[str, Any]:
    import linkedin_store

    return linkedin_store.put_post(table, doc, expected_revision=expected)


def save_post_image(
    table: Any, post_id: str, content_type: str, data: bytes, *, empty_slot: bool = False
) -> dict[str, Any]:
    import linkedin_media
    import linkedin_store
    from linkedin_store import LinkedInError, PostConflict

    linkedin_media.check_post_media(content_type, data)
    for _attempt in range(_ATTEMPTS):
        doc = linkedin_store.get_post(table, post_id, consistent=True)
        if not doc:
            raise LinkedInError("post not found")
        if str(doc.get("status") or "") in ("published", "archived"):
            raise LinkedInError("That post can no longer be edited.")
        image = _g if isinstance(_g := doc.get("image"), dict) else {}
        if empty_slot and _slot_taken(image):
            raise PostConflict
        expected = str(doc.get("revision") or "")
        if _bucket():
            _put_bytes(_image_key(post_id), content_type, data)
        else:
            IMAGE_MEMORY[post_id] = (content_type, data)
        doc["image"] = {
            **image,
            "contentType": content_type,
            "bytes": len(data),
            "status": "ready",
            "error": "",
            "mediaUrn": "",
            "mediaOwner": "",
        }
        try:
            return _commit(table, doc, expected)
        except PostConflict:
            if empty_slot:
                raise
            continue
    raise LinkedInError("That picture was changed while it was being saved. Try again.")


def delete_post_image(table: Any, post_id: str) -> dict[str, Any]:
    import linkedin_store
    from linkedin_store import LinkedInError, PostConflict

    for _attempt in range(_ATTEMPTS):
        doc = linkedin_store.get_post(table, post_id, consistent=True)
        if not doc:
            raise LinkedInError("post not found")
        if str(doc.get("status") or "") in ("published", "archived"):
            raise LinkedInError("That post can no longer be edited.")
        expected = str(doc.get("revision") or "")
        if _bucket():
            _delete_bytes(_image_key(post_id))
        IMAGE_MEMORY.pop(post_id, None)
        doc["image"] = None
        try:
            return _commit(table, doc, expected)
        except PostConflict:
            continue
    raise LinkedInError("That picture was changed while it was being saved. Try again.")


def load_post_image(post_id: str) -> tuple[str, bytes] | None:
    if not _bucket():
        return IMAGE_MEMORY.get(post_id)
    return _read_bytes(_image_key(post_id))


def load_post_media(post_id: str, media_id: str) -> tuple[str, bytes] | None:
    if not _MEDIA_ID.fullmatch(media_id):
        return None
    if not _bucket():
        return EXTRA_MEMORY.get((post_id, media_id))
    return _read_bytes(_extra_key(post_id, media_id))


def store_extra(post_id: str, media_id: str, content_type: str, data: bytes) -> None:
    if _bucket():
        _put_bytes(_extra_key(post_id, media_id), content_type, data)
        return
    EXTRA_MEMORY[(post_id, media_id)] = (content_type, data)


def drop_extra(post_id: str, media_id: str) -> None:
    if _bucket():
        _delete_bytes(_extra_key(post_id, media_id))
    EXTRA_MEMORY.pop((post_id, media_id), None)
