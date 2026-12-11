"""Small string helpers shared by the subject builder and the renderer."""

from __future__ import annotations

import html
import re
from datetime import datetime
from zoneinfo import ZoneInfo

_BREAKS = re.compile(r"[\r\n]+")
_HKT = ZoneInfo("Asia/Hong_Kong")


def single_line(value: str) -> str:
    """Collapse line breaks so a value cannot add a mail header."""
    return _BREAKS.sub(" ", value).strip()


def clip(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: limit - 1] + "…"


def esc(value: object) -> str:
    """The one HTML escape. Every renderer value goes through here."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def esc_text(value: object) -> str:
    return esc(value).replace("\n", "<br>")


def format_hkt(when: datetime) -> str:
    local = when.astimezone(_HKT)
    return f"{local.day} {local.strftime('%b %Y, %H:%M')} HKT"
