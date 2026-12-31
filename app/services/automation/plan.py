import json
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError


class GeneratedScene(BaseModel):
    title: str = Field(default="")
    narration: str = Field(min_length=20)
    search_queries: list[str] = Field(default_factory=list, min_length=1)
    duration_seconds: float = Field(default=20, gt=0, le=180)
    transition: str = "fade"


class DocumentaryPlan(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(default="")
    tags: list[str] = Field(default_factory=list)
    thumbnail_prompt: str = Field(default="")
    scenes: list[GeneratedScene] = Field(min_length=8, max_length=60)


def extract_plan_json(text: str) -> dict[str, Any]:
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            value, _end = decoder.raw_decode(text[match.start() :])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and "scenes" in value:
            return value
    raise ValueError("StepFun Studio did not return a valid documentary JSON plan")


def parse_documentary_plan(text: str) -> DocumentaryPlan:
    try:
        return DocumentaryPlan.model_validate(extract_plan_json(text))
    except ValidationError as exc:
        raise ValueError(f"StepFun Studio returned an invalid plan: {exc}") from exc


def normalize_plan_for_duration(plan: DocumentaryPlan, target_seconds: float) -> DocumentaryPlan:
    """Scale scene durations so the rendered timeline matches the target.

    The renderer adds a 2-second intro and outro and overlaps every adjacent
    scene by 0.5 seconds, so the scene sum must compensate for those overlaps.
    """
    scene_count = len(plan.scenes)
    desired_scene_sum = target_seconds - 4 + (scene_count + 1) * 0.5
    if desired_scene_sum < scene_count * 3:
        raise ValueError("Target duration is too short for the generated scene count")
    current_sum = sum(scene.duration_seconds for scene in plan.scenes)
    scale = desired_scene_sum / current_sum
    normalized = []
    for scene in plan.scenes:
        duration = max(3.0, scene.duration_seconds * scale)
        transition = scene.transition if scene.transition in {
            "fade",
            "dissolve",
            "fadeblack",
            "wipe",
            "slide",
        } else "fade"
        normalized.append(
            scene.model_copy(
                update={
                    "duration_seconds": round(duration, 3),
                    "transition": transition,
                    "search_queries": list(
                        dict.fromkeys(query.strip() for query in scene.search_queries if query.strip())
                    ) or [scene.title or "documentary archival footage"],
                }
            )
        )
    # Correct rounding drift on the final scene.
    drift = desired_scene_sum - sum(scene.duration_seconds for scene in normalized)
    normalized[-1] = normalized[-1].model_copy(
        update={"duration_seconds": round(normalized[-1].duration_seconds + drift, 3)}
    )
    return plan.model_copy(update={"scenes": normalized})


def build_stepfun_prompt(topic: str, target_minutes: int, language: str) -> str:
    return f"""Create an original, factual, cinematic {target_minutes}-minute documentary plan about: {topic}

Language: {language}

Requirements:
- Write original narration; do not copy existing scripts or lyrics.
- Use a neutral documentary tone and clearly separate verified facts from interpretation.
- Create 20-30 scenes with a combined narration length appropriate for {target_minutes} minutes.
- Each scene must include 1-3 specific free-stock footage search queries.
- Prefer subjects that can be illustrated with Pixabay, Pexels, Wikimedia Commons, Internet Archive, Mixkit, Videvo, or Openverse media.
- Include a compelling YouTube title (maximum 100 characters), a 3-5 paragraph description, relevant tags, and a thumbnail concept.
- Include chapter titles.
- Do not use paid services, paid stock, or copyrighted music.
- Return ONLY one valid JSON object. No markdown fence and no explanation.

JSON schema:
{{
  "title": "YouTube title",
  "description": "YouTube description without chapter timestamps",
  "tags": ["tag one", "tag two"],
  "thumbnail_prompt": "visual thumbnail concept",
  "scenes": [
    {{
      "title": "Scene or chapter title",
      "narration": "Original narration for this scene",
      "search_queries": ["specific footage search query"],
      "duration_seconds": 20,
      "transition": "fade"
    }}
  ]
}}

The sum of scene duration_seconds should be about {target_minutes * 60} seconds. Transitions are fade, dissolve, fadeblack, wipe, or slide.
"""
