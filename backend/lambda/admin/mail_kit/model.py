"""Blocks, messages and delivery for the mail kit.

A message is a catalogue id, a template and a list of blocks. The
template decides which blocks are allowed and which headers the MIME
message carries. See ``docs/architecture/mail-standard.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class MailKitError(ValueError):
    """The message or the delivery does not follow the standard."""


class Template(Enum):
    NOTICE = "notice"
    DIGEST = "digest"
    ACCOUNT = "account"
    TRANSACTIONAL = "transactional"
    LETTER = "letter"
    NEWSLETTER = "newsletter"


class Severity(Enum):
    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    FAILURE = "failure"
    RECOVERED = "recovered"
    SECURITY = "security"


CUSTOMER = frozenset({Template.ACCOUNT, Template.TRANSACTIONAL, Template.LETTER, Template.NEWSLETTER})
INTERNAL = frozenset({Template.NOTICE, Template.DIGEST})


@dataclass(frozen=True)
class Headline:
    text: str


@dataclass(frozen=True)
class Greeting:
    text: str


@dataclass(frozen=True)
class Paragraph:
    text: str


@dataclass(frozen=True)
class Facts:
    rows: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Section:
    title: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class Quote:
    text: str


@dataclass(frozen=True)
class Code:
    text: str


@dataclass(frozen=True)
class Action:
    label: str
    url: str


@dataclass(frozen=True)
class SignOff:
    text: str


Block = Headline | Greeting | Paragraph | Facts | Section | Quote | Code | Action | SignOff


@dataclass(frozen=True)
class Reason:
    """Footer clauses, one per locale that the message actually uses.

    English starts with ``because`` and has no full stop. Chinese is the
    clause between the comma and the full stop. A bilingual letter fills
    more than one.
    """

    en: str = ""
    zh_hk: str = ""
    zh_cn: str = ""


@dataclass(frozen=True)
class Message:
    catalogue_id: str
    template: Template
    brand: str
    blocks: tuple[Block, ...]
    subject: str
    locale: str = "en"
    severity: Severity | None = None
    area: str = ""
    why: str | Reason = ""
    job_id: str = ""
    sent_at: datetime | None = None


@dataclass(frozen=True)
class Attachment:
    filename: str
    content: bytes
    content_type: str = "application/octet-stream"


@dataclass(frozen=True)
class Delivery:
    from_address: str
    from_name: str
    to: tuple[str, ...]
    environment: str = "production"
    cc: tuple[str, ...] = ()
    reply_to: str | None = None
    questions: str | None = None
    automatic: bool | None = None
    unsubscribe_url: str | None = None
    html: bool | None = None
    in_reply_to: str | None = None
    references: tuple[str, ...] = ()
    board_seat: str | None = None
    attachments: tuple[Attachment, ...] = ()
    message_id: str = ""


@dataclass(frozen=True)
class BuiltMail:
    message: Message
    delivery: Delivery
    subject: str
    text: str
    html: str | None
    message_id: str
    reply_to: str | None
    automatic: bool
