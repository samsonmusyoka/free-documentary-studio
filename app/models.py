from datetime import UTC, date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")
    aspect_ratio: Mapped[str] = mapped_column(String(16), default="16:9")
    target_width: Mapped[int] = mapped_column(Integer, default=3840)
    target_height: Mapped[int] = mapped_column(Integer, default=2160)
    fps: Mapped[int] = mapped_column(Integer, default=30)
    status: Mapped[str] = mapped_column(String(32), default="draft")
    background_music_path: Mapped[str] = mapped_column(Text, default="")
    background_music_volume: Mapped[float] = mapped_column(Float, default=0.18)
    sound_effects_path: Mapped[str] = mapped_column(Text, default="")
    sound_effects_volume: Mapped[float] = mapped_column(Float, default=0.25)
    piper_model_path: Mapped[str] = mapped_column(Text, default="")
    piper_speaker_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dynamic_zoom: Mapped[bool] = mapped_column(Boolean, default=True)
    color_grade: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    scenes: Mapped[list["Scene"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Scene.position"
    )
    render_jobs: Mapped[list["RenderJob"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class Scene(Base):
    __tablename__ = "scenes"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(240), default="")
    narration: Mapped[str] = mapped_column(Text, default="")
    search_queries: Mapped[list[str]] = mapped_column(JSON, default=list)
    duration_seconds: Mapped[float] = mapped_column(Float, default=6.0)
    transition: Mapped[str] = mapped_column(String(32), default="fade")
    selected_asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )

    project: Mapped[Project] = relationship(back_populates="scenes")
    selected_asset: Mapped["MediaAsset | None"] = relationship(foreign_keys=[selected_asset_id])


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(64))
    source_website: Mapped[str] = mapped_column(String(255))
    original_media_url: Mapped[str] = mapped_column(Text)
    source_page_url: Mapped[str] = mapped_column(Text, default="")
    title: Mapped[str] = mapped_column(String(500), default="")
    creator: Mapped[str] = mapped_column(String(255), default="")
    license_name: Mapped[str] = mapped_column(String(255), default="")
    license_url: Mapped[str] = mapped_column(Text, default="")
    attribution: Mapped[str] = mapped_column(Text, default="")
    download_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    original_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    original_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    local_path: Mapped[str] = mapped_column(Text, default="")
    downloaded: Mapped[bool] = mapped_column(Boolean, default=False)
    license_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    quality_tier: Mapped[str] = mapped_column(String(32), default="unknown")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project | None] = relationship()


class RenderJob(Base):
    __tablename__ = "render_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(32), default="queued")
    output_path: Mapped[str] = mapped_column(Text, default="")
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    fps: Mapped[int] = mapped_column(Integer)
    video_codec: Mapped[str] = mapped_column(String(32), default="auto")
    audio_codec: Mapped[str] = mapped_column(String(32), default="aac")
    options: Mapped[dict] = mapped_column(JSON, default=dict)
    quality_report: Mapped[dict] = mapped_column(JSON, default=dict)
    resource_usage: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="render_jobs")


class UsageEvent(Base):
    __tablename__ = "usage_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    service: Mapped[str] = mapped_column(String(64))
    event_type: Mapped[str] = mapped_column(String(64))
    units: Mapped[float] = mapped_column(Float, default=0)
    unit: Mapped[str] = mapped_column(String(32), default="request")
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AutomationJob(Base):
    __tablename__ = "automation_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(String(300))
    target_minutes: Mapped[int] = mapped_column(Integer, default=10)
    language: Mapped[str] = mapped_column(String(32), default="English")
    privacy_status: Mapped[str] = mapped_column(String(16), default="private")
    auto_publish: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    current_step: Mapped[str] = mapped_column(String(64), default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    render_job_id: Mapped[int | None] = mapped_column(
        ForeignKey("render_jobs.id", ondelete="SET NULL"), nullable=True
    )
    plan: Mapped[dict] = mapped_column(JSON, default=dict)
    youtube_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    thumbnail_path: Mapped[str] = mapped_column(Text, default="")
    description_path: Mapped[str] = mapped_column(Text, default="")
    youtube_video_id: Mapped[str] = mapped_column(String(64), default="")
    youtube_url: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project | None] = relationship()
    render_job: Mapped[RenderJob | None] = relationship()
