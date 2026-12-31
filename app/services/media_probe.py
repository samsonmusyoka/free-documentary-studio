import json
import subprocess
from dataclasses import dataclass

from ..config import settings


@dataclass(frozen=True)
class MediaProbe:
    width: int | None
    height: int | None
    duration_seconds: float | None
    video_codec: str | None
    audio_codec: str | None


def probe_media(path: str) -> MediaProbe:
    result = subprocess.run(
        [
            settings.ffprobe_path,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height",
            "-of",
            "json",
            path,
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr.strip()}")
    payload = json.loads(result.stdout or "{}")
    video = next((s for s in payload.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in payload.get("streams", []) if s.get("codec_type") == "audio"), {})
    duration = payload.get("duration")
    return MediaProbe(
        width=video.get("width"),
        height=video.get("height"),
        duration_seconds=float(duration) if duration else None,
        video_codec=video.get("codec_name"),
        audio_codec=audio.get("codec_name"),
    )
