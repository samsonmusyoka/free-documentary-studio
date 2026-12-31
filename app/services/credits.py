import json
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ..config import settings
from ..models import MediaAsset, Project


def generate_asset_credits(db: Session, project_id: int) -> dict:
    project = db.get(Project, project_id)
    if not project:
        raise ValueError("Project not found")
    used_ids = {scene.selected_asset_id for scene in project.scenes if scene.selected_asset_id}
    all_project_assets = (
        db.query(MediaAsset)
        .filter(MediaAsset.project_id == project.id)
        .order_by(MediaAsset.id)
        .all()
    )
    generated = datetime.now(UTC).isoformat()
    payload = {
        "project": project.title,
        "generated_at": generated,
        "software_and_media_cost_usd": 0.0,
        "note": "Verify attribution and share-alike obligations before public distribution.",
        "assets": [
            {
                "used_in_timeline": asset.id in used_ids,
                "title": asset.title,
                "creator": asset.creator,
                "source_website": asset.source_website,
                "source_page_url": asset.source_page_url,
                "original_media_url": asset.original_media_url,
                "license_name": asset.license_name,
                "license_url": asset.license_url,
                "attribution": asset.attribution,
                "download_date": asset.download_date.isoformat() if asset.download_date else None,
                "original_resolution": (
                    f"{asset.original_width}x{asset.original_height}"
                    if asset.original_width and asset.original_height
                    else "unknown"
                ),
            }
            for asset in all_project_assets
        ],
    }
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = settings.reports_dir / f"project-{project.id}-credits.json"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    lines = [
        f"# Asset credits — {project.title}",
        "",
        f"Generated: {generated}",
        "Software and media cost: **$0.00**",
        "",
        "> Verify attribution and share-alike obligations before public distribution.",
        "",
    ]
    for item in payload["assets"]:
        lines.extend(
            [
                f"## {item['title'] or 'Untitled asset'}",
                f"- Used in timeline: {'yes' if item['used_in_timeline'] else 'no'}",
                f"- Creator: {item['creator'] or 'unknown'}",
                f"- Source: {item['source_website']}",
                f"- Source page: {item['source_page_url'] or 'not provided'}",
                f"- Original media: {item['original_media_url']}",
                f"- License: {item['license_name']} ({item['license_url'] or 'no URL'})",
                f"- Attribution: {item['attribution'] or 'see license requirements'}",
                f"- Downloaded: {item['download_date'] or 'not downloaded'}",
                f"- Original resolution: {item['original_resolution']}",
                "",
            ]
        )
    markdown_path = settings.reports_dir / f"project-{project.id}-credits.md"
    markdown_path.write_text("\n".join(lines), encoding="utf-8")
    return {**payload, "json_path": str(json_path), "markdown_path": str(markdown_path)}
