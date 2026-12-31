import shlex
import subprocess
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ..config import settings
from .usage import record_usage

STEPFUN_URL = "https://chat.stepfun.com/"


def stepfun_status() -> dict:
    configured = settings.stepfun_mode == "browser" and bool(settings.stepfun_browser_command)
    return {
        "mode": settings.stepfun_mode,
        "configured": configured,
        "access": "existing free account, browser-assisted",
        "quota_policy": "Use only visible free quota; never bypass quotas or trial restrictions.",
        "paid_fallback": False,
        "message": (
            "Ready to open the local browser workflow."
            if configured
            else "StepFun browser-assisted workflow is not configured."
        ),
    }


def open_stepfun_workspace() -> dict:
    status = stepfun_status()
    if not status["configured"]:
        raise RuntimeError(status["message"])
    command = shlex.split(settings.stepfun_browser_command) + [STEPFUN_URL]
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
