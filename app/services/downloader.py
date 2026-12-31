import asyncio
import hashlib
import ipaddress
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from ..config import settings
from ..models import MediaAsset, Project
from ..schemas import DownloadRequest
from .discovery.licensing import require_downloadable
from .media_probe import probe_media

MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {
    "video/mp4",
    "video/webm",
    "video/ogg",
    "video/quicktime",
    "video/x-matroska",
    "application/octet-stream",
    "audio/mpeg",
    "audio/wav",
    "audio/x-wav",
    "audio/ogg",
    "image/jpeg",
    "image/png",
    "image/webp",
}


async def _validate_public_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Only HTTPS URLs are allowed")
    loop = asyncio.get_running_loop()
    addresses = await loop.getaddrinfo(parsed.hostname, parsed.port or 443, type=2)
    if not addresses:
        raise ValueError("Host did not resolve")
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global:
            raise ValueError("Private, loopback, and reserved addresses are not allowed")


def _safe_extension(url: str, content_type: str) -> str:
    mapping = {
        "video/mp4": ".mp4",
        "video/webm": ".webm",
        "video/ogg": ".ogv",
        "video/quicktime": ".mov",
        "video/x-matroska": ".mkv",
        "audio/mpeg": ".mp3",
        "audio/wav": ".wav",
        "audio/x-wav": ".wav",
        "audio/ogg": ".ogg",
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }
    if content_type in mapping:
        return mapping[content_type]
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in {".mp4", ".webm", ".ogv", ".mov", ".mkv", ".mp3", ".wav", ".ogg", ".jpg", ".png"}:
        return suffix
    raise ValueError("Unsupported media type")


async def download_asset(db: Session, request: DownloadRequest) -> MediaAsset:
    candidate = request.candidate
    require_downloadable(candidate, request.confirm_license)
    project = db.get(Project, request.project_id)
    if not project:
        raise ValueError("Project not found")

    await _validate_public_url(candidate.original_media_url)
    extension = ""
    final_url = candidate.original_media_url
    digest = hashlib.sha256()
    total = 0
    temporary_path: Path | None = None

    async with httpx.AsyncClient(
        headers={"User-Agent": settings.user_agent},
        timeout=httpx.Timeout(60, connect=15),
        follow_redirects=False,
    ) as client:
        for _redirect in range(6):
            await _validate_public_url(final_url)
            async with client.stream("GET", final_url) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise ValueError("Redirect did not include a location")
                    final_url = str(httpx.URL(final_url).join(location))
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";")[0].lower()
                if content_type not in ALLOWED_CONTENT_TYPES:
                    raise ValueError(f"Unsupported content type: {content_type or 'unknown'}")
                extension = _safe_extension(final_url, content_type)
                content_length = int(response.headers.get("content-length") or 0)
                if content_length > MAX_DOWNLOAD_BYTES:
                    raise ValueError("Asset exceeds the 2 GiB local download limit")
                temporary_path.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    dir=settings.media_dir, suffix=extension, delete=False
                ) as temporary_file:
                    temporary_path = Path(temporary_file.name)
                    output = temporary_file
                    async for chunk in response.aiter_bytes(chunk_size=1024 * 1024):
                        total += len(chunk)
                        if total > MAX_DOWNLOAD_BYTES:
                            raise ValueError("Asset exceeds the 2 GiB local download limit")
                        digest.update(chunk)
                        output.write(chunk)
                break
        else:
            raise ValueError("Too many redirects")

    if not temporary_path:
        raise ValueError("Download did not produce a file")
    final_path = settings.media_dir / f"{digest.hexdigest()[:24]}{extension}"
    temporary_path.replace(final_path)

    probe = probe_media(str(final_path))
    tier = "unknown"
    if probe.width and probe.height:
        tier = (
            "native_4k_or_higher"
            if probe.width >= 3840 or probe.height >= 2160
            else "full_hd"
            if probe.width >= 1920 or probe.height >= 1080
            else "below_full_hd"
        )
    asset = MediaAsset(
        project_id=project.id,
        provider=candidate.provider,
        source_website=candidate.source_website,
        original_media_url=candidate.original_media_url,
        source_page_url=candidate.source_page_url,
        title=candidate.title,
        creator=candidate.creator,
        license_name=candidate.license_name,
        license_url=candidate.license_url,
        attribution=candidate.attribution,
        download_date=datetime.now(UTC).date(),
        original_width=probe.width or candidate.width,
        original_height=probe.height or candidate.height,
        duration_seconds=probe.duration_seconds or candidate.duration_seconds,
        local_path=str(final_path),
        downloaded=True,
        license_verified=True,
        quality_tier=tier,
        notes=candidate.notes,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset
