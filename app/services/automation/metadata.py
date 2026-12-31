import json
from pathlib import Path

from ...config import settings
from ...models import Project
from .plan import DocumentaryPlan


def timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes}:{secs:02}"


def build_chapters(plan: DocumentaryPlan) -> list[dict]:
    chapters = [{"start_seconds": 0, "title": plan.scenes[0].title or "Opening"}]
    cursor = 2.0 + plan.scenes[0].duration_seconds - 0.5
    for scene in plan.scenes[1:]:
        chapters.append({"start_seconds": round(cursor, 3), "title": scene.title or "Chapter"})
        cursor += scene.duration_seconds - 0.5
    return chapters


def build_youtube_metadata(
    project: Project,
    plan: DocumentaryPlan,
    credits: dict,
    output_dir: Path,
) -> dict:
    chapters = build_chapters(plan)
    description_parts = [plan.description.strip(), "", "Chapters"]
    description_parts.extend(
        f"{timestamp(chapter['start_seconds'])} {chapter['title']}" for chapter in chapters
    )
    attributions = [
        asset.get("attribution") or asset.get("creator") or asset.get("title")
        for asset in credits.get("assets", [])
        if asset.get("used_in_timeline")
    ]
    if attributions:
        description_parts.extend(["", "Media credits"])
        description_parts.extend(dict.fromkeys(attributions))
    description_parts.extend(["", "Produced with free and open-source software."])
    description = "\n".join(description_parts).strip()
    if len(description) > 4900:
        description = description[:4890].rsplit("\n", 1)[0] + "\n[Credits truncated; full report generated locally.]"
    tags = list(dict.fromkeys(tag.strip() for tag in plan.tags if tag.strip()))
    tag_string = ",".join(tags)
    while tags and len(tag_string) > 480:
        tags.pop()
        tag_string = ",".join(tags)
    output_dir.mkdir(parents=True, exist_ok=True)
    description_path = output_dir / f"project-{project.id}-youtube-description.txt"
    metadata_path = output_dir / f"project-{project.id}-youtube-metadata.json"
    description_path.write_text(description, encoding="utf-8")
    metadata = {
        "title": plan.title[:100],
        "description": description,
        "tags": tags,
        "chapters": chapters,
        "thumbnail_prompt": plan.thumbnail_prompt,
        "category_id": settings.youtube_category_id,
        "description_path": str(description_path),
        "metadata_path": str(metadata_path),
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata
