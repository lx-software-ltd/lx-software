"""Hand a built message to SES.

The bare address is what SES authorises. The display name stays in the
MIME header. A notice that fails to send does not raise, so the job that
raised it still finishes. The log line carries the catalogue id, the SES
id and the recipient count, never an address.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Callable

from mail_kit.build import mime_bytes
from mail_kit.model import CUSTOMER, BuiltMail
from mail_kit.textutil import single_line

logger = logging.getLogger("mail_kit")
Log = Callable[[dict[str, object]], None]


@dataclass(frozen=True)
class SendResult:
    ok: bool
    skipped: str
    ses_message_id: str
    catalogue_id: str
    recipients: int


def send(
    built: BuiltMail,
    *,
    client: Any,
    production: bool,
    staging_to: str | None = None,
    log: Log | None = None,
) -> SendResult:
    write = log or _default_log
    catalogue_id = built.message.catalogue_id
    subject = built.subject
    recipients = built.delivery.to
    if built.message.template in CUSTOMER and not production:
        staging = single_line(staging_to or "")
        if not staging:
            write({"level": "info", "tag": "lx_mail_skipped", "id": catalogue_id, "reason": "no staging address"})
            return SendResult(False, "no staging address", "", catalogue_id, 0)
        subject = "[staging] " + subject
        recipients = (staging,)
    raw = mime_bytes(built, subject=subject, to=recipients)
    payload: dict[str, Any] = {
        "FromEmailAddress": built.delivery.from_address,
        "Destination": {"ToAddresses": list(recipients)},
        "Content": {"Raw": {"Data": raw}},
    }
    if built.reply_to:
        payload["ReplyToAddresses"] = [built.reply_to]
    try:
        response = client.send_email(**payload)
    except Exception as exc:
        write({"level": "error", "tag": "lx_mail_failed", "id": catalogue_id, "error": type(exc).__name__})
        return SendResult(False, "", "", catalogue_id, 0)
    ses_id = str((response or {}).get("MessageId") or "")
    write({"level": "info", "tag": "lx_mail_sent", "id": catalogue_id, "ses": ses_id, "to": len(recipients)})
    return SendResult(True, "", ses_id, catalogue_id, len(recipients))


def _default_log(note: dict[str, object]) -> None:
    level = str(note.get("level") or "info")
    payload = {key: value for key, value in note.items() if key != "level" and value is not None}
    line = json.dumps(payload, default=str)
    if level == "error":
        logger.error(line)
    elif level == "warning":
        logger.warning(line)
    else:
        logger.info(line)
