from unittest.mock import patch

import pytest

from app.policy import FreeOnlyViolation
from app.services.usage import record_usage
from app.services.youtube import (
    THUMBNAIL_QUOTA_UNITS,
    UPLOAD_QUOTA_UNITS,
    ensure_youtube_quota,
    upload_documentary,
    youtube_quota_used_today,
)


def test_quota_guard_stops_before_free_limit(db):
    record_usage(db, "youtube", "quota_units", 9900, "quota_units", "prior uploads")
    assert youtube_quota_used_today(db) == 9900
    with pytest.raises(FreeOnlyViolation):
        ensure_youtube_quota(db, UPLOAD_QUOTA_UNITS + THUMBNAIL_QUOTA_UNITS)


def test_upload_builds_expected_youtube_request(db, tmp_path):
    video = tmp_path / "video.mp4"
    thumbnail = tmp_path / "thumbnail.jpg"
    video.write_bytes(b"video")
    thumbnail.write_bytes(b"image")
    captured = {}

    class InsertRequest:
        def next_chunk(self):
            return None, {"id": "video123"}

    class Videos:
        def insert(self, **kwargs):
            captured["insert"] = kwargs
            return InsertRequest()

    class Thumbnails:
        def set(self, **kwargs):
            captured["thumbnail"] = kwargs

            class Response:
                def execute(self):
                    return {}

            return Response()

    class Service:
        def videos(self):
            return Videos()

        def thumbnails(self):
            return Thumbnails()

    with patch("app.services.youtube.get_youtube_service", return_value=Service()), patch(
        "app.services.youtube.MediaFileUpload", side_effect=lambda path, **kwargs: path
    ):
        result = upload_documentary(
            db,
            str(video),
            str(thumbnail),
            "Title",
            "Description",
            ["tag"],
            "public",
        )

    assert result["video_id"] == "video123"
    assert result["url"] == "https://www.youtube.com/watch?v=video123"
    assert captured["insert"]["body"]["status"]["privacyStatus"] == "public"
    assert captured["insert"]["body"]["snippet"]["title"] == "Title"
    assert captured["thumbnail"]["videoId"] == "video123"
    assert "media_body" in captured["thumbnail"]
    assert youtube_quota_used_today(db) == UPLOAD_QUOTA_UNITS + THUMBNAIL_QUOTA_UNITS
