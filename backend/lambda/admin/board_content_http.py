"""HTTP for the content calendar. Kept out of board_routes so that file can stay formatted."""

from __future__ import annotations

import base64
from typing import Any
from urllib.parse import parse_qs

import board_content
import board_content_remove
import board_content_render
import board_store
from http_common import _audit, _json_response, _parse_json_body, method_not_allowed, not_found

# A 1080px card is well under this. Larger blobs stay a link so the response fits.
INLINE_CREATIVE_MAX_BYTES = 1_500_000
CREATIVE_UNREADABLE = "The picture could not be loaded."


def content_route(event: dict[str, Any], method: str, rest: list[str], user_sub: str | None) -> dict[str, Any]:
    try:
        return _dispatch(event, method, rest, user_sub)
    except board_content.ContentError as exc:
        return _json_response(400, {"message": str(exc)})
    except KeyError:
        return _json_response(404, {"message": "Content not found"})


def _dispatch(event: dict[str, Any], method: str, rest: list[str], user_sub: str | None) -> dict[str, Any]:
    table = board_store.records_table()
    settings = board_store.load_settings(table)
    qs = parse_qs(event.get("rawQueryString") or "")

    def saved(doc: dict[str, Any], audit: str) -> dict[str, Any]:
        _audit(user_sub, audit, str(doc.get("contentId") or ""), event)
        return _json_response(200, {"item": board_content.public_row(doc)})

    if len(rest) == 1 and method == "GET":
        status, start, end = ((qs.get(k) or [""])[0] for k in ("status", "from", "to"))
        rows = board_content.list_for_api(table, status=status or None, start=start, end=end)
        return _json_response(200, {"items": rows, "assisted": board_content.assisted_due(table, settings)})
    if len(rest) >= 2 and rest[1] == "pictures":
        import board_pictures_http

        return board_pictures_http.pictures_route(event, method, rest[1:], user_sub)
    if len(rest) == 1 and method == "POST":
        body = _parse_json_body(event)
        stored = board_store.get_content(table, str(body.get("contentId") or "")) or {}
        # Checked on what the row would become, so a card that cannot be drawn is never saved.
        board_content_render.require_drawable(
            table, {**stored, **{key: value for key, value in body.items() if value not in (None, "")}}
        )
        doc = board_content.render_item(table, board_content.upsert_item(table, body, status="drafted"))
        return saved(board_content.schedule_publish(table, settings, doc), "BOARD_CONTENT_CREATE")
    if len(rest) == 1:
        return method_not_allowed()
    # Delete reads the row once, inside remove_item, and conditions the delete.
    if len(rest) == 2 and method == "DELETE":
        board_content_remove.remove_item(table, rest[1])
        _audit(user_sub, "BOARD_CONTENT_DELETE", rest[1], event)
        return _json_response(200, {"ok": True})
    row = board_store.get_content(table, rest[1])
    if not row:
        raise KeyError(rest[1])
    if len(rest) == 2 and method == "GET":
        return _json_response(200, {"item": board_content.public_row(row)})
    if len(rest) == 2 and method == "PUT":
        return saved(board_content.owner_put(table, rest[1], _parse_json_body(event)), "BOARD_CONTENT_PUT")
    if len(rest) == 2:
        return method_not_allowed()
    if len(rest) == 3 and rest[2] == "delete-post" and method == "POST":
        return saved(board_content.delete_post(table, rest[1]), "BOARD_CONTENT_DELETE_POST")
    if len(rest) == 3 and rest[2] == "render" and method == "POST":
        return saved(board_content.render_item(table, row), "BOARD_CONTENT_RENDER")
    if len(rest) == 4 and rest[2] == "creative" and method == "GET":
        try:
            index = int(rest[3])
        except ValueError:
            return not_found()
        keys = list(row.get("creativeKeys") or [])
        if index < 0 or index >= len(keys):
            return _json_response(404, {"message": "Creative not found"})
        return _json_response(200, _creative_payload(str(keys[index])))
    return not_found()


def _creative_payload(key: str) -> dict[str, Any]:
    """A data URL the admin page is allowed to paint, or a stated failure.

    The console that is already live puts ``url`` in an img tag, and that
    policy allows data: URLs. Success stores the picture there. A presigned https
    URL is returned only when the file is too large to inline. A failed read
    names the failure and does not pretend the picture is merely a link.
    """
    import board_staff_blobs

    try:
        raw = board_staff_blobs.read_blob(key)
    except board_staff_blobs.BlobReadError:
        return {"key": key, "error": CREATIVE_UNREADABLE}
    if not raw:
        return {"key": key, "error": CREATIVE_UNREADABLE}
    if len(raw) > INLINE_CREATIVE_MAX_BYTES:
        return {"key": key, "url": board_content.presigned_url(key)}
    kind = "jpeg" if raw[:2] == b"\xff\xd8" else "png"
    data_url = f"data:image/{kind};base64," + base64.b64encode(raw).decode("ascii")
    return {"key": key, "url": data_url, "dataUrl": data_url}
