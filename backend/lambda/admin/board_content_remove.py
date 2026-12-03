"""Drop a calendar row that no longer tracks a live post."""

from __future__ import annotations

from typing import Any

import board_store

# The delete is conditional so a status change between the read and the
# delete cannot remove a row that has since become a live post.
_REMOVABLE = (
    "#status = :vetoed OR (#status = :published AND (attribute_not_exists(#post) OR #post = :empty OR #post = :manual))"
)
_NAMES = {"#status": "status", "#post": "platformPostId"}
_VALUES = {":vetoed": "vetoed", ":published": "published", ":empty": "", ":manual": "manual"}


def removable(doc: dict[str, Any]) -> bool:
    """A vetoed row, or a published row with no live platform post id."""
    status = str(doc.get("status") or "")
    post_id = str(doc.get("platformPostId") or "")
    if status == "vetoed":
        return True
    return status == "published" and post_id in {"", "manual"}


def remove_item(table: Any, content_id: str) -> None:
    """Delete one removable row. A live published post stays on the calendar."""
    import board_content

    doc = board_store.get_content(table, content_id)
    if not doc:
        raise KeyError("content not found")
    if not removable(doc):
        raise board_content.ContentError("only a vetoed item, or a published item with no live post, can be removed")
    try:
        table.delete_item(
            Key=board_store.content_key(content_id),
            ConditionExpression=_REMOVABLE,
            ExpressionAttributeNames=_NAMES,
            ExpressionAttributeValues=_VALUES,
        )
    except Exception as exc:
        # The admin suite stubs botocore.exceptions, so this cannot rely on
        # catching one ClientError class. Match the condition-failure code.
        if not _conditional_failure(exc):
            raise
        if not board_store.get_content(table, content_id):
            raise KeyError("content not found") from exc
        raise board_content.ContentError("the item changed; remove it again") from exc


def _conditional_failure(exc: BaseException) -> bool:
    response = getattr(exc, "response", None)
    code = ""
    if isinstance(response, dict):
        code = str((response.get("Error") or {}).get("Code") or "")
    return code == "ConditionalCheckFailedException" or "ConditionalCheckFailed" in type(exc).__name__
