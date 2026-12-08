"""Draw a calendar item: text cards, photo cards and carousel slides.

A feed item draws an English and a Chinese card and posts the first. A story
draws one. An Instagram item with ``slides`` draws one picture per slide and
posts them all as a carousel, so each slide carries both languages itself.

A photo card is drawn only from pictures in the library. A picture that is
not there stops the render and, at the slot, the publish.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

import board_content
import board_content_brief
import board_creative
import board_creative_photo
import board_pictures
import board_staff
import board_store
from contract_constants import BOARD_KEY
from PIL import Image

SLIDES_MIN = 2
# Set by the 25-second publish budget, not by Instagram: each slide is a Graph
# call and a status read before the carousel itself can be made.
SLIDES_MAX = 6
# Slides kept on a row, so an over-long carousel is reported and not cut short.
_SLIDES_STORED = 12
# A smaller picture is soft when it fills a 1080 card. It still works as a print.
PHOTO_MIN_SIDE = 720


def coerce_slides(value: Any) -> list[dict[str, Any]]:
    """Slides as ``{template, fields}``. Anything else in the list is dropped."""
    slides: list[dict[str, Any]] = []
    for raw in value if isinstance(value, list) else []:
        if not isinstance(raw, dict):
            continue
        template = str(raw.get("template") or "").strip().lower()[:40]
        slides.append({"template": template, "fields": board_content.coerce_fields(raw.get("fields")) or {}})
    return slides[:_SLIDES_STORED]


def is_carousel(doc: dict[str, Any]) -> bool:
    return str(doc.get("channel") or "") == "instagram" and len(coerce_slides(doc.get("slides"))) >= SLIDES_MIN


def item_cards(item: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """Label, template and fields of each card the item draws: its slides, else itself."""
    slides = coerce_slides(item.get("slides"))
    if slides:
        return [
            (f"slide {index}: ", slide["template"], board_content_brief.normalise_fields(slide["fields"]))
            for index, slide in enumerate(slides, start=1)
        ]
    template = str(item.get("template") or "spotlight")
    return [("", template, board_content_brief.normalise_fields(item.get("fields")))]


def picture_ids(item: dict[str, Any]) -> list[str]:
    """Every library id the item names, on the row or on a slide, once each."""
    cards = item_cards(item)
    if item.get("slides"):
        cards.append(("", str(item.get("template") or ""), board_content_brief.normalise_fields(item.get("fields"))))
    found: list[str] = []
    for _label, template, fields in cards:
        for ref in board_creative_photo.picture_refs(template, fields):
            if ref not in found:
                found.append(ref)
    return found


def slide_problems(item: dict[str, Any], library: dict[str, dict[str, Any]] | None) -> list[str]:
    """Why the item's cards cannot be drawn. ``library`` is skipped when None."""
    problems: list[str] = []
    slides = coerce_slides(item.get("slides"))
    if slides:
        if str(item.get("channel") or "") != "instagram":
            problems.append("slides make an Instagram carousel. Use channel instagram, or leave slides out")
        if not SLIDES_MIN <= len(slides) <= SLIDES_MAX:
            problems.append(f"a carousel has {SLIDES_MIN} to {SLIDES_MAX} slides. This one has {len(slides)}")
    for label, template, fields in item_cards(item):
        if slides and template not in board_content.TEMPLATES:
            problems.append(f"{label}template is one of {', '.join(board_content.TEMPLATES)}")
            continue
        if template not in board_creative_photo.TEMPLATES:
            continue
        refs = board_creative_photo.picture_refs(template, fields)
        if not refs:
            where = "fields.picture" if template == "photo" else "fields.pictures"
            problems.append(f"{label}a {template} card names a library picture in {where}")
        cut = fields.get("slice")
        if cut not in (None, "") and board_creative_photo.slice_of(cut) is None:
            problems.append(f'{label}slice is written "2/3": the second of three cuts of one picture')
        if library is None:
            continue
        for ref in refs:
            row = library.get(ref)
            if not row:
                problems.append(f"{label}picture {ref[:40]} is not in the library. Use an id from the list")
            elif template == "photo" and min(int(row.get("width") or 0), int(row.get("height") or 0)) < PHOTO_MIN_SIDE:
                problems.append(f"{label}picture {ref[:40]} is too small to fill a card. Use it on a prints card")
    return problems


def require_drawable(table: Any, item: dict[str, Any]) -> None:
    """Refuse an item before it is saved when its cards could not be drawn."""
    library = board_pictures.library(table) if picture_ids(item) else {}
    problems = slide_problems(item, library)
    if problems:
        raise board_content.ContentError(problems[0])


def missing_pictures(table: Any, doc: dict[str, Any]) -> list[str]:
    """Pictures the item shows that have left the library since it was drawn."""
    return [ref for ref in picture_ids(doc) if not board_pictures.get(table, ref)]


def _load(table: Any, doc: dict[str, Any]) -> dict[str, Image.Image]:
    try:
        return {ref: board_pictures.load(table, ref) for ref in picture_ids(doc)}
    except board_pictures.PictureError as exc:
        raise board_content.ContentError(str(exc)) from exc


def _slide_fields(doc: dict[str, Any], slide: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    """A slide's fields with the plate and the day's colour filled in, as for any card."""
    given = board_content_brief.normalise_fields(slide.get("fields"))
    fields = board_content_brief.card_fields({**doc, "template": slide["template"], "fields": given}, settings)
    # A slide may be a picture with no headline, and it does not repeat the pillar.
    if not given.get("title"):
        fields.pop("title", None)
    fields.pop("pillar", None)
    if str(given.get("area") or "").strip().lower() == "none":
        fields["area"] = fields["areaZh"] = ""
    return fields


def _jpeg(png: bytes) -> bytes:
    out = BytesIO()
    with Image.open(BytesIO(png)) as im:
        im.convert("RGB").save(out, format="JPEG", quality=92, optimize=True, subsampling=0)
    return out.getvalue()


def _draw(
    template: str,
    fields: dict[str, Any],
    images: dict[str, Image.Image],
    *,
    size: tuple[int, int],
    lang: str,
    jpeg: bool,
) -> tuple[bytes, str]:
    if template in board_creative_photo.TEMPLATES:
        try:
            return board_creative_photo.render(template, fields, images, size=size, lang=lang), "jpg"
        except board_creative_photo.PhotoError as exc:
            raise board_content.ContentError(str(exc)) from exc
    if size == board_creative.STORY_SIZE:
        png = board_creative.render_story(template, fields, lang=lang)
    else:
        png = board_creative.render_card(template, fields, lang=lang, portrait=size == board_creative.PORTRAIT_SIZE)
    return (_jpeg(png), "jpg") if jpeg else (png, "png")


def render_item(table: Any, doc: dict[str, Any]) -> dict[str, Any]:
    settings = board_store.load_settings(table)
    channel = str(doc.get("channel") or "facebook")
    images = _load(table, doc)
    cid = str(doc["contentId"])
    if channel == "instagram_story":
        size = board_creative.STORY_SIZE
    else:
        # The Instagram feed shows 4:5 at full width. Facebook stays square.
        size = board_creative.PORTRAIT_SIZE if channel == "instagram" else board_creative.CARD_SIZE
    if is_carousel(doc):
        # Every slide is posted, and Instagram wants one file type across a carousel.
        drawn = [
            _draw(slide["template"], _slide_fields(doc, slide, settings), images, size=size, lang="en", jpeg=True)
            for slide in coerce_slides(doc.get("slides"))
        ]
    else:
        fields = board_content_brief.card_fields(doc, settings)
        template = str(doc.get("template") or "spotlight")
        only_chinese = bool(doc.get("copyZh")) and not doc.get("copyEn")
        langs = ("zh-HK" if only_chinese else "en",) if channel == "instagram_story" else ("en", "zh-HK")
        drawn = [_draw(template, fields, images, size=size, lang=lang, jpeg=False) for lang in langs]
    keys = [f"board/{BOARD_KEY}/content/{cid}/{index}.{kind}" for index, (_raw, kind) in enumerate(drawn)]
    for key, (raw, _kind) in zip(keys, drawn, strict=True):
        board_staff._blob_put(key, raw)  # noqa: SLF001
    for stale in doc.get("creativeKeys") or []:
        if stale not in keys:
            board_staff._blob_delete(str(stale))  # noqa: SLF001
    doc["creativeKeys"] = keys
    doc["status"] = "creative"
    doc["updatedAt"] = board_store.now_iso()
    board_store.put_content(table, doc)
    return doc
