"""Turn a message into an ordered list of pieces both renderers share."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

from mail_kit.brands import SEVERITY_WORD, Brand
from mail_kit.model import (
    CUSTOMER,
    Action,
    Block,
    Code,
    Delivery,
    Facts,
    Greeting,
    Headline,
    MailKitError,
    Message,
    Paragraph,
    Quote,
    Reason,
    Section,
    SignOff,
    Template,
)
from mail_kit.textutil import format_hkt, single_line

_HTTPS = re.compile(r"^https://[^\s<>]+$")
_ID = re.compile(r"^[a-z0-9]+(?:\.[a-z0-9-]+)+$")
_CJK = re.compile(r"[\u3400-\u9fff]")
_LOCALES = ("en", "zh-HK", "zh-CN")
# Characters that differ between the two Chinese standards. 后 and 台 are left
# out because traditional text uses them too.
_TRADITIONAL = set("為們這對從個時會問題訂閱發兒顧護請謝國華東門開關長電話與還說體過進現經點給寫讀書買賣車親見")
_SIMPLIFIED = set("为们这对从个时会问题订阅发儿顾护请谢国华东门开关长电话与还说体过进现经点给写读书买卖车亲见")

_ALLOWED: dict[Template, frozenset[type[Block]]] = {
    Template.NOTICE: frozenset({Headline, Paragraph, Facts, Section, Quote, Action}),
    Template.DIGEST: frozenset({Headline, Paragraph, Section, Action}),
    Template.ACCOUNT: frozenset({Headline, Paragraph, Code, Action}),
    Template.TRANSACTIONAL: frozenset({Headline, Greeting, Paragraph, Facts, Quote, Action, SignOff}),
    Template.LETTER: frozenset({Greeting, Paragraph, Quote, SignOff}),
    Template.NEWSLETTER: frozenset({Paragraph, Section, Action, SignOff}),
}
_REPEATABLE = frozenset({Paragraph, Section})
_ORDER = (Headline, Greeting, Paragraph, Facts, Section, Quote, Code, Action, SignOff)
_BRAND_HEADER = frozenset({Template.ACCOUNT, Template.TRANSACTIONAL, Template.NEWSLETTER})
_SIGN_OFF = frozenset({Template.TRANSACTIONAL, Template.LETTER, Template.NEWSLETTER})


@dataclass(frozen=True)
class Piece:
    kind: str
    text: str = ""
    label: str = ""
    url: str = ""
    rows: tuple[tuple[str, str], ...] = ()
    lines: tuple[str, ...] = ()


def layout(message: Message, delivery: Delivery, brand: Brand) -> tuple[Piece, ...]:
    if not _ID.fullmatch(message.catalogue_id):
        raise MailKitError(f"The catalogue id {message.catalogue_id!r} is not valid.")
    grouped = _grouped(message)
    pieces: list[Piece] = []
    if message.template in _BRAND_HEADER:
        pieces.append(Piece("brand", text=brand.name(message.locale)))
    if message.template is Template.NOTICE:
        pieces.append(_severity(message))
    for kind in _ORDER:
        for block in grouped.get(kind, ()):
            pieces.append(_piece(block))
    if message.template in _SIGN_OFF and not grouped.get(SignOff):
        pieces.append(Piece("signoff", text=brand.sign_off(message.locale)))
    pieces.append(Piece("footer", text=_footer(message, delivery, brand), url=delivery.unsubscribe_url or ""))
    return tuple(pieces)


def check_action_url(url: str) -> str:
    if not _HTTPS.fullmatch(url):
        raise MailKitError("An action link must be an https URL.")
    return url


def _grouped(message: Message) -> dict[type[Block], list[Block]]:
    allowed = _ALLOWED[message.template]
    grouped: dict[type[Block], list[Block]] = {}
    for block in message.blocks:
        kind = type(block)
        if kind not in allowed:
            raise MailKitError(f"{message.template.value} does not use {kind.__name__}.")
        grouped.setdefault(kind, []).append(block)
        if kind not in _REPEATABLE and len(grouped[kind]) > 1:
            raise MailKitError(f"{message.template.value} takes one {kind.__name__}.")
    if message.template in {Template.NOTICE, Template.DIGEST, Template.ACCOUNT, Template.TRANSACTIONAL}:
        if not grouped.get(Headline):
            raise MailKitError(f"{message.template.value} needs a headline.")
    if message.template is Template.ACCOUNT and not (grouped.get(Code) or grouped.get(Action)):
        raise MailKitError("An account message needs a code or a button.")
    if message.template is Template.LETTER and not grouped.get(Paragraph):
        raise MailKitError("A letter needs a paragraph.")
    if message.template is Template.NEWSLETTER and not (grouped.get(Paragraph) or grouped.get(Section)):
        raise MailKitError("A newsletter needs a paragraph or a section.")
    if message.template is Template.NOTICE and not single_line(message.area):
        raise MailKitError("A notice needs an area.")
    return grouped


def _severity(message: Message) -> Piece:
    if message.severity is None:
        raise MailKitError("A notice needs a severity.")
    product = message.subject.split("]", 1)[0].lstrip("[")
    line = f"{SEVERITY_WORD[message.severity]} · {product} · {single_line(message.area)}"
    return Piece("severity", text=line, label=message.severity.value)


def _piece(block: Block) -> Piece:
    if isinstance(block, Headline):
        return Piece("headline", text=block.text)
    if isinstance(block, Greeting):
        return Piece("greeting", text=block.text)
    if isinstance(block, Paragraph):
        return Piece("paragraph", text=block.text)
    if isinstance(block, Facts):
        return Piece("facts", rows=tuple((str(label), str(value)) for label, value in block.rows))
    if isinstance(block, Section):
        return Piece("section", text=block.title, lines=tuple(block.lines))
    if isinstance(block, Quote):
        return Piece("quote", text=block.text)
    if isinstance(block, Code):
        return Piece("code", text=block.text)
    if isinstance(block, Action):
        return Piece("action", label=block.label, url=check_action_url(block.url))
    if isinstance(block, SignOff):
        return Piece("signoff", text=block.text)
    raise MailKitError(f"Unknown block {type(block).__name__}.")


def _footer(message: Message, delivery: Delivery, brand: Brand) -> str:
    when = message.sent_at or datetime.now(timezone.utc)
    if message.template not in CUSTOMER:
        lines = ["Sent automatically.", message.catalogue_id, single_line(delivery.environment)]
        if message.job_id:
            lines.append(message.job_id)
        lines.append(format_hkt(when))
        return "\n".join(lines)
    mailbox = delivery.questions or brand.support
    if not mailbox:
        raise MailKitError(f"{brand.key} has no mailbox a person reads.")
    blocks = [
        _customer_footer(locale, clause, brand, mailbox, delivery.unsubscribe_url)
        for locale, clause in _clauses(message)
    ]
    return "\n\n".join(blocks)


def _clauses(message: Message) -> tuple[tuple[str, str], ...]:
    reason = _reason(message)
    mapping = {"en": reason.en, "zh-HK": reason.zh_hk, "zh-CN": reason.zh_cn}
    if message.locale not in mapping:
        raise MailKitError(f"Unknown locale {message.locale!r}.")
    primary = mapping[message.locale].strip()
    if not primary:
        raise MailKitError("Customer mail says why the reader got it.")
    ordered = [(message.locale, primary)]
    for locale in _LOCALES:
        if locale == message.locale:
            continue
        extra = mapping[locale].strip()
        if extra:
            ordered.append((locale, extra))
    for locale, clause in ordered:
        _check_clause(locale, clause)
    return tuple(ordered)


def _reason(message: Message) -> Reason:
    why = message.why
    if isinstance(why, Reason):
        return why
    text = why.strip()
    if message.locale == "zh-HK":
        return Reason(zh_hk=text)
    if message.locale == "zh-CN":
        return Reason(zh_cn=text)
    return Reason(en=text)


def _check_clause(locale: str, text: str) -> None:
    if not text or "\n" in text:
        raise MailKitError("The reason is one line.")
    if locale == "en":
        if not text.startswith("because ") or text.endswith((".", "!", "?")):
            raise MailKitError("The English reason starts with 'because' and has no full stop.")
        return
    if text.startswith("because") or text.endswith((".", "。", "!", "！")):
        raise MailKitError("The Chinese reason is a clause, with no full stop.")
    if not _CJK.search(text):
        raise MailKitError("The Chinese reason is in Chinese.")
    if locale == "zh-HK" and any(char in _SIMPLIFIED for char in text):
        raise MailKitError("The Traditional Chinese reason uses traditional characters.")
    if locale == "zh-CN" and any(char in _TRADITIONAL for char in text):
        raise MailKitError("The simplified Chinese reason uses simplified characters.")


def _customer_footer(locale: str, clause: str, brand: Brand, mailbox: str, unsubscribe_url: str | None) -> str:
    name = brand.name(locale)
    if locale == "zh-CN":
        lines = [f"{name}发出这封信，{clause}。", f"如有问题：{mailbox}"]
        if unsubscribe_url:
            lines.append(f"取消订阅：{unsubscribe_url}")
    elif locale == "zh-HK":
        lines = [f"{name}寄出這封信，{clause}。", f"如有問題：{mailbox}"]
        if unsubscribe_url:
            lines.append(f"取消訂閱：{unsubscribe_url}")
    else:
        lines = [f"{name} sent this {clause}.", f"Questions: {mailbox}"]
        if unsubscribe_url:
            lines.append(f"Unsubscribe: {unsubscribe_url}")
    return "\n".join(lines)
