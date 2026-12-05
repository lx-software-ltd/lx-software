"""Write a Meta message once and keep each thread summary moving forward only."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import board_meta
import board_pii
import board_store
from botocore.exceptions import ClientError
from contract_constants import BOARD_TOOLS_CONTRACT
from http_common import _log_event, _utc_iso_z

_TEXT_MAX = int(BOARD_TOOLS_CONTRACT["limits"]["metaMessageTextMax"])
_LIVE_HOURS = 24
_NAMES = "meta#names"
_LAST_INBOUND = "meta:last-inbound"
_INBOUND_CHANNELS = ("page", "instagram", "whatsapp")
_LAST_INBOUND_TTL = 3650 * 86400


def inbound_stamp(thread: dict[str, Any]) -> str:
    """Inbound time. An older row that never stored one uses its thread time, unless that message was outbound."""
    at = str(thread.get("lastInboundAt") or "")
    if not at and str(thread.get("lastDirection") or "") != "out":
        at = str(thread.get("lastMessageAt") or "")
    return at


def _inbound_payload(table: Any) -> dict[str, Any]:
    payload = (board_store.get_cache(table, _LAST_INBOUND) or {}).get("payload") or {}
    return payload if isinstance(payload, dict) else {}


def note_last_inbound(table: Any, channel: str, at: str) -> None:
    if channel not in _INBOUND_CHANNELS or not at:
        return
    current = _inbound_payload(table)
    if at <= str(current.get(channel) or ""):
        return
    payload = {name: str(current.get(name) or "") for name in _INBOUND_CHANNELS}
    payload[channel] = at
    board_store.put_cache(table, _LAST_INBOUND, payload, ttl_seconds=_LAST_INBOUND_TTL)


def refresh_last_inbound(table: Any) -> None:
    """The hourly catch-up records threads already stored, so a status read does not list them."""
    latest = {name: "" for name in _INBOUND_CHANNELS}
    for thread in board_store.list_meta_threads(table):
        channel = str(thread.get("channel") or "")
        if channel not in latest:
            continue
        at = inbound_stamp(thread)
        if at > latest[channel]:
            latest[channel] = at
    current = _inbound_payload(table)
    payload: dict[str, str] = {}
    changed = False
    for name in _INBOUND_CHANNELS:
        best = latest[name] if latest[name] > str(current.get(name) or "") else str(current.get(name) or "")
        payload[name] = best
        changed = changed or best != str(current.get(name) or "")
    if changed:
        board_store.put_cache(table, _LAST_INBOUND, payload, ttl_seconds=_LAST_INBOUND_TTL)


def delivery_times(table: Any, threads: list[dict[str, Any]]) -> dict[str, str | None]:
    """Latest time on the threads already loaded, then the stored note, then the webhook note."""
    latest = {name: "" for name in _INBOUND_CHANNELS}
    for thread in threads:
        channel = str(thread.get("channel") or "")
        if channel not in latest:
            continue
        at = inbound_stamp(thread)
        if at > latest[channel]:
            latest[channel] = at
    current = _inbound_payload(table)
    out: dict[str, str | None] = {}
    for name in _INBOUND_CHANNELS:
        at = latest[name]
        remembered = str(current.get(name) or "")
        if remembered > at:
            at = remembered
        if not at:
            note = (board_store.get_cache(table, f"meta:webhook:{name}") or {}).get("payload") or {}
            at = str(note.get("at") or "")
        out[name] = at or None
    return out


def last_inbound(table: Any) -> dict[str, str | None]:
    return delivery_times(table, [])


def received_at(raw: Any, fallback: str) -> str:
    """One stored format for epoch seconds, epoch milliseconds and Graph's ISO strings."""
    text = str(raw or "").strip()
    if text.isdigit():
        stamp = int(text)
        if stamp > 10_000_000_000:
            return _utc_iso_z(datetime.fromtimestamp(stamp / 1000, timezone.utc))
        if stamp > 1_000_000_000:
            return _utc_iso_z(datetime.fromtimestamp(stamp, timezone.utc))
        return fallback
    if not text:
        return fallback
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return fallback
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return _utc_iso_z(parsed)


def claim(table: Any, suffix: str, sort_key: str, extra: dict[str, Any] | None = None) -> bool:
    """Conditional put. False when another writer already holds the row."""
    item = {
        "pk": board_store.board_pk(suffix),
        "sk": sort_key,
        "expiresAt": board_store._meta_expires_at(),
        **(extra or {}),
    }
    try:
        table.put_item(Item=item, ConditionExpression="attribute_not_exists(pk)")
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False
        raise
    return True


def known_message_ids(table: Any, thread_id: str) -> set[str]:
    return {str(row.get("messageId") or "") for row in board_store.list_meta_messages(table, thread_id)}


class Writer:
    """Stores messages for one delivery and writes each touched thread once."""

    def __init__(self, table: Any) -> None:
        self.table = table
        self.pseud = board_pii.Pseudonymizer(table)
        self.now = _utc_iso_z(datetime.now(timezone.utc))
        self._threads: dict[str, dict[str, Any]] = {}
        self._dirty: set[str] = set()
        self._names: dict[str, str] = {}
        self._wa_inbound_at = ""

    def thread(self, thread_id: str) -> dict[str, Any]:
        if thread_id not in self._threads:
            self._threads[thread_id] = board_store.get_meta_thread(self.table, thread_id) or {}
        return self._threads[thread_id]

    def add(self, msg: dict[str, Any]) -> bool:
        """Store one message. False when this message id is already on the thread."""
        channel = str(msg.get("channel") or "")
        thread_id = str(msg.get("_threadId") or board_meta.thread_id_for(channel, str(msg.get("threadKey"))))
        msg["_threadId"] = thread_id
        message_id = str(msg.get("messageId") or "")
        received = received_at(msg.get("timestampMs"), self.now)
        text = str(msg.get("text") or "")[:_TEXT_MAX]
        masked = self.pseud.mask_text(text)
        inbound = (msg.get("direction") or "in") == "in"
        row = {
            "threadId": thread_id,
            "messageId": message_id,
            "receivedAt": received,
            "direction": "in" if inbound else "out",
            "text": text,
            "textMasked": masked,
            "channel": channel,
            "senderName": str(msg.get("senderName") or "")[:120] if inbound else "",
            "source": msg.get("source") or "webhook",
            "attachments": msg.get("attachments") or [],
            "replyTo": str(msg.get("replyTo") or ""),
        }
        # The sort key carries the timestamp, and two paths can report different
        # timestamps for one message. The claim row is keyed on the id alone.
        marker = f"MID#{message_id}"
        stored = claim(self.table, f"meta#thread#{thread_id}", marker)
        if stored:
            try:
                stored = board_store.put_meta_message_if_new(self.table, row)
            except Exception:
                self.table.delete_item(Key={"pk": board_store.board_pk(f"meta#thread#{thread_id}"), "sk": marker})
                raise
        if not stored:
            _log_event("info", tag="board_meta_duplicate_delivery", threadId=thread_id, messageId=message_id)
            return False
        live = inbound and _is_live(str(row["source"]), received)
        msg["_live"] = live
        self._advance(thread_id, msg, row, masked, live=live)
        return True

    def _advance(self, thread_id: str, msg: dict[str, Any], row: dict[str, Any], masked: str, *, live: bool) -> None:
        import board_inbound_ignore

        thread = self.thread(thread_id)
        channel = str(row["channel"])
        inbound = row["direction"] == "in"
        received = str(row["receivedAt"])
        phone = str(msg.get("phone") or thread.get("phone") or "")
        # The owner's contact-book name wins over the profile name the sender chose.
        name = str(thread.get("displayName") or "")
        if not name and channel == "whatsapp" and phone:
            name = self._contact_name(phone)
        name = name or str(row["senderName"] or "")
        sender_id = str(msg.get("senderId") or thread.get("senderId") or "")
        handle = str(thread.get("handle") or msg.get("handle") or "")
        phone_for_match = phone if phone else (sender_id if channel == "whatsapp" else "")
        # Skip the unread flicker when senderId / phone / name already match
        # the ignore list. Handle-only matches still wait for Graph fill_name.
        ignored = ""
        if inbound and live:
            ignored = board_inbound_ignore.match_meta(
                handle=handle,
                sender_id=sender_id,
                phone=phone_for_match,
                display_name=name,
            )
        count_unread = live and not ignored
        thread.update(
            {
                "threadId": thread_id,
                "channel": channel,
                "kind": msg.get("kind") or thread.get("kind") or "message",
                "senderId": sender_id or thread.get("senderId"),
                "displayName": name[:120],
                "phone": phone,
                "messageCount": int(thread.get("messageCount") or 0) + 1,
                "unread": bool(thread.get("unread")) or count_unread,
                "unreadCount": int(thread.get("unreadCount") or 0) + (1 if count_unread else 0),
            }
        )
        if ignored:
            thread["ignoredReason"] = board_inbound_ignore.reason_for(ignored)
            thread["unread"] = False
            thread["unreadCount"] = 0
        if received >= str(thread.get("lastMessageAt") or ""):
            thread.update(
                {
                    "text": str(row["text"])[:240],
                    "lastTextMasked": masked[:240],
                    "lastMessageAt": received,
                    "lastDirection": row["direction"],
                }
            )
        side = "lastInboundAt" if inbound else "lastOutboundAt"
        if received > str(thread.get(side) or ""):
            thread[side] = received
        if inbound and channel == "whatsapp" and received > self._wa_inbound_at:
            self._wa_inbound_at = received
        self._dirty.add(thread_id)

    def remember_name(self, phone: str, name: str) -> None:
        """Contact sync arrives before the history, so the name waits for its thread."""
        digits = board_meta._phone_digits(phone)
        name = str(name or "").strip()[:120]
        if not digits or not name:
            return
        self.table.put_item(
            Item={
                "pk": board_store.board_pk(_NAMES),
                "sk": f"WA#{digits}",
                "name": name,
                "expiresAt": board_store._meta_expires_at(),
            }
        )
        self._names[digits] = name
        self.set_name(board_meta.thread_id_for("whatsapp", digits), name, replace=True)

    def set_name(self, thread_id: str, name: str, *, replace: bool = False) -> None:
        """Name a thread that already exists. A thread is never created from a name alone."""
        thread = self.thread(thread_id)
        if not thread or not name or thread.get("displayName") == name:
            return
        if thread.get("displayName") and not replace:
            return
        thread["displayName"] = name[:120]
        self._dirty.add(thread_id)

    def _contact_name(self, phone: str) -> str:
        digits = board_meta._phone_digits(phone)
        if digits and digits not in self._names:
            res = self.table.get_item(Key={"pk": board_store.board_pk(_NAMES), "sk": f"WA#{digits}"})
            item = res.get("Item") if isinstance(res, dict) else None
            self._names[digits] = str((item or {}).get("name") or "")
        return self._names.get(digits, "")

    def flush(self) -> None:
        for thread_id in sorted(self._dirty):
            thread = self._threads[thread_id]
            board_store.put_meta_thread(self.table, thread)
            note_last_inbound(self.table, str(thread.get("channel") or ""), inbound_stamp(thread))
        self._clear_whatsapp_disconnect()
        self._dirty.clear()
        self.pseud.save()

    def _clear_whatsapp_disconnect(self) -> None:
        """A WhatsApp inbound stored after the disconnect retires that notice. A status read does not."""
        latest = self._wa_inbound_at
        if not latest:
            return
        payload = (board_store.get_cache(self.table, "meta:whatsapp-disconnected") or {}).get("payload") or {}
        disconnected = str(payload.get("at") or "")
        if disconnected and latest > disconnected:
            self.table.delete_item(Key=board_store.cache_key("meta:whatsapp-disconnected"))


def _is_live(source: str, received: str) -> bool:
    """Only a message that just arrived is unread and triaged. Imported history never is."""
    if source == "webhook":
        return True
    if source != "backfill":
        return False
    try:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(received.replace("Z", "+00:00"))
    except ValueError:
        return False
    return age <= timedelta(hours=_LIVE_HOURS)
