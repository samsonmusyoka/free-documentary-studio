from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ...config import settings
from ...database import SessionLocal
from ...models import Project, RenderJob
from ...schemas import RenderRequest
from .renderer import render_project


class LocalRenderQueue:
    """Single-worker local queue. It never dispatches work to a paid service."""

    def __init__(self):
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="local-render")

    def enqueue(self, db: Session, project_id: int, request: RenderRequest) -> RenderJob:
        project = db.get(Project, project_id)
        if not project:
            raise ValueError("Project not found")
        job = RenderJob(
            project_id=project_id,
            status="queued",
            width=project.target_width,
            height=project.target_height,
            fps=project.fps,
            video_codec=request.video_codec,
            audio_codec=request.audio_codec,
            options=request.model_dump(),
        )
        db.add(job)
        db.flush()
        job.output_path = str(settings.renders_dir / f"project-{project_id}-render-{job.id}.mp4")
        db.commit()
        db.refresh(job)
        self._executor.submit(self._run, job.id)
        return job

    def _run(self, job_id: int) -> None:
        db = SessionLocal()
        try:
            job = db.get(RenderJob, job_id)
            if not job:
                return
            job.status = "rendering"
            job.started_at = datetime.now(UTC)
            db.commit()
            request = RenderRequest(**job.options)
            render_project(db, job, request)
            job.status = "completed"
            job.finished_at = datetime.now(UTC)
            db.commit()
        except Exception as exc:  # noqa: BLE001 - persist any worker failure
            db.rollback()
            job = db.get(RenderJob, job_id)
            if job:
                job.status = "failed"
                job.error = str(exc)[:8000]
                job.finished_at = datetime.now(UTC)
                db.commit()
        finally:
            db.close()

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)


render_queue = LocalRenderQueue()
