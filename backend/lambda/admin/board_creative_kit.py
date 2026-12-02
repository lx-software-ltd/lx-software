"""Brand tokens and the drawn parts of a content card.

``board_creative_text`` sets the type. ``board_creative`` arranges these
parts into the five templates.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from board_creative_text import Block, has_cjk, runs, spans, text_width
from board_creative_text import font as _font
from PIL import Image, ImageDraw, ImageFilter

BRAND_DIR = Path(__file__).resolve().parent / "brand"

Color = tuple[int, int, int]
Box = tuple[int, int, int, int]

_FALLBACK_THEME = {"bg": "#fffaec", "ink": "#2e1d12", "soft": "#8a7461", "pop": "#f5c51b", "line": "#2e1d12"}


@dataclass(frozen=True)
class Theme:
    name: str
    bg: Color
    ink: Color
    soft: Color
    pop: Color
    line: Color


def hex_color(value: str) -> Color:
    text = str(value).strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


@lru_cache(maxsize=1)
def brand() -> dict[str, Any]:
    path = BRAND_DIR / "brand.json"
    raw = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return raw if isinstance(raw, dict) else {}


def theme(name: str) -> Theme:
    themes = brand().get("themes")
    themes = themes if isinstance(themes, dict) else {}
    key = name if name in themes else "cream"
    raw = {**_FALLBACK_THEME, **(themes.get(key) or {})}
    return Theme(key, *(hex_color(raw[part]) for part in ("bg", "ink", "soft", "pop", "line")))


def theme_for(template: str, wanted: str = "") -> Theme:
    themes = brand().get("themes")
    if wanted and isinstance(themes, dict) and wanted in themes:
        return theme(wanted)
    by_template = brand().get("templates")
    return theme(str((by_template if isinstance(by_template, dict) else {}).get(template) or "cream"))


class Canvas:
    """An image plus the box that holds everything a reader must see."""

    def __init__(self, size: tuple[int, int], palette: Theme) -> None:
        self.im = Image.new("RGB", size, palette.bg)
        self.draw = ImageDraw.Draw(self.im)
        self.theme = palette
        self.content: Box | None = None
        self.taken: list[Box] = []

    def mark(self, box: tuple[float, float, float, float]) -> None:
        x0, y0, x1, y1 = (round(v) for v in box)
        self.taken.append((x0, y0, x1, y1))
        if self.content is None:
            self.content = (x0, y0, x1, y1)
            return
        a = self.content
        self.content = (min(a[0], x0), min(a[1], y0), max(a[2], x1), max(a[3], y1))

    def text(self, x: float, baseline: float, text: str, size: int, weight: int, fill: Color) -> float:
        for kind, run in runs(text):
            face = _font(kind, size, weight)
            self.draw.text((x, baseline), run, font=face, fill=fill, anchor="ls")
            x += face.getlength(run)
        return x

    def block(self, block: Block, x: int, y: int, *, fill: Color) -> int:
        """Draw a fitted block with its top-left at ``x, y``. Returns the bottom."""
        size, weight = block.size, block.weight
        text = "".join(word.text for line in block.lines for word in line)
        rise = 0.88 if has_cjk(text) else 0.78
        pad = size * 0.11
        for row, line in enumerate(block.lines):
            baseline = y + row * block.line_height + size * rise
            placed = [(x + left, x + right, word) for left, right, word in spans(line, size, weight)]
            start: float | None = None
            for index, (left, right, word) in enumerate(placed):
                if word.em and start is None:
                    start = left
                closes = index + 1 == len(placed) or not placed[index + 1][2].em
                if word.em and closes and start is not None:
                    self.draw.rounded_rectangle(
                        (start - pad, baseline - size * 0.76, right + pad, baseline + size * 0.2),
                        radius=max(8, size // 6),
                        fill=self.theme.pop,
                    )
                    start = None
            for left, _right, word in placed:
                self.text(left, baseline, word.text, size, weight, self.theme.line if word.em else fill)
        bottom = y + block.height
        self.mark((x, y, x + block.width, bottom))
        return bottom

    def tile(self, box: Box, *, fill: Color, radius: int, outline: int = 4, shadow: int = 6) -> None:
        """A filled shape with an outline and a hard offset shadow, like a sticker."""
        x0, y0, x1, y1 = box
        if shadow:
            self.draw.rounded_rectangle(
                (x0 + shadow, y0 + shadow, x1 + shadow, y1 + shadow), radius=radius, fill=self.theme.line
            )
        self.draw.rounded_rectangle(box, radius=radius, fill=fill, outline=self.theme.line, width=outline)
        self.mark((x0, y0, x1 + shadow, y1 + shadow))

    def label(self, box: Box, text: str, size: int, weight: int, fill: Color, *, pad: int) -> None:
        """Text centred vertically in ``box``, starting ``pad`` from its left edge."""
        x0, y0, _x1, y1 = box
        lift = 0.37 if has_cjk(text) else 0.35
        self.text(x0 + pad, (y0 + y1) / 2 + size * lift, text, size, weight, fill)


def plate_size(en: str, zh: str, height: int) -> tuple[int, int]:
    size = round(height * 0.5)
    pad = round(height * 0.42)
    gap = round(height * 0.3) if en and zh else 0
    return round(pad * 2 + text_width(en, size, 600) + gap + text_width(zh, size, 600)), height


def plate(canvas: Canvas, x: int, y: int, en: str, zh: str, *, height: int = 88) -> Box:
    """The neighbourhood as a Hong Kong street sign: white plate, dark border, both languages."""
    width, _ = plate_size(en, zh, height)
    box = (x, y, x + width, y + height)
    canvas.tile(
        box, fill=hex_color(str(brand().get("plate") or "#ffffff")), radius=round(height * 0.16), outline=5, shadow=7
    )
    size = round(height * 0.5)
    pad = round(height * 0.42)
    ink = hex_color(_FALLBACK_THEME["ink"])
    cursor = float(x)
    if en:
        canvas.label(box, en, size, 600, ink, pad=pad)
        cursor = x + pad + text_width(en, size, 600)
    if zh:
        offset = round(cursor - x + (height * 0.3 if en else pad))
        canvas.label(box, zh, size, 600, ink, pad=offset)
    rivet = max(3, height // 22)
    for cx in (x + pad // 2, x + width - pad // 2):
        canvas.draw.ellipse((cx - rivet, y + height // 2 - rivet, cx + rivet, y + height // 2 + rivet), fill=ink)
    return box


def pill(canvas: Canvas, x: int, y: int, text: str, *, size: int = 34) -> Box:
    """The kicker: a solid pill in the ink colour with the background colour as text."""
    height = round(size * 1.7)
    pad = round(size * 0.75)
    box = (x, y, round(x + pad * 2 + text_width(text, size, 600)), y + height)
    canvas.draw.rounded_rectangle(box, radius=height // 2, fill=canvas.theme.ink)
    canvas.label(box, text, size, 600, canvas.theme.bg, pad=pad)
    canvas.mark(box)
    return box


def chip_rows(labels: list[str], *, max_width: int, size: int, max_rows: int = 2) -> list[list[tuple[str, int]]]:
    """Lay chips out in rows. Each entry is the label and its width."""
    pad = round(size * 0.62)
    gap = round(size * 0.5)
    rows: list[list[tuple[str, int]]] = [[]]
    used = 0
    for label in labels:
        width = round(text_width(label, size, 600) + pad * 2)
        if width > max_width:
            continue
        if rows[-1] and used + gap + width > max_width:
            if len(rows) == max_rows:
                break
            rows.append([])
            used = 0
        used += width + (gap if rows[-1] else 0)
        rows[-1].append((label, width))
    return [row for row in rows if row]


def chips_height(rows: list[list[tuple[str, int]]], size: int) -> int:
    if not rows:
        return 0
    return len(rows) * round(size * 1.75) + (len(rows) - 1) * round(size * 0.55) + 6


def chips(
    canvas: Canvas, x: int, y: int, rows: list[list[tuple[str, int]]], *, size: int, first_solid: bool = False
) -> int:
    """Fact chips: age, price, day, place. Returns the bottom."""
    height = round(size * 1.75)
    pad = round(size * 0.62)
    gap = round(size * 0.5)
    for row_index, row in enumerate(rows):
        cursor = x
        for index, (label, width) in enumerate(row):
            box = (cursor, y, cursor + width, y + height)
            solid = first_solid and row_index == 0 and index == 0
            canvas.tile(
                box, fill=canvas.theme.line if solid else canvas.theme.pop, radius=height // 2, outline=4, shadow=5
            )
            canvas.label(box, label, size, 600, canvas.theme.pop if solid else canvas.theme.line, pad=pad)
            cursor += width + gap
        y += height + round(size * 0.55)
    return y


def sticker_names() -> list[str]:
    folder = BRAND_DIR / "stickers"
    return sorted(path.stem for path in folder.glob("*.png")) if folder.is_dir() else []


def pick_sticker(fields: dict[str, Any]) -> str | None:
    """The sticker the item names, else a stable choice from its headline."""
    names = sticker_names()
    wanted = str(fields.get("sticker") or "").strip().lower()
    if wanted == "none" or not names:
        return None
    if wanted in names:
        return wanted
    seed = str(fields.get("title") or fields.get("headline") or fields.get("quote") or "")
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return names[digest[0] % len(names)]


@lru_cache(maxsize=32)
def _picture(relative: str) -> Image.Image | None:
    path = BRAND_DIR / relative
    if not path.is_file():
        return None
    with Image.open(path) as handle:
        return handle.convert("RGBA")


def sticker(canvas: Canvas, name: str, *, centre: tuple[int, int], size: int, angle: float = 0.0) -> None:
    """Paste a Small World sticker with a die-cut white edge and a hard shadow."""
    art = _picture(f"stickers/{name}.png")
    if art is None:
        return
    # Built at twice the size and scaled down, so the cut edge is smooth.
    big = size * 2
    edge = max(12, big // 20)
    scale = big / max(art.size)
    art = art.resize((round(art.width * scale), round(art.height * scale)), Image.Resampling.LANCZOS)
    padded = Image.new("RGBA", (art.width + edge * 4, art.height + edge * 4), (0, 0, 0, 0))
    padded.paste(art, (edge * 2, edge * 2), art)
    grown = padded.getchannel("A").filter(ImageFilter.GaussianBlur(edge * 0.6)).point(lambda v: 255 if v > 20 else 0)
    backing = Image.new("RGBA", padded.size, (255, 255, 255, 0))
    backing.putalpha(grown)
    backing.alpha_composite(padded)
    shade = Image.new("RGBA", padded.size, (*canvas.theme.line, 0))
    shade.putalpha(grown)
    if angle:
        backing = backing.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
        shade = shade.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    final = (backing.width // 2, backing.height // 2)
    backing = backing.resize(final, Image.Resampling.LANCZOS)
    shade = shade.resize(final, Image.Resampling.LANCZOS)
    left = centre[0] - backing.width // 2
    top = centre[1] - backing.height // 2
    drop = max(5, size // 30)
    canvas.im.paste(shade, (left + drop, top + drop), shade)
    canvas.im.paste(backing, (left, top), backing)
    canvas.taken.append((left, top, left + backing.width, top + backing.height))


def footer(canvas: Canvas, *, margin: int, bottom: int, height: int = 92) -> int:
    """Logo mark and wordmark on the left, the site on the right. Returns the top."""
    top = bottom - height
    width = canvas.im.width
    cursor = margin
    mark = _picture(str(brand().get("logoMark") or "logo-mark.png"))
    if mark is not None:
        logo = mark.copy()
        logo.thumbnail((height, height), Image.Resampling.LANCZOS)
        canvas.im.paste(logo, (cursor, top + (height - logo.height) // 2), logo)
        cursor += logo.width + round(height * 0.2)
    wordmark = _picture(str(brand().get("wordmark") or "wordmark.png"))
    if wordmark is not None:
        word = wordmark.copy()
        word.thumbnail((width, round(height * 0.46)), Image.Resampling.LANCZOS)
        canvas.im.paste(word, (cursor, top + (height - word.height) // 2), word)
    site = str(brand().get("site") or "siutindei.com")
    size = round(height * 0.4)
    box = (round(width - margin - text_width(site, size, 600)), top, width - margin, bottom)
    canvas.label(box, site, size, 600, canvas.theme.ink, pad=0)
    canvas.mark((margin, top, width - margin, bottom))
    return top
