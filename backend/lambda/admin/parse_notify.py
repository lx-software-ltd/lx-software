"""Email the operator when a statement parse job succeeds or fails.

Uses SES v2. Empty ``STATEMENT_PARSE_NOTIFY_EMAIL`` disables sending.
SES failures must never change the job outcome.
"""

from __future__ import annotations

import os
from typing import Any

import boto3
from contract_constants import STATEMENT_BOOK_LABELS

_OWNER_LABELS = {
    "hillmarton": "32 Hillmarton",
    "morrison": "The Morrison",
    **STATEMENT_BOOK_LABELS,
}

_SOURCE_LABELS = {
    "inbound_mail": "inbound email",
    "api": "admin upload",
}

# Keep the SES body readable when a statement yields dozens of rows.
_INGESTED_LINES_IN_EMAIL = 40
_INGESTED_DESCRIPTION_MAX = 120

_sesv2: Any = None


def _ses_client() -> Any:
    global _sesv2
    if _sesv2 is None:
        _sesv2 = boto3.client("sesv2")
    return _sesv2


def reset_ses_client_for_tests() -> None:
    global _sesv2
    _sesv2 = None


def notify_recipients() -> list[str]:
    raw = (os.environ.get("STATEMENT_PARSE_NOTIFY_EMAIL") or "").strip()
    if not raw:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for part in raw.split(","):
        addr = part.strip()
        if addr.count("@") != 1 or addr.startswith("@") or addr.endswith("@"):
            continue
        key = addr.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(addr)
    return out


def notify_from_address() -> str:
    explicit = (os.environ.get("STATEMENT_PARSE_NOTIFY_FROM") or "").strip()
    if explicit and "@" in explicit:
        return explicit
    domain = (os.environ.get("INBOUND_MAIL_DOMAIN") or "inbound.lx-software.com").strip()
    return f"statements@{domain}"


def owner_display_label(house: str) -> str:
    key = (house or "").strip()
    return _OWNER_LABELS.get(key, key or "Unknown")


def source_display_label(source: str) -> str:
    key = (source or "").strip()
    return _SOURCE_LABELS.get(key, key or "unknown")


def _file_names(doc: dict[str, Any]) -> list[str]:
    raw = doc.get("s3Keys")
    keys: list[str] = []
    if isinstance(raw, list):
        keys = [str(x).strip() for x in raw if isinstance(x, str) and str(x).strip()]
    if not keys:
        sk = doc.get("s3Key")
        if isinstance(sk, str) and sk.strip():
            keys = [sk.strip()]
    names: list[str] = []
    for key in keys:
        base = key.rsplit("/", 1)[-1]
        if base.startswith("00_") or (len(base) > 3 and base[2] == "_" and base[:2].isdigit()):
            names.append(base[3:])
        else:
            names.append(base)
    return names


def _repeated_filename_lines(doc: dict[str, Any]) -> list[str]:
    """Operator notes when a parsed file reused a filename or an exact S3 key."""
    raw_names = doc.get("duplicateBasenames")
    names = (
        [name for name in raw_names if isinstance(name, str) and name.strip()] if isinstance(raw_names, list) else []
    )
    raw_skipped = doc.get("skippedExistingAssetKeys")
    skipped = (
        [key for key in raw_skipped if isinstance(key, str) and key.strip()] if isinstance(raw_skipped, list) else []
    )
    if not names and not skipped:
        return []
    lines: list[str] = []
    if names:
        lines.append("Repeated filename: " + ", ".join(names))
        content = str(doc.get("duplicateBasenameContent") or "")
        if content == "same":
            lines.append(
                "The file matches an earlier import (same size and S3 etag). "
                "New lines may repeat amounts already recorded."
            )
        elif content == "different":
            lines.append("The file size or S3 etag differs from the earlier import.")
        else:
            lines.append("The earlier copy could not be compared.")
    if skipped:
        lines.append("This exact file is already linked to a statement line, so no new lines were added.")
    return lines


def _format_money(amount: Any) -> str:
    try:
        return f"{float(amount):.2f}"
    except (TypeError, ValueError):
        return "?"


def _format_line_date(date_utc: Any) -> str:
    text = str(date_utc or "").strip()
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return text[:10]
    return text or "?"


def _format_ingested_line(row: dict[str, Any]) -> str:
    description = str(row.get("description") or "").strip() or "(no description)"
    if len(description) > _INGESTED_DESCRIPTION_MAX:
        description = description[: _INGESTED_DESCRIPTION_MAX - 1] + "…"
    line_type = str(row.get("type") or "").strip() or "?"
    currency = str(row.get("currency") or "").strip() or "?"
    return (
        f"{_format_line_date(row.get('dateUtc'))} · {line_type} · "
        f"{currency} {_format_money(row.get('grossAmount'))} · {description}"
    )


def notice_for(doc: dict[str, Any]) -> tuple[Any, Any] | None:
    """The kit message for a terminal parse job, or ``None``."""
    from mail_kit.model import Action, Delivery, Facts, Headline, Message, Quote, Section, Severity, Template
    from mail_kit.subjects import internal_subject
    from mail_outbound import environment_name

    status = str(doc.get("status") or "").strip()
    if status not in ("succeeded", "failed"):
        return None
    label = owner_display_label(str(doc.get("house") or "").strip())
    reference = label.replace("[", "").replace("]", "").strip() or "statement"
    job_id = str(doc.get("jobId") or "").strip() or "unknown"
    source = source_display_label(str(doc.get("source") or ""))
    files = _file_names(doc)
    origin = (os.environ.get("ADMIN_WEB_ORIGIN") or "https://admin.lx-software.com").rstrip("/")
    succeeded = status == "succeeded"
    outcome = "succeeded" if succeeded else "failed"
    rows = [("Entity", label), ("Job", job_id), ("Source", source)]
    blocks: list[Any] = [
        Headline(f"A statement parse job {outcome}."),
        Facts(rows=tuple(rows)),
        Section("Files:", tuple(files)) if files else Section("Files: (none recorded)", ()),
    ]
    if succeeded:
        try:
            added = int(doc.get("addedLines") or 0)
        except (TypeError, ValueError):
            added = 0
        blocks.append(Section(f"Lines added: {added}", ()))
        ingested = _ingested_lines(doc)
        if ingested:
            blocks.append(Section("Ingested lines:", tuple(ingested)))
        blocks.extend(Section(line, ()) for line in _repeated_filename_lines(doc))
    else:
        err = str(doc.get("errorMessage") or "Statement parse failed").strip()
        blocks.append(Quote(f"Error: {err}"))
    if origin.startswith("https://") and " " not in origin:
        blocks.append(Action("Open admin", origin))
    message = Message(
        catalogue_id="lx.statements.parse-result",
        template=Template.NOTICE,
        brand="lx-software",
        blocks=tuple(blocks),
        subject=internal_subject("LX Software", "Statements", f"parse {outcome}", reference),
        severity=Severity.SUCCESS if succeeded else Severity.FAILURE,
        area="Statements",
        job_id=job_id[:80],
    )
    delivery = Delivery(
        from_address=notify_from_address(),
        from_name="LX Software Statements",
        to=("operator@example.com",),
        environment=environment_name(),
    )
    return message, delivery


def _ingested_lines(doc: dict[str, Any]) -> list[str]:
    raw = doc.get("addedLineSummaries")
    if not isinstance(raw, list):
        return []
    summaries = [row for row in raw if isinstance(row, dict)]
    if not summaries:
        return []
    try:
        added = int(doc.get("addedLines") or 0)
    except (TypeError, ValueError):
        added = len(summaries)
    shown = summaries[:_INGESTED_LINES_IN_EMAIL]
    lines = [_format_ingested_line(row) for row in shown]
    remaining = max(added, len(summaries)) - len(shown)
    if remaining > 0:
        lines.append(f"… and {remaining} more")
    return lines


def build_parse_notify_message(doc: dict[str, Any]) -> tuple[str, str] | None:
    """Return ``(subject, body)`` for a terminal parse job, or ``None``."""
    from mail_kit.build import build_mail

    pair = notice_for(doc)
    if pair is None:
        return None
    built = build_mail(*pair)
    return built.subject, built.text


def notify_parse_job_outcome(doc: dict[str, Any]) -> bool:
    """Send a success/failure email when notify is configured. Never raises."""
    from dataclasses import replace

    from http_common import _log_event
    from mail_outbound import deliver

    recipients = notify_recipients()
    if not recipients:
        return False
    pair = notice_for(doc)
    if pair is None:
        return False
    message, delivery = pair
    result = deliver(message, replace(delivery, to=tuple(recipients)), client=_ses_client())
    job_id = str(doc.get("jobId") or "")[:64]
    if result.ok:
        _log_event(
            "info",
            tag="parse_job_notify_sent",
            job_id=job_id,
            status=str(doc.get("status") or ""),
            recipients=len(recipients),
        )
    else:
        _log_event(
            "warning",
            tag="parse_job_notify_send_failed",
            job_id=job_id,
            error=result.error or result.skipped or "send_failed",
        )
    return result.ok
