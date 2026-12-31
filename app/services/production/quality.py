from dataclasses import asdict, dataclass

from ...models import Project


@dataclass(frozen=True)
class SourceQuality:
    asset_id: int
    scene_position: int
    source_width: int | None
    source_height: int | None
    output_width: int
    output_height: int
    native_uhd: bool
    upscaled: bool
    aspect_preserved: bool


def _is_uhd(width: int, height: int, target_width: int, target_height: int) -> bool:
    if target_width >= target_height:
        return width >= 3840 and height >= 2160
    return width >= 2160 and height >= 3840


def build_quality_report(project: Project, encoder: str) -> dict:
    sources = []
    for scene in sorted(project.scenes, key=lambda item: item.position):
        asset = scene.selected_asset
        if not asset or not asset.downloaded:
            continue
        source_width = asset.original_width or 0
        source_height = asset.original_height or 0
        native = _is_uhd(source_width, source_height, project.target_width, project.target_height)
        source_ratio = source_width / source_height if source_height else 0
        target_ratio = project.target_width / project.target_height
        sources.append(
            SourceQuality(
                asset_id=asset.id,
                scene_position=scene.position,
                source_width=asset.original_width,
                source_height=asset.original_height,
                output_width=project.target_width,
                output_height=project.target_height,
                native_uhd=native,
                upscaled=not native,
                aspect_preserved=abs(source_ratio - target_ratio) < 0.01 if source_ratio else False,
            )
        )
    native_count = sum(source.native_uhd for source in sources)
    return {
        "target": {
            "width": project.target_width,
            "height": project.target_height,
            "fps": project.fps,
            "aspect_ratio": project.aspect_ratio,
        },
        "encoder": encoder,
        "source_count": len(sources),
        "native_uhd_count": native_count,
        "upscaled_count": len(sources) - native_count,
        "honest_label": (
            "Native UHD sources available"
            if native_count == len(sources) and sources
            else "Mixed-resolution production — includes upscaled sources"
            if sources
            else "No video sources selected"
        ),
        "sources": [asdict(source) for source in sources],
        "upscaling_policy": "Lanczos scaling with aspect-preserving crop/pad; never labeled native UHD.",
    }
