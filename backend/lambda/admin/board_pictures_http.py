"""HTTP for the picture library, under ``/content/pictures``.

Responses carry the record only: no bytes and no links. A picture is seen on
the card it is drawn into, through the creative route.
"""

from __future__ import annotations

from typing import Any

import board_pictures
import board_store
from http_common import _audit, _json_response, _parse_json_body, method_not_allowed, not_found


def pictures_route(event: dict[str, Any], method: str, rest: list[str], user_sub: str | None) -> dict[str, Any]:
    """``rest`` starts at ``pictures``."""
    table = board_store.records_table()
    try:
        if len(rest) == 1:
            if method == "GET":
                rows = board_pictures.list_pictures(table)
                return _json_response(200, {"items": [board_pictures.public_row(row) for row in rows]})
            if method == "POST":
                doc = board_pictures.add(table, _parse_json_body(event), actor=str(user_sub or ""))
                _audit(user_sub, "BOARD_PICTURE_ADD", str(doc["pictureId"]), event)
                return _json_response(201, {"item": board_pictures.public_row(doc)})
            return method_not_allowed()
        if len(rest) == 2:
            if method == "GET":
                found = board_pictures.get(table, rest[1])
                if not found:
                    raise KeyError(rest[1])
                return _json_response(200, {"item": board_pictures.public_row(found)})
            if method == "DELETE":
                board_pictures.remove(table, rest[1])
                _audit(user_sub, "BOARD_PICTURE_REMOVE", rest[1], event)
                return _json_response(200, {"ok": True})
            return method_not_allowed()
    except board_pictures.PictureError as exc:
        return _json_response(400, {"message": str(exc)})
    except KeyError:
        return _json_response(404, {"message": "Picture not found"})
    return not_found()
