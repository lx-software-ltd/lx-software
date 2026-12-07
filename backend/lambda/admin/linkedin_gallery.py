"""Several pictures, or one video, on a LinkedIn draft.

The drawn picture stays the first slot. Further files are ``media`` on the
post. LinkedIn publishes 2 to 20 pictures as one multi-image post. A video
is posted on its own.
"""

from __future__ import annotations

import base64
import json
import os
import re
from typing import Any
from urllib.parse import parse_qs

import linkedin_api
import linkedin_image
import linkedin_media
import linkedin_store
import linkedin_video
from http_common import _audit, _json_response, _parse_json_body
from linkedin_api import LinkedInApiError
from linkedin_store import LinkedInError

_MEDIA_ID = re.compile(r"^med_[0-9a-f]{12}$")
_EXTRA_MEMORY: dict[tuple[str, str], tuple[str, bytes]] = {}
_LOCKED = ("published", "archived")


def clear_memory_for_tests() -> None:
    _EXTRA_MEMORY.clear()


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


def save_post_image(table: Any, post_id: str, content_type: str, data: bytes) -> dict[str, Any]:
    doc = linkedin_store.get_post(table, post_id, consistent=True)
    if not doc:
        raise LinkedInError("post not found")
    if str(doc.get("status") or "") in _LOCKED:
        raise LinkedInError("That post can no longer be edited.")
    linkedin_media.check_post_media(content_type, data)
    if _bucket():
        _put_bytes(_image_key(post_id), content_type, data)
    else:
        linkedin_store._IMAGE_MEMORY[post_id] = (content_type, data)
    previous = _g if isinstance(_g := doc.get("image"), dict) else {}
    doc["image"] = {
        **previous,
        "contentType": content_type,
        "bytes": len(data),
        "status": "ready",
        "error": "",
        "mediaUrn": "",
    }
    return linkedin_store.put_post(table, doc)


def delete_post_image(table: Any, post_id: str) -> dict[str, Any]:
    doc = linkedin_store.get_post(table, post_id)
    if not doc:
        raise LinkedInError("post not found")
    if str(doc.get("status") or "") in _LOCKED:
        raise LinkedInError("That post can no longer be edited.")
    if _bucket():
        _delete_bytes(_image_key(post_id))
    linkedin_store._IMAGE_MEMORY.pop(post_id, None)
    doc["image"] = None
    return linkedin_store.put_post(table, doc)


def load_post_image(post_id: str) -> tuple[str, bytes] | None:
    if not _bucket():
        return linkedin_store._IMAGE_MEMORY.get(post_id)
    return _read_bytes(_image_key(post_id))


def load_post_media(post_id: str, media_id: str) -> tuple[str, bytes] | None:
    if not _MEDIA_ID.fullmatch(media_id):
        return None
    if not _bucket():
        return _EXTRA_MEMORY.get((post_id, media_id))
    return _read_bytes(_extra_key(post_id, media_id))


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


def _append(table: Any, doc: dict[str, Any], content_type: str, data: bytes) -> dict[str, Any]:
    post_id = str(doc["postId"])
    media_id = linkedin_store._new_id("med_")
    if _bucket():
        _put_bytes(_extra_key(post_id, media_id), content_type, data)
    else:
        _EXTRA_MEMORY[(post_id, media_id)] = (content_type, data)
    doc["media"] = [
        *_extras(doc),
        {"mediaId": media_id, "contentType": content_type, "bytes": len(data), "status": "ready", "caption": ""},
    ]
    return linkedin_store.put_post(table, doc)


def attach_post_media(table: Any, post_id: str, content_type: str, data: bytes) -> dict[str, Any]:
    """Add a picture, or set the only video. The first picture fills the drawn slot."""
    doc = linkedin_store.get_post(table, post_id, consistent=True)
    if not doc:
        raise LinkedInError("post not found")
    if str(doc.get("status") or "") in _LOCKED:
        raise LinkedInError("That post can no longer be edited.")
    linkedin_media.check_post_media(content_type, data)
    image = _g if isinstance(_g := doc.get("image"), dict) else {}
    kind = _primary_kind(image)
    extras = _extras(doc)
    incoming_video = content_type == "video/mp4"
    pictures = _picture_count(kind, extras)
    videos = _video_count(kind, extras)
    if incoming_video and (pictures or videos):
        raise LinkedInError(linkedin_media.MIXED_MEDIA_ERROR)
    if not incoming_video and videos:
        raise LinkedInError(linkedin_media.MIXED_MEDIA_ERROR)
    if not incoming_video and pictures >= linkedin_media.POST_MEDIA_MAX:
        raise LinkedInError(linkedin_media.TOO_MANY_PICTURES_ERROR)
    if incoming_video or kind == "":
        return linkedin_store.save_post_image(table, post_id, content_type, data)
    return _append(table, doc, content_type, data)


def delete_post_media(table: Any, post_id: str, media_id: str) -> dict[str, Any]:
    if not _MEDIA_ID.fullmatch(media_id):
        raise LinkedInError("That picture is not on this post.")
    doc = linkedin_store.get_post(table, post_id)
    if not doc:
        raise LinkedInError("post not found")
    if str(doc.get("status") or "") in _LOCKED:
        raise LinkedInError("That post can no longer be edited.")
    kept = [row for row in _extras(doc) if str(row.get("mediaId") or "") != media_id]
    if len(kept) == len(_extras(doc)):
        raise LinkedInError("That picture is not on this post.")
    if _bucket():
        _delete_bytes(_extra_key(post_id, media_id))
    _EXTRA_MEMORY.pop((post_id, media_id), None)
    doc["media"] = kept
    return linkedin_store.put_post(table, doc)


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


def _load_item(post_id: str, item: dict[str, Any]) -> tuple[str, bytes] | None:
    if item["source"] == "primary":
        return load_post_image(post_id)
    return load_post_media(post_id, str(item["source"]))


def create_post(
    token: str,
    author: str,
    text: str,
    *,
    image_urn: str = "",
    alt_text: str = "",
    content: dict[str, Any] | None = None,
) -> str:
    """Posts API document. ``content`` is a multi-image body; one file uses ``image_urn``."""
    document: dict[str, Any] = {
        "author": author,
        "commentary": text,
        "visibility": "PUBLIC",
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    if content:
        document["content"] = content
    elif image_urn:
        alt = str(alt_text or "").strip()
        document["content"] = {"media": {"id": image_urn, **({"altText": alt[:300]} if alt else {})}}
    status, headers, payload = linkedin_api._call(
        "POST",
        f"{linkedin_api.REST}/posts",
        linkedin_api._api_headers(token, json_body=True),
        json.dumps(document).encode("utf-8"),
    )
    linkedin_api._expect(status, payload, ok={201})
    urn = str(headers.get("x-restli-id") or linkedin_api._json_body(payload).get("id") or "").strip()
    if not urn:
        raise LinkedInApiError("LinkedIn did not return a post id.")
    return urn


def multi_image_content(images: list[tuple[str, str]]) -> dict[str, Any] | None:
    """LinkedIn multi-image body. One picture stays on ``content.media`` instead."""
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
    post_id = str(doc["postId"])
    uploaded: list[tuple[str, str]] = []
    for item in items:
        loaded = _load_item(post_id, item)
        if not loaded:
            raise LinkedInApiError("An attached image could not be loaded.")
        urn = linkedin_api.upload_image(token, author, loaded[1])
        uploaded.append((urn, linkedin_store.caption_alt(str(item["meta"].get("caption") or ""))))
    if len(uploaded) == 1:
        return uploaded[0][0], uploaded[0][1], False, []
    return "", "", False, uploaded


def _require_enabled():
    if linkedin_store.feature_enabled():
        return None
    return _json_response(403, {"message": "LinkedIn is turned off.", "reason": "linkedin_disabled"})


def _table():
    import board_store

    return board_store.records_table()


def _query_value(event: dict[str, Any], name: str) -> str:
    raw = str(event.get("rawQueryString") or "")
    return (parse_qs(raw).get(name) or [""])[0].strip()


def _image_bytes(event: dict[str, Any]) -> tuple[str, bytes]:
    body = _parse_json_body(event)
    try:
        data = base64.b64decode(str(body.get("dataBase64") or ""), validate=True)
    except (ValueError, TypeError) as exc:
        raise LinkedInError("The image is not valid base64.") from exc
    return str(body.get("contentType") or ""), data


def handle_image(event: dict[str, Any], method: str, parts: list[str], user_sub: str | None) -> dict[str, Any]:
    post_id = parts[1]
    action = parts[3] if len(parts) > 3 else ""
    if action == "regenerate":
        return _regenerate(event, method, post_id, user_sub)
    if action == "brief":
        return _brief(event, method, post_id, user_sub)
    if action:
        return _json_response(404, {"message": "Not found"})
    return _image(event, method, post_id, user_sub)


def _regenerate(event: dict[str, Any], method: str, post_id: str, user_sub: str | None) -> dict[str, Any]:
    if method != "POST":
        return _json_response(404, {"message": "Not found"})
    blocked = _require_enabled()
    if blocked:
        return blocked
    body = _parse_json_body(event)
    try:
        doc = linkedin_image.queue_for_post(
            _table(),
            post_id,
            scene=str(body.get("scene") or ""),
            caption=str(body.get("caption") or ""),
            expression=str(body.get("expression") or ""),
        )
    except LinkedInError as exc:
        status = 409 if "already being drawn" in str(exc) else 404 if str(exc) == "post not found" else 400
        return _json_response(status, {"message": str(exc)})
    _audit(user_sub, "LINKEDIN_IMAGE_REGENERATE", post_id, event)
    return _json_response(202, {"item": linkedin_store.public_post(doc)})


def _brief(event: dict[str, Any], method: str, post_id: str, user_sub: str | None) -> dict[str, Any]:
    """Queue a new scene, expression, and caption from the post. The picture is not redrawn."""
    if method != "POST":
        return _json_response(404, {"message": "Not found"})
    blocked = _require_enabled()
    if blocked:
        return blocked
    try:
        doc = linkedin_image.queue_brief(_table(), post_id)
    except LinkedInError as exc:
        text = str(exc)
        status = 404 if text == "post not found" else 409 if text.endswith(("being drawn.", "being written.")) else 400
        return _json_response(status, {"message": text})
    _audit(user_sub, "LINKEDIN_IMAGE_BRIEF", post_id, event)
    return _json_response(202, {"item": linkedin_store.public_post(doc)})


def _image(event: dict[str, Any], method: str, post_id: str, user_sub: str | None) -> dict[str, Any]:
    media_id = _query_value(event, "mediaId")
    if method == "GET":
        if media_id and not _MEDIA_ID.fullmatch(media_id):
            return _json_response(400, {"message": "That picture is not on this post."})
        loaded = load_post_media(post_id, media_id) if media_id else load_post_image(post_id)
        if not loaded:
            return _json_response(404, {"message": "No picture stored."})
        return _json_response(
            200,
            {"contentType": loaded[0], "dataBase64": base64.b64encode(loaded[1]).decode("ascii")},
        )
    blocked = _require_enabled()
    if blocked:
        return blocked
    table = _table()
    try:
        if method == "DELETE" and media_id:
            doc = delete_post_media(table, post_id, media_id)
        elif method == "DELETE":
            doc = linkedin_store.delete_post_image(table, post_id)
        elif method == "POST":
            content_type, data = _image_bytes(event)
            doc = attach_post_media(table, post_id, content_type, data)
        else:
            return _json_response(404, {"message": "Not found"})
    except LinkedInError as exc:
        status = 404 if str(exc) == "post not found" else 400
        return _json_response(status, {"message": str(exc)})
    _audit(user_sub, "LINKEDIN_IMAGE", post_id, event)
    return _json_response(200, {"item": linkedin_store.public_post(doc)})
