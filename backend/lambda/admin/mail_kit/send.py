"""Hand a built message to SES.

The bare address is what SES authorises. The display name stays in the
MIME header. Building the message and calling SES both sit in the error
handler, so a notice that fails to send does not raise and the job that
raised it still finishes. The log line carries the catalogue id, the SES
id and the recipient count, never an address.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Callable

from mail_kit.build import build_mail, check_address, for_staging, mime_bytes
from mail_kit.model import CUSTOMER, BuiltMail, Delivery, MailKitError, Message
from mail_kit.textutil import clip, single_line

logger = logging.getLogger("mail_kit")
Log = Callable[[dict[str, object]], None]
_TAG = re.compile(r"^[A-Za-z0-9_-]{1,256}$")
_STAGING = "[staging] "
_SUBJECT_LIMIT = 120


@dataclass(frozen=True)
class SendResult:
    ok: bool
    skipped: str
    ses_message_id: str
    catalogue_id: str
    recipients: int
    detail: str = ""
    raw: bytes = b""
    error: str = ""


def send(
    built: BuiltMail,
    *,
    client: Any,
    production: bool,
    staging_to: str | None = None,
    configuration_set: str = "",
    email_tags: tuple[tuple[str, str], ...] = (),
    log: Log | None = None,
) -> SendResult:
    write = log or _default_log
    catalogue_id = built.message.catalogue_id
    try:
        return _deliver(
            built,
            client=client,
            production=production,
            staging_to=staging_to,
            configuration_set=configuration_set,
            email_tags=email_tags,
            write=write,
        )
    except MailKitError:
        _safe_log(write, {"level": "warning", "tag": "lx_mail_skipped", "id": catalogue_id, "reason": "invalid"})
        return SendResult(False, "invalid", "", catalogue_id, 0)
    except Exception as exc:
        return _failed(write, catalogue_id, exc)


def _deliver(
    built: BuiltMail,
    *,
    client: Any,
    production: bool,
    staging_to: str | None,
    configuration_set: str,
    email_tags: tuple[tuple[str, str], ...],
    write: Log,
) -> SendResult:
    catalogue_id = built.message.catalogue_id
    _check_environment(built.delivery.environment, production)
    subject = built.subject
    recipients = built.delivery.to
    mailing = built
    if not production:
        if built.message.template in CUSTOMER:
            staging = single_line(staging_to or "")
            if not staging:
                _safe_log(
                    write,
                    {"level": "info", "tag": "lx_mail_skipped", "id": catalogue_id, "reason": "no staging address"},
                )
                return SendResult(False, "no staging address", "", catalogue_id, 0)
            check_address(staging, "Staging")
            recipients = (staging,)
            message, delivery = for_staging(built.message, built.delivery)
            mailing = build_mail(message, delivery, staging_copy=True)
        subject = clip(_STAGING + subject, _SUBJECT_LIMIT)
    raw = mime_bytes(mailing, subject=subject, to=recipients)
    destination: dict[str, list[str]] = {"ToAddresses": list(recipients)}
    if mailing.delivery.cc:
        destination["CcAddresses"] = list(mailing.delivery.cc)
    payload: dict[str, Any] = {
        "FromEmailAddress": mailing.delivery.from_address,
        "Destination": destination,
        "Content": {"Raw": {"Data": raw}},
    }
    if mailing.reply_to:
        payload["ReplyToAddresses"] = [mailing.reply_to]
    if configuration_set:
        name = single_line(configuration_set)
        if not _TAG.fullmatch(name):
            raise MailKitError("The configuration set name is not valid.")
        payload["ConfigurationSetName"] = name
    if email_tags:
        payload["EmailTags"] = [_tag(name, value) for name, value in email_tags]
    response = client.send_email(**payload)
    ses_id = ""
    if isinstance(response, dict):
        ses_id = str(response.get("MessageId") or "")
    copies = len(recipients) + len(mailing.delivery.cc)
    _safe_log(write, {"level": "info", "tag": "lx_mail_sent", "id": catalogue_id, "ses": ses_id, "to": copies})
    return SendResult(True, "", ses_id, catalogue_id, copies, raw=raw)


def submit(
    message: Message,
    delivery: Delivery,
    *,
    client: Any,
    production: bool,
    log: Log | None = None,
    staging_to: str | None = None,
    configuration_set: str = "",
    email_tags: tuple[tuple[str, str], ...] = (),
) -> SendResult:
    """Build and send. A bad message is a result, the same as a SES refusal."""
    write = log or _default_log
    catalogue_id = message.catalogue_id
    try:
        built = build_mail(message, delivery)
    except MailKitError:
        _safe_log(write, {"level": "warning", "tag": "lx_mail_skipped", "id": catalogue_id, "reason": "invalid"})
        return SendResult(False, "invalid", "", catalogue_id, 0, error="invalid")
    except Exception as exc:
        return _failed(write, catalogue_id, exc)
    return send(
        built,
        client=client,
        production=production,
        staging_to=staging_to,
        configuration_set=configuration_set,
        email_tags=email_tags,
        log=write,
    )


def _failed(write: Log, catalogue_id: str, exc: BaseException) -> SendResult:
    code = _error_code(exc)
    _safe_log(write, {"level": "error", "tag": "lx_mail_failed", "id": catalogue_id, "error": code})
    detail = " ".join(str(exc).split())[:700]
    return SendResult(False, "", "", catalogue_id, 0, detail, error=code)


def _error_code(exc: BaseException) -> str:
    """SES error code, or the exception type. Never an address."""
    response = getattr(exc, "response", None)
    code = ""
    if isinstance(response, dict):
        err = response.get("Error")
        if isinstance(err, dict):
            code = str(err.get("Code") or "")
    code = "".join(code.split())
    if code and "@" not in code and code.isascii() and len(code) <= 64:
        return code
    return type(exc).__name__


def _tag(name: str, value: str) -> dict[str, str]:
    cleaned_name = single_line(name)
    cleaned_value = single_line(value)
    if not _TAG.fullmatch(cleaned_name) or not _TAG.fullmatch(cleaned_value):
        raise MailKitError("An email tag is letters, digits, underscores and dashes.")
    return {"Name": cleaned_name, "Value": cleaned_value}


def _check_environment(environment: str, production: bool) -> None:
    label = single_line(environment)
    if production and label != "production":
        raise MailKitError("A production send must be marked production.")
    if not production and label == "production":
        raise MailKitError("A staging send must not be marked production.")


def _safe_log(write: Log, note: dict[str, object]) -> None:
    try:
        write(note)
    except Exception:
        logger.warning("mail_kit log failed")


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
