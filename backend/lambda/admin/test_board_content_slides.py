"""Photo cards and carousels on the calendar: drawn, checked, approved and published as a set."""

from __future__ import annotations

import base64
from io import BytesIO
from typing import Any

import board_content
import board_content_brief
import board_content_render
import board_pictures
import board_publish_gate
import board_staff
import board_store
import board_tools
from PIL import Image
from test_board_pictures import picture_bytes, upload_body
from test_board_publish_gate import GateTestCase, _pending

COPY = {"copyEn": "Four ideas for the weekend. Three are free.", "copyZh": "今個周末四個好去處，三個免費。"}


def _open(raw: bytes) -> Image.Image:
    return Image.open(BytesIO(raw))


class SlideCase(GateTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.wide = board_pictures.add(self.table, upload_body(picture_bytes((3000, 1200))), actor="owner-sub")
        self.tall = board_pictures.add(
            self.table,
            upload_body(picture_bytes((900, 1500)), place="Stanley Ma Hang Park", shows="The boardwalk"),
            actor="owner-sub",
        )
        self.small = board_pictures.add(
            self.table,
            upload_body(picture_bytes((480, 360)), place="Slime it!", shows="The neon tunnel"),
            actor="owner-sub",
        )

    def _slides(self) -> list[dict[str, Any]]:
        return [
            {
                "template": "prints",
                "fields": {
                    "title": "This weekend: *four ideas*",
                    "pictures": [self.wide["pictureId"], self.tall["pictureId"]],
                },
            },
            {
                "template": "photo",
                "fields": {
                    "title": "Stanley *Main Beach*",
                    "picture": self.wide["pictureId"],
                    "ticket": "Free",
                    "number": "1",
                },
            },
            {"template": "guide", "fields": {"title": "Save it", "items": [{"title": "Main Beach", "note": "free"}]}},
        ]

    def _carousel(self, **changes: Any) -> dict[str, Any]:
        item = {
            "channel": "instagram",
            "slotAt": self._slot(3),
            **COPY,
            "template": "photo",
            "fields": {"title": "The Thursday list"},
            "slides": self._slides(),
            **changes,
        }
        return board_content.render_item(self.table, board_content.upsert_item(self.table, item))

    def _blob(self, key: str) -> bytes:
        return board_staff._blob_get(key)  # noqa: SLF001


class RenderTests(SlideCase):
    def test_a_carousel_draws_one_jpeg_per_slide(self) -> None:
        doc = self._carousel()
        self.assertEqual(len(doc["creativeKeys"]), 3)
        self.assertTrue(all(key.endswith(f"/{index}.jpg") for index, key in enumerate(doc["creativeKeys"])))
        for key in doc["creativeKeys"]:
            card = _open(self._blob(key))
            self.assertEqual((card.format, card.size), ("JPEG", (1080, 1350)))
        self.assertEqual(doc["status"], "creative")
        self.assertEqual(board_content.public_row(doc)["slides"], doc["slides"])
        self.assertEqual([slide["template"] for slide in doc["slides"]], ["prints", "photo", "guide"])

    def test_one_photo_card_draws_in_both_languages_and_a_story_once(self) -> None:
        fields = {"title": "Low tide", "titleZh": "退潮", "picture": self.wide["pictureId"]}
        feed = board_content.render_item(
            self.table,
            board_content.upsert_item(
                self.table, {"channel": "instagram", **COPY, "template": "photo", "fields": fields}
            ),
        )
        self.assertEqual([key.rsplit("/", 1)[1] for key in feed["creativeKeys"]], ["0.jpg", "1.jpg"])
        self.assertNotEqual(self._blob(feed["creativeKeys"][0]), self._blob(feed["creativeKeys"][1]))
        story = board_content.render_item(
            self.table,
            board_content.upsert_item(
                self.table, {"channel": "instagram_story", **COPY, "template": "prints", "fields": fields}
            ),
        )
        self.assertEqual(len(story["creativeKeys"]), 1)
        self.assertEqual(_open(self._blob(story["creativeKeys"][0])).size, (1080, 1920))
        square = board_content.render_item(
            self.table,
            board_content.upsert_item(
                self.table, {"channel": "facebook", **COPY, "template": "photo", "fields": fields}
            ),
        )
        self.assertEqual(_open(self._blob(square["creativeKeys"][0])).size, (1080, 1080))

    def test_a_text_card_is_still_a_png(self) -> None:
        doc = board_content.render_item(
            self.table,
            board_content.upsert_item(
                self.table, {"channel": "instagram", **COPY, "template": "guide", "fields": {"title": "Three places"}}
            ),
        )
        self.assertEqual([key.rsplit("/", 1)[1] for key in doc["creativeKeys"]], ["0.png", "1.png"])
        self.assertEqual(_open(self._blob(doc["creativeKeys"][0])).format, "PNG")
        self.assertEqual(doc["slides"], [])

    def test_drawing_again_with_fewer_cards_removes_the_ones_left_over(self) -> None:
        doc = self._carousel()
        old = list(doc["creativeKeys"])
        doc["slides"] = doc["slides"][:2]
        doc = board_content.render_item(self.table, doc)
        self.assertEqual(doc["creativeKeys"], old[:2])
        self.assertEqual(self._blob(old[2]), b"")

    def test_a_slide_fills_in_the_plate_and_hides_it_on_request(self) -> None:
        doc = {"channel": "instagram", "pillar": "weekend", "slotAt": self._slot(3), **COPY}
        fields = board_content_render._slide_fields(  # noqa: SLF001
            doc, {"template": "photo", "fields": {"picture": "x"}}, self.settings
        )
        self.assertEqual((fields["area"], fields["areaZh"]), ("Stanley", "赤柱"))
        self.assertNotIn("title", fields)
        self.assertNotIn("pillar", fields)
        hidden = board_content_render._slide_fields(  # noqa: SLF001
            doc, {"template": "prints", "fields": {"pictures": ["x"], "area": "none"}}, self.settings
        )
        self.assertEqual((hidden["area"], hidden["areaZh"]), ("", ""))
        self.assertIn(hidden["theme"], board_content_brief.SPOTLIGHT_THEMES)

    def test_a_picture_outside_the_library_stops_the_render(self) -> None:
        slides = self._slides()
        slides[1]["fields"]["picture"] = "not-in-the-library"
        doc = board_content.upsert_item(self.table, {"channel": "instagram", **COPY, "slides": slides})
        with self.assertRaises(board_content.ContentError) as caught:
            board_content.render_item(self.table, doc)
        self.assertIn("not in the library", str(caught.exception))
        self.assertFalse((board_store.get_content(self.table, doc["contentId"]) or {}).get("creativeKeys"))


class CheckTests(SlideCase):
    def _problems(self, item: dict[str, Any]) -> str:
        library = board_pictures.library(self.table)
        return " / ".join(board_content_render.slide_problems(item, library))

    def _row(self, **changes: Any) -> dict[str, Any]:
        return {
            "channel": "instagram",
            "template": "guide",
            "fields": {"title": "T"},
            "slides": self._slides(),
            **changes,
        }

    def test_a_good_carousel_and_a_plain_text_card_pass(self) -> None:
        self.assertEqual(self._problems(self._row()), "")
        self.assertEqual(self._problems({"channel": "facebook", "template": "guide", "fields": {"title": "T"}}), "")
        self.assertEqual(board_content_render.slide_problems(self._row(), None), [])

    def test_slides_are_instagram_only_and_two_to_six(self) -> None:
        self.assertIn("Instagram carousel", self._problems(self._row(channel="facebook")))
        self.assertIn("Instagram carousel", self._problems(self._row(channel="instagram_story")))
        self.assertIn("2 to 6 slides. This one has 1", self._problems(self._row(slides=self._slides()[:1])))
        self.assertIn("2 to 6 slides. This one has 9", self._problems(self._row(slides=self._slides() * 3)))

    def test_each_slide_names_a_template_and_its_pictures(self) -> None:
        slides = self._slides()
        slides[0] = {"template": "collage", "fields": {"title": "x"}}
        slides[1]["fields"].pop("picture")
        slides[2] = {"template": "prints", "fields": {"title": "No pictures"}}
        text = self._problems(self._row(slides=slides))
        self.assertIn("slide 1: template is one of spotlight, guide, seasonal, quote, news, photo, prints", text)
        self.assertIn("slide 2: a photo card names a library picture in fields.picture", text)
        self.assertIn("slide 3: a prints card names a library picture in fields.pictures", text)

    def test_a_picture_must_be_in_the_library_and_big_enough_to_fill_a_card(self) -> None:
        slides = self._slides()
        slides[0]["fields"]["pictures"] = [self.small["pictureId"], "0000000000"]
        slides[1]["fields"]["picture"] = self.small["pictureId"]
        slides[1]["fields"]["slice"] = "second of three"
        text = self._problems(self._row(slides=slides))
        self.assertIn("slide 1: picture 0000000000 is not in the library", text)
        self.assertNotIn(f"slide 1: picture {self.small['pictureId']}", text)
        self.assertIn(f"slide 2: picture {self.small['pictureId']} is too small to fill a card", text)
        self.assertIn('slide 2: slice is written "2/3"', text)
        single = {"channel": "facebook", "template": "photo", "fields": {"title": "T", "picture": "0000000000"}}
        self.assertIn("picture 0000000000 is not in the library", self._problems(single))

    def test_every_slide_is_held_to_the_copy_rules(self) -> None:
        def problems(fields: dict[str, Any]) -> str:
            slides = self._slides()
            slides[2]["fields"].update(fields)
            item = {"channel": "instagram", **COPY, "fields": {"title": "The Thursday list"}, "slides": slides}
            return " / ".join(board_content_brief.check_item(item, known=set(), seen=set(), pictures=None))

        self.assertEqual(problems({}), "")
        self.assertIn("Simplified", problems({"titleZh": "这个周末"}))
        self.assertIn("赤柱", problems({"deck": "斯坦利的海滩"}))
        self.assertIn("no app, bookings or sign-up", problems({"ticketNote": "Book now"}))
        self.assertIn("slide 3: title is too long", problems({"title": "x" * 71}))
        self.assertIn("slide 3: titleZh is too long", problems({"titleZh": "赤" * 27}))

    def test_staging_refuses_a_carousel_with_a_picture_that_is_not_there(self) -> None:
        good = {
            "slotAt": self._slot(4),
            "channel": "instagram",
            **COPY,
            "fields": {"title": "List A"},
            "slides": self._slides(),
        }
        bad_slides = self._slides()
        bad_slides[1]["fields"]["picture"] = "0000000000"
        bad = {**good, "slotAt": self._slot(5), "fields": {"title": "List B"}, "slides": bad_slides}
        kept, rejected = board_content_brief.screen(self.table, self.settings, [good, bad])
        self.assertEqual([item["fields"]["title"] for item in kept], ["List A"])
        self.assertIn("slide 2: picture 0000000000 is not in the library", rejected[0]["problems"][0])


class ApprovalTests(SlideCase):
    def test_a_row_without_slides_keeps_the_digest_it_had_before_slides_existed(self) -> None:
        row = {"channel": "facebook", "pillar": "neighbourhood", "copyEn": "a", "fields": {"title": "t"}}
        # The value main produced for this row before this change.
        self.assertEqual(board_publish_gate.content_digest(row), "9d851b466dd8996498214d70eb1874b0")
        self.assertEqual(board_publish_gate.content_digest({**row, "slides": []}), "9d851b466dd8996498214d70eb1874b0")

    def test_the_digest_follows_every_slide(self) -> None:
        row = {"channel": "instagram", "copyEn": "a", "fields": {"title": "t"}, "slides": self._slides()}
        base = board_publish_gate.content_digest(row)
        self.assertNotEqual(base, board_publish_gate.content_digest({**row, "slides": []}))
        for change in (
            lambda s: s[1]["fields"].update(picture=self.tall["pictureId"]),
            lambda s: s[1]["fields"].update(title="Another beach"),
            lambda s: s[2].update(template="quote"),
            lambda s: s.reverse(),
            lambda s: s.pop(),
        ):
            slides = self._slides()
            change(slides)
            self.assertNotEqual(board_publish_gate.content_digest({**row, "slides": slides}), base)

    def test_the_approval_card_says_all_the_pictures_are_posted(self) -> None:
        doc = board_content.schedule_publish(self.table, self.settings, self._carousel())
        approval = next(a for a in _pending(self.table) if a["arguments"]["contentId"] == doc["contentId"])
        self.assertEqual(approval["preview"]["creativeCount"], 3)
        self.assertIs(approval["preview"]["carousel"], True)
        single = self._item(channel="instagram")
        other = next(a for a in _pending(self.table) if a["arguments"]["contentId"] == single["contentId"])
        self.assertEqual((other["preview"]["creativeCount"], other["preview"]["carousel"]), (2, False))

    def test_an_approved_carousel_goes_out_as_one_post_and_counts_once(self) -> None:
        doc = board_content.schedule_publish(self.table, self.settings, self._carousel())
        approval = next(a for a in _pending(self.table) if a["arguments"]["contentId"] == doc["contentId"])
        self.assertEqual(self._approve(approval["approvalId"])["status"], "executed")
        self.assertEqual(self._published(), [])
        self.assertEqual(self._run_due(), 1)
        posts = [(path, kwargs.get("body") or {}) for method, path, kwargs in self.graph.calls if method == "POST"]
        children = [body for path, body in posts if body.get("is_carousel_item")]
        self.assertEqual(len(children), 3)
        self.assertTrue(all(".jpg" in body["image_url"] for body in children))
        parents = [body for path, body in posts if body.get("media_type") == "CAROUSEL"]
        self.assertEqual(len(parents), 1)
        self.assertIn("Four ideas for the weekend", parents[0]["caption"])
        self.assertEqual(len([path for path, _body in posts if path.endswith("/media_publish")]), 1)
        row = board_store.get_content(self.table, doc["contentId"]) or {}
        self.assertEqual((row["status"], row["platformPostId"]), ("published", "ig-pub-1"))
        self.assertEqual(board_content._ig_count(self.table), 1)  # noqa: SLF001

    def test_a_slide_changed_after_approval_goes_back_to_the_founder(self) -> None:
        doc = board_content.schedule_publish(self.table, self.settings, self._carousel())
        approval = next(a for a in _pending(self.table) if a["arguments"]["contentId"] == doc["contentId"])
        self._approve(approval["approvalId"])
        row = board_store.get_content(self.table, doc["contentId"]) or {}
        row["slides"][1]["fields"]["title"] = "A beach nobody approved"
        board_store.put_content(self.table, row)
        self._run_due()
        self.assertEqual(self._published(), [])
        self.assertEqual(len(_pending(self.table)), 1)

    def test_a_picture_taken_out_of_the_library_stops_the_post_at_the_slot(self) -> None:
        doc = self._carousel()
        board_store.put_content(self.table, {**doc, "status": "vetoed"})
        board_pictures.remove(self.table, self.tall["pictureId"])
        board_store.put_content(self.table, {**doc, "status": "scheduled"})
        out = board_content.publish(self.table, self.settings, doc["contentId"])
        self.assertEqual(out, {"error": f"picture {self.tall['pictureId']} is no longer in the library"})
        self.assertEqual(self._published(), [])


class RouteTests(SlideCase):
    def test_posting_a_carousel_draws_it_and_asks_the_founder(self) -> None:
        body = {"channel": "instagram", "slotAt": self._slot(3), **COPY, "fields": {"title": "The Thursday list"}}
        status, out = self.call("/v1/admin/siutindei/board/content", "POST", {**body, "slides": self._slides()})
        self.assertEqual(status, 200)
        item = out["item"]
        self.assertEqual(len(item["creativeKeys"]), 3)
        self.assertEqual(len(item["slides"]), 3)
        self.assertEqual(len(_pending(self.table)), 1)
        status, creative = self.call(f"/v1/admin/siutindei/board/content/{item['contentId']}/creative/1")
        self.assertEqual(status, 200)
        self.assertTrue(creative["dataUrl"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(creative["url"], creative["dataUrl"])
        raw = base64.b64decode(creative["dataUrl"].split(",", 1)[1])
        self.assertEqual(_open(raw).size, (1080, 1350))

    def test_a_carousel_that_cannot_be_drawn_is_refused_and_not_saved(self) -> None:
        slides = self._slides()
        slides[1]["fields"]["picture"] = "0000000000"
        body = {"channel": "instagram", **COPY, "fields": {"title": "The Thursday list"}, "slides": slides}
        status, out = self.call("/v1/admin/siutindei/board/content", "POST", body)
        self.assertEqual(status, 400)
        self.assertIn("slide 2: picture 0000000000 is not in the library", out["message"])
        status, out = self.call("/v1/admin/siutindei/board/content", "POST", {**body, "channel": "facebook"})
        self.assertEqual(status, 400)
        self.assertIn("Instagram carousel", out["message"])
        self.assertEqual(board_content.list_for_api(self.table), [])
        self.assertEqual(_pending(self.table), [])


class BriefTests(SlideCase):
    def test_the_brief_is_unchanged_while_the_library_is_empty(self) -> None:
        for row in board_pictures.list_pictures(self.table):
            board_pictures.remove(self.table, row["pictureId"])
        cfg = board_content.content_cfg(self.settings)
        brief = board_content_brief.full_brief(self.table, self.settings, cfg)
        self.assertEqual(
            board_content_brief.plan_brief(cfg, self.settings, photos=False),
            board_content_brief.plan_brief(cfg, self.settings),
        )
        self.assertNotIn("Photo cards", brief)
        self.assertNotIn("Pictures in the library", brief)

    def test_the_brief_names_the_photo_cards_and_lists_the_pictures(self) -> None:
        for n in range(120):
            board_store.put_candidate(
                self.table,
                {
                    "candidateId": f"x{n}",
                    "status": "imported",
                    "nameEn": f"Stanley Sample Listing Number {n}",
                    "area": "stanley",
                },
            )
        cfg = board_content.content_cfg(self.settings)
        brief = board_content_brief.full_brief(self.table, self.settings, cfg)
        self.assertLessEqual(len(brief), board_content_brief.BRIEF_MAX)
        self.assertIn("photo: fields.picture fills the card", brief)
        self.assertIn("slides: 2-6 {template, fields}", brief)
        self.assertIn(f"- {self.wide['pictureId']} | Stanley Main Beach | The beach at low tide, looking east", brief)
        self.assertIn(f"- {self.small['pictureId']} | Slime it! | The neon tunnel | prints only", brief)
        self.assertIn("- Stanley Sample Listing Number", brief)

    def test_the_staging_tool_takes_slides(self) -> None:
        schema = board_tools.REGISTRY["content_stage_items"].parameters
        item = schema["properties"]["items"]["items"]
        self.assertEqual(item["properties"]["slides"]["maxItems"], board_content_render.SLIDES_MAX)
        self.assertNotIn("slides", item["required"])
