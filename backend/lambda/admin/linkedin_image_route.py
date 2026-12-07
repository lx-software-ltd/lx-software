"""HTTP for one LinkedIn draft picture.

Reads, uploads, and deletes stay on ``/posts/{id}/image``. An extra file uses
the ``mediaId`` query. A longer path is not a regenerate or a brief.
"""

from __future__ import annotations

import base64
from typing import Any
from urllib.parse import parse_qs

import linkedin_bytes
import linkedin_gallery
import linkedin_image
import linkedin_store
from http_common import _audit, _json_response, _parse_json_body
from linkedin_store import LinkedInError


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
    if len(parts) not in (3, 4):
        return _json_response(404, {"message": "Not found"})
    post_id = parts[1]
    action = parts[3] if len(parts) == 4 else ""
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
        if media_id and not linkedin_gallery._MEDIA_ID.fullmatch(media_id):
            return _json_response(400, {"message": "That picture is not on this post."})
        loaded = (
            linkedin_gallery.load_post_media(post_id, media_id) if media_id else linkedin_bytes.load_post_image(post_id)
        )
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
            doc = linkedin_gallery.delete_post_media(table, post_id, media_id)
        elif method == "DELETE":
            doc = linkedin_store.delete_post_image(table, post_id)
        elif method == "POST":
            content_type, data = _image_bytes(event)
            doc = linkedin_gallery.attach_post_media(table, post_id, content_type, data)
        else:
            return _json_response(404, {"message": "Not found"})
    except LinkedInError as exc:
        status = 404 if str(exc) == "post not found" else 400
        return _json_response(status, {"message": str(exc)})
    _audit(user_sub, "LINKEDIN_IMAGE", post_id, event)
    return _json_response(200, {"item": linkedin_store.public_post(doc)})
