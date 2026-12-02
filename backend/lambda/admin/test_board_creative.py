"""Content cards: brand layout, type fitting, and the story safe area."""

from __future__ import annotations

import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

import board_creative
import board_creative_kit
import board_creative_text
from PIL import Image, ImageChops, ImageDraw

LONG = {
    "area": "Repulse Bay",
    "areaZh": "淺水灣",
    "kicker": "A very long kicker that would run into the corner sticker if nothing stopped it",
    "title": "Fourteen days off school and *nine camps* within a ten-minute walk of the beach road playground",
    "titleZh": "放假十四日 步行十分鐘 有九個假期營 仲有海灘遊樂場",
    "deck": "Tell us the class, coach or club your kids love and we will list it first. " * 3,
    "chips": ["Ages 3–12", "Free", "Half and full day", "Stanley Plaza", "A fifth chip that is dropped"],
    "items": [{"title": f"Place number {n} with a long name that needs cutting", "note": "free"} for n in range(8)],
    "credit": "A Stanley parent, founder of Siu Tin Dei",
    "number": "127",
    "unit": "things for kids to do",
}


def _open(png: bytes) -> Image.Image:
    return Image.open(BytesIO(png))


def _stem_width(script: str, weight: int) -> int:
    """Ink columns in a single vertical stroke at 200 px."""
    face = board_creative_text.font(script, 200, weight)
    im = Image.new("L", (400, 400), 0)
    ImageDraw.Draw(im).text((100, 300), "l" if script == "latin" else "丨", font=face, fill=255, anchor="ls")
    box = im.point(lambda v: 255 if v > 127 else 0).getbbox()
    return box[2] - box[0] if box else 0


class CardTests(unittest.TestCase):
    def test_every_template_renders_each_size_in_both_languages(self) -> None:
        for template in board_creative.TEMPLATES:
            for lang in ("en", "zh-HK"):
                with self.subTest(template=template, lang=lang):
                    self.assertEqual(_open(board_creative.render_card(template, LONG, lang=lang)).size, (1080, 1080))
                    tall = board_creative.render_card(template, LONG, lang=lang, portrait=True)
                    self.assertEqual(_open(tall).size, (1080, 1350))
                    self.assertEqual(_open(board_creative.render_story(template, LONG, lang=lang)).size, (1080, 1920))

    def test_a_card_renders_from_no_fields_and_from_odd_ones(self) -> None:
        odd = {"title": None, "chips": "Free | Ages 3–5", "items": "not a list", "theme": "nope", "sticker": "nope"}
        cases: tuple[dict[str, Any], ...] = ({}, odd, {"title": "🎉 Party ✓ →"})
        for fields in cases:
            for template in (*board_creative.TEMPLATES, "unknown"):
                with self.subTest(template=template, fields=fields):
                    self.assertEqual(_open(board_creative.render_card(template, fields)).size, (1080, 1080))

    def test_the_story_keeps_every_word_inside_the_instagram_safe_area(self) -> None:
        top, bottom = board_creative.STORY_SAFE
        for template in board_creative.TEMPLATES:
            for lang in ("en", "zh-HK"):
                with self.subTest(template=template, lang=lang):
                    box = board_creative.content_box(board_creative.STORY_SIZE, template, LONG, lang=lang)
                    self.assertGreaterEqual(box[1], top)
                    self.assertLessEqual(box[3], bottom)

    def test_nothing_runs_off_the_card(self) -> None:
        for size in (board_creative.CARD_SIZE, board_creative.PORTRAIT_SIZE, board_creative.STORY_SIZE):
            for template in board_creative.TEMPLATES:
                with self.subTest(template=template, size=size):
                    left, top, right, bottom = board_creative.content_box(size, template, LONG)
                    self.assertGreaterEqual(min(left, top), 40)
                    self.assertLessEqual(right, size[0] - 40)
                    self.assertLessEqual(bottom, size[1] - 40)

    def test_a_chinese_card_leads_with_chinese_and_carries_the_english_under_it(self) -> None:
        fields = {"title": "Free *this Saturday*", "titleZh": "星期六 免費", "kicker": "Play", "kickerZh": "遊樂"}
        zh = board_creative.card_text(fields, "zh-HK")
        self.assertEqual((zh["title"], zh["other"], zh["kicker"]), ("星期六 免費", "Free this Saturday", "遊樂"))
        en = board_creative.card_text(fields, "en")
        self.assertEqual((en["title"], en["other"], en["kicker"]), ("Free *this Saturday*", "星期六 免費", "Play"))

    def test_the_caption_is_not_the_kicker_of_a_chinese_card(self) -> None:
        text = board_creative.card_text({"title": "Hello", "pillar": "activity spotlight"}, "zh-HK")
        self.assertEqual((text["kicker"], text["other"]), ("", ""))

    def test_the_sticker_is_the_named_one_or_a_stable_choice(self) -> None:
        names = board_creative_kit.sticker_names()
        self.assertIn("junk", names)
        self.assertEqual(board_creative_kit.pick_sticker({"sticker": "junk", "title": "x"}), "junk")
        self.assertIsNone(board_creative_kit.pick_sticker({"sticker": "none"}))
        first = board_creative_kit.pick_sticker({"title": "Beach day"})
        self.assertIn(first, names)
        self.assertEqual(first, board_creative_kit.pick_sticker({"title": "Beach day", "sticker": "not-a-sticker"}))

    def test_seasonal_dots_fall_in_the_gaps_and_never_on_a_word_or_a_sticker(self) -> None:
        fields = {"title": "School's out. *Stanley isn't.*", "chips": ["Camps", "Sport"], "sticker": "lantern"}
        with patch.object(board_creative, "_confetti"):
            plain = board_creative._compose(board_creative.STORY_SIZE, "seasonal", fields, "en")  # noqa: SLF001
        dotted = board_creative._compose(board_creative.STORY_SIZE, "seasonal", fields, "en")  # noqa: SLF001
        changed = ImageChops.difference(plain.im.convert("RGB"), dotted.im.convert("RGB"))
        self.assertIsNotNone(changed.getbbox())
        self.assertGreater(len(plain.taken), 3)
        for box in plain.taken:
            self.assertIsNone(changed.crop(box).getbbox(), box)

    def test_a_missing_brand_folder_still_gives_a_card(self) -> None:
        with tempfile.TemporaryDirectory() as empty, patch.object(board_creative_kit, "BRAND_DIR", Path(empty)):
            board_creative_kit.brand.cache_clear()
            board_creative_kit._picture.cache_clear()  # noqa: SLF001
            self.addCleanup(board_creative_kit.brand.cache_clear)
            self.addCleanup(board_creative_kit._picture.cache_clear)  # noqa: SLF001
            self.assertEqual(_open(board_creative.render_story("seasonal", LONG)).size, (1080, 1920))


class TypeTests(unittest.TestCase):
    def test_the_weight_axis_is_set_whatever_its_position_in_the_font(self) -> None:
        # Fredoka orders its axes weight, width. The old code assumed width, weight
        # and drew every Latin headline as a hairline.
        self.assertGreaterEqual(_stem_width("latin", 700), 24)
        self.assertGreater(_stem_width("latin", 700), _stem_width("latin", 300) * 1.5)
        self.assertGreater(_stem_width("cjk", 700), _stem_width("cjk", 300) * 1.5)

    def test_a_headline_takes_the_largest_size_that_fits_its_box(self) -> None:
        sizes = tuple(range(190, 57, -6))
        short = board_creative_text.fit("Free today", width=900, height=420, sizes=sizes)
        long = board_creative_text.fit(LONG["title"], width=900, height=420, sizes=sizes)
        self.assertEqual(short.size, 190)
        self.assertLess(long.size, short.size)
        for block in (short, long):
            self.assertLessEqual(block.width, 900)
            self.assertLessEqual(block.height, 420)

    def test_the_type_shrinks_a_little_to_keep_an_emphasised_phrase_on_one_line(self) -> None:
        sizes = tuple(range(190, 57, -6))
        plain = board_creative_text.fit("Repulse Bay, you're next.", width=900, height=600, sizes=sizes)
        marked = board_creative_text.fit("Repulse Bay, *you're next.*", width=900, height=600, sizes=sizes)
        self.assertLess(marked.size, plain.size)
        self.assertGreaterEqual(marked.size, plain.size * board_creative_text.KEEP_TOGETHER)
        self.assertEqual([[word.text for word in line] for line in marked.lines][-1], ["you're", "next."])
        # A phrase too long for one line at any near size keeps the big type and breaks.
        phrase = "Now at *the Stanley Plaza amphitheatre stage tonight*"
        long = board_creative_text.fit(phrase, width=900, height=600, sizes=sizes)
        self.assertGreater(sum(1 for line in long.lines if line[0].em), 1)

    def test_text_that_cannot_fit_is_cut_with_an_ellipsis_inside_the_box(self) -> None:
        block = board_creative_text.fit("Supercalifragilistic" * 12, width=300, height=130, sizes=(60, 40), max_lines=2)
        self.assertLessEqual(block.width, 300)
        self.assertLessEqual(block.height, 130)
        self.assertEqual(block.lines[-1][-1].text, "…")

    def test_chinese_breaks_at_the_writers_spaces(self) -> None:
        block = board_creative_text.fit(
            "海盜船遊樂場 朝早十點前幾乎無人", width=900, height=400, sizes=tuple(range(190, 57, -6))
        )
        lines = ["".join(word.text for word in line) for line in block.lines]
        self.assertEqual(lines, ["海盜船遊樂場", "朝早十點前幾乎無人"])

    def test_chinese_without_spaces_still_wraps_and_keeps_punctuation_off_the_line_start(self) -> None:
        text = "小天地是一個協助家長尋找兒童活動的平台，我們重視安全、多元與社區連結。" * 3
        block = board_creative_text.fit(text, width=600, height=2000, sizes=(48,), max_lines=40)
        self.assertGreater(len(block.lines), 2)
        for line in block.lines:
            self.assertNotIn(line[0].text[0], board_creative_text.NO_LINE_START)

    def test_emphasis_marks_are_read_not_printed(self) -> None:
        words = board_creative_text.words("Stanley when it *pours*, bring **boots**")
        self.assertEqual([word.text for word in words], ["Stanley", "when", "it", "pours", ",", "bring", "boots"])
        self.assertEqual([word.em for word in words], [False, False, False, True, False, False, True])
        self.assertEqual([word.glue for word in words], [False, False, False, False, True, False, False])
        self.assertEqual([word.text for word in board_creative_text.words("5 * 3 stars")], ["5", "3", "stars"])

    def test_emphasis_gets_room_so_its_box_does_not_touch_the_next_word(self) -> None:
        plain = board_creative_text.line_width(board_creative_text.words("it pours now"), 100, 700)
        marked = board_creative_text.line_width(board_creative_text.words("it *pours* now"), 100, 700)
        self.assertAlmostEqual(marked - plain, 22, delta=0.01)

    def test_latin_and_chinese_share_a_line_in_their_own_fonts(self) -> None:
        self.assertEqual(
            board_creative_text.runs("Stanley 赤柱 Market → 5"),
            [("latin", "Stanley "), ("cjk", "赤柱 "), ("latin", "Market "), ("cjk", "→ "), ("latin", "5")],
        )
        self.assertEqual(board_creative_text.clean("  Party 🎉  time\n"), "Party time")


if __name__ == "__main__":
    unittest.main()
