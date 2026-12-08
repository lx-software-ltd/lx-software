"""Photo cards: a photograph with the board's plate, type, ticket and footer on top.

``photo`` fills the card with one picture. ``prints`` lays one to four
pictures on a brand colour as tilted paper prints. Both use the type, plate,
stickers and footer of ``board_creative``, so a photo card and a text card
read as one feed.

Fields, on top of the ones every card takes (``title``, ``titleZh``,
``kicker``, ``deck``, ``area``): ``picture`` (a library id) or ``pictures``
(a list of ids, or of ``{id, focus}``), ``focus`` (``[x, y]`` from 0 to 1:
the part of the picture to keep), ``slice`` (``"2/3"``: the second of three
cuts of one wide picture), ``ticket`` and ``ticketNote`` (the day and the
time on a paper ticket), ``ticketAt`` (``left`` or ``right``), ``number``
(a round badge), ``sticker``, and ``theme`` for ``prints``.

The caller loads the pictures. A card that names a picture it was not given
raises ``PhotoError``; it never draws without it.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

import board_creative_kit as kit
import board_creative_text as type_
from board_creative import _Frame, _frame, _header, _sizes, _text, card_text
from PIL import Image, ImageDraw, ImageEnhance

TEMPLATES = ("photo", "prints")
MAX_PRINTS = 4
MAX_SLICES = 6

_DEEP = kit.hex_color("#120b04")
_INK = kit.hex_color("#2e1d12")
_WHITE = (255, 255, 255)
# Where each print sits in the free band, by how many there are:
# centre x, centre y, width (all fractions of the band) and the turn in degrees.
_SPOTS: dict[int, tuple[tuple[float, float, float, float], ...]] = {
    1: ((0.5, 0.5, 0.9, -3.0),),
    2: ((0.36, 0.33, 0.62, -5.0), (0.64, 0.68, 0.62, 4.0)),
    3: ((0.3, 0.29, 0.54, -5.0), (0.72, 0.38, 0.5, 4.0), (0.44, 0.75, 0.52, -2.0)),
    4: ((0.28, 0.27, 0.5, -5.0), (0.73, 0.25, 0.47, 4.0), (0.71, 0.73, 0.46, -3.0), (0.29, 0.75, 0.48, 5.0)),
}
_TALLEST = {1: 0.94, 2: 0.6, 3: 0.5, 4: 0.48}
# The ticket's centre in the band, by how many prints there are.
_TICKET_SPOT = {1: (0.72, 0.9), 2: (0.27, 0.86), 3: (0.76, 0.84), 4: (0.5, 0.5)}


class PhotoError(ValueError):
    """A photo card that cannot be drawn as asked."""


def _ref(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("id") or value.get("picture")
    return str(value).strip()[:64] if isinstance(value, (str, int)) and str(value).strip() else ""


def picture_refs(template: str, fields: dict[str, Any]) -> list[str]:
    """Library ids the card shows, in drawing order."""
    fields = fields if isinstance(fields, dict) else {}
    if template == "photo":
        ref = _ref(fields.get("picture"))
        return [ref] if ref else []
    if template != "prints":
        return []
    raw = fields.get("pictures") or fields.get("picture")
    items = raw if isinstance(raw, list) else [raw]
    return [ref for item in items if (ref := _ref(item))][:MAX_PRINTS]


def _pair(value: Any) -> tuple[float, float] | None:
    if isinstance(value, str):
        value = value.replace(";", ",").replace("/", ",").split(",")
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return None
    try:
        return float(value[0]), float(value[1])
    except (TypeError, ValueError):
        return None


def _focus(value: Any) -> tuple[float, float]:
    pair = _pair(value)
    if pair is None:
        return 0.5, 0.5
    return min(1.0, max(0.0, pair[0])), min(1.0, max(0.0, pair[1]))


def slice_of(value: Any) -> tuple[int, int] | None:
    """``"2/3"`` as (2, 3). None when the field is absent or makes no sense."""
    pair = _pair(value)
    if pair is None:
        return None
    index, count = int(pair[0]), int(pair[1])
    return (index, count) if 1 <= index <= count <= MAX_SLICES and count > 1 else None


def _cover(
    im: Image.Image, size: tuple[int, int], focus: tuple[float, float], part: tuple[int, int] | None = None
) -> Image.Image:
    """Crop ``im`` to fill ``size`` with ``focus`` in view. ``part`` cuts one slide out of a wider crop."""
    width, height = size
    count = part[1] if part else 1
    scale = max(width * count / im.width, height / im.height)
    crop_w, crop_h = width * count / scale, height / scale
    left = max(0.0, min(focus[0] * im.width - crop_w / 2, im.width - crop_w))
    top = max(0.0, min(focus[1] * im.height - crop_h / 2, im.height - crop_h))
    if part:
        crop_w /= count
        left += crop_w * (part[0] - 1)
    box = (left, top, min(float(im.width), left + crop_w), min(float(im.height), top + crop_h))
    return im.resize(size, Image.Resampling.LANCZOS, box=box)


def _grade(im: Image.Image) -> Image.Image:
    """A little more colour and contrast, so a phone picture holds up next to the brand colours."""
    return ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.06)).enhance(1.03)


def _scrim(canvas: kit.Canvas, *, side: str, reach: float, strength: float, power: float = 1.2) -> None:
    """A dark gradient from one edge, so type reads on a photograph."""
    width, height = canvas.im.size
    span = max(2, min(height, round(height * reach)))
    ramp = Image.new("L", (1, span))
    for row in range(span):
        ramp.putpixel((0, row), round(255 * strength * (row / (span - 1)) ** power))
    ramp = ramp.resize((width, span))
    if side == "top":
        ramp = ramp.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    canvas.im.paste(Image.new("RGB", (width, span), _DEEP), (0, height - span if side == "bottom" else 0), ramp)


def _run(draw: ImageDraw.ImageDraw, x: float, baseline: float, text: str, size: int, weight: int) -> None:
    for kind, run in type_.runs(text):
        face = type_.font(kind, size, weight)
        draw.text((x, baseline), run, font=face, fill=(*_INK, 255), anchor="ls")
        x += face.getlength(run)


def _turn(layer: Image.Image, angle: float) -> Image.Image:
    return layer.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True) if angle else layer


def _paste(canvas: kit.Canvas, layer: Image.Image, centre: tuple[float, float], *, shadow: int) -> kit.Box:
    """Paste a cut-out with a hard offset shadow. Returns the box it covers, shadow included."""
    left, top = round(centre[0] - layer.width / 2), round(centre[1] - layer.height / 2)
    shade = Image.new("RGBA", layer.size, (*_DEEP, 0))
    shade.putalpha(layer.getchannel("A").point(lambda v: 255 if v > 40 else 0))
    canvas.im.paste(shade, (left + shadow, top + shadow), shade)
    canvas.im.paste(layer, (left, top), layer)
    return left, top, left + layer.width + shadow, top + layer.height + shadow


def _ticket(big: str, small: str, *, scale: float, fill: kit.Color, angle: float, max_width: float) -> Image.Image:
    """The day and the time as a paper ticket with a notch on each side."""
    big_size, small_size = round(56 * scale), round(31 * scale)
    pad_x, pad_y, gap = round(34 * scale), round(22 * scale), round(8 * scale)
    big = type_.ellipsize(big, big_size, 700, max_width - pad_x * 2)
    small = type_.ellipsize(small, small_size, 600, max_width - pad_x * 2) if small else ""
    longest = max(type_.text_width(big, big_size, 700), type_.text_width(small, small_size, 600) if small else 0)
    width = round(longest) + pad_x * 2
    height = pad_y * 2 + big_size + (gap + small_size if small else 0)
    # Drawn at twice the size and scaled down, so the cut edge is smooth.
    layer = Image.new("RGBA", (width * 2, height * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    line = (*_INK, 255)
    draw.rounded_rectangle((0, 0, width * 2 - 1, height * 2 - 1), radius=36, fill=(*fill, 255), outline=line, width=10)
    notch = round(13 * scale) * 2
    for cx in (0, width * 2):
        draw.ellipse(
            (cx - notch, height - notch, cx + notch, height + notch), fill=(0, 0, 0, 0), outline=line, width=10
        )
    draw.rectangle((-notch * 2, height - notch, -1, height + notch), fill=(0, 0, 0, 0))
    _run(draw, pad_x * 2, (pad_y + big_size * 0.8) * 2, big, big_size * 2, 700)
    if small:
        _run(draw, pad_x * 2, (pad_y + big_size + gap + small_size * 0.82) * 2, small, small_size * 2, 600)
    return _turn(layer.resize((width, height), Image.Resampling.LANCZOS), angle)


def _print(im: Image.Image, *, width: int, ratio: float, focus: tuple[float, float], angle: float) -> Image.Image:
    """A photograph as a paper print: white border, dark edge, slightly turned."""
    border = max(12, round(width * 0.045))
    inner = (width - border * 2, round((width - border * 2) * ratio))
    layer = Image.new("RGBA", (width, inner[1] + border * 2), (*_WHITE, 255))
    layer.paste(_grade(_cover(im, inner, focus)), (border, border))
    ImageDraw.Draw(layer).rectangle((0, 0, layer.width - 1, layer.height - 1), outline=(*_INK, 255), width=5)
    return _turn(layer, angle)


def _badge(canvas: kit.Canvas, label: str, centre: tuple[int, int], radius: int) -> None:
    x, y = centre
    drop = max(5, radius // 8)
    canvas.draw.ellipse((x - radius + drop, y - radius + drop, x + radius + drop, y + radius + drop), fill=_DEEP)
    canvas.draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=canvas.theme.pop, outline=_INK, width=6)
    size = round(radius * (1.1 if len(label) == 1 else 0.82))
    canvas.text(x - type_.text_width(label, size, 700) / 2, y + size * 0.35, label, size, 700, _INK)
    canvas.mark((x - radius, y - radius, x + radius + drop, y + radius + drop))


def _picture(images: dict[str, Image.Image], ref: str) -> Image.Image:
    im = images.get(ref)
    if im is None:
        raise PhotoError(f"picture {ref} was not loaded")
    return im


def _words(frame: _Frame, fields: dict[str, Any], lang: str, *, biggest: int, lines: int) -> list[tuple[Any, str]]:
    """Headline, other-language line and deck as fitted blocks, top to bottom."""
    width = frame.inner
    words = card_text(fields, lang)
    named = bool(type_.clean(fields.get("title")) or type_.clean(fields.get("titleZh")))
    blocks: list[tuple[Any, str]] = []
    if named:
        sizes = _sizes(frame.px(biggest), frame.px(56))
        head = type_.fit(words["title"], width=width, height=frame.px(biggest * 2.9), sizes=sizes, max_lines=lines)
        blocks.append((head, "ink"))
        if words["other"]:
            sizes = _sizes(frame.px(46), frame.px(34))
            other = type_.fit(words["other"], width=width, height=frame.px(120), sizes=sizes, weight=600, max_lines=2)
            blocks.append((other, "soft"))
    if words["deck"]:
        sizes = (frame.px(36), frame.px(32))
        deck = type_.fit(
            words["deck"], width=width, height=frame.px(140), sizes=sizes, weight=500, max_lines=3, balance=False
        )
        blocks.append((deck, "ink"))
    return blocks


def _draw_words(canvas: kit.Canvas, frame: _Frame, blocks: list[tuple[Any, str]], top: int) -> None:
    y = top
    for block, tone in blocks:
        y = canvas.block(block, frame.margin, y, fill=getattr(canvas.theme, tone)) + frame.px(18)


def _place_ticket(
    canvas: kit.Canvas, frame: _Frame, fields: dict[str, Any], lang: str, centre: tuple[float, float], *, left: bool
) -> None:
    big = _text(fields, "ticket", lang)
    if not big:
        return
    layer = _ticket(
        big.upper(),
        _text(fields, "ticketNote", lang),
        scale=frame.scale,
        fill=canvas.theme.pop,
        angle=4.0 if left else -4.0,
        max_width=frame.inner * 0.7,
    )
    shadow = max(5, frame.px(7))
    x = min(max(centre[0], frame.margin + layer.width / 2), frame.width - frame.margin - layer.width / 2 - shadow)
    canvas.mark(_paste(canvas, layer, (x, centre[1]), shadow=shadow))


def _named_sticker(canvas: kit.Canvas, fields: dict[str, Any], centre: tuple[int, int], size: int) -> None:
    name = str(fields.get("sticker") or "").strip().lower()
    if name in kit.sticker_names():
        kit.sticker(canvas, name, centre=centre, size=size, angle=-8.0)


def _photo(size: tuple[int, int], fields: dict[str, Any], images: dict[str, Image.Image], lang: str) -> kit.Canvas:
    refs = picture_refs("photo", fields)
    if not refs:
        raise PhotoError("a photo card names its picture in fields.picture")
    frame = _frame(size)
    canvas = kit.Canvas(size, kit.theme("night"))
    part = slice_of(fields.get("slice"))
    canvas.im.paste(_grade(_cover(_picture(images, refs[0]), size, _focus(fields.get("focus")), part)))
    # A cut panorama carries the plate on its first slide and the footer on its last.
    first, last = part is None or part[0] == 1, part is None or part[0] == part[1]
    number = type_.clean(fields.get("number"))[:2]
    radius = frame.px(56)
    foot_height = frame.px(72)
    blocks = _words(frame, fields, lang, biggest=120, lines=4)
    words_bottom = frame.bottom - (foot_height + frame.px(34) if last else 0)
    words_top = words_bottom - sum(block.height for block, _ in blocks) - frame.px(18) * max(0, len(blocks) - 1)
    reach = min(0.8, (frame.height - words_top + frame.px(190)) / frame.height)
    _scrim(canvas, side="top", reach=(frame.top + frame.px(230)) / frame.height, strength=0.5)
    if part:
        # Every cut is shaded alike, whatever it carries, so no edge shows where two slides meet.
        _scrim(canvas, side="bottom", reach=max(0.55, reach), strength=0.93, power=0.85)
    else:
        _scrim(canvas, side="bottom", reach=reach, strength=0.93 if blocks else 0.7, power=0.85)
    canvas.draw = ImageDraw.Draw(canvas.im)
    band_top = frame.top
    if first:
        header = {key: value for key, value in fields.items() if key != "pillar"}
        band_top = _header(canvas, frame, header, lang, reserve=radius * 2 + frame.px(20) if number else 0)
    if number:
        _badge(canvas, number, (frame.width - frame.margin - radius, frame.top + radius), radius)
        band_top = max(band_top, frame.top + radius * 2 + frame.px(20))
    if last:
        kit.footer(canvas, margin=frame.margin, bottom=frame.bottom, height=foot_height)
    _draw_words(canvas, frame, blocks, words_top)
    left = str(fields.get("ticketAt") or "").strip().lower() == "left"
    band = max(frame.px(160), words_top - band_top)
    centre_y = min(band_top + band * 0.36, words_top - frame.px(110))
    centre_x = 0.0 if left else float(frame.width)
    _place_ticket(canvas, frame, fields, lang, (centre_x, max(centre_y, band_top + frame.px(90))), left=left)
    corner = frame.px(220)
    x = frame.width - frame.margin - corner // 2 if left else frame.margin + corner // 2
    _named_sticker(canvas, fields, (x, words_top - corner // 2 - frame.px(24)), corner)
    return canvas


def _prints(size: tuple[int, int], fields: dict[str, Any], images: dict[str, Image.Image], lang: str) -> kit.Canvas:
    refs = picture_refs("prints", fields)
    if not refs:
        raise PhotoError("a prints card names its pictures in fields.pictures")
    frame = _frame(size)
    canvas = kit.Canvas(size, kit.theme_for("prints", str(fields.get("theme") or "").strip().lower()))
    number = type_.clean(fields.get("number"))[:2]
    radius = frame.px(56)
    header = {key: value for key, value in fields.items() if key != "pillar"}
    top = _header(canvas, frame, header, lang, reserve=radius * 2 + frame.px(20) if number else 0)
    if number:
        _badge(canvas, number, (frame.width - frame.margin - radius, frame.top + radius), radius)
        top = max(top, frame.top + radius * 2 + frame.px(20))
    foot = kit.footer(canvas, margin=frame.margin, bottom=frame.bottom, height=frame.px(72))
    blocks = _words(frame, fields, lang, biggest=100, lines=3)
    words_bottom = foot - frame.px(34)
    words_top = words_bottom - sum(block.height for block, _ in blocks) - frame.px(18) * max(0, len(blocks) - 1)
    band = (frame.margin, top + frame.px(10), frame.width - frame.margin, words_top - frame.px(30))
    band_w, band_h = band[2] - band[0], max(frame.px(240), band[3] - band[1])
    given = fields.get("pictures")
    raw: list[Any] = given if isinstance(given, list) else []
    edge = frame.px(20)
    for index, (ref, (cx, cy, share, angle)) in enumerate(zip(refs, _SPOTS[len(refs)], strict=True)):
        im = _picture(images, ref)
        ratio = min(1.25, max(0.62, im.height / im.width))
        width = round(min(band_w * share, band_h * _TALLEST[len(refs)] / ratio))
        entry = raw[index] if index < len(raw) and isinstance(raw[index], dict) else {}
        layer = _print(im, width=width, ratio=ratio, focus=_focus(entry.get("focus")), angle=angle)
        x = min(max(band[0] + band_w * cx, edge + layer.width / 2), frame.width - edge - layer.width / 2)
        box = _paste(canvas, layer, (x, band[1] + band_h * cy), shadow=max(8, frame.px(12)))
        canvas.taken.append(box)
    canvas.draw = ImageDraw.Draw(canvas.im)
    _draw_words(canvas, frame, blocks, words_top)
    tx, ty = _TICKET_SPOT[len(refs)]
    centre = (band[0] + band_w * tx, min(band[1] + band_h * ty, words_top - frame.px(70)))
    _place_ticket(canvas, frame, fields, lang, centre, left=tx < 0.5)
    corner = frame.px(210)
    x = frame.width - frame.margin - corner // 2 if tx < 0.5 else frame.margin + corner // 2
    _named_sticker(canvas, fields, (x, band[1] + band_h - corner // 2), corner)
    return canvas


def compose(
    size: tuple[int, int], template: str, fields: dict[str, Any], images: dict[str, Image.Image], lang: str = "en"
) -> kit.Canvas:
    fields = fields if isinstance(fields, dict) else {}
    lang = "zh-HK" if str(lang).startswith("zh") else "en"
    if template == "prints":
        return _prints(size, fields, images, lang)
    return _photo(size, fields, images, lang)


def content_box(
    size: tuple[int, int], template: str, fields: dict[str, Any], images: dict[str, Image.Image], *, lang: str = "en"
) -> kit.Box:
    """The box that holds every word, ticket, badge and logo of a photo card."""
    return compose(size, template, fields, images, lang).content or (0, 0, 0, 0)


def render(
    template: str, fields: dict[str, Any], images: dict[str, Image.Image], *, size: tuple[int, int], lang: str = "en"
) -> bytes:
    """One photo card as a JPEG. Full chroma, so type keeps a clean edge on a colour."""
    out = BytesIO()
    canvas = compose(size, template, fields, images, lang)
    canvas.im.convert("RGB").save(out, format="JPEG", quality=90, optimize=True, subsampling=0)
    return out.getvalue()
