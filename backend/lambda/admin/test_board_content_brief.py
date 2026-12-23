"""The weekly content plan is grounded in real listings and checked before it becomes cards."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any
from unittest.mock import patch

import board_content
import board_content_brief
import board_staff
import board_store
import board_tools
from contract_constants import BOARD_KEY
from PIL import Image
from test_board import BoardTestCase
from test_board_content import _enable_staff


def _slot(days: int) -> str:
    """Noon HKT some days from now: inside the repeat window and outside quiet hours."""
    return (
        (datetime.now(timezone.utc) + timedelta(days=days))
        .replace(hour=4, minute=0, second=0, microsecond=0)
        .isoformat()
    )


GOOD = {
    "slotAt": _slot(5),
    "channel": "instagram",
    "template": "spotlight",
    "copyEn": "The slime workshop at Stanley Plaza runs every Saturday. Find it on siutindei.com",
    "copyZh": "赤柱廣場嘅史萊姆工作坊逢星期六開班。喺 siutindei.com 搵到。",
    "fields": {
        "title": "Slime, *every Saturday*",
        "titleZh": "逢星期六 玩史萊姆",
        "listing": "Slime it! @ Stanley Plaza",
    },
    "linkPath": "/en/search?neighbourhood=southern-stanley",
}


def _with(**changes: Any) -> dict[str, Any]:
    item = json.loads(json.dumps(GOOD))
    fields = changes.pop("fields", None)
    item.update(changes)
    if fields is not None:
        item["fields"] = {**item["fields"], **fields}
    return item


def _problems(item: dict[str, Any], *, seen: set[tuple[str, str]] | None = None) -> str:
    known = {"slimeitstanleyplaza", "stanleymainbeach"}
    return " / ".join(board_content_brief.check_item(item, known=known, seen=set() if seen is None else seen))


class CheckTests(BoardTestCase):
    def test_a_grounded_item_passes(self) -> None:
        self.assertEqual(_problems(GOOD), "")

    def test_simplified_chinese_is_refused_and_cantonese_is_not(self) -> None:
        self.assertEqual(
            board_content_brief.simplified_characters("我哋喺赤柱嘅遊樂場玩咗成個朝早，啲細路好開心。裏面有綫上地圖"),
            "",
        )
        self.assertIn("这", board_content_brief.simplified_characters("这个周末我们去游乐场"))
        self.assertIn("Simplified", _problems(_with(copyZh="这个周末我们去游乐场")))
        self.assertIn("Simplified", _problems(_with(fields={"chipsZh": ["免费"]})))

    def test_stanley_keeps_its_hong_kong_name(self) -> None:
        self.assertIn("赤柱", _problems(_with(copyZh="斯坦利市場好好玩")))

    def test_claims_about_an_app_or_bookings_are_refused(self) -> None:
        refused = (
            "Book now through Siu Tin Dei",
            "Download our app today",
            "Find it in the app",
            "New feature alert: Book activities directly from the app!",
            "Bookings for the camp are open on our website",
            "Create an account to save your favourites",
        )
        for copy in refused:
            with self.subTest(copy=copy):
                self.assertIn("no app", _problems(_with(copyEn=copy)))
        self.assertIn("no app", _problems(_with(copyZh="立即預約試堂")))
        allowed = (
            "A book corner for under-fives, on siutindei.com",
            "Book in advance with the centre. Find it on siutindei.com",
            "No booking needed. Message the coach on WhatsApp",
        )
        for copy in allowed:
            with self.subTest(copy=copy):
                self.assertEqual(_problems(_with(copyEn=copy)), "")

    def test_the_link_is_a_real_page(self) -> None:
        for path in (
            "/en/activities",
            "/zh-HK/activity/?id=abc-123",
            "/activities",
            "/en/about",
            "",
            "/zh-HK/search?neighbourhood=southern-repulse-bay",
            "/en/areas",
            "/zh-HK/guides/rainy-day-stanley",
            "/en/organisers",
            "/bot",
        ):
            with self.subTest(path=path):
                self.assertEqual(_problems(_with(linkPath=path)), "")
        for path in (
            "/stanley-guide",
            "/en/app/download",
            "https://example.com/x",
            "/en/blog/post",
            "/en/bot",
            "/en/areas/southern-stanley",
            "/en/collections/free",
        ):
            with self.subTest(path=path):
                self.assertIn("not a page", _problems(_with(linkPath=path)))

    def test_a_site_url_in_copy_must_match_the_language(self) -> None:
        zh = "https://siutindei.com/zh-HK/search?neighbourhood=southern-stanley"
        en = "https://siutindei.com/en/search?neighbourhood=southern-stanley"
        self.assertIn("Chinese site", _problems(_with(copyEn=f"All on Siu Tin Dei: {zh}")))
        self.assertIn("English site", _problems(_with(copyZh=f"全部喺 Siu Tin Dei 搵到：{en}")))
        self.assertEqual(
            _problems(_with(copyEn=f"All on Siu Tin Dei: {en}", copyZh=f"全部喺 Siu Tin Dei 搵到：{zh}")),
            "",
        )
        self.assertEqual(_problems(_with(copyEn="Find it on siutindei.com")), "")
        channel = _with(
            channel="assisted_whatsapp_channel",
            copyEn=f"All on Siu Tin Dei: {zh}",
            copyZh=f"全部喺 Siu Tin Dei 搵到：{zh}",
            fields={},
        )
        self.assertIn("Chinese site", _problems(channel))

    def test_a_card_needs_a_headline_short_enough_to_read(self) -> None:
        self.assertIn("fields.title is the headline", _problems(_with(fields={"title": ""})))
        self.assertIn("Keep it to 70", _problems(_with(fields={"title": "word " * 20})))
        self.assertIn("titleZh is too long", _problems(_with(fields={"titleZh": "赤柱" * 14})))

    def test_a_spotlight_names_a_listing_that_is_on_the_site(self) -> None:
        self.assertIn("names its listing", _problems(_with(fields={"listing": ""})))
        self.assertIn("not a listing", _problems(_with(fields={"listing": "Stanley Kids Yoga Studio"})))
        self.assertEqual(_problems(_with(fields={"listing": "slime it @ stanley plaza"})), "")
        self.assertEqual(_problems(_with(template="quote", fields={"listing": ""})), "")

    def test_a_photo_card_names_the_places_it_shows(self) -> None:
        cards: tuple[tuple[str, dict[str, Any]], ...] = (
            ("photo", {"picture": "a1"}),
            ("prints", {"pictures": ["a1", "b2"]}),
        )
        for template, picture in cards:
            with self.subTest(template=template):
                bare = _with(template=template, fields={**picture, "listing": ""})
                self.assertIn(f"a {template} card names its listing", _problems(bare))
                invented = _with(template=template, fields={**picture, "listing": "A made-up place"})
                self.assertIn("'A made-up place' is not a listing", _problems(invented))
                self.assertEqual(_problems(_with(template=template, fields=picture)), "")
        several = {"pictures": ["a1", "b2"], "listing": ["Stanley Main Beach", "Slime it! @ Stanley Plaza"]}
        self.assertEqual(_problems(_with(template="prints", fields=several)), "")
        one_invented = {**several, "listing": ["Stanley Main Beach", "Invented café"]}
        self.assertIn("'Invented café' is not a listing", _problems(_with(template="prints", fields=one_invented)))

    def test_every_carousel_slide_that_shows_a_place_names_it(self) -> None:
        slides = [
            {"template": "photo", "fields": {"picture": "a1", "listing": "Stanley Main Beach"}},
            {"template": "prints", "fields": {"pictures": ["b2"]}},
            {"template": "guide", "fields": {"title": "How to get there"}},
            {"template": "quote", "fields": {"title": "x", "listing": "Invented café"}},
        ]
        carousel = _with(template="guide", fields={"listing": ""}, slides=slides)
        text = _problems(carousel)
        self.assertIn("slide 2: a prints card names its listing", text)
        self.assertIn("slide 4: 'Invented café' is not a listing", text)
        self.assertNotIn("slide 1", text)
        self.assertNotIn("slide 3", text)
        own = _with(template="guide", fields={"listing": "Stanley Kids Yoga Studio"}, slides=slides[:1] * 2)
        self.assertIn("'Stanley Kids Yoga Studio' is not a listing", _problems(own))
        self.assertEqual(_problems(_with(template="guide", fields={"listing": ""}, slides=slides[:1] * 2)), "")

    def test_photo_cards_need_no_listing_while_the_catalog_is_empty(self) -> None:
        item = _with(template="photo", fields={"picture": "a1", "listing": ""})
        self.assertEqual(board_content_brief.check_item(item, known=set(), seen=set()), [])

    def test_a_headline_does_not_repeat_on_one_channel(self) -> None:
        seen: set[tuple[str, str]] = set()
        self.assertEqual(_problems(GOOD, seen=seen), "")
        self.assertIn("already ran on instagram", _problems(GOOD, seen=seen))
        self.assertEqual(_problems(_with(channel="facebook"), seen=seen), "")

    def test_an_seo_item_is_checked_for_language_only(self) -> None:
        self.assertEqual(_problems({"channel": "seo", "copyEn": "Ten indoor ideas for a wet Saturday"}), "")
        self.assertIn("Simplified", _problems({"channel": "seo", "copyZh": "这个周末"}))


class PlanTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["BOARD_STAFF_ENABLED"] = "true"
        os.environ.pop("ASSETS_BUCKET_NAME", None)
        self.addCleanup(lambda: os.environ.pop("BOARD_STAFF_ENABLED", None))
        self.settings = _enable_staff(self.table)
        board_store.save_staff_override(self.table, "content-marketer", {"isActive": True})
        rows = [
            ("c1", "Slime it! @ Stanley Plaza", "", "stanley", "Class", "Shop 117, L1, Stanley Plaza, 23 Carmel Rd"),
            ("c2", "Stanley Main Beach", "赤柱正灘", "stanley", "Outdoor activity", "Stanley Beach Rd, Stanley"),
            ("c3", "Repulse Bay Beach Playground", "", "repulse-bay", "Outdoor activity", "Beach Rd, Repulse Bay"),
        ]
        for cid, name, name_zh, area, category, address in rows:
            board_store.put_candidate(
                self.table,
                {
                    "candidateId": cid,
                    "status": "imported",
                    "nameEn": name,
                    "nameZh": name_zh,
                    "area": area,
                    "category": category,
                    "addressEn": address,
                },
            )
        board_store.put_candidate(
            self.table, {"candidateId": "c4", "status": "new", "nameEn": "Not Imported Club", "area": "stanley"}
        )

    def _task(self) -> tuple[dict[str, Any], board_tools.ToolContext]:
        task = board_staff.create_task(
            self.table,
            self.settings,
            assignee="content-marketer",
            origin="duty",
            brief="Plan the week.",
            deliverable_type="json",
            event_ref={"kind": "duty", "id": "content-plan:2026-12-06"},
            created_by="test",
        )
        task["status"] = "running"
        board_store.put_task(self.table, task)
        board_store.claim_task_step(self.table, task["taskId"], 0)
        ctx = board_tools.ToolContext(
            table=self.table,
            settings=self.settings,
            persona_id="cmo",
            kind="task",
            task_id=task["taskId"],
            seat_id="content-marketer",
            actor="persona",
        )
        return task, ctx

    def test_the_brief_lists_the_focus_neighbourhoods_real_listings_and_fits(self) -> None:
        cfg = board_content.content_cfg(self.settings)
        brief = board_content_brief.full_brief(self.table, self.settings, cfg)
        self.assertLessEqual(len(brief), board_content_brief.BRIEF_MAX)
        self.assertIn("stanley = Stanley 赤柱 (/en/search?neighbourhood=southern-stanley)", brief)
        self.assertIn("- Slime it! @ Stanley Plaza | Class | Shop 117", brief)
        self.assertIn("- Stanley Main Beach | 赤柱正灘 | Outdoor activity", brief)
        for absent in ("Repulse Bay Beach Playground", "Not Imported Club"):
            self.assertNotIn(absent, brief)

    def test_opening_a_neighbourhood_puts_its_listings_in_the_brief(self) -> None:
        settings = {
            **self.settings,
            "catalog": {**(self.settings.get("catalog") or {}), "focusAreas": ["stanley", "repulse-bay"]},
        }
        brief = board_content_brief.full_brief(self.table, settings, board_content.content_cfg(settings))
        self.assertIn("repulse-bay = Repulse Bay 淺水灣 (/en/search?neighbourhood=southern-repulse-bay)", brief)
        self.assertIn("- Repulse Bay Beach Playground", brief)

    def test_a_long_catalog_is_cut_to_whole_lines_inside_the_brief(self) -> None:
        for n in range(120):
            board_store.put_candidate(
                self.table,
                {
                    "candidateId": f"x{n}",
                    "status": "imported",
                    "nameEn": f"Stanley Sample Listing Number {n}",
                    "area": "stanley",
                    "category": "Class",
                },
            )
        # Listing order changes with the ISO week. Freeze the clock so a
        # dropped listing block fails in every week, not only in some weeks.
        frozen = datetime(2026, 12, 23, 4, 0, tzinfo=timezone.utc)

        class FrozenDateTime(datetime):
            @classmethod
            def now(cls, tz: Any = None) -> datetime:
                return frozen if tz is None else frozen.astimezone(tz)

        with patch.object(board_content_brief, "datetime", FrozenDateTime):
            brief = board_content_brief.full_brief(self.table, self.settings, board_content.content_cfg(self.settings))
        self.assertLessEqual(len(brief), board_content_brief.BRIEF_MAX)
        listed = [line for line in brief.splitlines() if line.startswith("- Stanley Sample Listing Number")]
        self.assertGreater(len(listed), 20)
        self.assertTrue(all(line.endswith("| Class") for line in listed))

    def test_a_listing_block_that_fills_the_context_budget_is_kept(self) -> None:
        # A fixed listing block, so the join is judged on its own. The live
        # listing fitter can return a shorter block when the budget shrinks.
        line = "- Stanley Sample Listing Number 1 | Class"
        rows = [
            {
                "name": "Stanley Sample Listing Number 1",
                "nameZh": "",
                "category": "Class",
                "where": "",
                "area": "stanley",
            }
        ]
        head = f"Listings on the site ({len(rows)} in focus, name | Chinese name | category | where):\n"
        chunk = head + line
        with (
            patch.object(board_content_brief, "listings", return_value=rows),
            patch.object(board_content_brief, "_listing_lines", return_value=line),
        ):
            context = board_content_brief.plan_context(self.table, self.settings, budget=len(chunk), pictures="")
        self.assertEqual(context, chunk)

    def test_the_owner_sets_the_plan_and_the_next_brief_asks_for_it(self) -> None:
        before = board_store.load_settings(self.table)["boundaries"]
        edits = {"pillars": ["thursday list", "founder note"], "voice": "A Stanley parent writing to neighbours."}
        # perWeek is a map field, so the channel id instagram_story is not renamed.
        sent = {
            **before["content"],
            **edits,
            "perWeek": {"facebook": 4, "instagram": 4, "instagram_story": 5, "seo": 2},
        }
        status, body = self.call("/v1/admin/siutindei/board/settings", "PUT", {"boundaries": {"content": sent}})
        self.assertEqual(status, 200)
        self.assertEqual(body["settings"]["boundaries"]["content"]["perWeek"]["instagram_story"], 5)
        saved = board_store.load_settings(self.table)
        stored = sent
        self.assertEqual(saved["boundaries"]["content"], stored)
        for kept in ("holds", "reply", "escalation", "outreach"):
            self.assertEqual(saved["boundaries"][kept], before[kept])
        brief = board_content_brief.full_brief(self.table, saved, board_content.content_cfg(saved))
        self.assertIn("Pillars: ['thursday list', 'founder note'].", brief)
        self.assertIn("Social week is 13 items (4 facebook, 4 instagram, 5 instagram_story)", brief)
        self.assertIn("\nVoice: A Stanley parent writing to neighbours.\n", brief)
        self.assertIn("assisted_whatsapp_channel", brief)
        self.assertIn("Thursday 20:00", brief)
        self.assertIn("copyZh uses /zh-HK", brief)
        self.assertIn("copyEn uses /en", brief)

    def test_the_whatsapp_channel_stays_on_when_settings_omit_it(self) -> None:
        settings = {"boundaries": {"content": {"assistedChannels": ["assisted_xiaohongshu", "assisted_fb_group"]}}}
        self.assertIn("assisted_whatsapp_channel", board_content.assisted_channels(settings))
        text = board_content.caption_for(
            {"channel": "assisted_whatsapp_channel", "copyEn": "EN", "copyZh": "繁"},
            {"boundaries": {"content": {}}},
        )
        self.assertEqual(text, "繁\n\nEN")

    def test_a_long_voice_is_cut_and_leaves_room_for_listings(self) -> None:
        cfg = {**board_content.content_cfg(self.settings), "voice": "Name the street.\n" + "x" * 2000}
        brief = board_content_brief.full_brief(self.table, self.settings, cfg)
        self.assertLessEqual(len(brief), board_content_brief.BRIEF_MAX)
        voice = next(line for line in brief.splitlines() if line.startswith("Voice: "))
        self.assertTrue(voice.startswith("Voice: Name the street. xxx"))
        self.assertEqual(len(voice), len("Voice: ") + board_content_brief.VOICE_MAX)
        self.assertIn("- Slime it! @ Stanley Plaza | Class | Shop 117", brief)
        self.assertIn("- Stanley Main Beach | 赤柱正灘 | Outdoor activity", brief)

    def test_no_voice_adds_no_line(self) -> None:
        cfg = {**board_content.content_cfg(self.settings), "voice": "  "}
        self.assertNotIn("Voice:", board_content_brief.plan_brief(cfg, self.settings))

    def test_staging_sends_a_bad_item_back_with_the_reason_and_keeps_the_good_one(self) -> None:
        task, ctx = self._task()
        invented = _with(slotAt=_slot(6), fields={"title": "Kids yoga", "listing": "Stanley Kids Yoga Studio"})
        out = board_content.op_stage_items(ctx, {"items": [GOOD, invented]})
        self.assertEqual(out["staged"], 1)
        self.assertEqual(out["rejected"][0]["slotAt"], _slot(6))
        self.assertIn("not a listing on the site", out["rejected"][0]["problems"][0])
        self.assertEqual(
            [item["fields"]["title"] for item in board_content.load_staged_items(task["taskId"])],
            ["Slime, *every Saturday*"],
        )
        nothing = board_content.op_stage_items(ctx, {"items": [invented]})
        self.assertIn("no item passed", nothing["error"])
        self.assertEqual(len(board_content.load_staged_items(task["taskId"])), 1)

    def test_a_delivered_plan_makes_cards_only_from_items_that_pass(self) -> None:
        existing = board_content.upsert_item(
            self.table, {"channel": "facebook", "copyEn": "Approved copy", "fields": {"title": "Approved"}}
        )
        task, _ctx = self._task()
        items = [
            {**GOOD, "contentId": existing["contentId"]},
            _with(channel="facebook", copyZh="这个周末我们去游乐场"),
            _with(channel="instagram_story", fields={"listing": "Stanley Main Beach", "title": "The beach at *8am*"}),
        ]
        key = f"board/{BOARD_KEY}/staff/{task['taskId']}/deliverable.json"
        board_staff._blob_put(key, json.dumps({"items": items}).encode("utf-8"))  # noqa: SLF001
        task["deliverableKey"] = key
        board_store.put_task(self.table, task)
        out = board_content.on_plan_delivered(self.table, self.settings, task)
        self.assertEqual(out, {"items": 2, "refused": 1})
        untouched = board_store.get_content(self.table, existing["contentId"]) or {}
        self.assertEqual((untouched["copyEn"], untouched["status"]), ("Approved copy", "drafted"))
        cards = board_store.list_content(self.table, "creative")
        self.assertEqual(sorted(row["channel"] for row in cards), ["instagram", "instagram_story"])
        again = board_content.on_plan_delivered(self.table, self.settings, task)
        self.assertEqual(again, {"items": 0, "refused": 3})


class CardFieldTests(BoardTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ.pop("ASSETS_BUCKET_NAME", None)

    def _fields(self, doc: dict[str, Any], settings: dict[str, Any] | None = None) -> dict[str, Any]:
        return board_content_brief.card_fields(doc, settings or {})

    def test_the_headline_falls_back_to_the_first_sentence_and_the_caption_stays_off_the_card(self) -> None:
        fields = self._fields(
            {"copyEn": "Free play at the beach. Bring a hat and water for the walk back.", "pillar": "district guide"}
        )
        self.assertEqual(fields["title"], "Free play at the beach.")
        self.assertEqual(fields["pillar"], "district guide")
        self.assertNotIn("body", fields)

    def test_the_plate_names_the_items_neighbourhood_else_the_focus(self) -> None:
        self.assertEqual(self._fields({"fields": {"title": "x"}})["area"], "Stanley")
        named = self._fields({"fields": {"title": "x", "area": "repulse-bay"}})
        self.assertEqual((named["area"], named["areaZh"]), ("Repulse Bay", "淺水灣"))
        by_name = self._fields({"fields": {"title": "x", "area": "Repulse Bay"}})
        self.assertEqual(by_name["areaZh"], "淺水灣")
        free_text = self._fields({"fields": {"title": "x", "area": "Tai Tam Country Park"}})
        self.assertEqual((free_text["area"], free_text.get("areaZh")), ("Tai Tam Country Park", None))
        no_focus = self._fields({"fields": {"title": "x"}}, {"catalog": {"focusAreas": []}})
        self.assertNotIn("area", no_focus)

    def test_the_spellings_the_seat_has_used_are_read(self) -> None:
        fields = self._fields(
            {"fields": {"title_en": "Hello", "title_zh": "你好", "description": "Short line", "body_zh": "短句"}}
        )
        self.assertEqual(
            (fields["title"], fields["titleZh"], fields["deck"], fields["bodyZh"]),
            ("Hello", "你好", "Short line", "短句"),
        )

    def test_spotlight_colours_change_from_day_to_day(self) -> None:
        themes = [
            self._fields({"template": "spotlight", "slotAt": f"2026-12-{day:02d}T02:00:00Z", "fields": {"title": "x"}})[
                "theme"
            ]
            for day in range(7, 12)
        ]
        self.assertEqual(sorted(themes), sorted(board_content_brief.SPOTLIGHT_THEMES))
        kept = self._fields(
            {"template": "spotlight", "slotAt": "2026-12-07T02:00:00Z", "fields": {"title": "x", "theme": "night"}}
        )
        self.assertEqual(kept["theme"], "night")
        self.assertNotIn(
            "theme", self._fields({"template": "quote", "slotAt": "2026-12-07T02:00:00Z", "fields": {"title": "x"}})
        )

    def test_instagram_gets_a_tall_card_and_facebook_a_square_one(self) -> None:
        sizes = {}
        for channel in ("instagram", "facebook", "instagram_story"):
            doc = board_content.render_item(
                self.table, board_content.upsert_item(self.table, {**GOOD, "channel": channel})
            )
            sizes[channel] = [Image.open(BytesIO(board_staff._blob_get(key))).size for key in doc["creativeKeys"]]  # noqa: SLF001
        self.assertEqual(sizes["instagram"], [(1080, 1350), (1080, 1350)])
        self.assertEqual(sizes["facebook"], [(1080, 1080), (1080, 1080)])
        self.assertEqual(sizes["instagram_story"], [(1080, 1920)])
