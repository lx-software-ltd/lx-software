"""Write customer previews the mail-preview action can check.

Each file is the MIME ``send`` would hand to SES in staging. The
recipient is the placeholder. Internal mail is refused.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

from mail_kit.build import build_mail
from mail_kit.model import CUSTOMER, Delivery, MailKitError, Message
from mail_kit.send import send

PLACEHOLDER = "preview@example.com"


@dataclass(frozen=True)
class Preview:
    variant: str
    message: Message
    delivery: Delivery


class _Capture:
    """Stands in for SES. Nothing is sent."""

    def send_email(self, **_kwargs: object) -> dict[str, str]:
        return {"MessageId": "preview"}


def _quiet(_note: dict[str, object]) -> None:
    """Drop the send log. A preview does not go out."""
    return


def export(previews: list[Preview], out_dir: Path, *, product: str) -> None:
    """Write one ``.eml`` per preview and ``manifest.json``."""
    if not product or not product.strip():
        raise MailKitError("The product name is missing.")
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    prepared: list[tuple[str, str, bytes, Preview]] = []
    seen: set[str] = set()
    for preview in previews:
        item = _one(preview)
        if item[0] in seen:
            raise MailKitError("Two previews share a file name.")
        seen.add(item[0])
        prepared.append(item)
    _clear(directory)
    rows: list[dict[str, str]] = []
    for name, production_subject, raw, preview in prepared:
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


def _one(preview: Preview) -> tuple[str, str, bytes, Preview]:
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
        log=_quiet,
    )
    if not result.ok or not result.raw:
        raise MailKitError("The preview was not sent.")
    return name, built.subject, result.raw, preview


def _clear(directory: Path) -> None:
    """Drop an earlier run so a file it wrote cannot fail the next one."""
    for path in directory.glob("*.eml"):
        path.unlink()
    manifest = directory / "manifest.json"
    if manifest.is_file():
        manifest.unlink()


def _file_name(catalogue_id: str, variant: str) -> str:
    name = f"{catalogue_id}--{variant}.eml"
    if not catalogue_id or not variant or Path(name).name != name:
        raise MailKitError("The preview file name is not valid.")
    return name
