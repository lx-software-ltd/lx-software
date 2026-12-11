"""LinkedIn notices as kit messages. The sentences are the ones the jobs send today."""

from __future__ import annotations

from dataclasses import dataclass

from mail_kit.model import Action, Delivery, Headline, Message, Paragraph, Quote, Severity, Template
from mail_kit.subjects import internal_subject
from mail_outbound import deliver, environment_name

_HTTPS = "https://"


@dataclass(frozen=True)
class Notice:
    catalogue_id: str
    severity: str
    subject: str
    body: str
    headline: str
    paragraphs: tuple[str, ...] = ()
    quote: str = ""
    action_label: str = ""
    action_url: str = ""
    job_id: str = ""


def drafts_ready(count: int, url: str) -> Notice:
    noun = "draft" if count == 1 else "drafts"
    verb = "is" if count == 1 else "are"
    headline = f"{count} new {noun} {verb} waiting for review."
    return _notice(
        catalogue_id="lx.linkedin.drafts-ready",
        severity="info",
        subject=internal_subject("LX Software", "LinkedIn", f"{count} {noun} ready for review"),
        headline=headline,
        action_label="Review the drafts",
        action_url=url,
        job_id="weekly-plan",
    )


def publish_reminder(cause: str, *, failure: str, hook: str, url: str, post_id: str) -> Notice:
    if cause == "reconnect":
        return _notice(
            catalogue_id="lx.linkedin.publish-failed",
            severity="failure",
            subject=internal_subject("LX Software", "LinkedIn", "post failed to publish"),
            headline="Reconnect LinkedIn in Settings. This post stays approved.",
            paragraphs=_hook(hook),
            quote=f"Automatic posting failed: {failure}",
            action_label="Open the post",
            action_url=url,
            job_id=post_id,
        )
    if cause == "failed":
        return _notice(
            catalogue_id="lx.linkedin.publish-failed",
            severity="failure",
            subject=internal_subject("LX Software", "LinkedIn", "post failed to publish"),
            headline="It will be tried again. You can also use the share box and mark it posted.",
            paragraphs=_hook(hook),
            quote=f"Automatic posting failed: {failure}",
            action_label="Open the post",
            action_url=url,
            job_id=post_id,
        )
    if cause == "not_connected":
        headline = "LinkedIn is not connected, so this post was not published. Connect it, or use the share box."
    elif cause == "stale":
        headline = (
            "This slot is more than three hours old, so it was not posted automatically. "
            "Open it, use the share box, then mark it posted."
        )
    else:
        headline = "This post is due. Open it, use the share box, then mark it posted."
    return _notice(
        catalogue_id="lx.linkedin.post-due",
        severity="warning",
        subject=internal_subject("LX Software", "LinkedIn", "post due"),
        headline=headline,
        paragraphs=_hook(hook),
        action_label="Open the post",
        action_url=url,
        job_id=post_id,
    )


def retries_stopped(*, failure: str, hook: str, url: str, post_id: str) -> Notice:
    paragraphs = [
        "Automatic posting failed three times and will not be tried again. Use the share box and mark it posted."
    ]
    if failure.strip():
        paragraphs.append(failure.strip())
    paragraphs.extend(_hook(hook))
    return _notice(
        catalogue_id="lx.linkedin.retries-stopped",
        severity="failure",
        subject=internal_subject("LX Software", "LinkedIn", "post stopped retrying"),
        headline=paragraphs[0],
        paragraphs=tuple(paragraphs[1:]),
        action_label="Open the post",
        action_url=url,
        job_id=post_id,
    )


def deliver_notice(to_address: str, notice: Notice, *, from_address: str) -> bool:
    blocks: list[Headline | Paragraph | Quote | Action] = [Headline(notice.headline)]
    for paragraph in notice.paragraphs:
        if paragraph:
            blocks.append(Paragraph(paragraph))
    if notice.quote:
        blocks.append(Quote(notice.quote))
    url = notice.action_url.strip()
    if url.startswith(_HTTPS) and " " not in url:
        blocks.append(Action(notice.action_label or "Open", url))
    elif url:
        blocks.append(Paragraph(url))
    message = Message(
        catalogue_id=notice.catalogue_id,
        template=Template.NOTICE,
        brand="lx-software",
        blocks=tuple(blocks),
        subject=notice.subject,
        severity=_severity(notice.severity),
        area="LinkedIn",
        job_id=notice.job_id,
    )
    delivery = Delivery(
        from_address=from_address,
        from_name="LX Software LinkedIn",
        to=(to_address,),
        environment=environment_name(),
    )
    return deliver(message, delivery).ok


def _notice(
    *,
    catalogue_id: str,
    severity: str,
    subject: str,
    headline: str,
    paragraphs: tuple[str, ...] = (),
    quote: str = "",
    action_label: str = "",
    action_url: str = "",
    job_id: str = "",
) -> Notice:
    parts = [headline, *paragraphs]
    if quote:
        parts.append(quote)
    if action_url:
        parts.append(action_url)
    body = "\n\n".join(part for part in parts if part) + "\n"
    return Notice(
        catalogue_id=catalogue_id,
        severity=severity,
        subject=subject,
        body=body,
        headline=headline,
        paragraphs=paragraphs,
        quote=quote,
        action_label=action_label,
        action_url=action_url,
        job_id=job_id,
    )


def _hook(hook: str) -> tuple[str, ...]:
    text = hook.strip()
    return (text,) if text else ()


def _severity(name: str) -> Severity:
    return {"info": Severity.INFO, "warning": Severity.WARNING, "failure": Severity.FAILURE}[name]
