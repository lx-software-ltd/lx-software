"""Byte rules for a LinkedIn draft attachment.

Pictures stay PNG or JPEG under the existing cap. A GIF stays a GIF. A video
is an H.264 MP4. Character photos keep the picture rule.
"""

from __future__ import annotations

GIF_BYTE_MAX = 3_000_000
VIDEO_BYTE_MAX = 3_000_000
VIDEO_BYTE_MIN = 75_000
# LinkedIn publishes at most this many pictures, or one video on its own.
POST_MEDIA_MAX = 20
MIXED_MEDIA_ERROR = "LinkedIn takes up to 20 pictures, or one video on its own."
TOO_MANY_PICTURES_ERROR = "LinkedIn allows 20 pictures on a post."
# Major brands LinkedIn can play, including Safari's recorder (``iso5``).
# The same set is ``STORED_BRANDS`` in ``fitLinkedInVideo.ts``.
# QuickTime (``qt  ``) and the MPEG-7 brand (``mp71``) are not movies.
_MP4_BRANDS = frozenset({b"isom", b"iso2", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V "})


def is_mp4(data: bytes) -> bool:
    return len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in _MP4_BRANDS


def check_picture(content_type: str, data: bytes) -> None:
    """PNG or JPEG under the stored picture cap. Used for character photos too."""
    from linkedin_store import IMAGE_BYTE_MAX, LinkedInError

    if content_type not in ("image/png", "image/jpeg"):
        raise LinkedInError("Use a PNG or JPEG image.")
    if not data or len(data) > IMAGE_BYTE_MAX:
        raise LinkedInError("The image must be under 1.5 MB.")
    if content_type == "image/png" and not data.startswith(b"\x89PNG"):
        raise LinkedInError("That file is not a PNG.")
    if content_type == "image/jpeg" and not data.startswith(b"\xff\xd8"):
        raise LinkedInError("That file is not a JPEG.")


def check_post_media(content_type: str, data: bytes) -> None:
    """What a draft may store: a picture, a GIF, or an H.264 MP4."""
    from linkedin_store import LinkedInError

    if content_type in ("image/png", "image/jpeg"):
        check_picture(content_type, data)
        return
    if content_type == "image/gif":
        # LinkedIn's multi-image posts accept GIF as well as JPEG and PNG.
        if not data or len(data) > GIF_BYTE_MAX:
            raise LinkedInError("That GIF must be under 3 MB.")
        if not data.startswith((b"GIF87a", b"GIF89a")):
            raise LinkedInError("That file is not a GIF.")
        return
    if content_type == "video/mp4":
        if len(data) < VIDEO_BYTE_MIN:
            raise LinkedInError("LinkedIn needs a video of at least 75 KB.")
        if len(data) > VIDEO_BYTE_MAX:
            raise LinkedInError("The video must be under 3 MB.")
        if not is_mp4(data):
            raise LinkedInError("That file is not an MP4 video.")
        return
    raise LinkedInError("Use a PNG, JPEG, GIF, or MP4 video.")


_CAPTION_ENDINGS = (".", "?", "!", "…")


def finish_caption(caption: str) -> str:
    """The spoken line as it is drawn and read: no wrapping quotes, and it ends with a mark.

    A question mark or an exclamation mark is kept; anything else gets a full stop.
    An apostrophe inside the line stays.
    """
    from linkedin_store import IMAGE_CAPTION_MAX

    text = str(caption or "").strip().strip("'\"“”‘’").strip()
    if not text:
        return ""
    text = text[:IMAGE_CAPTION_MAX].rstrip()
    while text and text[-1] in ",;:-—–":
        text = text[:-1].rstrip()
    if not text:
        return ""
    if text.endswith(_CAPTION_ENDINGS):
        return text
    return text + "."


def caption_alt(caption: str) -> str:
    """The caption as alt text: the same line that is drawn in the picture."""
    return finish_caption(caption)[:300]
