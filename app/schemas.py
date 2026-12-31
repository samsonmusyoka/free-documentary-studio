from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str = ""
    aspect_ratio: str = "16:9"
    fps: int = Field(default=30, ge=24, le=120)
    target_width: int = Field(default=3840, exclude=True)
    target_height: int = Field(default=2160, exclude=True)

    @model_validator(mode="after")
    def set_target(self):
        targets = {"16:9": (3840, 2160), "9:16": (2160, 3840)}
        if self.aspect_ratio not in targets:
            raise ValueError("aspect_ratio must be 16:9 or 9:16")
        self.target_width, self.target_height = targets[self.aspect_ratio]
        return self


class ProjectRead(ORMModel):
    id: int
    title: str
    description: str
    aspect_ratio: str
    target_width: int
    target_height: int
    fps: int
    status: str
    background_music_path: str
    background_music_volume: float
    sound_effects_path: str
    sound_effects_volume: float
    piper_model_path: str
    piper_speaker_id: int | None
    dynamic_zoom: bool
    color_grade: bool
    created_at: datetime


class ProjectSettingsUpdate(BaseModel):
    background_music_path: str = ""
    background_music_volume: float = Field(default=0.18, ge=0, le=1)
    sound_effects_path: str = ""
    sound_effects_volume: float = Field(default=0.25, ge=0, le=1)
    piper_model_path: str = ""
    piper_speaker_id: int | None = Field(default=None, ge=0)
    dynamic_zoom: bool = True
    color_grade: bool = True


class SceneCreate(BaseModel):
    position: int = Field(ge=0)
    title: str = ""
    narration: str = ""
    search_queries: list[str] = Field(default_factory=list)
    duration_seconds: float = Field(default=6.0, gt=0, le=600)
    transition: str = "fade"


class SceneRead(ORMModel):
    id: int
    project_id: int
    position: int
    title: str
    narration: str
    search_queries: list[str]
    duration_seconds: float
    transition: str
    selected_asset_id: int | None


class SceneAssetSelection(BaseModel):
    scene_id: int
    asset_id: int


class StepFunQuotaUpdate(BaseModel):
    used: int = Field(ge=0)
    limit: int = Field(gt=0)
    reset_at: str | None = None


class AssetRead(ORMModel):
    id: int
    project_id: int | None
    provider: str
    source_website: str
    original_media_url: str
    source_page_url: str
    title: str
    creator: str
    license_name: str
    license_url: str
    attribution: str
    download_date: date | None
    original_width: int | None
    original_height: int | None
    duration_seconds: float | None
    downloaded: bool
    license_verified: bool
    quality_tier: str
    notes: str


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    providers: list[str] | None = None
    per_provider: int = Field(default=12, ge=1, le=50)
    include_vertical: bool = True


class Candidate(BaseModel):
    provider: str
    source_website: str
    original_media_url: str
    source_page_url: str = ""
    title: str = ""
    creator: str = ""
    license_name: str = ""
    license_url: str = ""
    attribution: str = ""
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    quality_tier: str = "unknown"
    license_verified: bool = False
    notes: str = ""


class SearchResponse(BaseModel):
    query: str
    candidates: list[Candidate]
    provider_status: dict[str, str]


class ResearchResponse(SearchResponse):
    scene_queries: dict[int, list[str]]


class DownloadRequest(BaseModel):
    project_id: int
    candidate: Candidate
    confirm_license: bool = False


class LocalAssetImport(BaseModel):
    local_path: str = Field(min_length=1)
    source_website: str = Field(min_length=1)
    source_page_url: str = ""
    title: str = ""
    creator: str = ""
    license_name: str = Field(min_length=1)
    license_url: str = ""
    attribution: str = ""
    confirm_license: bool = False


class RenderRequest(BaseModel):
    video_codec: str = "auto"
    audio_codec: str = "aac"
    audio_bitrate: str = "320k"
    preset: str = "medium"
    crf: int = Field(default=18, ge=0, le=35)
    allow_software_fallback: bool = True


class RenderJobRead(ORMModel):
    id: int
    project_id: int
    status: str
    output_path: str
    width: int
    height: int
    fps: int
    video_codec: str
    audio_codec: str
    options: dict
    quality_report: dict
    resource_usage: dict
    error: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class AutomationCreate(BaseModel):
    topic: str = Field(min_length=3, max_length=300)
    target_minutes: int = Field(default=10, ge=1, le=60)
    privacy_status: str = "public"
    auto_publish: bool = True
    language: str = "English"

    @model_validator(mode="after")
    def validate_privacy(self):
        if self.privacy_status not in {"public", "unlisted", "private"}:
            raise ValueError("privacy_status must be public, unlisted, or private")
        return self


class AutomationRead(ORMModel):
    id: int
    topic: str
    target_minutes: int
    language: str
    privacy_status: str
    auto_publish: bool
    status: str
    current_step: str
    progress: int
    project_id: int | None
    render_job_id: int | None
    plan: dict
    youtube_metadata: dict
    thumbnail_path: str
    description_path: str
    youtube_video_id: str
    youtube_url: str
    error: str
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None
