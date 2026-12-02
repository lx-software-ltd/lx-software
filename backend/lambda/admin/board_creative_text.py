"""Fonts and mixed-script text layout for the content cards.

Latin text is set in Fredoka and Chinese in Noto Sans TC, on one baseline.
A headline is fitted to its box: the largest size that fits wins.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache, partial
from pathlib import Path
from typing import Any

from PIL import ImageFont

FONTS = Path(__file__).resolve().parent / "fonts"
LATIN_FONT = FONTS / "Fredoka-Variable.ttf"
CJK_FONT = FONTS / "NotoSansTC-Regular.otf"
NO_LINE_START = "，。！？、；：」』）》…"
# How far the type may shrink to keep an emphasised phrase on one line.
KEEP_TOGETHER = 0.8

_PICTOGRAPHS = re.compile("[\U0001f000-\U0001faff\ufe0f\u200d]")


@dataclass(frozen=True)
class Word:
    """One unbreakable piece of a line. ``glue`` means no space goes before it."""

    text: str
    em: bool = False
    glue: bool = False


@dataclass(frozen=True)
class Block:
    size: int
    weight: int
    lines: tuple[tuple[Word, ...], ...]
    line_height: int
    width: int

    @property
    def height(self) -> int:
        return self.line_height * len(self.lines)


def _set_weight(face: ImageFont.FreeTypeFont, weight: int) -> None:
    """Set the weight axis by name. Axis order differs between font files."""
    try:
        axes = face.get_variation_axes()
    except OSError:
        return
    values: list[float] = []
    for axis in axes:
        name = axis.get("name")
        label = name.decode("ascii", "ignore") if isinstance(name, bytes) else str(name)
        low, high = float(axis.get("minimum") or 0), float(axis.get("maximum") or 0)
        want = float(weight) if label.lower() == "weight" else float(axis.get("default") or low)
        values.append(min(max(want, low), high))
    face.set_variation_by_axes(values)


@lru_cache(maxsize=64)
def font(script: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
    if script == "cjk":
        face = ImageFont.truetype(str(CJK_FONT), size=size)
        # Fredoka is a heavy face. Chinese needs two steps more to sit beside it.
        _set_weight(face, weight + 200 if weight >= 600 else weight)
        return face
    face = ImageFont.truetype(str(LATIN_FONT), size=size)
    _set_weight(face, weight)
    return face


def script_of(ch: str) -> str:
    code = ord(ch)
    if 0x2E80 <= code <= 0x9FFF or 0xF900 <= code <= 0xFAFF or 0xFE30 <= code <= 0xFE4F:
        return "cjk"
    if 0xFF00 <= code <= 0xFFEF or 0x20000 <= code <= 0x2FA1F:
        return "cjk"
    # Arrows, shapes and ticks are missing from Fredoka and present in Noto Sans TC.
    return "cjk" if 0x2190 <= code <= 0x2BFF else "latin"


def has_cjk(text: str) -> bool:
    return any(script_of(ch) == "cjk" for ch in text)


def runs(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for ch in text:
        kind = out[-1][0] if ch == " " and out else script_of(ch)
        if out and out[-1][0] == kind:
            out[-1] = (kind, out[-1][1] + ch)
        else:
            out.append((kind, ch))
    return out


def clean(value: Any) -> str:
    text = _PICTOGRAPHS.sub("", str(value or ""))
    return " ".join(text.split())


def words(value: Any, *, phrases: bool = False) -> list[Word]:
    """Split text into words. ``*word*`` marks emphasis.

    Each Chinese character is a word, so a line can break anywhere. With
    ``phrases`` a line breaks only at the spaces the writer put in.
    """
    text = re.sub(r"\*{2,}", "*", clean(value))
    parts = text.split("*")
    if len(parts) % 2 == 0:
        parts = [text.replace("*", "")]
    out: list[Word] = []
    spaced = False
    for index, part in enumerate(parts):
        em = index % 2 == 1
        buf = ""
        buf_glue = False
        for ch in part:
            if ch == " ":
                if buf:
                    out.append(Word(buf, em, buf_glue))
                    buf = ""
                spaced = True
                continue
            if phrases or script_of(ch) == "latin":
                if not buf:
                    buf_glue = bool(out) and not spaced
                buf += ch
                spaced = False
                continue
            if buf:
                out.append(Word(buf, em, buf_glue))
                buf = ""
            if ch in NO_LINE_START and out:
                out[-1] = Word(out[-1].text + ch, out[-1].em, out[-1].glue)
            else:
                out.append(Word(ch, em, bool(out) and not spaced))
            spaced = False
        if buf:
            out.append(Word(buf, em, buf_glue))
    return out


_MEASURE_AT = 100


@lru_cache(maxsize=4096)
def _unit_width(text: str, weight: int) -> float:
    return sum(font(kind, _MEASURE_AT, weight).getlength(run) for kind, run in runs(text))


def text_width(text: str, size: int, weight: int) -> float:
    """Width at ``size``. Measured once at a reference size, since advances scale with size."""
    return _unit_width(text, weight) * size / _MEASURE_AT


def space_width(size: int, weight: int) -> float:
    return text_width(" ", size, weight)


def spans(line: tuple[Word, ...] | list[Word], size: int, weight: int) -> list[tuple[float, float, Word]]:
    """Left and right edge of each word, from the start of the line.

    Emphasised words get room on both sides for the box drawn behind them.
    """
    pad = size * 0.11
    out: list[tuple[float, float, Word]] = []
    cursor = 0.0
    for index, word in enumerate(line):
        if index and not word.glue:
            cursor += space_width(size, weight)
        if word.em != (out[-1][2].em if out else False):
            cursor += pad
        end = cursor + text_width(word.text, size, weight)
        out.append((cursor, end, word))
        cursor = end
    return out


def line_width(line: tuple[Word, ...] | list[Word], size: int, weight: int) -> float:
    placed = spans(line, size, weight)
    if not placed:
        return 0.0
    return placed[-1][1] + (size * 0.11 if placed[-1][2].em else 0.0)


def _units(items: list[Word]) -> list[list[Word]]:
    """Words that stay together: a comma or full stop never starts a line."""
    units: list[list[Word]] = []
    for word in items:
        if units and word.glue and not any(ch.isalnum() for ch in word.text):
            units[-1].append(word)
        else:
            units.append([word])
    return units


def _wrap(items: list[Word], size: int, weight: int, max_width: float) -> list[list[Word]] | None:
    """Greedy wrap. ``None`` when one word is wider than the box."""
    lines: list[list[Word]] = []
    current: list[Word] = []
    for unit in _units(items):
        if line_width(unit, size, weight) > max_width:
            return None
        if current and line_width([*current, *unit], size, weight) > max_width:
            lines.append(current)
            current = list(unit)
        else:
            current.extend(unit)
    if current:
        lines.append(current)
    return lines


def _balance(items: list[Word], size: int, weight: int, max_width: float, count: int) -> list[list[Word]]:
    """Split into ``count`` lines that read well.

    Greedy wrapping leaves one word alone on the last line. This keeps the
    line count and, in order: avoids one-word lines and breaks inside an
    emphasised phrase, makes the widest line as narrow as it can be, and
    evens the lines out. Ties leave the last line shortest.
    """
    units = _units(items)
    total = len(units)
    widths: dict[tuple[int, int], float] = {}
    for start in range(total):
        line: list[Word] = []
        for end in range(start + 1, total + 1):
            line.extend(units[end - 1])
            width = round(line_width(line, size, weight), 2)
            if width > max_width:
                break
            widths[start, end] = width
    worst = (float("inf"), float("inf"), float("inf"))
    best = [[worst] * (count + 1) for _ in range(total + 1)]
    cut = [[0] * (count + 1) for _ in range(total + 1)]
    best[0][0] = (0.0, 0.0, 0.0)
    for used in range(1, count + 1):
        for end in range(used, total + 1):
            for start in range(used - 1, end):
                span = widths.get((start, end))
                before = best[start][used - 1]
                if span is None or before == worst:
                    continue
                alone = end - start == 1 and total > count
                splits = start > 0 and units[start - 1][-1].em and units[start][0].em
                cost = (before[0] + alone + splits, max(before[1], span), before[2] + span * span)
                if cost < best[end][used] or (cost == best[end][used] and used == count):
                    best[end][used] = cost
                    cut[end][used] = start
    if best[total][count] == worst:
        return _wrap(items, size, weight, max_width) or []
    lines: list[list[Word]] = []
    end = total
    for used in range(count, 0, -1):
        start = cut[end][used]
        lines.append([word for unit in units[start:end] for word in unit])
        end = start
    return lines[::-1]


def _clip(lines: list[list[Word]], size: int, weight: int, max_width: float, max_lines: int) -> list[list[Word]]:
    if len(lines) <= max_lines:
        return lines
    kept = lines[:max_lines]
    last = list(kept[-1])
    dots = Word("…", glue=True)
    while last and line_width([*last, dots], size, weight) > max_width:
        last.pop()
    kept[-1] = [*last, dots]
    return kept


def _chop(items: list[Word], size: int, weight: int, max_width: float) -> list[Word]:
    """Break words that are wider than the box into pieces that fit."""
    out: list[Word] = []
    for word in items:
        piece = ""
        glue = word.glue
        for ch in word.text:
            if piece and text_width(piece + ch, size, weight) > max_width:
                out.append(Word(piece, word.em, glue))
                piece, glue = ch, True
            else:
                piece += ch
        if piece:
            out.append(Word(piece, word.em, glue))
    return out


def _split_emphasis(lines: list[list[Word]]) -> bool:
    return any(above and below and above[-1].em and below[0].em for above, below in zip(lines, lines[1:], strict=False))


def _largest(
    items: list[Word],
    *,
    width: int,
    height: int,
    sizes: tuple[int, ...],
    weight: int,
    max_lines: int,
    leading: float,
    balance: bool,
) -> Block | None:
    """The largest size that fits, or a slightly smaller one that keeps an emphasised phrase on one line."""
    biggest: Block | None = None
    for size in sizes:
        if biggest and size < biggest.size * KEEP_TOGETHER:
            break
        lines = _wrap(items, size, weight, width)
        line_height = round(size * leading)
        if lines is None or len(lines) > max_lines or len(lines) * line_height > height:
            continue
        if balance and len(lines) > 1:
            lines = _balance(items, size, weight, width, len(lines))
        block = _block(lines, size, weight, line_height)
        if not _split_emphasis(lines):
            return block
        biggest = biggest or block
    return biggest


def fit(
    value: Any,
    *,
    width: int,
    height: int,
    sizes: tuple[int, ...],
    weight: int = 700,
    max_lines: int = 5,
    balance: bool = True,
) -> Block:
    """The largest size at which the text fits the box. The smallest size is clipped with an ellipsis.

    Chinese prefers to break at the writer's spaces, as long as that costs
    less than a quarter of the size.
    """
    items = words(value)
    chinese = has_cjk("".join(word.text for word in items))
    leading = 1.2 if chinese else 1.06
    largest = partial(
        _largest,
        width=width,
        height=height,
        sizes=sizes,
        weight=weight,
        max_lines=max_lines,
        leading=leading,
        balance=balance,
    )
    best = largest(items)
    if chinese:
        phrased = largest(words(value, phrases=True))
        if phrased and (best is None or phrased.size >= best.size * 0.75):
            return phrased
    if best:
        return best
    size = sizes[-1]
    line_height = round(size * leading)
    room = max(1, min(max_lines, height // line_height))
    forced = _wrap(_chop(items, size, weight, width), size, weight, width) or [[]]
    return _block(_clip(forced, size, weight, width, room), size, weight, line_height)


def _block(lines: list[list[Word]], size: int, weight: int, line_height: int) -> Block:
    frozen = tuple(tuple(line) for line in lines)
    widest = max((line_width(line, size, weight) for line in frozen), default=0.0)
    return Block(size, weight, frozen, line_height, round(widest + 0.5))


def ellipsize(value: Any, size: int, weight: int, max_width: float) -> str:
    """One line of plain text, cut with an ellipsis when it is too wide."""
    text = clean(value).replace("*", "")
    if text_width(text, size, weight) <= max_width:
        return text
    while text and text_width(text + "…", size, weight) > max_width:
        text = text[:-1]
    return text.rstrip() + "…"
