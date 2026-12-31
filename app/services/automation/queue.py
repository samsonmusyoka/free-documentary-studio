from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ...database import SessionLocal
from ...models import AutomationJob
from ...schemas import AutomationCreate
from .pipeline import run_automation


class AutomationQueue:
    """Single-worker topic-to-YouTube pipeline."""

    def __init__(self):
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="automation")

    def enqueue(self, db: Session, payload: AutomationCreate) -> AutomationJob:
        job = AutomationJob(
            topic=payload.topic,
            target_minutes=payload.target_minutes,
            language=payload.language,
            privacy_status=payload.privacy_status,
            auto_publish=payload.auto_publish,
            status="queued",
            current_step="queued",
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        self._executor.submit(self._run, job.id)
        return job

    def _run(self, job_id: int) -> None:
        db = SessionLocal()
        try:
            job = db.get(AutomationJob, job_id)
            if not job:
                return
            job.status = "running"
            job.current_step = "Starting automatic pipeline"
            job.updated_at = datetime.now(UTC)
            db.commit()
            run_automation(db, job)
        except Exception as exc:  # noqa: BLE001 - persist any pipeline failure
            db.rollback()
            job = db.get(AutomationJob, job_id)
            if job:
                job.status = "failed"
                job.error = str(exc)[:12000]
                job.finished_at = datetime.now(UTC)
                job.updated_at = datetime.now(UTC)
                db.commit()
        finally:
            db.close()

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)


automation_queue = AutomationQueue()
