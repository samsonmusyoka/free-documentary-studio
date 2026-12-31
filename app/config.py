from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./data/studio.db"
    storage_dir: Path = Path("./data")
    user_agent: str = "FreeDocumentaryStudio/0.1 (local documentary production)"

    pixabay_api_key: str = ""
    pexels_api_key: str = ""

    stepfun_mode: str = "disabled"
    stepfun_browser_command: str = ""
    stepfun_studio_url: str = "https://studio.stepfun.ai/"
    stepfun_profile_dir: Path = Path("./data/stepfun-profile")
    stepfun_headless: bool = True

    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    piper_path: str = "piper"
    whisper_path: str = "whisper"
    piper_model_path: str = ""
    whisper_model: str = "base"
    whisper_language: str = ""
    automation_default_minutes: int = 10
    youtube_client_secrets_file: str = ""
    youtube_token_file: Path = Path("./data/youtube-token.json")
    youtube_default_privacy: str = "private"
    youtube_category_id: str = "27"
    youtube_daily_quota_units: int = 10000

    @property
    def media_dir(self) -> Path:
        return self.storage_dir / "media"

    @property
    def renders_dir(self) -> Path:
        return self.storage_dir / "renders"

    @property
    def reports_dir(self) -> Path:
        return self.storage_dir / "reports"


settings = Settings()

for directory in (settings.media_dir, settings.renders_dir, settings.reports_dir):
    directory.mkdir(parents=True, exist_ok=True)
