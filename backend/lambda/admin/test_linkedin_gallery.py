"""Several pictures, or one video, on a LinkedIn draft."""

from __future__ import annotations

import base64
import json
import unittest
from unittest.mock import patch

from test_support import FakeTable, install_aws_stubs

install_aws_stubs()

import linkedin  # noqa: E402
import linkedin_api  # noqa: E402
import linkedin_bytes  # noqa: E402
import linkedin_gallery  # noqa: E402
import linkedin_media  # noqa: E402
import linkedin_store  # noqa: E402
import runtime  # noqa: E402
from http_call import http_call  # noqa: E402
from linkedin_api import LinkedInApiError  # noqa: E402
from linkedin_store import LinkedInError  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\nrest"
JPEG = b"\xff\xd8rest"


def _mp4(size: int = 80_000) -> bytes:
    data = bytearray(size)
    data[4:8] = b"ftyp"
    data[8:12] = b"isom"
    return bytes(data)


def _event(path: str, method: str = "GET", body: dict | None = None, query: str = "") -> dict:
    event: dict = {
        "requestContext": {
            "http": {"method": method, "path": path},
            "requestId": "req-linkedin-gallery",
            "authorizer": {"jwt": {"claims": {"sub": "admin-sub", "cognito:groups": "[admin]"}}},
        },
        "rawQueryString": query,
    }
    if body is not None:
        event["body"] = json.dumps(body)
    return event


def _body(response: dict) -> dict:
    return json.loads(response["body"])


class LinkedInGalleryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.table = FakeTable()
        linkedin_gallery.clear_memory_for_tests()

    def _draft(self) -> dict:
        return linkedin_store.create_post(self.table, {"body": "A short hook.\n\nOne concrete detail."})

    def test_the_first_picture_fills_the_drawn_slot(self) -> None:
        doc = self._draft()
        saved = linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        public = linkedin_store.public_post(saved)
        self.assertEqual(public["image"]["contentType"], "image/png")
        self.assertEqual(public["media"], [])
        self.assertEqual(linkedin_store.load_post_image(doc["postId"]), ("image/png", PNG))

    def test_a_second_picture_is_kept_beside_the_first(self) -> None:
        doc = self._draft()
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        saved = linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        public = linkedin_store.public_post(saved)
        self.assertEqual(public["image"]["contentType"], "image/png")
        self.assertEqual(public["image"]["scene"], "")
        self.assertEqual(len(public["media"]), 1)
        media_id = public["media"][0]["mediaId"]
        self.assertEqual(public["media"][0]["contentType"], "image/jpeg")
        self.assertNotIn("mediaUrn", public["media"][0])
        self.assertEqual(linkedin_gallery.load_post_media(doc["postId"], media_id), ("image/jpeg", JPEG))
        self.assertEqual(linkedin_store.load_post_image(doc["postId"]), ("image/png", PNG))

    def test_a_picture_that_is_still_drawing_is_not_replaced(self) -> None:
        doc = self._draft()
        doc["image"] = {"status": "pending", "scene": "A desk.", "caption": "Wait.", "expression": "deadpan"}
        linkedin_store.put_post(self.table, doc)
        saved = linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        self.assertEqual(saved["image"]["status"], "pending")
        self.assertEqual(saved["image"]["scene"], "A desk.")
        self.assertEqual(len(saved["media"]), 1)
        self.assertIsNone(linkedin_store.load_post_image(doc["postId"]))

    def test_removing_one_picture_leaves_the_others(self) -> None:
        doc = self._draft()
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        saved = linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        media_id = saved["media"][0]["mediaId"]
        kept = linkedin_gallery.delete_post_media(self.table, doc["postId"], media_id)
        self.assertEqual(kept["media"], [])
        self.assertEqual(kept["image"]["contentType"], "image/png")
        self.assertIsNone(linkedin_gallery.load_post_media(doc["postId"], media_id))
        with self.assertRaises(LinkedInError) as caught:
            linkedin_gallery.delete_post_media(self.table, doc["postId"], media_id)
        self.assertEqual(str(caught.exception), "That picture is not on this post.")

    def test_twenty_pictures_fit_and_the_next_is_refused(self) -> None:
        doc = self._draft()
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        for _ in range(linkedin_media.POST_MEDIA_MAX - 1):
            linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        with self.assertRaises(LinkedInError) as caught:
            linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        self.assertEqual(str(caught.exception), linkedin_media.TOO_MANY_PICTURES_ERROR)
        stored = linkedin_store.get_post(self.table, doc["postId"])
        assert stored is not None
        self.assertEqual(len(stored["media"]), linkedin_media.POST_MEDIA_MAX - 1)

    def test_a_video_cannot_share_the_post_with_pictures(self) -> None:
        pictures = self._draft()
        linkedin_gallery.attach_post_media(self.table, pictures["postId"], "image/png", PNG)
        with self.assertRaises(LinkedInError) as mixed:
            linkedin_gallery.attach_post_media(self.table, pictures["postId"], "video/mp4", _mp4())
        self.assertEqual(str(mixed.exception), linkedin_media.MIXED_MEDIA_ERROR)

        video = linkedin_store.create_post(self.table, {"body": "A second hook.\n\nOne concrete detail."})
        linkedin_gallery.attach_post_media(self.table, video["postId"], "video/mp4", _mp4())
        with self.assertRaises(LinkedInError) as second:
            linkedin_gallery.attach_post_media(self.table, video["postId"], "video/mp4", _mp4())
        self.assertEqual(str(second.exception), linkedin_media.MIXED_MEDIA_ERROR)
        with self.assertRaises(LinkedInError) as picture:
            linkedin_gallery.attach_post_media(self.table, video["postId"], "image/jpeg", JPEG)
        self.assertEqual(str(picture.exception), linkedin_media.MIXED_MEDIA_ERROR)

    def test_a_picture_still_being_drawn_counts_toward_the_twenty(self) -> None:
        doc = self._draft()
        doc["image"] = {"status": "pending", "scene": "A desk."}
        linkedin_store.put_post(self.table, doc)
        for _ in range(linkedin_media.POST_MEDIA_MAX - 1):
            linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        with self.assertRaises(LinkedInError) as caught:
            linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        self.assertEqual(str(caught.exception), linkedin_media.TOO_MANY_PICTURES_ERROR)

    def test_a_new_picture_follows_the_ones_that_remain(self) -> None:
        doc = self._draft()
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        linkedin_store.delete_post_image(self.table, doc["postId"])
        saved = linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        self.assertIsNone(saved.get("image"))
        self.assertEqual([row["contentType"] for row in saved["media"]], ["image/jpeg", "image/png"])

    def test_an_upload_does_not_hide_a_picture_that_finished_drawing(self) -> None:
        doc = self._draft()
        doc["image"] = {"status": "pending", "scene": "A desk.", "caption": "Wait.", "expression": "deadpan"}
        linkedin_store.put_post(self.table, doc)
        real = linkedin_store.get_post
        state = {"armed": True}

        def get_post(table, post_id, consistent=False):
            if state["armed"]:
                state["armed"] = False
                stale = real(table, post_id, consistent=consistent)
                linkedin_bytes.save_post_image(table, post_id, "image/png", PNG)
                return stale
            return real(table, post_id, consistent=consistent)

        with patch.object(linkedin_store, "get_post", get_post):
            saved = linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        self.assertEqual(saved["image"]["status"], "ready")
        self.assertEqual(saved["image"]["contentType"], "image/png")
        self.assertEqual(len(saved["media"]), 1)
        self.assertEqual(linkedin_store.load_post_image(doc["postId"]), ("image/png", PNG))

    def test_a_finished_drawing_does_not_drop_an_upload(self) -> None:
        doc = self._draft()
        doc["image"] = {"status": "pending", "scene": "A desk.", "caption": "Wait.", "expression": "deadpan"}
        linkedin_store.put_post(self.table, doc)
        real = linkedin_store.get_post
        state = {"armed": True}

        def get_post(table, post_id, consistent=False):
            if state["armed"]:
                state["armed"] = False
                stale = real(table, post_id, consistent=consistent)
                linkedin_gallery.attach_post_media(table, post_id, "image/jpeg", JPEG)
                return stale
            return real(table, post_id, consistent=consistent)

        with patch.object(linkedin_store, "get_post", get_post):
            saved = linkedin_bytes.save_post_image(self.table, doc["postId"], "image/png", PNG)
        self.assertEqual(saved["image"]["status"], "ready")
        self.assertEqual(saved["image"]["contentType"], "image/png")
        self.assertEqual(saved["media"][0]["contentType"], "image/jpeg")

    def test_marking_the_picture_keeps_an_upload(self) -> None:
        doc = self._draft()
        doc["image"] = {"status": "pending", "scene": "A desk.", "caption": "Wait.", "expression": "deadpan"}
        linkedin_store.put_post(self.table, doc)
        real = linkedin_store.get_post
        state = {"armed": True}

        def get_post(table, post_id, consistent=False):
            if state["armed"]:
                state["armed"] = False
                stale = real(table, post_id, consistent=consistent)
                linkedin_gallery.attach_post_media(table, post_id, "image/jpeg", JPEG)
                return stale
            return real(table, post_id, consistent=consistent)

        with patch.object(linkedin_store, "get_post", get_post):
            linkedin_gallery.mark_image(self.table, doc["postId"], status="ready", model="seedream")
        stored = linkedin_store.get_post(self.table, doc["postId"])
        assert stored is not None
        self.assertEqual(stored["image"]["status"], "ready")
        self.assertEqual(stored["image"]["model"], "seedream")
        self.assertEqual(stored["media"][0]["contentType"], "image/jpeg")

    def test_a_published_post_rejects_another_picture(self) -> None:
        doc = self._draft()
        doc["status"] = "published"
        linkedin_store.put_post(self.table, doc)
        with self.assertRaises(LinkedInError) as caught:
            linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        self.assertEqual(str(caught.exception), "That post can no longer be edited.")


class LinkedInGalleryPublishTests(unittest.TestCase):
    def setUp(self) -> None:
        self.table = FakeTable()
        linkedin_gallery.clear_memory_for_tests()
        linkedin_store.save_connection(
            self.table,
            {
                "accessToken": "token-1",
                "refreshToken": "refresh-1",
                "tokenExpiresAt": "2099-01-01T00:00:00.000Z",
                "memberId": "member1",
                "memberName": "Example Member",
                "channel": "profile",
            },
        )

    def tearDown(self) -> None:
        linkedin_api.set_transport_for_tests(None)

    def _transport(self, posts: list[bytes]):
        seen = {"n": 0}

        def transport(method: str, url: str, headers: dict, body: bytes | None):
            del method, headers
            if url.endswith("/images?action=initializeUpload"):
                seen["n"] += 1
                payload = {
                    "value": {"uploadUrl": f"https://upload.example/{seen['n']}", "image": f"urn:li:image:{seen['n']}"}
                }
                return 200, {}, json.dumps(payload).encode()
            if url.startswith("https://upload.example/"):
                return 201, {}, b""
            if url.endswith("/posts"):
                posts.append(body or b"")
                return 201, {"x-restli-id": "urn:li:share:9"}, b""
            return 404, {}, b'{"message":"missing"}'

        linkedin_api.set_transport_for_tests(transport)
        return seen

    def test_two_pictures_publish_as_a_multi_image_post(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nOne concrete detail."})
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        stored = linkedin_store.get_post(self.table, doc["postId"])
        assert stored is not None
        stored["image"]["caption"] = "The queue."
        linkedin_store.put_post(self.table, stored)
        posts: list[bytes] = []
        seen = self._transport(posts)
        fresh = linkedin_store.get_post(self.table, doc["postId"])
        assert fresh is not None
        linkedin.publish_one(self.table, fresh)
        self.assertEqual(seen["n"], 2)
        content = json.loads(posts[0])["content"]
        self.assertEqual(
            content["multiImage"]["images"],
            [{"id": "urn:li:image:1", "altText": "The queue."}, {"id": "urn:li:image:2"}],
        )
        self.assertNotIn("media", content)

    def test_a_drawing_picture_is_noted_when_other_pictures_are_posted(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nOne concrete detail."})
        doc["image"] = {"status": "pending", "scene": "A desk.", "caption": "Wait.", "expression": "deadpan"}
        linkedin_store.put_post(self.table, doc)
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        posts: list[bytes] = []
        self._transport(posts)
        fresh = linkedin_store.get_post(self.table, doc["postId"])
        assert fresh is not None
        updated = linkedin.publish_one(self.table, fresh)
        self.assertEqual(updated["imageNote"], "Posted without the picture; it was not ready.")
        self.assertEqual(json.loads(posts[0])["content"], {"media": {"id": "urn:li:image:1"}})

    def test_a_retry_does_not_upload_the_same_pictures_again(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nOne concrete detail."})
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/jpeg", JPEG)
        posts: list[bytes] = []
        seen = self._transport(posts)
        fresh = linkedin_store.get_post(self.table, doc["postId"])
        assert fresh is not None
        linkedin_gallery.attachments_for_publish(self.table, fresh, "token", "urn:li:person:member1")
        self.assertEqual(seen["n"], 2)
        again = linkedin_store.get_post(self.table, doc["postId"])
        assert again is not None
        linkedin_gallery.attachments_for_publish(self.table, again, "token", "urn:li:person:member1")
        self.assertEqual(seen["n"], 2)

    def test_a_gif_is_sent_in_a_multi_image_post(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nOne concrete detail."})
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/gif", b"GIF89a" + b"x" * 20)
        posts: list[bytes] = []
        self._transport(posts)
        fresh = linkedin_store.get_post(self.table, doc["postId"])
        assert fresh is not None
        linkedin.publish_one(self.table, fresh)
        images = json.loads(posts[0])["content"]["multiImage"]["images"]
        self.assertEqual(len(images), 2)

    def test_one_picture_still_uses_a_single_media_object(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nOne concrete detail."})
        linkedin_gallery.attach_post_media(self.table, doc["postId"], "image/png", PNG)
        posts: list[bytes] = []
        self._transport(posts)
        fresh = linkedin_store.get_post(self.table, doc["postId"])
        assert fresh is not None
        linkedin.publish_one(self.table, fresh)
        content = json.loads(posts[0])["content"]
        self.assertEqual(content, {"media": {"id": "urn:li:image:1"}})

    def test_a_multi_image_body_is_what_linkedin_receives(self) -> None:
        seen: list[bytes] = []

        def transport(method: str, url: str, headers: dict, body: bytes | None):
            del method, headers
            if url.endswith("/posts"):
                seen.append(body or b"")
                return 201, {"x-restli-id": "urn:li:share:3"}, b""
            raise AssertionError(url)

        linkedin_api.set_transport_for_tests(transport)
        content = linkedin_gallery.multi_image_content([("urn:li:image:1", "The queue."), ("urn:li:image:2", "")])
        urn = linkedin_api.create_post("token", "urn:li:person:member1", "Hello", content=content)
        self.assertEqual(urn, "urn:li:share:3")
        self.assertEqual(json.loads(seen[0])["content"]["multiImage"]["images"][0]["altText"], "The queue.")
        self.assertNotIn("altText", json.loads(seen[0])["content"]["multiImage"]["images"][1])


class LinkedInGalleryHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.table = FakeTable()
        linkedin_gallery.clear_memory_for_tests()
        patcher = patch.object(runtime, "_ddb")
        mock_ddb = patcher.start()
        self.addCleanup(patcher.stop)
        mock_ddb.Table.return_value = self.table
        env = patch.dict(
            "os.environ",
            {
                "RECORDS_TABLE_NAME": "records-test",
                "AUDIT_LOG_TABLE_NAME": "audit-test",
                "LINKEDIN_ENABLED": "true",
            },
            clear=False,
        )
        env.start()
        self.addCleanup(env.stop)

    def test_upload_get_and_delete_round_trip_one_extra_picture(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nOne concrete detail."})
        path = f"/v1/admin/lx-software/linkedin/posts/{doc['postId']}/image"
        first = http_call(
            _event(path, "POST", {"contentType": "image/png", "dataBase64": base64.b64encode(PNG).decode()}),
            None,
        )
        self.assertEqual(first["statusCode"], 200)
        self.assertEqual(_body(first)["item"]["media"], [])
        second = http_call(
            _event(path, "POST", {"contentType": "image/jpeg", "dataBase64": base64.b64encode(JPEG).decode()}),
            None,
        )
        item = _body(second)["item"]
        media_id = item["media"][0]["mediaId"]
        loaded = http_call(_event(path, "GET", query=f"mediaId={media_id}"), None)
        self.assertEqual(_body(loaded)["contentType"], "image/jpeg")
        self.assertEqual(base64.b64decode(_body(loaded)["dataBase64"]), JPEG)
        removed = http_call(_event(path, "DELETE", query=f"mediaId={media_id}"), None)
        self.assertEqual(_body(removed)["item"]["media"], [])
        self.assertEqual(_body(removed)["item"]["image"]["contentType"], "image/png")
        missing = http_call(_event(path, "GET", query=f"mediaId={media_id}"), None)
        self.assertEqual(missing["statusCode"], 404)

    def test_a_second_video_is_refused_on_the_route(self) -> None:
        doc = linkedin_store.create_post(self.table, {"body": "A short hook.\n\nOne concrete detail."})
        path = f"/v1/admin/lx-software/linkedin/posts/{doc['postId']}/image"
        blob = base64.b64encode(_mp4()).decode()
        first = http_call(_event(path, "POST", {"contentType": "video/mp4", "dataBase64": blob}), None)
        self.assertEqual(first["statusCode"], 200)
        second = http_call(_event(path, "POST", {"contentType": "video/mp4", "dataBase64": blob}), None)
        self.assertEqual(second["statusCode"], 400)
        self.assertEqual(_body(second)["message"], linkedin_media.MIXED_MEDIA_ERROR)

    def test_a_longer_image_path_is_not_found(self) -> None:
        response = linkedin.handle_http(
            {},
            "POST",
            "/lx-software/linkedin/posts/li_1/image/regenerate/xyz",
            None,
        )
        self.assertEqual(response["statusCode"], 404)


class LinkedInGalleryPublishGuardTests(unittest.TestCase):
    def test_a_video_beside_a_picture_is_not_posted(self) -> None:
        with self.assertRaises(LinkedInApiError) as caught:
            linkedin_gallery.attachments_for_publish(
                FakeTable(),
                {
                    "postId": "li_mixed",
                    "image": {"contentType": "video/mp4", "status": "ready"},
                    "media": [{"mediaId": "med_abc123abc123", "contentType": "image/png", "status": "ready"}],
                },
                "token",
                "urn:li:person:member1",
            )
        self.assertEqual(str(caught.exception), linkedin_media.MIXED_MEDIA_ERROR)
