import subprocess
from pathlib import Path

from ...config import settings
from ...models import Scene
from .subtitles import parse_srt


def scripted_cues(scene: Scene, offset: float = 0) -> list[dict]:
    text = " ".join(scene.narration.split())
    if not text:
        return []
    words = text.split()
    chunks = []
    current = []
    for word in words:
        current.append(word)
        if len(current) >= 9 or word.endswith((".", "!", "?")):
            chunks.append(" ".join(current))
            current = []
    if current:
        chunks.append(" ".join(current))
    total_weight = sum(len(chunk.split()) for chunk in chunks) or 1
    cursor = offset
    cues = []
    for chunk in chunks:
        duration = scene.duration_seconds * len(chunk.split()) / total_weight
        cues.append({"start": cursor, "end": cursor + max(duration, 0.5), "text": chunk})
        cursor += duration
    return cues


def transcribe_or_script(audio_path: Path, scene: Scene, work_dir: Path) -> tuple[list[dict], str]:
    if not audio_path or not scene.narration.strip():
        return [], "none"
    if not Path(settings.whisper_path).exists() and settings.whisper_path == "whisper":
        try:
            import shutil

            if not shutil.which(settings.whisper_path):
                return scripted_cues(scene), "scripted timing (Whisper unavailable)"
        except ImportError:
            return scripted_cues(scene), "scripted timing (Whisper unavailable)"
    output_dir = work_dir / f"scene-{scene.id}-whisper"
    output_dir.mkdir(parents=True, exist_ok=True)
    command = [
        settings.whisper_path,
        str(audio_path),
        "--model",
        settings.whisper_model,
        "--output_dir",
        str(output_dir),
        "--output_format",
        "srt",
    ]
    if settings.whisper_language:
        command.extend(["--language", settings.whisper_language])
    result = subprocess.run(command, capture_output=True, text=True, timeout=900, check=False)
    if result.returncode != 0:
        return scripted_cues(scene), "scripted timing (Whisper failed)"
    srt_files = list(output_dir.glob("*.srt"))
    if not srt_files:
        return scripted_cues(scene), "scripted timing (Whisper returned no SRT)"
    return parse_srt(srt_files[0]), "Whisper transcription"
