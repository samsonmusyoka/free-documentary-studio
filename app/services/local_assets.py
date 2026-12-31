from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from ..models import MediaAsset, Project
from ..policy import FreeOnlyViolation
from ..schemas import LocalAssetImport
from .discovery.licensing import is_reusable_license, normalize_license
from .media_probe import probe_media


def import_local_asset(db: Session, project_id: int, payload: LocalAssetImport) -> MediaAsset:
    project = db.get(Project, project_id)
    if not project:
        raise ValueError("Project not found")
    if not payload.confirm_license:
        raise FreeOnlyViolation("Explicit per-asset license confirmation is required")
    license_name = normalize_license(payload.license_name, payload.license_url)
    if not is_reusable_license(license_name, payload.license_url):
        raise FreeOnlyViolation("Asset license is not verified as legally reusable")
    path = Path(payload.local_path).expanduser()
    if not path.is_file():
        raise ValueError("Local media file does not exist")
    probe = probe_media(str(path))
    if probe.video_codec:
        tier = (
            "native_4k_or_higher"
            if (probe.width or 0) >= 2160 and (probe.height or 0) >= 2160
            else "full_hd"
            if (probe.width or 0) >= 1280 and (probe.height or 0) >= 720
            else "below_full_hd"
        )
    else:
        tier = "unknown"
    asset = MediaAsset(
        project_id=project.id,
        provider="local_import",
        source_website=payload.source_website,
        original_media_url="",
        source_page_url=payload.source_page_url,
        title=payload.title or path.stem,
        creator=payload.creator,
        license_name=license_name,
        license_url=payload.license_url,
        attribution=payload.attribution,
        download_date=date.today(),
        original_width=probe.width,
        original_height=probe.height,
        duration_seconds=probe.duration_seconds,
        local_path=str(path.resolve()),
        downloaded=True,
        license_verified=True,
        quality_tier=tier,
        notes="Imported from local storage; provenance supplied by operator.",
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset
