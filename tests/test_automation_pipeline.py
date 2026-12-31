from pathlib import Path
from unittest.mock import AsyncMock, patch

from app.models import AutomationJob, RenderJob
from app.services.automation.pipeline import run_automation
from app.services.automation.plan import DocumentaryPlan, GeneratedScene


def _plan():
    return DocumentaryPlan(
        title="Pipeline Test",
        description="Description",
        tags=["test"],
        thumbnail_prompt="Thumbnail",
        scenes=[
            GeneratedScene(
                title=f"Scene {index}",
                narration="Original narration for this automated pipeline test scene.",
                search_queries=[" archival footage "],
                duration_seconds=20,
            )
            for index in range(8)
        ],
    )


def test_pipeline_runs_all_stages_and_publishes(db, tmp_path):
    job = AutomationJob(topic="Test topic", target_minutes=10, privacy_status="public", auto_publish=True)
    db.add(job)
    db.commit()
    db.refresh(job)
    render_job = RenderJob(
        project_id=1,
        status="completed",
        output_path=str(tmp_path / "render.mp4"),
        width=3840,
        height=2160,
        fps=30,
    )

    with patch("app.services.automation.pipeline._preflight"), patch(
        "app.services.automation.pipeline.generate_documentary_plan", return_value=_plan()
    ), patch(
        "app.services.automation.pipeline._source_scene_media", new=AsyncMock()
    ), patch(
        "app.services.automation.pipeline._add_free_background_music", new=AsyncMock()
    ), patch(
        "app.services.automation.pipeline.render_queue.enqueue", return_value=render_job
    ), patch(
        "app.services.automation.pipeline._wait_for_render", return_value=render_job
    ), patch(
        "app.services.automation.pipeline.generate_asset_credits",
        return_value={"assets": []},
    ), patch(
        "app.services.automation.pipeline.build_youtube_metadata",
        return_value={
            "title": "Pipeline Test",
            "description": "Description",
            "tags": ["test"],
            "description_path": str(tmp_path / "description.txt"),
        },
    ), patch(
        "app.services.automation.pipeline.generate_thumbnail",
        return_value=tmp_path / "thumbnail.jpg",
    ), patch(
        "app.services.automation.pipeline.upload_documentary",
        return_value={
            "video_id": "vid123",
            "url": "https://www.youtube.com/watch?v=vid123",
        },
    ):
        run_automation(db, job)

    assert job.status == "completed"
    assert job.progress == 100
    assert job.youtube_url == "https://www.youtube.com/watch?v=vid123"
    assert job.project_id is not None
    assert len(job.project.scenes) == 8
    assert job.project.status == "published"


def test_pipeline_can_stop_at_ready_for_review(db, tmp_path):
    job = AutomationJob(topic="Review topic", target_minutes=10, privacy_status="private", auto_publish=False)
    db.add(job)
    db.commit()
    db.refresh(job)
    render_job = RenderJob(
        project_id=1,
        status="completed",
        output_path=str(tmp_path / "render.mp4"),
        width=3840,
        height=2160,
        fps=30,
    )
    with patch("app.services.automation.pipeline._preflight"), patch(
        "app.services.automation.pipeline.generate_documentary_plan", return_value=_plan()
    ), patch(
        "app.services.automation.pipeline._source_scene_media", new=AsyncMock()
    ), patch(
        "app.services.automation.pipeline._add_free_background_music", new=AsyncMock()
    ), patch(
        "app.services.automation.pipeline.render_queue.enqueue", return_value=render_job
    ), patch(
        "app.services.automation.pipeline._wait_for_render", return_value=render_job
    ), patch(
        "app.services.automation.pipeline.generate_asset_credits", return_value={"assets": []}
    ), patch(
        "app.services.automation.pipeline.build_youtube_metadata",
        return_value={
            "title": "Pipeline Test",
            "description": "Description",
            "tags": ["test"],
            "description_path": str(tmp_path / "description.txt"),
        },
    ), patch(
        "app.services.automation.pipeline.generate_thumbnail",
        return_value=Path(tmp_path / "thumbnail.jpg"),
    ), patch("app.services.automation.pipeline.upload_documentary") as upload:
        run_automation(db, job)

    assert job.status == "ready_for_review"
    upload.assert_not_called()
