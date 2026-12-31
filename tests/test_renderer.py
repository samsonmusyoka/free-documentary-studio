from unittest.mock import patch

from app.models import MediaAsset, Project, RenderJob, Scene
from app.schemas import RenderRequest
from app.services.media_probe import MediaProbe
from app.services.production.renderer import (
    _build_ffmpeg_command,
    _prepare_scenes,
    select_encoder,
)


def _project_with_scene(db, tmp_path, suffix=".mp4"):
    media = tmp_path / f"source{suffix}"
    media.write_bytes(b"fake")
    project = Project(title="Render Test", target_width=3840, target_height=2160, fps=30)
    db.add(project)
    db.flush()
    asset = MediaAsset(
        project_id=project.id,
        provider="test",
        source_website="https://example.org/",
        original_media_url="https://example.org/video.mp4",
        local_path=str(media),
        downloaded=True,
        original_width=1920,
        original_height=1080,
    )
    db.add(asset)
    db.flush()
    scene = Scene(
        project_id=project.id,
        position=0,
        title="Opening",
        narration="",
        duration_seconds=6,
        transition="fade",
        selected_asset_id=asset.id,
    )
    db.add(scene)
    db.commit()
    return project, asset, scene, media


def test_render_plan_preserves_aspect_and_reports_duration(db, tmp_path):
    project, _asset, _scene, _media = _project_with_scene(db, tmp_path)
    job = RenderJob(
        project_id=project.id,
        output_path=str(tmp_path / "out.mp4"),
        width=3840,
        height=2160,
        fps=30,
    )
    work = tmp_path / "work"
    work.mkdir()
    with patch(
        "app.services.media_probe.probe_media",
        return_value=MediaProbe(1920, 1080, 6, "h264", "aac"),
    ):
        preparations, titles = _prepare_scenes(db, project, work)
        command, duration = _build_ffmpeg_command(
            project,
            job,
            RenderRequest(video_codec="libx264"),
            "libx264",
            preparations,
            [],
            titles,
            work,
        )
    graph = command[command.index("-filter_complex") + 1]
    assert "scale=" in graph
    assert "crop=" in graph
    assert "xfade=" in graph
    assert "ass=" in graph
    assert "loudnorm=" in graph
    assert duration == 9.0


def test_render_plan_loops_still_images(db, tmp_path):
    project, _asset, _scene, _media = _project_with_scene(db, tmp_path, suffix=".png")
    job = RenderJob(
        project_id=project.id,
        output_path=str(tmp_path / "out.mp4"),
        width=3840,
        height=2160,
        fps=30,
    )
    work = tmp_path / "work"
    work.mkdir()
    with patch(
        "app.services.media_probe.probe_media",
        return_value=MediaProbe(3840, 2160, None, "png", None),
    ):
        preparations, titles = _prepare_scenes(db, project, work)
        command, _duration = _build_ffmpeg_command(
            project,
            job,
            RenderRequest(video_codec="libx264"),
            "libx264",
            preparations,
            [],
            titles,
            work,
        )
    assert "-loop" in command


def test_encoder_selection_never_uses_paid_fallback():
    with patch("app.services.production.renderer.detect_hardware") as detect:
        detect.return_value.ffmpeg_available = True
        detect.return_value.ffprobe_available = True
        detect.return_value.encoders = ["libx264"]
        detect.return_value.recommended_codec = "libx264"
        detect.return_value.__dict__["software_rendering_required"] = True
        encoder, _hardware = select_encoder("auto", True)
        assert encoder == "libx264"

        try:
            select_encoder("paid_cloud_encoder", True)
        except RuntimeError as error:
            assert "No paid cloud fallback" in str(error)
        else:
            raise AssertionError("Paid encoder was accepted")
