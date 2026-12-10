"""Executive Board: email ingest, index, sending and the ``mail`` tools.

Flow (docs/architecture/executive-board.md §6.1 Mail):

- Cloudflare Email Routing fans every ``siutindei.com`` message out to the
  owner's inbox *and* to ``siutindei-board@<InboundMailDomain>``. SES stores
  the raw MIME under ``inbound-raw/<BOARD_MAIL_RAW_SEGMENT>/`` and
  ``inbound_email_handler`` hands the object to :func:`ingest_raw_object`.
- :func:`ingest_bytes` parses headers, the text body and attachment names
  (plus the content of ``text/*`` attachments; PDF text is **not** extracted
  because the Lambda bundle ships no local PDF reader — such attachments are
  listed under ``attachmentsSkipped``), threads the message (``References``
  / ``In-Reply-To`` first, then mailbox + normalised subject + counterpart)
  and writes thread + message rows with a 90-day TTL. Body and attachment
  text are capped so an item stays far below DynamoDB's 400 KB limit
  (``truncated: true`` records any cut). Bodies are stored as received;
  contacts are pseudonymised **when read by a persona**, never for the owner.
- Dedupe: a conditional ``MSGID#`` marker is claimed first (so concurrent
  deliveries cannot both index), and rolled back if the message or thread
  write fails, so the next delivery of the same bytes succeeds. Mails
  without a ``Message-ID`` fall back to a content hash.
- Sending goes through SES v2 from the mailbox the thread was addressed to,
  so replies from parents land back in the same Cloudflare-routed mailbox.
  Every outbound message is indexed as ``direction=out``.
"""

from __future__ import annotations

import hashlib
import html
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email import policy
from email.message import EmailMessage, Message
from email.parser import BytesParser
from email.utils import formataddr, getaddresses, make_msgid, parseaddr, parsedate_to_datetime
from typing import Any

import board_pii
import board_store
import boto3
from contract_constants import (
    BOARD_MAIL_BODY_MAX_CHARS,
    BOARD_MAIL_LIST_MAX_THREADS,
    BOARD_MAIL_MAX_RECIPIENTS,
    BOARD_MAIL_SUBJECT_MAX_LEN,
)
from http_common import _log_event, _utc_iso_z

SNIPPET_CHARS = 200
ATTACHMENT_TEXT_MAX_CHARS = 20000
# Across all attachments of one message. Body (BOARD_MAIL_BODY_MAX_CHARS) +
# this budget keeps a stored item well under DynamoDB's 400 KB item limit.
ATTACHMENT_TEXT_TOTAL_MAX_CHARS = 60000
MAX_ATTACHMENTS = 20
MAX_ADDRESSES_PER_HEADER = 50
_PDF_CONTENT_TYPES = frozenset({"application/pdf", "application/x-pdf"})
_SUBJECT_PREFIX_RE = re.compile(r"^\s*((re|fw|fwd|aw|wg|sv|antw)\s*(\[\d+\])?\s*:\s*)+", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_WS_RE = re.compile(r"[ \t\r\f\v]+")
_BLANKS_RE = re.compile(r"\n{3,}")

_sesv2: Any = None


class MailError(RuntimeError):
    """A mail operation could not be completed; the message is safe for the model."""


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def mail_domain() -> str:
    return (os.environ.get("BOARD_MAIL_DOMAIN") or "siutindei.com").strip().lower()


def raw_segment() -> str:
    """Segment after ``inbound-raw/`` that SES uses for the board mailbox."""
    return (os.environ.get("BOARD_MAIL_RAW_SEGMENT") or "siutindei").strip().strip("/").lower()


def inbound_address() -> str:
    return (os.environ.get("BOARD_MAIL_INBOUND_ADDRESS") or "").strip().lower()


def sending_enabled() -> bool:
    from config import env_flag

    return env_flag("BOARD_MAIL_SENDING_ENABLED")


def own_domains() -> set[str]:
    out = {mail_domain()}
    inbound = inbound_address()
    if "@" in inbound:
        out.add(inbound.rsplit("@", 1)[1])
    outreach = (os.environ.get("OUTREACH_SENDING_DOMAIN") or "").strip().lower()
    if outreach:
        out.add(outreach)
    return out


def pseudonymizer(table: Any) -> board_pii.Pseudonymizer:
    return board_pii.Pseudonymizer(table, own_domains=own_domains())


def _ses_client() -> Any:
    global _sesv2
    if _sesv2 is None:
        _sesv2 = boto3.client("sesv2")
    return _sesv2


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

@dataclass
class ParsedMail:
    rfc_message_id: str
    in_reply_to: str
    references: list[str]
    subject: str
    from_address: str
    from_name: str
    to: list[str]
    cc: list[str]
    date: str
    text: str
    attachments: list[dict[str, Any]] = field(default_factory=list)
    mailbox: str = ""
    raw_size: int = 0
    # Attachment names whose text could not be extracted (currently every PDF).
    attachments_skipped: list[str] = field(default_factory=list)
    # True when the body, attachment text or address lists were cut to fit.
    truncated: bool = False
    bulk: bool = False
    auto_submitted: str = ""
    list_unsubscribe: bool = False


def _single_line(value: Any, limit: int) -> str:
    """Collapse all whitespace (including CR/LF from folded or injected headers)."""
    return " ".join(str(value or "").split())[:limit]


def normalize_subject(subject: str) -> str:
    cleaned = _SUBJECT_PREFIX_RE.sub("", subject or "")
    return " ".join(cleaned.split()).lower()[:BOARD_MAIL_SUBJECT_MAX_LEN]


def html_to_text(markup: str) -> str:
    text = _SCRIPT_RE.sub(" ", markup or "")
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>|</h[1-6]>", "\n", text)
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = _WS_RE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    return _BLANKS_RE.sub("\n\n", text).strip()


def _addresses(msg: EmailMessage, header: str) -> list[str]:
    return _addresses_capped(msg, header)[0]


def _addresses_capped(msg: EmailMessage, header: str) -> tuple[list[str], bool]:
    """Unique normalised addresses in ``header`` and whether the list was cut."""
    values = msg.get_all(header, []) or []
    out: list[str] = []
    truncated = False
    for _name, addr in getaddresses([str(v) for v in values]):
        norm = board_pii.normalize_email(addr)
        if not norm or "@" not in norm or norm in out:
            continue
        if len(out) >= MAX_ADDRESSES_PER_HEADER:
            truncated = True
            break
        out.append(norm)
    return out, truncated


def _clean_msgid(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def msgid_digest(rfc_message_id: str) -> str:
    return hashlib.sha256(_clean_msgid(rfc_message_id).lower().encode("utf-8")).hexdigest()[:32]


def detect_mailbox(msg: EmailMessage, domain: str) -> str:
    """The ``@domain`` address this message was sent to (or from, for outbound)."""
    for header in ("X-Original-To", "Delivered-To", "X-Forwarded-To", "Envelope-To", "To", "Cc", "Bcc"):
        for addr in _addresses(msg, header):
            if addr.endswith(f"@{domain}"):
                return addr
    for addr in _addresses(msg, "From"):
        if addr.endswith(f"@{domain}"):
            return addr
    return f"unknown@{domain}"


def _body_text(msg: EmailMessage) -> tuple[str, bool]:
    """Plain-text body capped at ``BOARD_MAIL_BODY_MAX_CHARS`` and whether it was cut."""
    body = None
    try:
        body = msg.get_body(preferencelist=("plain", "html"))
    except Exception:  # pragma: no cover - malformed MIME
        body = None
    if not isinstance(body, EmailMessage):
        return "", False
    try:
        content = body.get_content()
    except Exception:  # pragma: no cover - undecodable payload
        payload = body.get_payload(decode=True)
        content = payload.decode("utf-8", "replace") if isinstance(payload, (bytes, bytearray)) else ""
    if not isinstance(content, str):
        return "", False
    if body.get_content_type() == "text/html":
        content = html_to_text(content)
    content = content.replace("\r\n", "\n").strip()
    return content[:BOARD_MAIL_BODY_MAX_CHARS], len(content) > BOARD_MAIL_BODY_MAX_CHARS


def _decode_text(payload: bytes | bytearray, charset: str | None) -> str:
    try:
        return payload.decode(charset or "utf-8", "replace")
    except LookupError:
        return payload.decode("utf-8", "replace")


def _is_pdf(part: Message, name: str) -> bool:
    return part.get_content_type() in _PDF_CONTENT_TYPES or name.lower().endswith(".pdf")


def _attachments(msg: EmailMessage) -> tuple[list[dict[str, Any]], list[str], bool]:
    """``(attachments, skipped_names, truncated)``.

    Text of ``text/*`` parts is kept, per part up to ``ATTACHMENT_TEXT_MAX_CHARS``
    and in total up to ``ATTACHMENT_TEXT_TOTAL_MAX_CHARS``. PDF parts are named
    in ``skipped_names``: no local PDF text extractor ships in this bundle.
    """
    out: list[dict[str, Any]] = []
    skipped: list[str] = []
    truncated = False
    budget = ATTACHMENT_TEXT_TOTAL_MAX_CHARS
    for part in msg.iter_attachments():
        if len(out) >= MAX_ATTACHMENTS:
            truncated = True
            break
        payload = part.get_payload(decode=True)
        size = len(payload) if isinstance(payload, (bytes, bytearray)) else 0
        name = os.path.basename(part.get_filename() or "attachment")[:180]
        entry: dict[str, Any] = {"name": name, "contentType": part.get_content_type(), "size": size}
        if part.get_content_maintype() == "text" and isinstance(payload, (bytes, bytearray)):
            text = _decode_text(payload, part.get_content_charset())
            kept = text[: max(0, min(ATTACHMENT_TEXT_MAX_CHARS, budget))]
            if len(kept) < len(text):
                truncated = True
            budget -= len(kept)
            entry["text"] = kept
        elif _is_pdf(part, name):
            skipped.append(name)
        out.append(entry)
    return out, skipped, truncated


def parse_mime(raw: bytes, *, domain: str | None = None) -> ParsedMail:
    domain = domain or mail_domain()
    parsed_msg = BytesParser(policy=policy.default).parsebytes(raw)
    if not isinstance(parsed_msg, EmailMessage):
        raise TypeError("expected an email message")
    msg = parsed_msg
    from_list = getaddresses([str(v) for v in (msg.get_all("From", []) or [])])
    from_name, from_addr = (from_list[0] if from_list else ("", ""))
    date_iso = ""
    if msg.get("Date"):
        try:
            date_iso = _utc_iso_z(parsedate_to_datetime(str(msg["Date"])))
        except (TypeError, ValueError):
            date_iso = ""
    references = [_clean_msgid(r) for r in str(msg.get("References") or "").split() if _clean_msgid(r)]
    text, body_cut = _body_text(msg)
    attachments, skipped, attachments_cut = _attachments(msg)
    to, to_cut = _addresses_capped(msg, "To")
    cc, cc_cut = _addresses_capped(msg, "Cc")
    return ParsedMail(
        rfc_message_id=_clean_msgid(msg.get("Message-ID")),
        in_reply_to=_clean_msgid(msg.get("In-Reply-To")),
        references=references,
        subject=_single_line(msg.get("Subject"), BOARD_MAIL_SUBJECT_MAX_LEN),
        from_address=board_pii.normalize_email(from_addr),
        from_name=_single_line(from_name, 120),
        to=to,
        cc=cc,
        date=date_iso,
        text=text,
        attachments=attachments,
        mailbox=detect_mailbox(msg, domain),
        raw_size=len(raw),
        attachments_skipped=skipped,
        truncated=body_cut or attachments_cut or to_cut or cc_cut,
        bulk=_is_bulk_mail(msg),
        auto_submitted=str(msg.get("Auto-Submitted") or "").strip(),
        list_unsubscribe=bool(msg.get("List-Unsubscribe")),
    )


# ---------------------------------------------------------------------------
# Ingest
# ---------------------------------------------------------------------------

BULK_LOCAL_PARTS = frozenset(
    {
        "noreply",
        "no-reply",
        "no_reply",
        "donotreply",
        "do-not-reply",
        "dmarc",
        "postmaster",
        "mailer-daemon",
        "mailerdaemon",
        "bounce",
        "bounces",
        "ses-bounces",
        "notifications",
        "notify",
    }
)
# Archive at triage, but do not mark ingest as bulk (a partner
# complaints@ mailbox can be a real sender).
ARCHIVE_LOCAL_PARTS = BULK_LOCAL_PARTS | frozenset({"complaints"})
_DMARC_SUBJECT_MARKERS = (
    "report domain:",
    "report-id:",
    "report-id ",
)
_BULK_SUBJECT_MARKERS = _DMARC_SUBJECT_MARKERS + (
    "amazon ses setup",
    "finish setting up amazon ses",
    "amazon ses identity",
    "verify your domain",
    "verify your email",
    "cloudflare email routing",
    "email routing address verification",
    "confirm your email address",
)


def _local_part(address: str) -> str:
    return str(address or "").split("@", 1)[0].strip().lower()


def _is_bulk_local_part(local: str) -> bool:
    return bool(local) and (
        local in BULK_LOCAL_PARTS or local.startswith("noreply") or local.startswith("bounce")
    )


def _own_recipient_local_parts(msg: EmailMessage) -> list[str]:
    """Local parts of recipients on our domains only.

    External ``notifications@school.edu`` Cc's must not mark a parent
    thread as bulk.
    """
    domains = own_domains()
    locals: list[str] = []
    for header in ("X-Original-To", "Delivered-To", "X-Forwarded-To", "Envelope-To", "To", "Cc"):
        for addr in _addresses(msg, header):
            if not board_pii.is_own_address(addr, domains):
                continue
            local = _local_part(addr)
            if local and local not in locals:
                locals.append(local)
    return locals


def is_dmarc_or_feedback_report(*, subject: str = "", text: str = "", content_type: str = "") -> bool:
    """Shared DMARC / ARF detector for ingest and triage."""
    subject_l = str(subject or "").lower()
    if any(marker in subject_l for marker in _DMARC_SUBJECT_MARKERS):
        return True
    blob = f"{text or ''}\n{content_type or ''}".lower()
    return "report-type=" in blob and ("dmarc" in blob or "feedback-report" in blob)


def is_human_inbound(parsed: ParsedMail) -> bool:
    """A person wrote this — ignore inherited DMARC / SES subjects on replies."""
    auto = str(parsed.auto_submitted or "").strip().lower()
    if auto and auto != "no":
        return False
    if parsed.list_unsubscribe:
        return False
    if _is_bulk_local_part(_local_part(parsed.from_address)):
        return False
    if _is_bulk_local_part(_local_part(parsed.mailbox)):
        return False
    return True


def _is_bulk_mail(msg: EmailMessage) -> bool:
    auto = str(msg.get("Auto-Submitted") or "").strip().lower()
    if auto and auto != "no":
        return True
    if msg.get("List-Unsubscribe"):
        return True
    if str(msg.get("Precedence") or "").strip().lower() in ("bulk", "junk", "list"):
        return True
    if str(msg.get("X-Auto-Response-Suppress") or "").strip():
        return True
    _from_name, from_addr = parseaddr(str(msg.get("From") or ""))
    if _is_bulk_local_part(_local_part(from_addr)):
        return True
    if any(_is_bulk_local_part(local) for local in _own_recipient_local_parts(msg)):
        return True
    subject = str(msg.get("Subject") or "").strip().lower()
    if any(marker in subject for marker in _BULK_SUBJECT_MARKERS):
        return True
    if is_dmarc_or_feedback_report(subject=subject, content_type=str(msg.get("Content-Type") or "")):
        return True
    return False


def is_archived_thread(thread: dict[str, Any]) -> bool:
    return str(thread.get("disposition") or "") == "archived"


def counts_as_unread(thread: dict[str, Any]) -> bool:
    """Archived bulk / no-action mail must not light the unread badge."""
    return bool(thread.get("unread")) and not is_archived_thread(thread)


def _is_own(address: str) -> bool:
    return board_pii.is_own_address(address, own_domains())


def counterpart(parsed: ParsedMail) -> str:
    """The external party in this message: the sender, or the first external recipient."""
    if parsed.from_address and not _is_own(parsed.from_address):
        return parsed.from_address
    for addr in [*parsed.to, *parsed.cc]:
        if not _is_own(addr):
            return addr
    return parsed.from_address


def _thread_id_for(table: Any, parsed: ParsedMail) -> str:
    for ref in [parsed.in_reply_to, *reversed(parsed.references)]:
        if not ref:
            continue
        found = board_store.get_mail_thread_for_msgid(table, msgid_digest(ref))
        if found:
            return found
    seed = f"{parsed.mailbox}|{normalize_subject(parsed.subject)}|{counterpart(parsed)}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]


def _snippet(text: str) -> str:
    return " ".join((text or "").split())[:SNIPPET_CHARS]


def synthetic_message_id(raw: bytes) -> str:
    """Deterministic stand-in for a missing ``Message-ID``: same bytes → same id."""
    return f"<sha256-{hashlib.sha256(raw).hexdigest()[:32]}@{mail_domain()}>"


def _rollback_ingest(table: Any, keys: list[dict[str, str]], *, reason: str) -> None:
    """Best-effort removal of rows written before an ingest failed.

    Above all the ``MSGID#`` marker must go, otherwise every redelivery of the
    same mail would be reported as a duplicate and the message lost for good.
    """
    for key in keys:
        try:
            table.delete_item(Key=key)
        except Exception as exc:  # noqa: BLE001 - keep trying the other keys
            _log_event(
                "warning",
                tag="board_mail_rollback_failed",
                sk=str(key.get("sk") or "")[:120],
                reason=reason[:200],
                error=str(exc)[:200],
            )


def ingest_bytes(
    table: Any,
    raw: bytes,
    *,
    direction: str = "in",
    source: str = "ses",
    received_at: str | None = None,
    deadline: float | None = None,
) -> dict[str, Any]:
    """Index one RFC 822 message. Returns ``{threadId, messageId, duplicate}``.

    Raises when the message or thread row cannot be written; the dedupe
    marker is removed first so the next delivery of the same bytes is indexed.
    """
    parsed = parse_mime(raw)
    if direction in ("out", "outbound") and parsed.from_address and _is_own(parsed.from_address):
        parsed.mailbox = parsed.from_address
    now = received_at or board_store.now_iso()
    message_id = board_store.new_id()
    thread_id = _thread_id_for(table, parsed)
    rfc_id = parsed.rfc_message_id or synthetic_message_id(raw)
    digest = msgid_digest(rfc_id)
    if not board_store.put_mail_msgid(table, digest, thread_id=thread_id, message_id=message_id):
        existing = board_store.get_mail_thread_for_msgid(table, digest)
        _log_event("info", tag="board_mail_duplicate", thread=existing, size=parsed.raw_size)
        return {"threadId": existing or thread_id, "messageId": "", "duplicate": True}

    message = {
        "messageId": message_id,
        "threadId": thread_id,
        "rfcMessageId": rfc_id,
        "inReplyTo": parsed.in_reply_to,
        "direction": direction,
        "source": source,
        "mailbox": parsed.mailbox,
        "from": {"address": parsed.from_address, "name": parsed.from_name},
        "to": parsed.to,
        "cc": parsed.cc,
        "subject": parsed.subject,
        "date": parsed.date or now,
        "receivedAt": now,
        "text": parsed.text,
        "attachments": parsed.attachments,
        "attachmentsSkipped": parsed.attachments_skipped,
        "truncated": parsed.truncated,
        "rawSize": parsed.raw_size,
        "bulk": parsed.bulk,
        "skipTriage": parsed.bulk,
        "autoSubmitted": parsed.auto_submitted,
        "listUnsubscribe": parsed.list_unsubscribe,
    }
    if parsed.truncated:
        _log_event(
            "warning",
            tag="board_mail_truncated",
            thread=thread_id,
            attachments=len(parsed.attachments),
            size=parsed.raw_size,
        )
    written: list[dict[str, str]] = [board_store._msgid_key(digest)]  # noqa: SLF001 - rollback needs the exact key
    try:
        board_store.put_mail_message(table, message)
        written.append(board_store.mail_message_key(thread_id, now, message_id))
        _upsert_thread(table, thread_id, parsed, direction=direction, now=now)
    except Exception as exc:
        _log_event(
            "warning",
            tag="board_mail_ingest_rolled_back",
            thread=thread_id,
            size=parsed.raw_size,
            error=str(exc)[:200],
        )
        _rollback_ingest(table, written, reason=type(exc).__name__)
        raise
    _log_event(
        "info",
        tag="board_mail_indexed",
        thread=thread_id,
        direction=direction,
        mailbox=parsed.mailbox,
        attachments=len(parsed.attachments),
        skipped=len(parsed.attachments_skipped),
        size=parsed.raw_size,
    )
    if direction in ("in", "inbound") and parsed.bulk:
        try:
            parsed_msg = BytesParser(policy=policy.default).parsebytes(raw)
            if not isinstance(parsed_msg, EmailMessage):
                raise TypeError("expected an email message")
            msg = parsed_msg
            if is_dmarc_or_feedback_report(
                subject=parsed.subject,
                text=parsed.text,
                content_type=str(msg.get("Content-Type") or ""),
            ):
                import board_dmarc

                board_dmarc.ingest_message(table, msg, thread_id=thread_id, deadline=deadline)
        except Exception as exc:
            _log_event("warning", tag="board_dmarc_parse_failed", thread=thread_id, error=str(exc)[:300])
    if direction in ("in", "inbound") and is_human_inbound(parsed):
        try:
            import board_triage

            settings = board_store.load_settings(table)
            thread = board_store.get_mail_thread(table, thread_id) or {"threadId": thread_id}
            board_triage.on_mail_ingested(table, settings, thread, message, deadline=deadline)
        except Exception as exc:
            _log_event("warning", tag="board_triage_mail_failed", error=str(exc)[:300])
    return {"threadId": thread_id, "messageId": message_id, "duplicate": False}


def _upsert_thread(table: Any, thread_id: str, parsed: ParsedMail, *, direction: str, now: str) -> None:
    thread = board_store.get_mail_thread(table, thread_id) or {
        "threadId": thread_id,
        "mailbox": parsed.mailbox,
        "subject": parsed.subject or "(no subject)",
        "normalizedSubject": normalize_subject(parsed.subject),
        "participants": [],
        "firstMessageAt": now,
        "messageCount": 0,
        "unread": False,
        "createdAt": now,
    }
    participants = [p for p in (thread.get("participants") or []) if isinstance(p, str)]
    for addr in [parsed.from_address, *parsed.to, *parsed.cc]:
        if addr and not _is_own(addr) and addr not in participants:
            participants.append(addr)
    prior_count = int(thread.get("messageCount") or 0)
    inbound = direction in ("in", "inbound")
    human = inbound and is_human_inbound(parsed)
    thread.update(
        {
            "participants": participants[:20],
            "messageCount": prior_count + 1,
            "lastMessageAt": now,
            "lastDirection": direction,
            "lastFrom": parsed.from_address,
            "lastFromName": parsed.from_name if not _is_own(parsed.from_address) else "",
            "snippet": _snippet(parsed.text),
            "hasAttachments": bool(thread.get("hasAttachments")) or bool(parsed.attachments),
            "unread": bool(thread.get("unread")) or human,
            "updatedAt": now,
        }
    )
    if inbound:
        thread["lastInboundAt"] = now
    if parsed.mailbox and str(thread.get("mailbox") or "").startswith("unknown@"):
        thread["mailbox"] = parsed.mailbox
    if human and is_archived_thread(thread):
        thread["disposition"] = ""
        thread.pop("archivedReason", None)
    elif inbound and parsed.bulk:
        # Only hide brand-new bulk (DMARC / SES) or a thread that is already
        # archived. An Auto-Submitted bounce must not bury a live conversation.
        if prior_count == 0 or is_archived_thread(thread):
            thread["disposition"] = "archived"
            if not thread.get("archivedReason"):
                thread["archivedReason"] = "bulk"
            thread["unread"] = False
    board_store.put_mail_thread(table, thread)


def ingest_raw_object(bucket: str, key: str, *, s3: Any = None, table: Any = None, deadline: float | None = None) -> dict[str, Any]:
    """Read an SES drop from S3, index it, then delete the raw object."""
    s3 = s3 or boto3.client("s3")
    table = table if table is not None else board_store.records_table()
    obj = s3.get_object(Bucket=bucket, Key=key)
    raw = obj["Body"].read()
    result = ingest_bytes(table, raw, direction="in", source="ses", deadline=deadline)
    try:
        s3.delete_object(Bucket=bucket, Key=key)
    except Exception as exc:  # noqa: BLE001 - lifecycle rule expires it anyway
        _log_event("warning", tag="board_mail_raw_delete_failed", key=key[:256], error=str(exc)[:200])
    return result


# ---------------------------------------------------------------------------
# Owner views (unmasked)
# ---------------------------------------------------------------------------

def _thread_hay(thread: dict[str, Any], table: Any | None = None) -> str:
    hay = " ".join(
        str(thread.get(k) or "")
        for k in ("subject", "snippet", "lastFrom", "lastFromName", "mailbox")
    ).lower()
    participants = [str(p) for p in (thread.get("participants") or []) if p]
    hay += " " + " ".join(participants).lower()
    if table is None:
        return hay
    try:
        pseud = pseudonymizer(table)
    except Exception:
        return hay
    extras: list[str] = []
    for addr in participants + [str(thread.get("lastFrom") or "")]:
        if "@" in addr:
            extras.append(str(pseud.alias_for_address(addr) or "").lower())
    return hay + " " + " ".join(x for x in extras if x)


def _query_groups(table: Any, query: str) -> list[list[str]]:
    """AND-groups of OR-alternatives so an email also matches its contact# alias."""
    words = [w for w in " ".join(str(query or "").lower().split()).split() if w]
    if not words:
        return []
    try:
        pseud = pseudonymizer(table)
    except Exception:
        pseud = None
    groups: list[list[str]] = []
    for word in words:
        alts = [word]
        if pseud and "@" in word:
            alias = str(pseud.alias_for_address(word) or "").lower()
            if alias and alias not in alts:
                alts.append(alias)
        if pseud and word.startswith("contact#"):
            resolved = str(pseud.resolve(word) or "").lower()
            if resolved and resolved not in alts:
                alts.append(resolved)
        groups.append(alts)
    return groups


def _matches(thread: dict[str, Any], groups: list[list[str]], table: Any | None = None) -> bool:
    hay = _thread_hay(thread, table)
    return all(any(alt in hay for alt in group) for group in groups)


def thread_list(
    table: Any,
    *,
    mailbox: str = "",
    query: str = "",
    unread_only: bool = False,
    archived: bool | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    threads = board_store.list_mail_threads(table)
    mailboxes: dict[str, dict[str, Any]] = {}
    for t in threads:
        box = str(t.get("mailbox") or "")
        entry = mailboxes.setdefault(box, {"address": box, "threadCount": 0, "unreadCount": 0, "lastMessageAt": ""})
        if not is_archived_thread(t):
            entry["threadCount"] += 1
        if counts_as_unread(t):
            entry["unreadCount"] += 1
        entry["lastMessageAt"] = max(str(entry["lastMessageAt"]), str(t.get("lastMessageAt") or ""))
    mailbox = board_pii.normalize_email(mailbox)
    if mailbox:
        threads = [t for t in threads if str(t.get("mailbox") or "") == mailbox]
    if unread_only:
        threads = [t for t in threads if counts_as_unread(t)]
    if archived is True:
        threads = [t for t in threads if is_archived_thread(t)]
    else:
        # Omitted or archived=0 is the inbox. Personas calling mail_list_threads
        # without a filter must not see DMARC / SES bulk reports.
        threads = [t for t in threads if not is_archived_thread(t)]
    groups = _query_groups(table, query)
    if groups:
        threads = [t for t in threads if _matches(t, groups, table)]
    limit = max(1, min(int(limit or 50), BOARD_MAIL_LIST_MAX_THREADS))
    return {
        "threads": threads[:limit],
        "total": len(threads),
        "mailboxes": sorted(mailboxes.values(), key=lambda m: str(m["address"])),
    }


def thread_detail(table: Any, thread_id: str) -> dict[str, Any] | None:
    thread = board_store.get_mail_thread(table, thread_id)
    if not thread:
        return None
    return {"thread": thread, "messages": board_store.list_mail_messages(table, thread_id)}


def mark_read(table: Any, thread_id: str, *, read: bool) -> bool:
    if not board_store.get_mail_thread(table, thread_id):
        return False
    board_store.set_mail_thread_unread(table, thread_id, unread=not read)
    return True


def status_summary(table: Any, *, include_health: bool = False) -> dict[str, Any]:
    threads = board_store.list_mail_threads(table)
    inbox = [t for t in threads if not is_archived_thread(t)]
    out = {
        "threadCount": len(inbox),
        "unreadCount": sum(1 for t in threads if counts_as_unread(t)),
        "domain": mail_domain(),
        "sendEnabled": sending_enabled(),
        "inboundAddress": inbound_address(),
    }
    if include_health:
        out["sendHealth"] = sending_health()
    return out


# ---------------------------------------------------------------------------
# Masked views for personas
# ---------------------------------------------------------------------------

def masked_thread(pseud: board_pii.Pseudonymizer, thread: dict[str, Any]) -> dict[str, Any]:
    return {
        "threadId": thread.get("threadId"),
        "mailbox": thread.get("mailbox"),
        "subject": pseud.mask_text(str(thread.get("subject") or "")),
        "participants": [pseud.alias_for_address(p) for p in (thread.get("participants") or [])],
        "lastFrom": pseud.alias_for_address(str(thread.get("lastFrom") or "")),
        "lastDirection": thread.get("lastDirection"),
        "lastMessageAt": thread.get("lastMessageAt"),
        "messageCount": thread.get("messageCount"),
        "unread": bool(thread.get("unread")),
        "hasAttachments": bool(thread.get("hasAttachments")),
        "snippet": pseud.mask_text(str(thread.get("snippet") or "")),
    }


def masked_message(pseud: board_pii.Pseudonymizer, message: dict[str, Any], *, text_limit: int = 4000) -> dict[str, Any]:
    sender = _g if isinstance(_g := message.get("from"), dict) else {}
    return {
        "messageId": message.get("messageId"),
        "direction": message.get("direction"),
        "from": pseud.alias_for_address(str(sender.get("address") or "")),
        "to": [pseud.alias_for_address(a) for a in (message.get("to") or [])],
        "cc": [pseud.alias_for_address(a) for a in (message.get("cc") or [])],
        "date": message.get("date"),
        "subject": pseud.mask_text(str(message.get("subject") or "")),
        "text": pseud.mask_text(str(message.get("text") or "")[:text_limit]),
        "attachments": [
            {k: (pseud.mask_text(str(v)) if k == "text" else v) for k, v in a.items() if k in ("name", "contentType", "size", "text")}
            for a in (message.get("attachments") or [])
            if isinstance(a, dict)
        ],
        # PDF text is not extracted; tell the persona which attachments it cannot read.
        "attachmentsSkipped": [str(n) for n in (message.get("attachmentsSkipped") or []) if n],
        "truncated": bool(message.get("truncated")),
    }


def masked_thread_detail(table: Any, thread_id: str) -> dict[str, Any] | None:
    detail = thread_detail(table, thread_id)
    if not detail:
        return None
    pseud = pseudonymizer(table)
    out = {
        "thread": masked_thread(pseud, detail["thread"]),
        "messages": [masked_message(pseud, m) for m in detail["messages"]],
    }
    pseud.save()
    return out


def digest_for_context(table: Any) -> dict[str, Any]:
    """Counts only (no subjects, no contacts) for the shared context pack."""
    threads = board_store.list_mail_threads(table)
    inbox = [t for t in threads if not is_archived_thread(t)]
    by_box: dict[str, int] = {}
    for t in threads:
        if counts_as_unread(t):
            box = str(t.get("mailbox") or "")
            by_box[box] = by_box.get(box, 0) + 1
    return {
        "threadCount": len(inbox),
        "unreadCount": sum(by_box.values()),
        "mailboxes": [{"address": k, "unreadCount": v} for k, v in sorted(by_box.items())],
    }


# ---------------------------------------------------------------------------
# Allow-list and recipients
# ---------------------------------------------------------------------------

def recipient_allowed(settings: dict[str, Any], address: str) -> bool:
    addr = board_pii.normalize_email(address)
    if not addr or "@" not in addr:
        return False
    if _is_own(addr):
        return True
    entries = (settings.get("tools") or {}).get("allowList") or []
    domain = addr.rsplit("@", 1)[1]
    return any(e == addr or e == f"@{domain}" for e in entries if isinstance(e, str))


def recipient_sourced(pseud: board_pii.Pseudonymizer, value: Any) -> bool:
    """True when the recipient is an alias or an own mailbox.

    Raw addresses are not sourced even if the seat just aliased them — that is
    how invented ``venue@district.hk`` recipients used to reach Approvals.
    """
    text = str(value or "").strip()
    if board_pii.ALIAS_RE.fullmatch(text):
        return isinstance(pseud.state.get("byAlias", {}).get(text), dict)
    addr = board_pii.normalize_email(text)
    if not addr:
        return False
    own = getattr(pseud, "own_domains", None)
    domains = {item for item in own if isinstance(item, str)} if isinstance(own, (set, list, tuple)) else set()
    return board_pii.is_own_address(addr, domains)


def recipient_values(values: Any) -> list[Any]:
    """Split a string ``to`` the same way ``resolve_recipients`` does."""
    if isinstance(values, str):
        return [v for v in re.split(r"[,;\s]+", values) if v]
    if isinstance(values, list):
        return list(values)
    return [values] if values else []


def resolve_recipients(pseud: board_pii.Pseudonymizer, values: Any) -> list[str]:
    """Aliases or addresses → real addresses; raises on unknown aliases."""
    values = recipient_values(values)
    if not values:
        return []
    out: list[str] = []
    for value in values:
        resolved = pseud.resolve(str(value))
        if not resolved:
            raise MailError(f"Unknown contact '{value}'. Use an alias from a thread you read, or a full address.")
        addr = board_pii.normalize_email(resolved)
        if not board_pii.EMAIL_RE.fullmatch(addr):
            raise MailError(f"'{value}' is not an email address.")
        if addr not in out:
            out.append(addr)
    if len(out) > BOARD_MAIL_MAX_RECIPIENTS:
        raise MailError(f"At most {BOARD_MAIL_MAX_RECIPIENTS} recipients per message.")
    return out


def resolve_mailbox(value: Any, *, partner: bool = False) -> str:
    """``billing`` or ``billing@siutindei.com`` → ``billing@siutindei.com``."""
    text = board_pii.normalize_email(str(value or ""))
    if not text:
        raise MailError("fromMailbox is required (e.g. hello@" + mail_domain() + ").")
    if "@" not in text:
        text = f"{text}@{mail_domain()}"
    if (not text.endswith(f"@{mail_domain()}") or text.startswith("unknown@")) and not (partner and text == "security@lx-software.com"):
        raise MailError("security@lx-software.com is only sent when sent_by is partner-key." if text == "security@lx-software.com" else f"Mail can only be sent from a {mail_domain()} mailbox.")
    if not board_pii.EMAIL_RE.fullmatch(text):
        raise MailError(f"'{value}' is not a valid mailbox.")
    return text


def _last_inbound(messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    for m in reversed(messages):
        if m.get("direction") == "in":
            return m
    return None


def outgoing_plan(table: Any, op: str, args: dict[str, Any], *, require_sourced: bool = True) -> dict[str, Any]:
    """Resolve what a write operation would send (real addresses; owner-facing).

    Returns ``{fromMailbox, to, cc, subject, text, inReplyTo, references, threadId}``.
    """
    pseud = pseudonymizer(table)
    body = pseud.unmask_text(str(args.get("body") or "").strip()[:BOARD_MAIL_BODY_MAX_CHARS])
    if op == "mail_send":
        raw_to = args.get("to")
        to = resolve_recipients(pseud, raw_to)
        if not to:
            raise MailError("At least one recipient is required.")
        subject = " ".join(str(args.get("subject") or "").split())[:BOARD_MAIL_SUBJECT_MAX_LEN]
        if not subject:
            raise MailError("subject is required.")
        from_mailbox = resolve_mailbox(args.get("fromMailbox"))
        if require_sourced:
            originals = recipient_values(raw_to)
            if any(value and not recipient_sourced(pseud, value) for value in originals):
                raise MailError("recipient not sourced")
        plan = {
            "fromMailbox": from_mailbox,
            "to": to,
            "cc": [],
            "subject": subject,
            "text": body,
            "inReplyTo": "",
            "references": [],
            "threadId": "",
        }
        pseud.save()
        return plan

    thread_id = str(args.get("threadId") or "").strip()
    detail = thread_detail(table, thread_id) if thread_id else None
    if not detail:
        raise MailError(f"Thread '{thread_id}' not found. Use mail_list_threads first.")
    thread, messages = detail["thread"], detail["messages"]
    last_in = _last_inbound(messages)
    last = messages[-1] if messages else None
    mailbox = str(thread.get("mailbox") or "")
    if mailbox.startswith("unknown@"):
        raise MailError("This thread's mailbox is unknown; use mail_send with an explicit fromMailbox.")
    subject = str(thread.get("subject") or "(no subject)")
    if op == "mail_reply":
        if not last_in:
            raise MailError("Nothing to reply to: this thread has no inbound message.")
        sender = _g if isinstance(_g := last_in.get("from"), dict) else {}
        to = [board_pii.normalize_email(str(sender.get("address") or ""))]
        if not to[0] or _is_own(to[0]):
            raise MailError("The last inbound message has no external sender to reply to.")
        cc = [a for a in (last_in.get("cc") or []) if a and not _is_own(a) and a not in to][: BOARD_MAIL_MAX_RECIPIENTS - 1]
        refs = [r for r in [str(last_in.get("inReplyTo") or ""), str(last_in.get("rfcMessageId") or "")] if r]
        plan = {
            "fromMailbox": mailbox,
            "to": to,
            "cc": cc,
            "subject": subject if subject.lower().startswith("re:") else f"Re: {subject}",
            "text": body,
            "inReplyTo": str(last_in.get("rfcMessageId") or ""),
            "references": refs,
            "threadId": thread_id,
        }
        pseud.save()
        return plan

    if op == "mail_forward":
        to = resolve_recipients(pseud, args.get("to"))
        if not to:
            raise MailError("At least one recipient is required.")
        if not last:
            raise MailError("This thread has no messages to forward.")
        sender = _g if isinstance(_g := last.get("from"), dict) else {}
        quoted = "\n".join(f"> {line}" for line in str(last.get("text") or "").splitlines()[:200])
        note = pseud.unmask_text(str(args.get("note") or "").strip()[:BOARD_MAIL_BODY_MAX_CHARS])
        text = (
            f"{note}\n\n" if note else ""
        ) + (
            f"---------- Forwarded message ----------\n"
            f"From: {sender.get('address') or ''}\n"
            f"Date: {last.get('date') or ''}\n"
            f"Subject: {last.get('subject') or subject}\n"
            f"To: {', '.join(last.get('to') or [])}\n\n{quoted}"
        )
        plan = {
            "fromMailbox": mailbox,
            "to": to,
            "cc": [],
            "subject": subject if subject.lower().startswith("fwd:") else f"Fwd: {subject}",
            "text": text,
            "inReplyTo": "",
            "references": [],
            "threadId": thread_id,
        }
        pseud.save()
        return plan
    raise MailError(f"Unknown mail operation {op}")


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------

def send_plan(table: Any, plan: dict[str, Any], *, sent_by: str, index: bool = True) -> dict[str, Any]:
    """Send through SES v2 and (unless ``index`` is false) index the outbound copy."""
    if not sending_enabled():
        raise MailError(
            "Email sending is switched off for this deployment (SiutindeiBoardMailSendingEnabled). "
            "The founder can send it manually from their mail client."
        )
    from_mailbox = resolve_mailbox(plan.get("fromMailbox"), partner=sent_by == "partner-key")
    to = [board_pii.normalize_email(a) for a in (plan.get("to") or []) if a]
    cc = [board_pii.normalize_email(a) for a in (plan.get("cc") or []) if a]
    if not to:
        raise MailError("At least one recipient is required.")
    text = str(plan.get("text") or "").strip()
    if not text:
        raise MailError("The message body is empty.")
    msg = EmailMessage()
    msg["From"] = formataddr(("LX Software Security" if from_mailbox == "security@lx-software.com" else "siutindei", from_mailbox))
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    # Header values are collapsed to one line: the email library rejects CR/LF
    # (ValueError) and a stray line break must never become an extra header.
    msg["Subject"] = _single_line(plan.get("subject"), BOARD_MAIL_SUBJECT_MAX_LEN) or "(no subject)"
    msg["Message-ID"] = make_msgid(domain=mail_domain())
    in_reply_to = _clean_msgid(plan.get("inReplyTo"))
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    references = " ".join(r for r in (_clean_msgid(x) for x in (plan.get("references") or [])) if r)
    if references:
        msg["References"] = references
    msg["X-Siutindei-Board"] = _single_line(sent_by, 80)
    msg.set_content(text)
    html_body = plan.get("html")
    if isinstance(html_body, str) and html_body.strip():
        msg.add_alternative(html_body.strip(), subtype="html")
    for att in plan.get("attachments") or []:
        if not isinstance(att, dict):
            continue
        payload = att.get("content")
        if not isinstance(payload, (bytes, bytearray)):
            continue
        filename = str(att.get("filename") or "attachment.bin")[:180]
        ctype = str(att.get("contentType") or "application/octet-stream")
        main, _, sub = ctype.partition("/")
        msg.add_attachment(
            bytes(payload),
            maintype=main or "application",
            subtype=sub or "octet-stream",
            filename=filename,
        )
    raw = msg.as_bytes()
    # FromEmailAddress must be the bare mailbox: SES authorizes SendRawEmail
    # against identity/<mailbox>, and a display-name form is a different
    # identity again. The stack policy therefore grants on Resource * with a
    # ses:FromAddress condition instead of guessing identity ARNs.
    try:
        response = _ses_client().send_email(
            FromEmailAddress=from_mailbox,
            Destination={"ToAddresses": to, "CcAddresses": cc},
            Content={"Raw": {"Data": raw}},
        )
    except Exception as exc:
        # Catch broader than botocore.ClientError: unit tests stub that class,
        # and any SES failure must become MailError instead of crashing approve.
        code, detail, resource = describe_ses_error(exc)
        _log_event(
            "error",
            tag="board_mail_send_failed",
            code=code,
            detail=detail,
            resource=resource,
            frm=from_mailbox,
            to=len(to),
        )
        raise MailError(f"SES refused to send ({code}): {detail}") from exc
    ses_message_id = str((response or {}).get("MessageId") or "")
    if not index:
        _log_event("info", tag="board_mail_sent", to=len(to), by=sent_by, indexed=False)
        return {
            "ok": True,
            "sesMessageId": ses_message_id,
            "threadId": None,
            "messageId": None,
            "from": from_mailbox,
            "to": to,
            "cc": cc,
            "subject": str(msg["Subject"]),
        }
    indexed = ingest_bytes(table, raw, direction="out", source=f"board:{sent_by}"[:80])
    if indexed.get("threadId"):
        board_store.set_mail_thread_unread(table, str(indexed["threadId"]), unread=False)
    _log_event("info", tag="board_mail_sent", to=len(to), thread=indexed.get("threadId"), by=sent_by)
    return {
        "ok": True,
        "sesMessageId": ses_message_id,
        "threadId": indexed.get("threadId"),
        "messageId": indexed.get("messageId"),
        "from": from_mailbox,
        "to": to,
        "cc": cc,
        "subject": str(msg["Subject"]),
    }


_SES_RESOURCE_RE = re.compile(r"on resource:?\s*'?(arn:[^'\s]+)")
SES_ERROR_DETAIL_MAX = 700


def describe_ses_error(exc: BaseException) -> tuple[str, str, str]:
    """``(code, message, resourceArn)`` from a boto3 error, kept long enough to read.

    The IAM deny text puts the resource ARN *after* the ~170-char role ARN, so a
    short cap hides the one field that says which identity SES checked.
    """
    resp = getattr(exc, "response", None)
    if not isinstance(resp, dict) and exc.args and isinstance(exc.args[0], dict):
        # Some test suites replace botocore's ClientError with a bare Exception
        # subclass; the error dict is then the first positional argument.
        resp = exc.args[0]
    err = resp.get("Error") if isinstance(resp, dict) else {}
    if not isinstance(err, dict):
        err = {}
    code = str(err.get("Code") or type(exc).__name__)
    detail = " ".join(str(err.get("Message") or exc).split())[:SES_ERROR_DETAIL_MAX]
    match = _SES_RESOURCE_RE.search(detail)
    return code, detail, match.group(1) if match else ""


SELFTEST_SUBJECT = "Siu Tin Dei board mail self-test"


def send_selftest(table: Any, to_address: str, *, sent_by: str) -> dict[str, Any]:
    """Send one plain message from ``hello@`` to the signed-in owner.

    Not indexed into the company mail, so a test never shows up in the
    board's thread list. Raises :class:`MailError` with the SES reason.
    """
    to = board_pii.normalize_email(to_address)
    if not to or not board_pii.EMAIL_RE.fullmatch(to):
        raise MailError("Your sign-in has no usable email address to send the test to.")
    now = _utc_iso_z(datetime.now(timezone.utc))
    plan = {
        "fromMailbox": "hello",
        "to": [to],
        "cc": [],
        "subject": SELFTEST_SUBJECT,
        "text": (
            "This is a test message from the Siu Tin Dei Executive Board mail sender.\n\n"
            f"Sent {now} from hello@{mail_domain()} through Amazon SES. "
            "If you can read this, DKIM, SPF and the sending policy are working.\n"
        ),
    }
    return send_plan(table, plan, sent_by=sent_by, index=False)


# ---------------------------------------------------------------------------
# Sending health (owner view)
# ---------------------------------------------------------------------------

HEALTH_CACHE_TTL_SECONDS = 600
_health_cache: tuple[float, dict[str, Any]] | None = None


def sending_health(*, force: bool = False) -> dict[str, Any]:
    """What SES says about our ability to send, for the Mail header.

    ``sendEnabled`` alone only mirrors the stack flag; a deploy can flip it
    while the identity is still unverified or the account is sandboxed.
    Cached for ten minutes; read failures are reported, never raised.
    """
    global _health_cache
    now = datetime.now(timezone.utc).timestamp()
    if not force and _health_cache and now - _health_cache[0] < HEALTH_CACHE_TTL_SECONDS:
        return _health_cache[1]
    checked_at = _utc_iso_z(datetime.now(timezone.utc))
    out: dict[str, Any] = {
        "checkedAt": checked_at,
        "identityVerified": None,
        "dkimStatus": None,
        "mailFromDomain": None,
        "mailFromStatus": None,
        "productionAccess": None,
        "errors": [],
    }
    if not sending_enabled():
        out["errors"].append("Sending is switched off (SiutindeiBoardMailSendingEnabled).")
        _health_cache = (now, out)
        return out
    client = _ses_client()
    try:
        ident = client.get_email_identity(EmailIdentity=mail_domain())
        out["identityVerified"] = bool(ident.get("VerifiedForSendingStatus"))
        dkim = ident.get("DkimAttributes") or {}
        out["dkimStatus"] = str(dkim.get("Status") or "") or None
        mail_from = _g if isinstance(_g := ident.get("MailFromAttributes"), dict) else {}
        out["mailFromDomain"] = str(mail_from.get("MailFromDomain") or "") or None
        out["mailFromStatus"] = str(mail_from.get("MailFromDomainStatus") or "") or None
    except Exception as exc:
        code, detail, _ = describe_ses_error(exc)
        out["errors"].append(f"GetEmailIdentity: {code}: {detail[:200]}")
    try:
        account = client.get_account()
        out["productionAccess"] = bool(account.get("ProductionAccessEnabled"))
        sending = account.get("SendQuota") or {}
        if sending:
            out["dailyQuota"] = int(sending.get("Max24HourSend") or 0)
            out["sentLast24h"] = int(sending.get("SentLast24Hours") or 0)
    except Exception as exc:
        code, detail, _ = describe_ses_error(exc)
        out["errors"].append(f"GetAccount: {code}: {detail[:200]}")
    _health_cache = (now, out)
    return out


# ---------------------------------------------------------------------------
# Tool operations (persona-facing, masked)
# ---------------------------------------------------------------------------

def op_list_mailboxes(ctx: Any, _args: dict[str, Any]) -> dict[str, Any]:
    listing = thread_list(ctx.table, limit=1)
    return {
        "domain": mail_domain(),
        "sendEnabled": sending_enabled(),
        "mailboxes": listing["mailboxes"],
    }


def op_list_threads(ctx: Any, args: dict[str, Any]) -> dict[str, Any]:
    try:
        limit = min(max(1, int(args.get("limit") or 15)), 30)
    except (TypeError, ValueError):
        limit = 15
    mailbox = str(args.get("mailbox") or "").strip()
    if mailbox and "@" not in mailbox:
        mailbox = f"{mailbox}@{mail_domain()}"
    listing = thread_list(
        ctx.table,
        mailbox=mailbox,
        query=str(args.get("query") or ""),
        unread_only=bool(args.get("unreadOnly")),
        limit=limit,
    )
    pseud = pseudonymizer(ctx.table)
    out = {
        "total": listing["total"],
        "items": [masked_thread(pseud, t) for t in listing["threads"]],
        "mailboxes": listing["mailboxes"],
    }
    pseud.save()
    return out


def op_get_thread(ctx: Any, args: dict[str, Any]) -> dict[str, Any]:
    thread_id = str(args.get("threadId") or "").strip()
    detail = masked_thread_detail(ctx.table, thread_id) if thread_id else None
    if not detail:
        return {"error": f"Thread '{thread_id}' not found. Use mail_list_threads to find thread ids."}
    return detail


def op_contact_history(ctx: Any, args: dict[str, Any]) -> dict[str, Any]:
    pseud = pseudonymizer(ctx.table)
    contact = pseud.resolve(str(args.get("contact") or ""))
    if not contact or "@" not in contact:
        return {"error": "Unknown contact alias. Use the alias exactly as shown in a thread (e.g. contact#3)."}
    threads = [t for t in board_store.list_mail_threads(ctx.table) if contact in (t.get("participants") or [])]
    out = {
        "contact": pseud.alias_for_address(contact),
        "threadCount": len(threads),
        "items": [masked_thread(pseud, t) for t in threads[:20]],
    }
    pseud.save()
    return out


def _op_write(op: str):
    def _run(ctx: Any, args: dict[str, Any]) -> dict[str, Any]:
        try:
            plan = outgoing_plan(ctx.table, op, args)
            sent = send_plan(ctx.table, plan, sent_by=f"{ctx.actor}:{ctx.persona_id}")
        except MailError as exc:
            return {"error": str(exc)}
        pseud = pseudonymizer(ctx.table)
        result = {
            **sent,
            "to": [pseud.alias_for_address(a) for a in sent["to"]],
            "cc": [pseud.alias_for_address(a) for a in sent["cc"]],
        }
        pseud.save()
        return result

    return _run


def validate_outgoing(ctx: Any, args: dict[str, Any], *, op: str) -> str | None:
    """Reason a mail write can never send (unknown alias, not an address, unsourced).

    Runs before a hold or Approval is created so the seat sees the problem on
    this step instead of a failed hold a day later.
    """
    try:
        outgoing_plan(ctx.table, op, args)
    except MailError as exc:
        return str(exc)
    return None


def act_guard(ctx: Any, args: dict[str, Any], *, op: str) -> str | None:
    """Reason an ``act``-level write must still go to the founder, or None."""
    try:
        plan = outgoing_plan(ctx.table, op, args)
    except MailError:
        return None  # the executor reports the error to the model
    blocked = [a for a in [*plan["to"], *plan["cc"]] if not recipient_allowed(ctx.settings, a)]
    if blocked:
        pseud = pseudonymizer(ctx.table)
        aliases = ", ".join(pseud.alias_for_address(a) for a in blocked)
        pseud.save()
        return f"recipient(s) {aliases} are not on the founder's allow-list"
    return None


def op_report_phishing(ctx: Any, args: dict[str, Any]) -> dict[str, Any]:
    """Create a now-priority action so the founder reviews a suspected phishing thread."""
    thread_id = str(args.get("threadId") or "").strip()
    if not thread_id:
        raise MailError("threadId is required")
    thread = board_store.get_mail_thread(ctx.table, thread_id)
    if not thread:
        raise MailError(f"thread {thread_id} not found")
    note = str(args.get("note") or args.get("reason") or "").strip()
    subject = str(thread.get("subject") or "(no subject)")[:120]
    for existing in board_store.list_actions(ctx.table):
        if existing.get("threadId") == thread_id and existing.get("status") == "open" and str(
            existing.get("title") or ""
        ).startswith("Phishing report:"):
            return {
                "ok": True,
                "actionId": existing.get("actionId"),
                "threadId": thread_id,
                "subject": subject,
                "duplicate": True,
            }
    now = _utc_iso_z(datetime.now(timezone.utc))
    doc: dict[str, Any] = {
        "actionId": board_store.new_id(),
        "title": f"Phishing report: {subject}"[:200],
        "detail": (note or f"CISO flagged mail thread {thread_id}.")[:800],
        "persona": getattr(ctx, "persona_id", None) or "ciso",
        "priority": "now",
        "effort": "S",
        "metric": "Thread reviewed and quarantined or cleared",
        "dependsOn": [],
        "status": "open",
        "note": "",
        "meetingId": getattr(ctx, "meeting_id", "") or "",
        # Only reachable after the founder approves (always_propose), like _board_add_action.
        "source": "approval",
        "reaffirmedByMeetingIds": [],
        "dueAt": None,
        "createdAt": now,
        "updatedAt": now,
        "threadId": thread_id,
    }
    board_store.put_action(ctx.table, doc)
    return {"ok": True, "actionId": doc["actionId"], "threadId": thread_id, "subject": subject}


def owner_preview_phishing(ctx: Any, args: dict[str, Any]) -> dict[str, Any]:
    thread_id = str(args.get("threadId") or "").strip()
    thread = board_store.get_mail_thread(ctx.table, thread_id) if thread_id else None
    if not thread:
        return {"error": f"thread {thread_id or '(missing)'} not found"}
    return {
        "kind": "phishing",
        "threadId": thread_id,
        "subject": str(thread.get("subject") or ""),
        "mailbox": str(thread.get("mailbox") or ""),
        "from": str(thread.get("lastFrom") or ""),
        "note": str(args.get("note") or args.get("reason") or ""),
    }


def owner_preview(ctx: Any, args: dict[str, Any], *, op: str) -> dict[str, Any] | None:
    """Unmasked rendering of what would be sent, for the Approvals card."""
    try:
        plan = outgoing_plan(ctx.table, op, args)
    except MailError as exc:
        return {"error": str(exc)}
    return {
        "kind": "email",
        "from": plan["fromMailbox"],
        "to": plan["to"],
        "cc": plan["cc"],
        "subject": plan["subject"],
        "text": plan["text"],
        "threadId": plan["threadId"],
        "sendEnabled": sending_enabled(),
    }
