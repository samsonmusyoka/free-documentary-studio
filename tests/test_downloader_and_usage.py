import pytest

from app.models import Project, RenderJob
from app.services.downloader import _validate_public_url
from app.services.usage import cost_dashboard, record_usage


@pytest.mark.asyncio
async def test_downloader_blocks_loopback_targets():
    with pytest.raises(ValueError):
        await _validate_public_url("https://127.0.0.1/video.mp4")


def test_cost_dashboard_is_always_zero(db):
    project = Project(title="Cost Test")
    db.add(project)
    db.flush()
    db.add(
        RenderJob(
            project_id=project.id,
            width=3840,
            height=2160,
            fps=30,
            resource_usage={"elapsed_seconds": 42.5},
        )
    )
    record_usage(db, "ffmpeg", "render_queued", 1, "job", "local_only=true")
    metrics = cost_dashboard(db)
    assert metrics["estimated_monetary_cost_usd"] == 0.0
    assert metrics["paid_services_used"] is False
    assert metrics["render_resource_seconds"] == 42.5
