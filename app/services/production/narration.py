import subprocess
from pathlib import Path

from ...config import settings
from ...models import Scene


def synthesize_narration(scene: Scene, model_path: str, output_path: Path) -> Path | None:
    text = scene.narration.strip()
    if not text:
        return None
    if not model_path:
        raise RuntimeError(
            "Piper model is not configured. Install Piper and a free local voice model, "
            "then set PIPER_MODEL_PATH or the project voice model."
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [settings.piper_path, "--model", model_path, "--output_file", str(output_path)]
    if scene.project.piper_speaker_id is not None:
        command.extend(["--speaker_id", str(scene.project.piper_speaker_id)])
    result = subprocess.run(
        command,
        input=text,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Piper narration failed: {result.stderr.strip()}")
    return output_path
