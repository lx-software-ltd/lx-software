"""Send one kit message.

This stack is production unless ``MAIL_ENVIRONMENT`` is ``staging``.
Staging keeps internal recipients and prefixes the subject. Customer
mail goes to ``MAIL_STAGING_TO`` or is skipped. The bare address is
what SES sees. A caller that passes a table also indexes the outbound
copy, the way ``board_mail.send_plan`` did.
"""

from __future__ import annotations

import os
from typing import Any

from mail_kit.model import Delivery, Message
from mail_kit.send import SendResult, submit

_ses: Any = None


def is_production() -> bool:
    return os.environ.get("MAIL_ENVIRONMENT", "production").strip().lower() != "staging"


def environment_name() -> str:
    return "production" if is_production() else "staging"


def staging_address() -> str:
    return (os.environ.get("MAIL_STAGING_TO") or "").strip()


def ses_client() -> Any:
    global _ses
    if _ses is None:
        import boto3

        _ses = boto3.client("sesv2")
    return _ses


def reset_ses_client_for_tests() -> None:
    global _ses
    _ses = None


def deliver(
    message: Message,
    delivery: Delivery,
    *,
    client: Any | None = None,
    index_table: Any = None,
    sent_by: str = "",
    configuration_set: str = "",
    email_tags: tuple[tuple[str, str], ...] = (),
    staging_to: str | None = None,
) -> SendResult:
    """Build, send, and optionally index. Does not raise."""
    result = submit(
        message,
        delivery,
        client=client or ses_client(),
        production=is_production(),
        staging_to=staging_address() if staging_to is None else staging_to,
        configuration_set=configuration_set,
        email_tags=email_tags,
    )
    if result.ok and result.raw and index_table is not None:
        import board_mail

        try:
            board_mail.ingest_bytes(index_table, result.raw, direction="out", source=f"board:{sent_by}"[:80])
        except Exception as exc:
            board_mail._log_event(
                "warning",
                tag="board_mail_index_failed",
                id=message.catalogue_id,
                error=type(exc).__name__,
            )
    return result
