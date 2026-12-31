from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import UsageEvent
from ..policy import FreeOnlyViolation
from .usage import record_usage

YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
UPLOAD_QUOTA_UNITS = 100
THUMBNAIL_QUOTA_UNITS = 50


def authorize_youtube() -> dict:
    if not settings.youtube_client_secrets_file:
        raise RuntimeError(
            "YOUTUBE_CLIENT_SECRETS_FILE is not configured. Create a free Google Cloud OAuth client and set its JSON path."
        )
    flow = InstalledAppFlow.from_client_secrets_file(settings.youtube_client_secrets_file, YOUTUBE_SCOPES)
    credentials = flow.run_local_server(port=0)
    settings.youtube_token_file.parent.mkdir(parents=True, exist_ok=True)
    settings.youtube_token_file.write_text(credentials.to_json(), encoding="utf-8")
    return {"authorized": True, "token_file": str(settings.youtube_token_file)}


def _load_credentials() -> Credentials | None:
    if not settings.youtube_token_file.is_file():
        return None
    credentials = Credentials.from_authorized_user_file(
        str(settings.youtube_token_file), YOUTUBE_SCOPES
    )
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
        settings.youtube_token_file.write_text(credentials.to_json(), encoding="utf-8")
    return credentials if credentials.valid else None


def get_youtube_service():
    if not settings.youtube_client_secrets_file:
        raise RuntimeError(
            "YouTube OAuth is not configured. Set YOUTUBE_CLIENT_SECRETS_FILE, then run: "
            ".venv\\Scripts\\python.exe -m app youtube-auth"
        )
    credentials = _load_credentials()
    if not credentials:
        raise RuntimeError(
            "YouTube authorization is required. Run: .venv\\Scripts\\python.exe -m app youtube-auth"
        )
    return build("youtube", "v2", credentials=credentials, cache_discovery=False)


def _quota_day_start_utc() -> datetime:
    pacific_now = datetime.now(ZoneInfo("America/Los_Angeles"))
    pacific_start = pacific_now.replace(hour=0, minute=0, second=0, microsecond=0)
    return pacific_start.astimezone(UTC)


def youtube_quota_used_today(db: Session) -> int:
    start = _quota_day_start_utc()
    events = db.scalars(
        select(UsageEvent).where(
            UsageEvent.service == "youtube",
            UsageEvent.event_type == "quota_units",
        )
    ).all()
    total = 0
    for event in events:
        created = event.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=UTC)
        if created >= start:
            total += int(event.units)
    return total


def ensure_youtube_quota(db: Session, required_units: int) -> None:
    used = youtube_quota_used_today(db)
    if used + required_units > settings.youtube_daily_quota_units:
        raise FreeOnlyViolation(
            "YouTube free daily quota would be exceeded. Stop and notify the operator; no paid quota or fallback is available."
        )


def youtube_status(db: Session) -> dict:
    configured = bool(settings.youtube_client_secrets_file)
    try:
        authorized = bool(_load_credentials())
    except (RefreshError, ValueError, OSError):
        authorized = False
    used = youtube_quota_used_today(db)
    return {
        "configured": configured,
        "authorized": authorized,
        "quota_units_used_today": used,
        "quota_units_remaining": max(0, settings.youtube_daily_quota_units - used),
        "quota_reset_timezone": "America/Los_Angeles",
        "upload_and_thumbnail_cost_units": UPLOAD_QUOTA_UNITS + THUMBNAIL_QUOTA_UNITS,
        "default_privacy": settings.youtube_default_privacy,
        "paid_fallback": False,
    }


def upload_documentary(
    db: Session,
    video_path: str,
    thumbnail_path: str,
    title: str,
    description: str,
    tags: list[str],
    privacy_status: str,
) -> dict:
    if privacy_status not in {"public", "unlisted", "private"}:
        raise ValueError("privacy_status must be public, unlisted, or private")
    if not Path(video_path).is_file():
        raise ValueError("Rendered video file does not exist")
    if not Path(thumbnail_path).is_file():
        raise ValueError("Thumbnail file does not exist")
    required = UPLOAD_QUOTA_UNITS + THUMBNAIL_QUOTA_UNITS
    ensure_youtube_quota(db, required)
    service = get_youtube_service()
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags[:50],
            "categoryId": settings.youtube_category_id,
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
            "notifySubscribers": False,
        },
    }
    media = MediaFileUpload(video_path, chunksize=8 * 1024 * 1024, resumable=True)
    try:
        request = service.videos().insert(part="snippet,status", body=body, media_body=media)
        response = None
        while response is None:
            _status, response = request.next_chunk()
    except HttpError as exc:
        if exc.resp.status == 403 and "quotaExceeded" in str(exc):
            raise FreeOnlyViolation(
                "YouTube reported quotaExceeded. Stop and notify the operator; no paid quota is available."
            ) from exc
        raise
    video_id = response["id"]
    record_usage(
        db,
        "youtube",
        "quota_units",
        UPLOAD_QUOTA_UNITS,
        "quota_units",
        f"videos.insert video_id={video_id}",
    )
    service.thumbnails().set(
        videoId=video_id,
        media_body=MediaFileUpload(thumbnail_path, chunksize=1024 * 1024, resumable=True),
    ).execute()
    record_usage(
        db,
        "youtube",
        "quota_units",
        THUMBNAIL_QUOTA_UNITS,
        "quota_units",
        f"thumbnails.set video_id={video_id}",
    )
    return {
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "privacy_status": privacy_status,
        "title": body["snippet"]["title"],
        "quota_units_used": required,
    }
