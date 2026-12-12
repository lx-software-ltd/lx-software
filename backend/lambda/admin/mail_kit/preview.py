"""Write customer previews the mail-preview action can check.

Each file is the MIME ``send`` would hand to SES in staging. The
recipient is the placeholder. Internal mail is refused.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from email import message_from_bytes
from email.policy import default
from pathlib import Path
from typing import Any

from mail_kit.build import build_mail
from mail_kit.model import CUSTOMER, Delivery, MailKitError, Message
from mail_kit.send import send

PLACEHOLDER = "preview@example.com"
_STAGING_PREFIX = "[staging] "


@dataclass(frozen=True)
class Preview:
    variant: str
    message: Message
    delivery: Delivery


class _Capture:
    """Records the SES request and returns a fake id. Nothing is sent."""

    def __init__(self) -> None:
        self.request: dict[str, Any] | None = None

    def send_email(self, **kwargs: Any) -> dict[str, str]:
        self.request = kwargs
        return {"MessageId": "preview"}


def export(previews: list[Preview], out_dir: Path, *, product: str) -> None:
    """Write one ``.eml`` per preview and ``manifest.json``."""
    if not product or not product.strip():
        raise MailKitError("The product name is missing.")
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for preview in previews:
        name, production_subject, raw = _one(preview)
        if name in seen:
            raise MailKitError("Two previews share a file name.")
        seen.add(name)
        (directory / name).write_bytes(raw)
        rows.append(
            {
                "file": name,
                "catalogue_id": preview.message.catalogue_id,
                "variant": preview.variant,
                "locale": preview.message.locale,
                "template": preview.message.template.value,
                "production_subject": production_subject,
            }
        )
    payload = {"version": 1, "product": product, "messages": rows}
    (directory / "manifest.json").write_text(
        json.dumps(payload, indent=2) + "\n",
        encoding="utf-8",
    )


def _one(preview: Preview) -> tuple[str, str, bytes]:
    message = preview.message
    if message.template not in CUSTOMER:
        raise MailKitError("Internal mail is not a preview.")
    name = _file_name(message.catalogue_id, preview.variant)
    delivery = replace(preview.delivery, environment="staging")
    built = build_mail(message, delivery)
    result = send(
        built,
        client=_Capture(),
        production=False,
        staging_to=PLACEHOLDER,
    )
    if not result.ok or not result.raw:
        raise MailKitError("The preview was not sent.")
    parsed = message_from_bytes(result.raw, policy=default)
    subject = str(parsed.get("Subject", ""))
    if not subject.startswith(_STAGING_PREFIX):
        raise MailKitError("The preview subject has no staging prefix.")
    return name, subject[len(_STAGING_PREFIX) :], result.raw


def _file_name(catalogue_id: str, variant: str) -> str:
    name = f"{catalogue_id}--{variant}.eml"
    if not catalogue_id or not variant or Path(name).name != name:
        raise MailKitError("The preview file name is not valid.")
    return name
