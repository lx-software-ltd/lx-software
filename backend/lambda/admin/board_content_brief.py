"""The weekly content plan: what the seat is told, what it may stage, and what a card shows.

The plan is grounded in the real listings of the focus neighbourhoods. Each
staged item is checked in code before it can become a card. A failed item
goes back to the seat with the reason. Publishing is not decided here: every
Facebook and Instagram post still waits for the founder in Approvals.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import board_catalog_focus
import board_content_pause
import board_creative_kit
import board_hk
import board_store
from http_common import _log_event

BRIEF_MAX = 4000
SOCIAL = ("facebook", "instagram", "instagram_story")
_INDEX_ROOTS = ("activities", "activity", "search", "about", "areas", "guides", "organisers")
_GUIDE_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_QUERY = re.compile(r"^[\w\-=&%.,]*$")
_TAIL = re.compile(r"[\w\-/]+")
_SITE_URL = re.compile(r"https?://(?:www\.)?siutindei\.com(/[^\s)\]>'\"，。]*)?", re.I)


def _site_url_locale(path: str) -> str:
    """``en``, ``zh-HK``, or empty when the URL has no locale prefix."""
    if path.startswith("/zh-HK"):
        return "zh-HK"
    if path == "/en" or path.startswith("/en/") or path.startswith("/en?"):
        return "en"
    return ""


def _copy_locale_problems(item: dict[str, Any]) -> list[str]:
    """A site URL inside copy must use the locale of that language."""
    problems: list[str] = []
    for text, wrong, reason in (
        (str(item.get("copyEn") or ""), "zh-HK", "English copy links to the Chinese site"),
        (str(item.get("copyZh") or ""), "en", "Chinese copy links to the English site"),
    ):
        if any(_site_url_locale(match.group(1) or "/") == wrong for match in _SITE_URL.finditer(text)):
            problems.append(reason)
    return problems


def site_path_ok(link: str) -> bool:
    """Pages the site always publishes. Area and collection pages are not among them."""
    if link == "":
        return True
    path, _, query = link.partition("?")
    if query and not _QUERY.fullmatch(query):
        return False
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    if path in ("/bot", "/en", "/zh-HK", "/"):
        return True
    rest = path
    if rest.startswith("/en/") or rest.startswith("/zh-HK/"):
        rest = rest[rest.find("/", 1) :]
    elif rest.startswith("/en") or rest.startswith("/zh-HK"):
        return False
    parts = [part for part in rest.split("/") if part]
    if not parts or parts[0] not in _INDEX_ROOTS:
        return False
    if parts[0] == "guides":
        return len(parts) == 1 or (len(parts) == 2 and _GUIDE_SLUG.fullmatch(parts[1]) is not None)
    if parts[0] in ("areas", "organisers"):
        return len(parts) == 1
    return len(parts) == 1 or _TAIL.fullmatch("/".join(parts[1:])) is not None


SPOTLIGHT_THEMES = ("sun", "teal", "cream", "blush", "leaf")
TITLE_MAX = 70
TITLE_ZH_MAX = 26
VOICE_MAX = 600
REPEAT_DAYS = 14

_US = r"(us|siu\s*tin\s*dei|siutindei|(the|our|this)\s+(site|website|app|platform))"
_BOOK = (
    r"bookings|booking\s+(is|opens?)|"
    r"book\s+(it|them|this|an?|your|activities|classes|lessons|camps|sessions|tickets|places?|spots?)"
)
# Claims that the site takes bookings or has an app. "Book with the centre" is allowed.
_NO_PRODUCT = re.compile(
    r"\bbook(ing|ings)?\s+(now|online|directly|here|today)\b"
    rf"|\b({_BOOK})\b[^.!?\n]{{0,40}}\b(through|via|on|in|from|with)\s+{_US}\b"
    r"|\b(the|our|an?|new|mobile)\s+app\b|\bapp\s+store\b|\bgoogle\s+play\b"
    r"|\bsign\s+up\s+(now|today)\b|\b(create|register)\s+(an?\s+|your\s+)?account\b"
    r"|下載.{0,8}(app|應用|程式)|(手機|流動)(app|應用程式|程式)"
    r"|(立即|即刻|線上|網上|馬上|直接)(預約|報名|book)",
    re.I,
)
_ALIASES = {
    "title_en": "title",
    "title_zh": "titleZh",
    "body_en": "body",
    "body_zh": "bodyZh",
    "description": "deck",
    "kicker_zh": "kickerZh",
    "area_zh": "areaZh",
    "chips_zh": "chipsZh",
    "items_zh": "itemsZh",
}


def simplified_characters(text: str) -> str:
    """Characters that exist in Simplified Chinese only.

    A character counts when GB2312 has it and Big5-HKSCS does not. Hong Kong
    Cantonese characters are in HKSCS, so they pass.
    """
    found: list[str] = []
    for ch in text:
        if not "\u4e00" <= ch <= "\u9fff" or ch in found:
            continue
        try:
            ch.encode("big5hkscs")
            continue
        except UnicodeEncodeError:
            pass
        try:
            ch.encode("gb2312")
        except UnicodeEncodeError:
            continue
        found.append(ch)
    return "".join(found)


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _strings(item)]
    if isinstance(value, list):
        return [text for item in value for text in _strings(item)]
    return []


# Cards that show a place, so they name it from the catalog.
PLACE_TEMPLATES = ("spotlight", "photo", "prints")


def _key(text: Any) -> str:
    return "".join(ch for ch in str(text or "").casefold() if ch.isalnum())


def normalise_fields(fields: Any) -> dict[str, Any]:
    """Card fields with the spellings the seat has used mapped to the documented ones."""
    out: dict[str, Any] = {}
    for name, value in (fields if isinstance(fields, dict) else {}).items():
        out.setdefault(_ALIASES.get(str(name), str(name)), value)
    return out


def listings(table: Any, settings: dict[str, Any]) -> list[dict[str, str]]:
    """Listings the board imported for the focus neighbourhoods, as the site shows them."""
    areas = set(board_catalog_focus.focus_area_ids(settings))
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in board_store.list_candidates(table, "imported", limit=400):
        name = " ".join(str(row.get("nameEn") or "").split())
        if not name or _key(name) in seen or (areas and str(row.get("area") or "") not in areas):
            continue
        seen.add(_key(name))
        out.append(
            {
                "name": name,
                "nameZh": " ".join(str(row.get("nameZh") or "").split()),
                "category": str(row.get("category") or ""),
                "where": str(row.get("addressEn") or "").split(",")[0][:40],
                "area": str(row.get("area") or ""),
            }
        )
    return out


def _listing_lines(rows: list[dict[str, str]], *, week: str, budget: int) -> str:
    """As many listings as fit, in an order that changes every week."""
    ordered = sorted(rows, key=lambda row: hashlib.sha256(f"{week}:{row['name']}".encode()).hexdigest())
    lines: list[str] = []
    used = 0
    for row in ordered:
        parts = [row["name"], row["nameZh"], row["category"], row["where"]]
        line = "- " + " | ".join(part for part in parts if part)
        if used + len(line) + 1 > budget:
            break
        lines.append(line)
        used += len(line) + 1
    return "\n".join(lines)


def _area_line(settings: dict[str, Any]) -> str:
    parts = []
    for area in board_catalog_focus.focus_areas(settings):
        slug = re.sub(r"[^a-z0-9]+", "-", str(area.get("district") or "").lower()).strip("-")
        parts.append(
            f"{area['id']} = {area['name']} {area.get('nameZh') or ''} (/en/search?neighbourhood={slug}-{area['id']})"
        )
    return "; ".join(parts) or "none set: write for Hong Kong families"


_PHOTO_BRIEF = (
    "\nPhoto cards use library pictures only (listed below), by id. photo: fields.picture fills the card. "
    "prints: fields.pictures, 1-4 ids laid on a colour. Both take fields.ticket and fields.ticketNote (the day, "
    "the time, the price) and fields.focus [x, y] from 0 to 1. An instagram item may carry slides: 2-6 "
    "{template, fields}, posted as one carousel; fields.title still names the post. Where a picture fits the "
    "place, use it and not a text card."
)


def plan_brief(cfg: dict[str, Any], settings: dict[str, Any], *, photos: bool = False) -> str:
    """``photos`` adds the photo templates. It is off while the library is empty."""
    stickers = ", ".join(board_creative_kit.sticker_names())
    voice = " ".join(str(cfg.get("voice") or "").split())[:VOICE_MAX]
    voice_line = f"Voice: {voice}\n" if voice else ""
    return (
        "Plan next week's content calendar. You write as a parent in the neighbourhood, for the families and the "
        "small local businesses in it. Stage items with content_stage_items, at most 6 a call, then task_finish "
        'with {"items":[]}. Do not put the week in one task_finish.\n'
        "Item: slotAt, channel, pillar, copyEn, copyZh, hashtags, template, fields, linkPath.\n"
        f"Pillars: {cfg.get('pillars')}. Per week: {cfg.get('perWeek')}. Windows HKT: {cfg.get('windowsHkt')}. "
        f"{board_content_pause.social_sentence(cfg)}\n"
        "One more item, not counted above: channel assisted_whatsapp_channel, Thursday 20:00 HKT. "
        "copyZh then copyEn, each under 400 characters: the Thursday List, four places from the list, "
        "no hashtags. A siutindei.com URL in copyZh uses /zh-HK; the same page in copyEn uses /en. "
        "The founder posts it by hand on the WhatsApp Channel.\n"
        f"{voice_line}"
        f"Neighbourhoods (fields.area): {_area_line(settings)}.\n"
        "The card is the post. fields draw it:\n"
        f"- title: the hook, at most {TITLE_MAX} characters, one fact a local parent would repeat. Put *asterisks* round the 1-3 words that matter.\n"
        f"- titleZh: the hook in Hong Kong Traditional Chinese, at most {TITLE_ZH_MAX} characters, with a space where a line may break.\n"
        "- kicker, kickerZh: 2-4 words above the headline. chips, chipsZh: up to 4 short facts (age, price, day, place).\n"
        "- listing: for a spotlight, photo or prints card, and for each such slide, the listing's name exactly as "
        "in the list below. A prints card of several places takes a list.\n"
        f"- sticker: one of {stickers}.\n"
        "Templates: spotlight (one listing), guide (fields.items: 3-5 {title, note} from the list), seasonal (a holiday "
        "or date; the first chip is the dates), quote (fields.credit says who), news (fields.number and fields.unit). "
        "Use at least three templates in a week. The same headline does not run twice on one channel in 14 days.\n"
        "Rules. Name only places in the list. Give no price, age or time the list does not give. Siu Tin Dei is a "
        "free directory: it has no app, takes no bookings and has no sign-up. Traditional Chinese only. Stanley is "
        "赤柱. No photos of children. linkPath is a neighbourhood link above, /en/activities, /en/about, or the "
        "/zh-HK twin. An item that breaks a rule comes back with the reason: fix it and stage it again."
    ) + (_PHOTO_BRIEF if photos else "")


def picture_lines(table: Any, *, week: str, budget: int = 520) -> str:
    """Library pictures the seat may name, in an order that changes every week."""
    import board_content_render
    import board_pictures

    rows = sorted(
        board_pictures.list_pictures(table),
        key=lambda row: hashlib.sha256(f"{week}:{row.get('pictureId')}".encode()).hexdigest(),
    )
    lines: list[str] = []
    used = 0
    for row in rows:
        small = min(int(row.get("width") or 0), int(row.get("height") or 0)) < board_content_render.PHOTO_MIN_SIDE
        parts = [str(row.get("pictureId") or ""), str(row.get("place") or ""), str(row.get("shows") or "")[:70]]
        line = "- " + " | ".join(part for part in parts if part) + (" | prints only" if small else "")
        if used + len(line) + 1 > budget:
            break
        lines.append(line)
        used += len(line) + 1
    return "\n".join(lines)


def plan_context(table: Any, settings: dict[str, Any], *, budget: int, pictures: str = "") -> str:
    """Real listings first, then the library pictures, then the evidence that fits in ``budget`` characters."""
    chunks: list[str] = []
    rows = listings(table, settings)
    picture_chunk = f"Pictures in the library (id | place | what it shows):\n{pictures}" if pictures else ""
    if rows:
        week = board_hk.as_hkt(datetime.now(timezone.utc)).strftime("%G-W%V")
        head = f"Listings on the site ({len(rows)} in focus, name | Chinese name | category | where):\n"
        # The pictures keep their room: a long catalog does not push them out of the brief.
        room = budget - len(head) - (len(picture_chunk) + 2 if picture_chunk else 0)
        chunks.append(head + _listing_lines(rows, week=week, budget=min(1900, room)))
    if picture_chunk:
        chunks.append(picture_chunk)
    perf = [
        {
            "channel": row.get("channel"),
            "title": (row.get("fields") or {}).get("title"),
            "performance": row.get("performance"),
        }
        for row in board_store.list_content(table, "published", limit=40)
        if row.get("performance")
    ]
    if perf:
        chunks.append("Last week's performance:\n" + json.dumps(perf[-8:], default=str, ensure_ascii=False)[:600])
    readout = board_store.get_cache(table, "content:readout")
    if readout and isinstance(readout.get("payload"), dict):
        chunks.append("Last readout:\n" + json.dumps(readout["payload"], default=str, ensure_ascii=False)[:400])
    try:
        import board_research

        holidays = board_research.op_edb_holidays(type("Ctx", (), {"table": table, "settings": settings})(), {})
        chunks.append("Upcoming EDB holidays:\n" + json.dumps(holidays, default=str, ensure_ascii=False)[:500])
    except Exception as exc:
        _log_event("info", tag="board_content_holidays_skipped", error=str(exc)[:200])
    out = ""
    for chunk in chunks:
        # The first chunk has no separator. Reserving two characters for one
        # drops a listing block that already fills the remaining budget.
        gap = 2 if out else 0
        if len(out) + len(chunk) + gap > budget:
            break
        out = f"{out}\n\n{chunk}" if out else chunk
    return out


def full_brief(table: Any, settings: dict[str, Any], cfg: dict[str, Any]) -> str:
    pictures = picture_lines(table, week=board_hk.as_hkt(datetime.now(timezone.utc)).strftime("%G-W%V"))
    brief = plan_brief(cfg, settings, photos=bool(pictures))
    context = plan_context(table, settings, budget=BRIEF_MAX - len(brief) - 2, pictures=pictures)
    return f"{brief}\n\n{context}"[:BRIEF_MAX] if context else brief[:BRIEF_MAX]


def recent_headlines(table: Any, *, days: int = REPEAT_DAYS) -> set[tuple[str, str]]:
    """Channel and headline of every card that ran, or is waiting, inside the window."""
    cutoff = board_hk.to_iso(datetime.now(timezone.utc) - timedelta(days=days))
    seen: set[tuple[str, str]] = set()
    for status in ("creative", "scheduled", "published"):
        rows = board_store._query_all(  # noqa: SLF001
            table,
            IndexName="gsi1",
            KeyConditionExpression="gsi1pk = :pk",
            ExpressionAttributeValues={":pk": board_store.board_pk(f"content#{status}")},
            ScanIndexForward=False,
            Limit=80,
        )
        for row in rows:
            title = _key((row.get("fields") or {}).get("title"))
            if title and str(row.get("slotAt") or "") >= cutoff:
                seen.add((str(row.get("channel") or ""), title))
    return seen


def check_item(
    item: dict[str, Any],
    *,
    known: set[str],
    seen: set[tuple[str, str]],
    pictures: dict[str, dict[str, Any]] | None = None,
) -> list[str]:
    """Why an item may not become a card. Empty when it may.

    ``known`` holds the catalog listing names. ``seen`` holds the channel and
    headline pairs already used; an accepted item is added to it. ``pictures``
    is the library by id; when it is None the library is not consulted.
    """
    import board_content_render

    problems: list[str] = []
    channel = str(item.get("channel") or "")
    fields = normalise_fields(item.get("fields"))
    slides = [normalise_fields(slide["fields"]) for slide in board_content_render.coerce_slides(item.get("slides"))]
    # Every slide is posted, so every slide's words are held to the same rules as the caption.
    text = " ".join(
        _strings({key: item.get(key) for key in ("copyEn", "copyZh", "hashtags")}) + _strings(fields) + _strings(slides)
    )
    simplified = simplified_characters(text)
    if simplified:
        problems.append(f"Traditional Chinese only. These are Simplified: {simplified[:20]}")
    if "斯坦利" in text:
        problems.append("Stanley is 赤柱 in Hong Kong, not 斯坦利")
    claim = _NO_PRODUCT.search(text)
    if claim:
        problems.append(
            f"'{claim.group(0)}': Siu Tin Dei has no app, bookings or sign-up. Say 'find it on siutindei.com'"
        )
    link = str(item.get("linkPath") or "")
    if link and not site_path_ok(link):
        problems.append(f"linkPath {link[:60]} is not a page on the site")
    problems.extend(_copy_locale_problems(item))
    if channel not in SOCIAL:
        return problems
    title = str(fields.get("title") or "").replace("*", "").strip()
    if not title:
        problems.append("fields.title is the headline on the card. Add it")
    elif len(title) > TITLE_MAX:
        problems.append(f"fields.title is {len(title)} characters. Keep it to {TITLE_MAX}")
    if len(str(fields.get("titleZh") or "").replace("*", "").replace(" ", "")) > TITLE_ZH_MAX:
        problems.append(f"fields.titleZh is too long. Keep it to {TITLE_ZH_MAX} characters")
    for index, slide in enumerate(slides, start=1):
        if len(str(slide.get("title") or "").replace("*", "").strip()) > TITLE_MAX:
            problems.append(f"slide {index}: title is too long. Keep it to {TITLE_MAX} characters")
        if len(str(slide.get("titleZh") or "").replace("*", "").replace(" ", "")) > TITLE_ZH_MAX:
            problems.append(f"slide {index}: titleZh is too long. Keep it to {TITLE_ZH_MAX} characters")
    problems.extend(board_content_render.slide_problems(item, pictures))
    if known:
        problems.extend(_listing_problems(item, fields, known))
    pair = (channel, _key(title))
    if title and pair in seen:
        problems.append(f"'{title}' already ran on {channel} in the last {REPEAT_DAYS} days. Write a new headline")
    if not problems and title:
        seen.add(pair)
    return problems


def _names(value: Any) -> list[str]:
    values = value if isinstance(value, list) else [value]
    return [" ".join(str(name).split()) for name in values if str(name or "").strip()]


def _on_site(name: str, known: set[str]) -> bool:
    key = _key(name)
    return any(key == other or (len(key) >= 8 and (key in other or other in key)) for other in known)


def _listing_problems(item: dict[str, Any], fields: dict[str, Any], known: set[str]) -> list[str]:
    """A card that shows a place names it from the catalog. Any listing named anywhere must be real."""
    import board_content_render

    problems: list[str] = []
    cards = board_content_render.item_cards(item)
    if item.get("slides"):
        cards.append(("", "", fields))
    for label, template, card in cards:
        names = _names(card.get("listing"))
        if not names and template in PLACE_TEMPLATES:
            noun = "spotlight" if template == "spotlight" else f"{template} card"
            problems.append(f"{label}a {noun} names its listing in fields.listing, exactly as in the list")
        problems.extend(
            f"{label}'{name}' is not a listing on the site. Use a name from the list"
            for name in names
            if not _on_site(name, known)
        )
    return problems


def known_names(table: Any, settings: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    for row in listings(table, settings):
        names.update(key for key in (_key(row["name"]), _key(row["nameZh"])) if key)
    return names


def screen(
    table: Any, settings: dict[str, Any], items: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split items into those that may become cards and those sent back with reasons."""
    import board_content_render
    import board_pictures

    known = known_names(table, settings)
    seen = recent_headlines(table)
    named = any(board_content_render.picture_ids(item) for item in items)
    pictures = board_pictures.library(table) if named else {}
    kept: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for item in items:
        problems = check_item(item, known=known, seen=seen, pictures=pictures)
        if problems:
            rejected.append({"slotAt": item.get("slotAt"), "channel": item.get("channel"), "problems": problems})
        else:
            kept.append(item)
    return kept, rejected


def card_fields(doc: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    """The fields a card is drawn from.

    The headline falls back to the first sentence of the caption. The caption
    itself is not printed on the card. The plate names the item's
    neighbourhood, else the first focus neighbourhood.
    """
    fields = normalise_fields(doc.get("fields"))
    if not fields.get("title"):
        caption = str(doc.get("copyEn") or doc.get("copyZh") or "Siu Tin Dei")
        fields["title"] = re.split(r"(?<=[.!?。！？])\s", caption.strip(), maxsplit=1)[0][:80]
    fields.setdefault("pillar", doc.get("pillar") or "")
    wanted = str(fields.get("area") or "").strip()
    area = next(
        (row for row in board_catalog_focus.areas() if wanted.lower() in (str(row["id"]), str(row["name"]).lower())),
        None,
    )
    if area is None and not wanted:
        area = next(iter(board_catalog_focus.focus_areas(settings)), None)
    if area:
        fields["area"] = area["name"]
        fields.setdefault("areaZh", area.get("nameZh") or "")
    if not fields.get("theme") and str(doc.get("template") or "spotlight") in ("spotlight", "prints"):
        # One colour per day, so neighbouring posts on the grid differ.
        try:
            day = board_hk.as_hkt(board_hk.parse_iso(str(doc.get("slotAt") or ""))).toordinal()
        except (ValueError, TypeError):
            day = 0
        fields["theme"] = SPOTLIGHT_THEMES[day % len(SPOTLIGHT_THEMES)]
    return fields
