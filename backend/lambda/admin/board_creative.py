"""Content cards for Facebook and Instagram, drawn on the Siu Tin Dei brand.

The five templates share one flow: the neighbourhood as a street-sign plate,
a kicker, a headline fitted to its box, a sub-line in the other language, a
short deck, fact chips, and the brand footer. Stories keep everything a
reader must see inside the Instagram safe area.

Fields (all optional): ``title``, ``titleZh``, ``kicker``, ``deck``, ``chips``
(list), ``area``, ``areaZh``, ``sticker``, ``theme``, ``items`` (guide),
``credit`` (quote), ``number`` and ``unit`` (news). A Chinese card reads the
``...Zh`` twin of a field first. ``*word*`` in a headline marks emphasis.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from io import BytesIO
from typing import Any

import board_creative_kit as kit
import board_creative_text as type_

TEMPLATES = ("spotlight", "guide", "seasonal", "quote", "news")
CARD_SIZE = (1080, 1080)
PORTRAIT_SIZE = (1080, 1350)
STORY_SIZE = (1080, 1920)
# Instagram covers the top and bottom of a story with its own controls.
STORY_SAFE = (270, 1580)

_MAX_CHIPS = 4
_MAX_ITEMS = 5


@dataclass(frozen=True)
class _Frame:
    width: int
    height: int
    margin: int
    top: int
    bottom: int
    scale: float

    @property
    def inner(self) -> int:
        return self.width - 2 * self.margin

    def px(self, value: float) -> int:
        return round(value * self.scale)


def _frame(size: tuple[int, int]) -> _Frame:
    width, height = size
    if height >= STORY_SIZE[1]:
        return _Frame(width, height, 80, STORY_SAFE[0] + 14, STORY_SAFE[1] - 14, 1.18)
    if height > width:
        return _Frame(width, height, 76, 72, height - 64, 1.08)
    return _Frame(width, height, 72, 60, height - 56, 1.0)


def _sizes(start: int, stop: int) -> tuple[int, ...]:
    return tuple(range(start, stop - 1, -6)) or (stop,)


def _text(fields: dict[str, Any], key: str, lang: str) -> str:
    value = (fields.get(f"{key}Zh") or fields.get(key)) if lang == "zh-HK" else fields.get(key)
    return type_.clean(value) if isinstance(value, (str, int, float)) else ""


def card_text(fields: dict[str, Any], lang: str) -> dict[str, str]:
    """The words of a card in one language.

    ``other`` is the headline in the other language, so one card speaks to
    both readers. The English pillar is a kicker on the English card only.
    """
    title = next((text for key in ("title", "headline", "quote") if (text := _text(fields, key, lang))), "Siu Tin Dei")
    english = type_.clean(fields.get("title")).replace("*", "")
    chinese = type_.clean(fields.get("titleZh")).replace("*", "")
    if lang == "zh-HK":
        other = english if chinese else ""
        kicker = _text(fields, "kicker", lang) if fields.get("kickerZh") or not fields.get("kicker") else ""
    else:
        other = chinese
        kicker = _text(fields, "kicker", lang) or type_.clean(fields.get("pillar"))
    deck = next((text for key in ("deck", "body", "subtitle") if (text := _text(fields, key, lang))), "")
    return {"title": title, "other": other, "kicker": kicker, "deck": deck}


def _list(fields: dict[str, Any], key: str, lang: str) -> list[Any]:
    value = (fields.get(f"{key}Zh") or fields.get(key)) if lang == "zh-HK" else fields.get(key)
    if isinstance(value, str):
        value = [part for part in value.replace(";", "|").replace("\n", "|").split("|")]
    return [item for item in value if item] if isinstance(value, list) else []


def _chip_labels(fields: dict[str, Any], lang: str, size: int, width: int) -> list[str]:
    labels = [
        type_.ellipsize(item, size, 600, width * 0.8)
        for item in _list(fields, "chips", lang)
        if isinstance(item, (str, int, float))
    ]
    return [label for label in labels if label][:_MAX_CHIPS]


def _header(canvas: kit.Canvas, frame: _Frame, fields: dict[str, Any], lang: str, *, reserve: int) -> int:
    """Plate and kicker. ``reserve`` keeps the top-right corner free for the sticker."""
    x, y = frame.margin, frame.top
    area, area_zh = type_.clean(fields.get("area")), type_.clean(fields.get("areaZh"))
    room = frame.inner - reserve
    if area or area_zh:
        height = frame.px(84)
        size = round(height * 0.5)
        area = type_.ellipsize(area, size, 600, room * 0.6)
        kit.plate(canvas, x, y, area, area_zh, height=height)
        y += height + frame.px(30)
    kicker = card_text(fields, lang)["kicker"]
    if kicker:
        size = frame.px(32)
        label = type_.ellipsize(kicker.upper(), size, 600, room - size * 1.5)
        box = kit.pill(canvas, x, y, label, size=size)
        y = box[3] + frame.px(30)
    return y


def _stack(
    canvas: kit.Canvas,
    frame: _Frame,
    fields: dict[str, Any],
    lang: str,
    top: int,
    bottom: int,
    *,
    biggest: int = 190,
    weight: int = 700,
    first_chip_solid: bool = False,
) -> tuple[int, int]:
    """Headline, other-language line, deck, then chips pinned to the bottom.

    Returns the empty band between the text and the chips.
    """
    x, width = frame.margin, frame.inner
    chip_size = frame.px(34)
    rows = kit.chip_rows(_chip_labels(fields, lang, chip_size, width), max_width=width, size=chip_size)
    chips_top = bottom - kit.chips_height(rows, chip_size)
    gap = frame.px(20)
    words = card_text(fields, lang)
    other = words["other"]
    other_block = (
        type_.fit(
            other, width=width, height=frame.px(140), sizes=_sizes(frame.px(50), frame.px(34)), weight=600, max_lines=2
        )
        if other
        else None
    )
    deck = words["deck"]
    deck_block = (
        type_.fit(
            deck,
            width=width,
            height=frame.px(150),
            sizes=(frame.px(38), frame.px(34)),
            weight=500,
            max_lines=3,
            balance=False,
        )
        if deck
        else None
    )
    below = sum(block.height + gap for block in (other_block, deck_block) if block)
    below += frame.px(36) if rows else 0
    head = type_.fit(
        card_text(fields, lang)["title"],
        width=width,
        height=max(frame.px(70), chips_top - top - below),
        sizes=_sizes(frame.px(biggest), frame.px(58)),
        weight=weight,
        max_lines=7 if frame.height >= STORY_SIZE[1] else 5,
    )
    spare = chips_top - top - below - head.height
    # A short headline sits a third of the way into the spare room, not against the header.
    y = canvas.block(head, x, top + (spare // 3 if spare > frame.px(90) else 0), fill=canvas.theme.ink)
    if other_block:
        y = canvas.block(other_block, x, y + gap, fill=canvas.theme.soft)
    if deck_block:
        y = canvas.block(deck_block, x, y + gap, fill=canvas.theme.ink)
    if rows:
        kit.chips(canvas, x, chips_top, rows, size=chip_size, first_solid=first_chip_solid)
    return y, chips_top


def _guide(
    canvas: kit.Canvas, frame: _Frame, fields: dict[str, Any], lang: str, top: int, bottom: int
) -> tuple[int, int]:
    """A numbered list: three to five places, each on one line."""
    items = _list(fields, "items", lang)[: _MAX_ITEMS + (1 if frame.height >= STORY_SIZE[1] else 0)]
    if not items:
        return _stack(canvas, frame, fields, lang, top, bottom, biggest=150)
    x, width = frame.margin, frame.inner
    row = frame.px(88)
    head = type_.fit(
        card_text(fields, lang)["title"],
        width=width,
        height=max(frame.px(70), bottom - top - row * len(items) - frame.px(30)),
        sizes=_sizes(frame.px(120), frame.px(52)),
        max_lines=3,
    )
    y = canvas.block(head, x, top, fill=canvas.theme.ink) + frame.px(30)
    spare = bottom - y - row * len(items)
    row += max(0, min(frame.px(30), spare // len(items)))
    badge = frame.px(60)
    size = frame.px(40)
    for index, item in enumerate(items):
        label, note = _item(item)
        centre = y + row // 2
        box = (x, centre - badge // 2, x + badge, centre + badge // 2)
        canvas.draw.ellipse(box, fill=canvas.theme.ink)
        digit = str(index + 1)
        digit_size = round(badge * 0.58)
        canvas.text(
            x + badge / 2 - type_.text_width(digit, digit_size, 700) / 2,
            centre + digit_size * 0.35,
            digit,
            digit_size,
            700,
            canvas.theme.bg,
        )
        left = x + badge + frame.px(24)
        room = x + width - left
        label = type_.ellipsize(label, size, 600, room)
        lift = 0.37 if type_.has_cjk(label + note) else 0.35
        end = canvas.text(left, centre + size * lift, label, size, 600, canvas.theme.ink)
        if note and x + width - end > frame.px(140):
            tail = type_.ellipsize(note, size, 400, x + width - end - frame.px(22))
            canvas.text(end + frame.px(22), centre + size * lift, tail, size, 400, canvas.theme.soft)
        canvas.mark((x, y, x + width, y + row))
        y += row
    return y, bottom


def _item(item: Any) -> tuple[str, str]:
    if isinstance(item, dict):
        label = item.get("title") or item.get("name") or item.get("label") or ""
        return type_.clean(label), type_.clean(item.get("note") or item.get("detail") or "")
    return type_.clean(item), ""


def _quote(
    canvas: kit.Canvas, frame: _Frame, fields: dict[str, Any], lang: str, top: int, bottom: int
) -> tuple[int, int]:
    """Words from a parent or a provider, with an opening quote mark and a credit."""
    x, width = frame.margin, frame.inner
    mark = frame.px(280)
    canvas.text(x - mark * 0.03, top + mark * 0.7, "“", mark, 700, canvas.theme.pop)
    top += round(mark * 0.42)
    credit = _text(fields, "credit", lang)
    credit_block = (
        type_.fit(
            f"— {credit}",
            width=width,
            height=frame.px(120),
            sizes=(frame.px(40), frame.px(34)),
            weight=600,
            max_lines=2,
        )
        if credit
        else None
    )
    below = credit_block.height + frame.px(30) if credit_block else 0
    head = type_.fit(
        card_text(fields, lang)["title"],
        width=width,
        height=max(frame.px(70), bottom - top - below),
        sizes=_sizes(frame.px(112), frame.px(46)),
        weight=600,
        max_lines=8,
    )
    y = canvas.block(head, x, top, fill=canvas.theme.ink)
    if credit_block:
        y = canvas.block(credit_block, x, y + frame.px(30), fill=canvas.theme.pop)
    return y, bottom


def _news(
    canvas: kit.Canvas, frame: _Frame, fields: dict[str, Any], lang: str, top: int, bottom: int
) -> tuple[int, int]:
    """One big number with its unit, then the headline."""
    number = type_.clean(fields.get("number"))[:8]
    if not number:
        return _stack(canvas, frame, fields, lang, top, bottom, biggest=170)
    x, width = frame.margin, frame.inner
    size = next(
        (s for s in _sizes(frame.px(330), frame.px(150)) if type_.text_width(number, s, 700) <= width * 0.62),
        frame.px(150),
    )
    stroke = max(6, size // 26)
    baseline = top + size * 0.76
    face = type_.font("latin", size, 700)
    drop = max(8, size // 22)
    canvas.draw.text(
        (x + drop, baseline + drop),
        number,
        font=face,
        fill=canvas.theme.line,
        anchor="ls",
        stroke_width=stroke,
        stroke_fill=canvas.theme.line,
    )
    canvas.draw.text(
        (x, baseline),
        number,
        font=face,
        fill=canvas.theme.pop,
        anchor="ls",
        stroke_width=stroke,
        stroke_fill=canvas.theme.line,
    )
    right = x + type_.text_width(number, size, 700) + frame.px(40)
    canvas.mark((x, top, right, top + size))
    unit = _text(fields, "unit", lang)
    if unit:
        block = type_.fit(
            unit,
            width=x + width - round(right),
            height=round(size * 0.8),
            sizes=_sizes(frame.px(64), frame.px(34)),
            weight=600,
            max_lines=3,
        )
        canvas.block(block, round(right), round(baseline - size * 0.36 - block.height / 2), fill=canvas.theme.ink)
    return _stack(canvas, frame, fields, lang, top + round(size * 1.02), bottom, biggest=96)


def _confetti(canvas: kit.Canvas, seed: str) -> None:
    """Dots in the gaps of the seasonal card, never on a word, a chip or a sticker.

    The seed keeps one item's card stable from render to render.
    """
    digest = hashlib.sha256(seed.encode("utf-8")).digest() * 4
    width, height = canvas.im.size
    for index in range(0, 120, 2):
        cx = digest[index] / 255 * width
        cy = digest[index + 1] / 255 * height
        radius = 8 + digest[index + 2] % 14
        clear = radius + 16
        if any(x0 - clear < cx < x1 + clear and y0 - clear < cy < y1 + clear for x0, y0, x1, y1 in canvas.taken):
            continue
        canvas.draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=canvas.theme.pop)


def _compose(size: tuple[int, int], template: str, fields: dict[str, Any], lang: str) -> kit.Canvas:
    name = str(template or "").strip().lower()
    name = name if name in TEMPLATES else "spotlight"
    lang = "zh-HK" if str(lang).startswith("zh") else "en"
    fields = fields if isinstance(fields, dict) else {}
    frame = _frame(size)
    canvas = kit.Canvas(size, kit.theme_for(name, str(fields.get("theme") or "").strip().lower()))
    art = kit.pick_sticker(fields)
    corner = frame.px(210)
    if art:
        centre = (frame.width - frame.margin - corner // 2 + frame.px(12), frame.top + corner // 2 - frame.px(14))
        kit.sticker(canvas, art, centre=centre, size=corner, angle=-8.0)
    top = _header(canvas, frame, fields, lang, reserve=corner + frame.px(20) if art else 0)
    top = max(top, frame.top + (corner if art else 0) + frame.px(6))
    foot = kit.footer(canvas, margin=frame.margin, bottom=frame.bottom, height=frame.px(88))
    bottom = foot - frame.px(40)
    if name == "guide":
        text_end, band_end = _guide(canvas, frame, fields, lang, top, bottom)
    elif name == "quote":
        text_end, band_end = _quote(canvas, frame, fields, lang, top, bottom)
    elif name == "news":
        text_end, band_end = _news(canvas, frame, fields, lang, top, bottom)
    else:
        text_end, band_end = _stack(canvas, frame, fields, lang, top, bottom, first_chip_solid=name == "seasonal")
    spare = band_end - text_end
    if art and spare >= frame.px(300):
        names = kit.sticker_names()
        second = names[(names.index(art) + 5) % len(names)]
        big = min(frame.px(460), spare - frame.px(60))
        kit.sticker(
            canvas, second, centre=(frame.width - frame.margin - big // 2, text_end + spare // 2), size=big, angle=7.0
        )
    if name == "seasonal":
        _confetti(canvas, card_text(fields, lang)["title"])
    return canvas


def content_box(
    size: tuple[int, int], template: str, fields: dict[str, Any], *, lang: str = "en"
) -> tuple[int, int, int, int]:
    """The box that holds every word, chip and logo of a card."""
    return _compose(size, template, fields, lang).content or (0, 0, 0, 0)


def _png(canvas: kit.Canvas) -> bytes:
    buf = BytesIO()
    canvas.im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_card(template: str, fields: dict[str, Any], *, lang: str = "en", portrait: bool = False) -> bytes:
    """A feed card. Square for Facebook, 4:5 for the Instagram feed."""
    return _png(_compose(PORTRAIT_SIZE if portrait else CARD_SIZE, template, fields, lang))


def render_story(template: str, fields: dict[str, Any], *, lang: str = "en") -> bytes:
    return _png(_compose(STORY_SIZE, template, fields, lang))
