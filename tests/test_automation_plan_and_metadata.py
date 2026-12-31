import json

from app.models import Project
from app.services.automation.metadata import build_youtube_metadata
from app.services.automation.plan import (
    DocumentaryPlan,
    GeneratedScene,
    build_stepfun_prompt,
    extract_plan_json,
    normalize_plan_for_duration,
    parse_documentary_plan,
)


def _plan(scene_count=20) -> DocumentaryPlan:
    return DocumentaryPlan(
        title="Test Documentary",
        description="Original description",
        tags=["history", "documentary"],
        thumbnail_prompt="Cinematic archival montage",
        scenes=[
            GeneratedScene(
                title=f"Scene {index}",
                narration="This is original narration for the documentary scene.",
                search_queries=["historical archival footage"],
                duration_seconds=20,
                transition="fade",
            )
            for index in range(scene_count)
        ],
    )


def test_stepfun_prompt_requests_strict_json_and_free_sources():
    prompt = build_stepfun_prompt("South Sudan history", 10, "English")
    assert "South Sudan history" in prompt
    assert "Return ONLY one valid JSON object" in prompt
    assert "Do not use paid services" in prompt
    assert '"scenes"' in prompt


def test_extract_plan_json_ignores_surrounding_text():
    plan = _plan(8)
    payload = plan.model_dump(mode="json")
    text = f"Here is the plan:\n{json.dumps(payload)}\nDone."
    assert extract_plan_json(text)["title"] == "Test Documentary"
    assert parse_documentary_plan(text).scenes[0].title == "Scene 0"


def test_normalize_plan_matches_rendered_target_duration():
    plan = normalize_plan_for_duration(_plan(20), 600)
    rendered_duration = 4 + sum(scene.duration_seconds for scene in plan.scenes) - 21 * 0.5
    assert abs(rendered_duration - 600) < 0.01
    assert all(scene.duration_seconds >= 3 for scene in plan.scenes)


def test_youtube_metadata_contains_chapters_tags_and_credits(db, tmp_path):
    project = Project(title="Metadata Test")
    db.add(project)
    db.commit()
    credits = {
        "assets": [
            {
                "used_in_timeline": True,
                "title": "Archive clip",
                "creator": "Archivist",
                "attribution": "Archive clip by Archivist (CC BY 4.0)",
            }
        ]
    }
    metadata = build_youtube_metadata(project, _plan(8), credits, tmp_path)
    assert metadata["title"] == "Test Documentary"
    assert metadata["chapters"][0]["start_seconds"] == 0
    assert "0:00 Scene 0" in metadata["description"]
    assert "Archive clip by Archivist" in metadata["description"]
    assert metadata["tags"] == ["history", "documentary"]
    assert tmp_path.joinpath("project-1-youtube-description.txt").is_file()
