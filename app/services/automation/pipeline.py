import asyncio
import shutil
import time
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ...config import settings
from ...models import AutomationJob, MediaAsset, Project, RenderJob, Scene
from ...schemas import DownloadRequest, RenderRequest, SearchRequest
from ..credits import generate_asset_credits
from ..discovery import discovery_engine
from ..downloader import download_asset
from ..production.hardware import detect_hardware
from ..production.queue import render_queue
from ..usage import record_usage
from ..youtube import (
    THUMBNAIL_QUOTA_UNITS,
    UPLOAD_QUOTA_UNITS,
    ensure_youtube_quota,
    upload_documentary,
    youtube_status,
)
from .metadata import build_youtube_metadata
from .stepfun_studio import generate_documentary_plan, studio_profile_ready
from .thumbnail import generate_thumbnail


def _update(db: Session, job: AutomationJob, step: str, progress: int, status: str = "running") -> None:
    job.current_step = step
    job.progress = progress
    job.status = status
    job.updated_at = datetime.now(UTC)
    db.commit()


def _preflight(db: Session, job: AutomationJob) -> None:
    hardware = detect_hardware()
    if not hardware.ffmpeg_available or not hardware.ffprobe_available:
        raise RuntimeError("FFmpeg and ffprobe are required for automatic production")
    if not studio_profile_ready():
        raise RuntimeError(
            "StepFun Studio is not signed in. Run: .venv\\Scripts\\python.exe -m app stepfun-login"
        )
    if not settings.piper_model_path:
        raise RuntimeError(
            "PIPER_MODEL_PATH is required for automatic narration. Install Piper and a free local voice model."
        )
    if not shutil.which(settings.piper_path):
        raise RuntimeError("Piper is required for automatic narration. Install the free local Piper binary.")
    if job.auto_publish:
        status = youtube_status(db)
        if not status["authorized"]:
            raise RuntimeError(
                "YouTube OAuth is required. Run: .venv\\Scripts\\python.exe -m app youtube-auth"
            )
        ensure_youtube_quota(db, UPLOAD_QUOTA_UNITS + THUMBNAIL_QUOTA_UNITS)


def _create_project_and_scenes(db: Session, job: AutomationJob, plan) -> Project:
    project = Project(
        title=plan.title,
        description=plan.description,
        aspect_ratio="16:9",
        target_width=3840,
        target_height=2160,
        fps=30,
        status="producing",
    )
    db.add(project)
    db.flush()
    for position, generated in enumerate(plan.scenes):
        db.add(
            Scene(
                project_id=project.id,
                position=position,
                title=generated.title,
                narration=generated.narration,
                search_queries=generated.search_queries,
                duration_seconds=generated.duration_seconds,
                transition=generated.transition,
            )
        )
    job.project_id = project.id
    job.plan = plan.model_dump(mode="json")
    db.commit()
    return project


async def _source_scene_media(db: Session, project: Project) -> None:
    scenes = sorted(project.scenes, key=lambda scene: scene.position)
    for index, scene in enumerate(scenes, start=1):
        selected = None
        for query in scene.search_queries:
            result = await discovery_engine.search(
                SearchRequest(query=query, per_provider=6, include_vertical=True)
            )
            for provider, provider_status in result.provider_status.items():
                record_usage(
                    db,
                    provider,
                    "automation_media_search",
                    1,
                    "request",
                    f"project_id={project.id};scene={scene.position};query={query};{provider_status}",
                )
            for candidate in result.candidates:
                if not candidate.license_verified:
                    continue
                if "audio" in candidate.notes.lower():
                    continue
                selected = candidate
                break
            if selected:
                break
        if not selected:
            raise RuntimeError(
                f"No verified reusable visual asset found for scene {index}: {scene.title or scene.search_queries}"
            )
        existing = (
            db.query(MediaAsset)
            .filter(
                MediaAsset.project_id == project.id,
                MediaAsset.original_media_url == selected.original_media_url,
                MediaAsset.downloaded.is_(True),
            )
            .first()
        )
        asset = existing or await download_asset(
            db,
            DownloadRequest(
                project_id=project.id,
                candidate=selected,
                confirm_license=True,
            ),
        )
        scene.selected_asset_id = asset.id
        db.commit()
        record_usage(
            db,
            asset.provider,
            "automation_asset_selected",
            1,
            "asset",
            f"project_id={project.id};scene={scene.position};asset_id={asset.id}",
        )


async def _add_free_background_music(db: Session, project: Project) -> None:
    try:
        result = await discovery_engine.search(
            SearchRequest(
                query="ambient documentary background music",
                providers=["openverse"],
                per_provider=12,
            )
        )
        for candidate in result.candidates:
            if "audio" not in candidate.notes.lower() or not candidate.license_verified:
                continue
            asset = await download_asset(
                db,
                DownloadRequest(project_id=project.id, candidate=candidate, confirm_license=True),
            )
            project.background_music_path = asset.local_path
            project.background_music_volume = 0.12
            db.commit()
            return
    except Exception:  # noqa: BLE001 - optional music must not block production
        # Music is optional; narration and source sound remain usable.
        return


def _wait_for_render(db: Session, render_job_id: int, timeout_seconds: int = 86_400) -> RenderJob:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        db.expire_all()
        job = db.get(RenderJob, render_job_id)
        if not job:
            raise RuntimeError("Render job disappeared")
        if job.status == "completed":
            return job
        if job.status == "failed":
            raise RuntimeError(f"Local render failed: {job.error}")
        time.sleep(5)
    raise TimeoutError("Local render exceeded 24 hours")


def run_automation(db: Session, job: AutomationJob) -> None:
    _preflight(db, job)
    _update(db, job, "StepFun Studio is writing the documentary", 10)
    plan = generate_documentary_plan(job.topic, job.target_minutes, job.language)
    job.plan = plan.model_dump(mode="json")
    db.commit()
    record_usage(db, "stepfun", "studio_documentary_plan", 1, "plan", f"topic={job.topic}")

    _update(db, job, "Creating project and scenes", 20)
    project = _create_project_and_scenes(db, job, plan)

    _update(db, job, "Researching and downloading free footage", 30)
    asyncio.run(_source_scene_media(db, project))
    asyncio.run(_add_free_background_music(db, project))
    _update(db, job, "Free footage and licenses are ready", 55)

    _update(db, job, "Rendering UHD documentary locally", 60)
    render_job = render_queue.enqueue(
        db,
        project.id,
        RenderRequest(video_codec="auto", audio_codec="aac", audio_bitrate="320k", crf=18),
    )
    job.render_job_id = render_job.id
    db.commit()
    render_job = _wait_for_render(db, render_job.id)
    _update(db, job, "Generating thumbnail and YouTube metadata", 90)

    credits = generate_asset_credits(db, project.id)
    metadata = build_youtube_metadata(project, plan, credits, settings.reports_dir)
    thumbnail_path = generate_thumbnail(
        render_job.output_path,
        plan.title,
        settings.reports_dir / f"project-{project.id}-youtube-thumbnail.jpg",
    )
    job.youtube_metadata = metadata
    job.thumbnail_path = str(thumbnail_path)
    job.description_path = metadata["description_path"]
    project.status = "rendered"
    db.commit()

    if job.auto_publish:
        _update(db, job, "Uploading to YouTube", 95)
        uploaded = upload_documentary(
            db,
            render_job.output_path,
            str(thumbnail_path),
            metadata["title"],
            metadata["description"],
            metadata["tags"],
            job.privacy_status,
        )
        job.youtube_video_id = uploaded["video_id"]
        job.youtube_url = uploaded["url"]
        project.status = "published"
        _update(db, job, "Published to YouTube", 100, status="completed")
    else:
        _update(db, job, "Ready for review", 100, status="ready_for_review")
    job.finished_at = datetime.now(UTC)
    db.commit()
