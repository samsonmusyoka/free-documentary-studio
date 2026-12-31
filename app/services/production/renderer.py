import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from ...config import settings
from ...models import Project, RenderJob, Scene
from ...schemas import RenderRequest
from .hardware import detect_hardware
from .narration import synthesize_narration
from .quality import build_quality_report
from .subtitles import build_ass
from .transcription import transcribe_or_script

TRANSITIONS = {
    "fade": "fade",
    "dissolve": "fade",
    "fadeblack": "fadeblack",
    "wipe": "wipeleft",
    "slide": "slideleft",
}


@dataclass(frozen=True)
class ScenePreparation:
    scene: Scene
    asset_path: str
    narration_path: Path | None
    start: float
    cues: list[dict]


def _filter_path(path: Path) -> str:
    return path.resolve().as_posix().replace(":", "\\:").replace("'", "\\'")


def _encoder_settings(request: RenderRequest, encoder: str) -> list[str]:
    if encoder == "libx264":
        return ["-preset", request.preset, "-crf", str(request.crf)]
    if encoder == "libx265":
        return ["-preset", request.preset, "-crf", str(request.crf), "-tag:v", "hvc1"]
    if encoder == "h264_nvenc":
        return ["-preset", "p5", "-rc", "vbr", "-cq", str(request.crf), "-b:v", "0"]
    if encoder == "h264_qsv":
        return ["-preset", "medium", "-global_quality", str(request.crf)]
    if encoder == "h264_amf":
        return ["-quality", "quality", "-rc", "cqp", "-qp_i", str(request.crf)]
    raise ValueError(f"Unsupported local video encoder: {encoder}")


def select_encoder(requested: str, allow_software_fallback: bool) -> tuple[str, dict]:
    hardware = detect_hardware()
    if not hardware.ffmpeg_available or not hardware.ffprobe_available:
        raise RuntimeError("FFmpeg and ffprobe are required. Install the free FFmpeg build locally.")
    if requested == "auto":
        return hardware.recommended_codec, hardware.__dict__
    if requested not in hardware.encoders:
        if requested == "libx264" and allow_software_fallback and "libx264" in hardware.encoders:
            return requested, hardware.__dict__
        raise RuntimeError(
            f"Local encoder {requested!r} is unavailable. No paid cloud fallback will be used."
        )
    return requested, hardware.__dict__


def _scene_video_filter(
    index: int,
    project: Project,
    scene: Scene,
    label: str,
) -> str:
    width, height, fps = project.target_width, project.target_height, project.fps
    duration = max(scene.duration_seconds, 0.6)
    if project.dynamic_zoom:
        zoom_width = (width * 108 // 100) // 2 * 2
        zoom_height = (height * 108 // 100) // 2 * 2
        geometry = (
            f"scale={zoom_width}:{zoom_height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}:x='(iw-ow)/2+((iw-ow)/4)*sin(t/4)':"
            f"y='(ih-oh)/2+((ih-oh)/4)*cos(t/5)',"
        )
    else:
        geometry = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,"
        )
    grade = "eq=contrast=1.03:saturation=1.05:brightness=0.005," if project.color_grade else ""
    return (
        f"[{index}:v]{geometry}setsar=1,fps={fps},trim=duration={duration},"
        f"setpts=PTS-STARTPTS,settb=AVTB,{grade}format=yuv420p[{label}]"
    )


def _prepare_scenes(
    db,
    project: Project,
    work_dir: Path,
) -> tuple[list[ScenePreparation], list[dict]]:
    preparations = []
    scene_titles = []
    transition = 0.5
    cursor = 2.0
    model_path = project.piper_model_path or settings.piper_model_path
    for scene in sorted(project.scenes, key=lambda item: item.position):
        asset = scene.selected_asset
        if not asset or not asset.downloaded or not asset.local_path:
            raise ValueError(f"Scene {scene.position + 1} has no downloaded video asset")
        if not Path(asset.local_path).is_file():
            raise ValueError(f"Scene {scene.position + 1} references a missing local file")
        narration = synthesize_narration(
            scene, model_path, work_dir / f"scene-{scene.id}-narration.wav"
        )
        cues, _method = transcribe_or_script(narration, scene, work_dir)
        offset_cues = [
            {**cue, "start": cue["start"] + cursor, "end": cue["end"] + cursor}
            for cue in cues
        ]
        preparations.append(
            ScenePreparation(
                scene=scene,
                asset_path=asset.local_path,
                narration_path=narration,
                start=cursor,
                cues=offset_cues,
            )
        )
        if scene.title:
            scene_titles.append(
                {
                    "start": cursor + 0.15,
                    "end": min(cursor + 3.2, cursor + scene.duration_seconds),
                    "text": scene.title,
                }
            )
        cursor += max(scene.duration_seconds, 0.6) - transition
    return preparations, scene_titles


def _build_ffmpeg_command(
    project: Project,
    job: RenderJob,
    request: RenderRequest,
    encoder: str,
    preparations: list[ScenePreparation],
    all_cues: list[dict],
    scene_titles: list[dict],
    work_dir: Path,
) -> tuple[list[str], float]:
    width, height, fps = project.target_width, project.target_height, project.fps
    output_path = Path(job.output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    ass_path = build_ass(
        work_dir / "documentary.ass",
        all_cues,
        project.title,
        f"{project.title} — End",
        4 + sum(max(item.scene.duration_seconds, 0.6) for item in preparations)
        - (len(preparations) + 1) * 0.5,
        scene_titles,
        width,
        height,
    )

    command = [settings.ffmpeg_path, "-y", "-hide_banner"]
    inputs: list[int] = []
    for item in preparations:
        inputs.append(len(inputs))
        suffix = Path(item.asset_path).suffix.lower()
        if suffix in {".jpg", ".jpeg", ".png", ".webp"}:
            command.extend(["-loop", "1", "-i", item.asset_path])
        elif suffix in {".mp4", ".webm", ".ogv", ".mov", ".mkv"}:
            command.extend(["-stream_loop", "-1", "-i", item.asset_path])
        else:
            raise ValueError(f"Unsupported scene media type: {suffix or 'unknown'}")
        if item.narration_path:
            inputs.append(len(inputs))
            command.extend(["-i", str(item.narration_path)])

    intro_index = len(inputs)
    command.extend(
        ["-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:r={fps}:d=2"]
    )
    inputs.append(intro_index)
    outro_index = len(inputs)
    command.extend(
        ["-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:r={fps}:d=2"]
    )
    inputs.append(outro_index)

    music_index = None
    if project.background_music_path:
        music_path = Path(project.background_music_path)
        if not music_path.is_file():
            raise ValueError("Background music file does not exist")
        music_index = len(inputs)
        command.extend(["-stream_loop", "-1", "-i", str(music_path)])
        inputs.append(music_index)
    sfx_index = None
    if project.sound_effects_path:
        sfx_path = Path(project.sound_effects_path)
        if not sfx_path.is_file():
            raise ValueError("Sound effects file does not exist")
        sfx_index = len(inputs)
        command.extend(["-stream_loop", "-1", "-i", str(sfx_path)])
        inputs.append(sfx_index)

    silence_indices = {}
    filters = []
    segments = []
    filters.append(
        f"[{intro_index}:v]trim=duration=2,setpts=PTS-STARTPTS,settb=AVTB,format=yuv420p[v0]"
    )
    segments.append(("v0", 2.0))
    audio_labels = []
    input_cursor = 0

    for position, item in enumerate(preparations, start=1):
        scene = item.scene
        duration = max(scene.duration_seconds, 0.6)
        video_index = input_cursor
        input_cursor += 1
        narration_index = input_cursor if item.narration_path else None
        if narration_index is not None:
            input_cursor += 1
        video_label = f"v{position}"
        filters.append(_scene_video_filter(video_index, project, scene, video_label))
        segments.append((video_label, duration))

        source_has_audio = False
        try:
            from .media_probe import probe_media

            source_has_audio = bool(probe_media(item.asset_path).audio_codec)
        except Exception:  # noqa: BLE001 - audio probing is an optional enhancement
            source_has_audio = False
        audio_parts = []
        if narration_index is not None:
            filters.append(
                f"[{narration_index}:a]atrim=duration={duration},asetpts=PTS-STARTPTS,"
                f"volume=1.0[n{position}]"
            )
            audio_parts.append(f"[n{position}]")
        if source_has_audio:
            volume = 0.22 if narration_index is not None else 0.65
            filters.append(
                f"[{video_index}:a]atrim=duration={duration},asetpts=PTS-STARTPTS,"
                f"volume={volume}[s{position}]"
            )
            audio_parts.append(f"[s{position}]")
        if not audio_parts:
            silence_index = len(inputs)
            command.extend(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"])
            inputs.append(silence_index)
            silence_indices[position] = silence_index
            filters.append(
                f"[{silence_index}:a]atrim=duration={duration},asetpts=PTS-STARTPTS[z{position}]"
            )
            audio_parts.append(f"[z{position}]")
        if len(audio_parts) == 2:
            mixed_label = f"a{position}"
            filters.append(
                f"{audio_parts[0]}{audio_parts[1]}amix=inputs=2:duration=longest:normalize=0,"
                f"atrim=duration={duration}[{mixed_label}]"
            )
        else:
            mixed_label = f"a{position}"
            filters.append(f"{audio_parts[0]}anull[{mixed_label}]")
        audio_labels.append(f"[{mixed_label}]")

    filters.append(
        f"[{outro_index}:v]trim=duration=2,setpts=PTS-STARTPTS,settb=AVTB,format=yuv420p[voutro]"
    )
    segments.append(("voutro", 2.0))

    current_label = segments[0][0]
    accumulated = segments[0][1]
    for position, (next_label, duration) in enumerate(segments[1:], start=1):
        scene = preparations[position - 1].scene if position <= len(preparations) else None
        transition_name = TRANSITIONS.get(scene.transition if scene else "fade", "fade")
        transition_duration = 0.5
        offset = max(0, accumulated - transition_duration)
        xfade_label = "vjoined" if position == len(segments) - 1 else f"x{position}"
        filters.append(
            f"[{current_label}][{next_label}]xfade=transition={transition_name}:"
            f"duration={transition_duration}:offset={offset}[{xfade_label}]"
        )
        current_label = xfade_label
        accumulated += duration - transition_duration

    filters.append(
        f"[{current_label}]ass=filename='{_filter_path(ass_path)}',format=yuv420p[vfinal]"
    )
    filters.append(
        f"{''.join(audio_labels)}concat=n={len(audio_labels)}:v=0:a=1,"
        f"apad=whole_dur={accumulated},atrim=duration={accumulated}[voice]"
    )
    mix_labels = ["[voice]"]
    if music_index is not None:
        filters.append(
            f"[{music_index}:a]volume={project.background_music_volume},"
            f"atrim=duration={accumulated},asetpts=PTS-STARTPTS[music]"
        )
        mix_labels.append("[music]")
    if sfx_index is not None:
        filters.append(
            f"[{sfx_index}:a]volume={project.sound_effects_volume},"
            f"atrim=duration={accumulated},asetpts=PTS-STARTPTS[sfx]"
        )
        mix_labels.append("[sfx]")
    filters.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=longest:normalize=0,"
        f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,atrim=duration={accumulated}[afinal]"
    )

    command.extend(["-filter_complex", ";".join(filters), "-map", "[vfinal]", "-map", "[afinal]"])
    command.extend(_encoder_settings(request, encoder))
    command.extend(
        [
            "-c:a",
            request.audio_codec,
            "-b:a",
            request.audio_bitrate,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-r",
            str(fps),
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-shortest",
            str(output_path),
        ]
    )
    return command, accumulated


def render_project(db, job: RenderJob, request: RenderRequest) -> dict:
    project = db.get(Project, job.project_id)
    if not project:
        raise ValueError("Project not found")
    if not project.scenes:
        raise ValueError("Project has no scenes")
    encoder, hardware = select_encoder(request.video_codec, request.allow_software_fallback)
    job.video_codec = encoder
    job.width = project.target_width
    job.height = project.target_height
    job.fps = project.fps
    db.commit()

    work_dir = settings.renders_dir / f"job-{job.id}"
    work_dir.mkdir(parents=True, exist_ok=True)
    preparations, scene_titles = _prepare_scenes(db, project, work_dir)
    all_cues = [cue for item in preparations for cue in item.cues]
    command, duration = _build_ffmpeg_command(
        project, job, request, encoder, preparations, all_cues, scene_titles, work_dir
    )
    started = time.monotonic()
    result = subprocess.run(command, capture_output=True, text=True, timeout=86_400, check=False)
    elapsed = time.monotonic() - started
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg render failed: {result.stderr[-4000:]}")
    if not Path(job.output_path).is_file() or Path(job.output_path).stat().st_size == 0:
        raise RuntimeError("FFmpeg completed without creating an output file")
    quality = build_quality_report(project, encoder)
    quality["duration_seconds"] = round(duration, 3)
    quality["output_file"] = job.output_path
    quality["audio_normalization"] = "EBU R128 target -16 LUFS, -1.5 dBTP"
    job.quality_report = quality
    job.resource_usage = {
        "elapsed_seconds": round(elapsed, 2),
        "hardware": hardware,
        "software_rendering": encoder in {"libx264", "libx265"},
        "paid_services_used": False,
        "estimated_cost_usd": 0.0,
        "ffmpeg_command_file": str(work_dir / "ffmpeg-command.json"),
    }
    import json

    (work_dir / "ffmpeg-command.json").write_text(
        json.dumps(command, indent=2), encoding="utf-8"
    )
    return quality
