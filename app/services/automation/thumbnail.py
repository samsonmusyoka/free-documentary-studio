import subprocess
from pathlib import Path

from ...config import settings


def _filter_path(path: Path) -> str:
    return path.resolve().as_posix().replace(":", "\\:").replace("'", "\\'")


def _font_option() -> str:
    candidates = [
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    font = next((path for path in candidates if path.is_file()), None)
    return f":fontfile='{_filter_path(font)}'" if font else ""


def generate_thumbnail(video_path: str, title: str, output_path: Path) -> Path:
    if not Path(video_path).is_file():
        raise ValueError("Rendered video does not exist")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    text_path = output_path.with_suffix(".txt")
    wrapped = title.strip()
    if len(wrapped) > 46:
        split_at = wrapped.rfind(" ", 0, 46)
        split_at = split_at if split_at > 0 else 46
        wrapped = wrapped[:split_at] + "\n" + wrapped[split_at:].strip()
    text_path.write_text(wrapped, encoding="utf-8")
    graph = (
        "scale=1280:720:force_original_aspect_ratio=increase,"
        "crop=1280:720,"
        "drawbox=x=0:y=430:w=1280:h=290:color=black@0.72:t=fill,"
        f"drawtext=textfile='{_filter_path(text_path)}'{_font_option()}:"
        "fontcolor=white:fontsize=58:line_spacing=8:borderw=2:bordercolor=black:"
        "x=(w-text_w)/2:y=h-text_h-70"
    )
    result = subprocess.run(
        [
            settings.ffmpeg_path,
            "-y",
            "-ss",
            "5",
            "-i",
            video_path,
            "-frames:v",
            "1",
            "-vf",
            graph,
            "-q:v",
            "2",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Thumbnail generation failed: {result.stderr[-2000:]}")
    return output_path
