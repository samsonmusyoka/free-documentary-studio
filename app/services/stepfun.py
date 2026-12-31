import shlex
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import settings
from .automation.stepfun_studio import _edge_path, studio_profile_ready
from .usage import record_usage

STEPFUN_URL = settings.stepfun_studio_url


def stepfun_status() -> dict:
    profile_ready = studio_profile_ready()
    browser_available = bool(settings.stepfun_browser_command or _edge_path())
    return {
        "mode": "studio_browser",
        "configured": profile_ready and browser_available,
        "profile_ready": profile_ready,
        "browser_available": browser_available,
        "studio_url": settings.stepfun_studio_url,
        "access": "existing free StepFun Studio account, persistent local browser session",
        "quota_policy": "Use only visible free quota; never bypass quotas or trial restrictions.",
        "paid_fallback": False,
        "message": (
            "StepFun Studio session is ready for automatic planning."
            if profile_ready and browser_available
            else "Run: .venv\\Scripts\\python.exe -m app stepfun-login"
        ),
    }


def open_stepfun_workspace() -> dict:
    status = stepfun_status()
    if not status["browser_available"]:
        raise RuntimeError("No local browser was found. Set STEPFUN_BROWSER_COMMAND.")
    browser_command = settings.stepfun_browser_command or _edge_path()
    if not browser_command:
        raise RuntimeError("No local browser was found. Set STEPFUN_BROWSER_COMMAND.")
    if Path(browser_command).exists():
        command = [
            browser_command,
            f"--user-data-dir={settings.stepfun_profile_dir}",
            STEPFUN_URL,
        ]
    else:
        command = shlex.split(browser_command) + [STEPFUN_URL]
    subprocess.Popen(command, close_fds=True)
    return {**status, "opened": True}


def record_stepfun_quota(
    db: Session,
    used: int,
    limit: int,
    reset_at: str | None = None,
) -> dict:
    if used < 0 or limit <= 0 or used > limit:
        raise ValueError("Quota values must satisfy 0 <= used <= limit and limit > 0")
    detail = f"used={used};limit={limit};remaining={limit - used};reset_at={reset_at or 'unknown'}"
    record_usage(db, "stepfun", "quota_observation", used, "generations", detail)
    return {
        "service": "stepfun",
        "used": used,
        "limit": limit,
        "remaining": limit - used,
        "observed_at": datetime.now(UTC).isoformat(),
        "reset_at": reset_at,
        "estimated_cost_usd": 0.0,
        "note": "Manually observed from the existing free account; no quota bypass is performed.",
    }
