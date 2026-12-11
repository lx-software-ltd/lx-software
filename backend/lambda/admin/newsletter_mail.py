"""Newsletter confirm and issue through the mail kit."""

from __future__ import annotations

from typing import Any

from mail_kit.model import Action, Delivery, Headline, Message, Paragraph, Section, Template
from mail_kit.textutil import clip, single_line
from mail_outbound import deliver, environment_name

_HELLO = "hello"


def from_address() -> str:
    import board_newsletter

    return board_newsletter.from_address()


def confirm_message(url: str, lang: str) -> tuple[Message, Delivery]:
    chinese = lang.startswith("zh")
    locale = "zh-HK" if chinese else "en"
    subject = "確認訂閱小天地清單" if chinese else "Confirm your Siu Tin Dei list"
    headline = "確認訂閱" if chinese else "Confirm your Siu Tin Dei list"
    paragraph = (
        "請按下面的按鈕。如果你沒有要求訂閱，可以不理這封信。"
        if chinese
        else "Press the button to start receiving the list. If you did not ask for it, you can ignore this message."
    )
    label = "確認訂閱" if chinese else "Confirm"
    why = "因為你要求訂閱清單" if chinese else "because you asked to join the list"
    message = Message(
        catalogue_id="lx.newsletter.confirm",
        template=Template.ACCOUNT,
        brand="siutindei",
        locale=locale,
        subject=subject,
        why=why,
        blocks=(Headline(headline), Paragraph(paragraph), Action(label, url)),
    )
    delivery = Delivery(
        from_address=from_address(),
        from_name="Siu Tin Dei",
        to=("operator@example.com",),
        reply_to=_hello(),
        environment=environment_name(),
    )
    return message, delivery


def issue_blocks(markdown: str, fallback: str) -> tuple[Paragraph | Section, ...]:
    sections: list[tuple[str, list[str]]] = []
    title = ""
    lines: list[str] = []
    for raw in markdown.splitlines():
        if raw.startswith("# "):
            continue
        if raw.startswith("## "):
            if title or any(item.strip() for item in lines):
                sections.append((title, lines))
            title = raw[3:].strip()
            lines = []
            continue
        lines.append(raw)
    if title or any(item.strip() for item in lines):
        sections.append((title, lines))
    blocks: list[Paragraph | Section] = []
    for heading, body_lines in sections:
        cleaned = [line[2:] if line.startswith("- ") else line.rstrip() for line in body_lines if line.strip()]
        if heading:
            blocks.append(Section(heading, tuple(cleaned) if cleaned else (heading,)))
        elif cleaned:
            blocks.append(Paragraph("\n".join(cleaned)))
    if not blocks:
        blocks.append(Paragraph(fallback.strip() or "Siu Tin Dei update"))
    return tuple(blocks)


def issue_message(
    *,
    subject: str,
    body: str,
    list_name: str,
    unsubscribe_url: str,
    to: str,
) -> tuple[Message, Delivery]:
    heading = single_line(subject).replace("[", "").replace("]", "").replace("!", "")
    if not heading:
        heading = f"Siu Tin Dei {list_name} update"
    message = Message(
        catalogue_id="lx.newsletter.issue",
        template=Template.NEWSLETTER,
        brand="siutindei",
        subject=clip(heading, 120),
        why="because you confirmed this list",
        blocks=issue_blocks(body, heading),
    )
    delivery = Delivery(
        from_address=from_address(),
        from_name="Siu Tin Dei",
        to=(to,),
        reply_to=_hello(),
        environment=environment_name(),
        unsubscribe_url=unsubscribe_url,
    )
    return message, delivery


def send_confirm(table: Any, email: str, url: str, lang: str, *, client: Any) -> bool:
    from dataclasses import replace

    import board_newsletter

    message, delivery = confirm_message(url, lang)
    result = deliver(
        message,
        replace(delivery, to=(email,)),
        client=client,
        index_table=table,
        sent_by="newsletter-confirm",
        configuration_set=board_newsletter.CONFIG_SET,
    )
    return result.ok


def send_issue_copy(
    *,
    email: str,
    subject: str,
    body: str,
    list_name: str,
    unsubscribe_url: str,
    issue_id: str,
    client: Any,
) -> bool:
    from dataclasses import replace

    import board_newsletter

    message, delivery = issue_message(
        subject=subject,
        body=body,
        list_name=list_name,
        unsubscribe_url=unsubscribe_url,
        to=email,
    )
    result = deliver(
        message,
        replace(delivery, to=(email,)),
        client=client,
        configuration_set=board_newsletter.CONFIG_SET,
        email_tags=(("issueId", str(issue_id)[:256]),),
    )
    return result.ok


def _hello() -> str:
    import board_mail

    return f"{_HELLO}@{board_mail.mail_domain()}"
