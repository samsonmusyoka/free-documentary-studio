
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import MediaAsset, RenderJob, UsageEvent


def record_usage(
    db: Session,
    service: str,
    event_type: str,
    units: float = 0,
    unit: str = "request",
    detail: str = "",
) -> UsageEvent:
    event = UsageEvent(
        service=service,
        event_type=event_type,
        units=units,
        unit=unit,
        estimated_cost_usd=0.0,
        detail=detail,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def storage_bytes() -> int:
    total = 0
    for path in settings.storage_dir.rglob("*"):
        try:
            if path.is_file():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def cost_dashboard(db: Session) -> dict:
    usage = db.execute(
        select(
            UsageEvent.service,
            func.sum(UsageEvent.units),
            func.sum(UsageEvent.estimated_cost_usd),
        ).group_by(UsageEvent.service)
    ).all()
    render_seconds = db.execute(
        select(func.sum(RenderJob.resource_usage["elapsed_seconds"].as_float()))
    ).scalar() or 0
    downloaded = db.execute(select(func.count(MediaAsset.id)).where(MediaAsset.downloaded.is_(True))).scalar() or 0
    render_count = db.execute(select(func.count(RenderJob.id))).scalar() or 0
    return {
        "policy": "FREE_ONLY",
        "estimated_monetary_cost_usd": 0.0,
        "paid_services_used": False,
        "paid_service_message": "PAID SERVICE REQUIRED — FREE ALTERNATIVE UNAVAILABLE",
        "storage": {
            "bytes": storage_bytes(),
            "megabytes": round(storage_bytes() / 1024**2, 2),
            "gigabytes": round(storage_bytes() / 1024**3, 3),
        },
        "downloaded_assets": downloaded,
        "render_jobs": render_count,
        "render_resource_seconds": round(float(render_seconds), 2),
        "usage_by_service": [
            {
                "service": service,
                "units": float(units or 0),
                "estimated_cost_usd": float(cost or 0),
            }
            for service, units, cost in usage
        ],
    }
