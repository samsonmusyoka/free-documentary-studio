
from app.models import MediaAsset, Project, Scene
from app.services.production.quality import build_quality_report
from app.services.production.subtitles import build_ass, parse_srt


def test_quality_report_separates_native_and_upscaled_sources(db):
    project = Project(title="Quality", target_width=3840, target_height=2160, fps=30)
    db.add(project)
    db.flush()
    common = {
        "project_id": project.id,
        "provider": "test",
        "source_website": "https://example.org/",
        "original_media_url": "https://example.org/video.mp4",
        "downloaded": True,
        "license_verified": True,
    }
    hd = MediaAsset(**common, original_width=1920, original_height=1080)
    uhd = MediaAsset(**common, original_width=3840, original_height=2160)
    db.add_all([hd, uhd])
    db.flush()
    db.add_all(
        [
            Scene(project_id=project.id, position=0, selected_asset_id=hd.id),
            Scene(project_id=project.id, position=1, selected_asset_id=uhd.id),
        ]
    )
    db.commit()

    report = build_quality_report(project, "libx264")
    assert report["native_uhd_count"] == 1
    assert report["upscaled_count"] == 1
    assert "includes upscaled sources" in report["honest_label"]
    assert report["sources"][0]["upscaled"] is True
    assert report["sources"][1]["native_uhd"] is True


def test_srt_parser_and_ass_generation(tmp_path):
    srt = tmp_path / "captions.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:01,500\nHello world\n",
        encoding="utf-8",
    )
    cues = parse_srt(srt)
    assert cues == [{"start": 0.0, "end": 1.5, "text": "Hello world"}]

    ass = build_ass(
        tmp_path / "documentary.ass",
        cues,
        title="Documentary",
        outro_title="End",
        total_duration=10,
        scene_titles=[{"start": 2, "end": 4, "text": "Lower third"}],
        width=3840,
        height=2160,
    )
    content = ass.read_text(encoding="utf-8")
    assert "Style: Subtitle" in content
    assert "Style: LowerThird" in content
    assert "Hello world" in content
    assert "Lower third" in content
