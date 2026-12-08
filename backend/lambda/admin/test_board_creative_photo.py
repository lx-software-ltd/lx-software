"""Photo cards: the picture fills the card and the words stay readable and in bounds."""

from __future__ import annotations

import unittest
from io import BytesIO
from typing import Any

import board_creative
import board_creative_photo as photo
from PIL import Image

SIZES = (board_creative.CARD_SIZE, board_creative.PORTRAIT_SIZE, board_creative.STORY_SIZE)
LONG: dict[str, Any] = {
    "area": "Repulse Bay",
    "areaZh": "淺水灣",
    "kicker": "A very long kicker that would run into the corner badge if nothing stopped it",
    "title": "Fourteen days off school and *nine camps* within a ten-minute walk of the beach road playground",
    "titleZh": "放假十四日 步行十分鐘 有九個假期營 仲有海灘遊樂場",
    "deck": "Tell us the class, coach or club your kids love and we will list it first. " * 3,
    "ticket": "Saturday and Sunday from ten in the morning until late",
    "ticketNote": "free for every child and every grown-up who brings one along",
    "number": "12",
    "sticker": "parasol",
    "picture": "wide",
    "pictures": ["wide", {"id": "tall", "focus": [0.2, 0.8]}, "wide", "tall"],
}


def gradient(size: tuple[int, int]) -> Image.Image:
    """Red rises left to right, green top to bottom, so a crop says where it came from."""
    ramp = Image.linear_gradient("L")
    return Image.merge("RGB", (ramp.rotate(90).resize(size), ramp.resize(size), Image.new("L", size, 120)))


IMAGES = {"wide": gradient((3000, 1200)), "tall": gradient((900, 1500))}


def _open(raw: bytes) -> Image.Image:
    return Image.open(BytesIO(raw))


def _rgb(image: Image.Image, at: tuple[int, int]) -> tuple[int, ...]:
    value = image.getpixel(at)
    assert isinstance(value, tuple)
    return value


class PhotoCardTests(unittest.TestCase):
    def test_both_templates_render_each_size_in_both_languages_as_jpeg(self) -> None:
        for template in photo.TEMPLATES:
            for size in SIZES:
                for lang in ("en", "zh-HK"):
                    with self.subTest(template=template, size=size, lang=lang):
                        card = _open(photo.render(template, LONG, IMAGES, size=size, lang=lang))
                        self.assertEqual((card.format, card.size), ("JPEG", size))

    def test_a_card_is_small_enough_to_show_inline_in_the_console(self) -> None:
        import board_content_http

        for template in photo.TEMPLATES:
            raw = photo.render(template, LONG, IMAGES, size=board_creative.PORTRAIT_SIZE)
            self.assertLess(len(raw), board_content_http.INLINE_CREATIVE_MAX_BYTES)

    def test_the_story_keeps_every_word_inside_the_instagram_safe_area(self) -> None:
        top, bottom = board_creative.STORY_SAFE
        for template in photo.TEMPLATES:
            for lang in ("en", "zh-HK"):
                with self.subTest(template=template, lang=lang):
                    box = photo.content_box(board_creative.STORY_SIZE, template, LONG, IMAGES, lang=lang)
                    self.assertGreaterEqual(box[1], top)
                    self.assertLessEqual(box[3], bottom)

    def test_nothing_runs_off_the_card(self) -> None:
        for size in SIZES:
            for template in photo.TEMPLATES:
                for side in ("left", "right"):
                    with self.subTest(template=template, size=size, side=side):
                        fields = {**LONG, "ticketAt": side}
                        left, top, right, bottom = photo.content_box(size, template, fields, IMAGES)
                        self.assertGreaterEqual(min(left, top), 40)
                        self.assertLessEqual(right, size[0] - 40)
                        self.assertLessEqual(bottom, size[1] - 40)

    def test_the_picture_fills_the_card_and_focus_chooses_the_part(self) -> None:
        size = board_creative.PORTRAIT_SIZE
        plain = {"picture": "wide", "area": ""}
        left = _open(photo.render("photo", {**plain, "focus": [0, 0.5]}, IMAGES, size=size)).convert("RGB")
        right = _open(photo.render("photo", {**plain, "focus": "1, 0.5"}, IMAGES, size=size)).convert("RGB")
        spot = (size[0] // 2, size[1] // 3)
        self.assertLess(_rgb(left, spot)[0], 80)
        self.assertGreater(_rgb(right, spot)[0], 170)
        # No brand colour shows at the edges: the photograph runs to all four.
        for x, y in ((2, 2), (size[0] - 3, 2), (2, size[1] // 2), (size[0] - 3, size[1] // 2)):
            self.assertNotEqual(_rgb(left, (x, y)), (36, 23, 8))

    def test_a_wide_picture_is_cut_across_slides_without_a_seam(self) -> None:
        size = board_creative.PORTRAIT_SIZE
        fields = {"picture": "wide", "area": "Stanley", "areaZh": "赤柱", "title": "The beach for *small feet*"}
        slides = [
            _open(photo.render("photo", {**fields, "slice": f"{n}/3"}, IMAGES, size=size)).convert("RGB")
            for n in (1, 2, 3)
        ]
        y = size[1] // 3
        reds = [_rgb(slide, (size[0] // 2, y))[0] for slide in slides]
        self.assertLess(reds[0], reds[1])
        self.assertLess(reds[1], reds[2])
        # The last column of one slide and the first of the next are neighbours in the picture.
        # That holds under the shading too, though only the first slide carries words.
        for row in (y, 60, size[1] - 160):
            for before, after in zip(slides, slides[1:], strict=False):
                edge, start = _rgb(before, (size[0] - 1, row)), _rgb(after, (0, row))
                self.assertLess(max(abs(a - b) for a, b in zip(edge, start, strict=True)), 8, row)
        # The plate is on the first slide only, and the footer on the last only.
        bare = {"picture": "wide", "area": "Stanley", "areaZh": "赤柱"}
        boxes = [photo.content_box(size, "photo", {**bare, "slice": f"{n}/3"}, IMAGES) for n in (1, 2, 3)]
        self.assertLess(boxes[0][3], 200)
        self.assertEqual(boxes[1], (0, 0, 0, 0))
        self.assertGreater(boxes[2][1], size[1] - 200)

    def test_a_picture_with_no_words_still_draws(self) -> None:
        cards: tuple[tuple[str, dict[str, Any]], ...] = (
            ("photo", {"picture": "tall"}),
            ("prints", {"pictures": ["tall"]}),
        )
        for template, fields in cards:
            with self.subTest(template=template):
                card = _open(photo.render(template, fields, IMAGES, size=board_creative.PORTRAIT_SIZE))
                self.assertEqual(card.size, board_creative.PORTRAIT_SIZE)

    def test_odd_fields_do_not_break_a_card(self) -> None:
        odd: tuple[dict[str, Any], ...] = (
            {"picture": "wide", "focus": "nowhere", "slice": "9/2", "ticket": None, "number": None},
            {"picture": "wide", "focus": [5, -3], "slice": [2], "ticketAt": 7, "sticker": "nope", "title": "🎉 ✓"},
            {"picture": {"id": "tall"}, "slice": "0/0", "theme": "nope", "pictures": "tall"},
        )
        for fields in odd:
            for template in photo.TEMPLATES:
                with self.subTest(template=template, fields=fields):
                    card = _open(photo.render(template, fields, IMAGES, size=board_creative.CARD_SIZE))
                    self.assertEqual(card.size, board_creative.CARD_SIZE)

    def test_one_to_four_prints_fit_the_card(self) -> None:
        for count in range(1, photo.MAX_PRINTS + 1):
            for size in SIZES:
                with self.subTest(count=count, size=size):
                    fields = {**LONG, "pictures": ["wide", "tall", "wide", "tall", "wide"][:count]}
                    canvas = photo.compose(size, "prints", fields, IMAGES)
                    for left, top, right, bottom in canvas.taken:
                        self.assertGreaterEqual(min(left, top), 0)
                        self.assertLessEqual(right, size[0])
                        self.assertLessEqual(bottom, size[1])
        many = {"pictures": ["wide"] * 9}
        self.assertEqual(len(photo.picture_refs("prints", many)), photo.MAX_PRINTS)

    def test_a_card_never_draws_without_its_picture(self) -> None:
        with self.assertRaises(photo.PhotoError):
            photo.render("photo", {"title": "No picture named"}, IMAGES, size=board_creative.CARD_SIZE)
        with self.assertRaises(photo.PhotoError):
            photo.render("photo", {"picture": "gone"}, IMAGES, size=board_creative.CARD_SIZE)
        with self.assertRaises(photo.PhotoError):
            photo.render("prints", {"pictures": []}, IMAGES, size=board_creative.CARD_SIZE)

    def test_the_ids_a_card_needs(self) -> None:
        self.assertEqual(photo.picture_refs("photo", LONG), ["wide"])
        self.assertEqual(photo.picture_refs("prints", LONG), ["wide", "tall", "wide", "tall"])
        self.assertEqual(photo.picture_refs("guide", LONG), [])
        self.assertEqual(photo.picture_refs("photo", {}), [])
        self.assertEqual(photo.slice_of("2/3"), (2, 3))
        self.assertIsNone(photo.slice_of("4/3"))
        self.assertIsNone(photo.slice_of("1/1"))
        self.assertIsNone(photo.slice_of(None))
