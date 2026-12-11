"""Subject lines for the two audiences."""

from __future__ import annotations

import re

from mail_kit.model import MailKitError
from mail_kit.textutil import clip, single_line

PRODUCTS = ("LX Software", "Siu Tin Dei", "Evolve Sprouts", "Finding Alpha")
_LIMIT = 120


def internal_subject(product: str, area: str, happened: str, reference: str = "") -> str:
    """``[Product] Area: what happened (reference)``."""
    if product not in PRODUCTS:
        raise MailKitError(f"The internal bracket must be the full product name, not {product!r}.")
    area = _plain(area, "area")
    happened = _plain(happened, "sentence")
    reference = _plain(reference, "reference")
    if not area or not happened or ":" in area:
        raise MailKitError("An internal subject needs an area and a sentence.")
    text = f"[{product}] {area}: {happened}"
    if reference:
        text = f"{text} ({reference})"
    return clip(text, _LIMIT)


def customer_subject(text: str, reference: str = "") -> str:
    """``What happened (reference)``, with no brand and no exclamation mark."""
    text = single_line(text)
    reference = single_line(reference)
    if not text:
        raise MailKitError("A customer subject is empty.")
    if reference:
        text = f"{text} ({reference})"
    _reject_customer(text)
    return clip(text, _LIMIT)


def check_subject(text: str, *, internal: bool) -> str:
    """Normalise a subject a caller already built, and reject one that breaks the shape."""
    text = clip(single_line(text), _LIMIT)
    if not text:
        raise MailKitError("The subject is empty.")
    if internal:
        allowed = "|".join(re.escape(name) for name in PRODUCTS)
        if not re.fullmatch(rf"\[(?:{allowed})\] [^:\[\]]+: [^\[\]]+", text):
            raise MailKitError(f"The internal subject does not follow the shape: {text!r}.")
        return text
    _reject_customer(text)
    return text


def _plain(value: str, label: str) -> str:
    value = single_line(value)
    if "[" in value or "]" in value:
        raise MailKitError(f"The {label} has no square brackets.")
    return value


def _reject_customer(text: str) -> None:
    if any(mark in text for mark in "[]!"):
        raise MailKitError("A customer subject has no brackets and no exclamation mark.")
