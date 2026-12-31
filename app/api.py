import asyncio
from collections import OrderedDict
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .models import AutomationJob, MediaAsset, Project, RenderJob, Scene
from .policy import PAID_SERVICE_MESSAGE, refuse_paid
from .schemas import (
    AssetRead,
    AutomationCreate,
    AutomationRead,
    Candidate,
    DownloadRequest,
    LocalAssetImport,
    ProjectCreate,
    ProjectRead,
    ProjectSettingsUpdate,
    RenderJobRead,
    RenderRequest,
    ResearchResponse,
    SceneAssetSelection,
    SceneCreate,
    SceneRead,
    SearchRequest,
    SearchResponse,
    StepFunQuotaUpdate,
)
from .services.automation.queue import automation_queue
from .services.credits import generate_asset_credits
from .services.discovery import discovery_engine, expand_semantic_query
from .services.downloader import download_asset
from .services.local_assets import import_local_asset
from .services.production.hardware import detect_hardware
from .services.production.queue import render_queue
from .services.stepfun import open_stepfun_workspace, record_stepfun_quota, stepfun_status
from .services.usage import cost_dashboard, record_usage
from .services.youtube import youtube_status

router = APIRouter(prefix="/api")


def _project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _asset(db: Session, asset_id: int) -> MediaAsset:
    asset = db.get(MediaAsset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    return asset


@router.get("/policy")
def policy():
    return {
        "mode": "FREE_ONLY",
        "paid_api_fallback": False,
        "paid_cloud_rendering": False,
        "paid_stock": False,
        "paid_voice": False,
        "automatic_billing": False,
        "paid_service_message": PAID_SERVICE_MESSAGE,
    }


@router.post("/paid/request", status_code=402)
def paid_request(service: str = Query(min_length=1)):
    return refuse_paid(service)


@router.post("/projects", response_model=ProjectRead, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    targets = {"16:9": (3840, 2160), "9:16": (2160, 3840)}
    width, height = targets[payload.aspect_ratio]
    project = Project(
        title=payload.title,
        description=payload.description,
        aspect_ratio=payload.aspect_ratio,
        target_width=width,
        target_height=height,
        fps=payload.fps,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("/projects", response_model=list[ProjectRead])
def list_projects(db: Session = Depends(get_db)):
    return db.scalars(select(Project).order_by(Project.created_at.desc())).all()


@router.get("/projects/{project_id}", response_model=ProjectRead)
def get_project(project_id: int, db: Session = Depends(get_db)):
    return _project(db, project_id)


@router.patch("/projects/{project_id}/settings", response_model=ProjectRead)
def update_project_settings(
    project_id: int, payload: ProjectSettingsUpdate, db: Session = Depends(get_db)
):
    project = _project(db, project_id)
    for key, value in payload.model_dump().items():
        setattr(project, key, value)
    db.commit()
    db.refresh(project)
    return project


@router.post("/projects/{project_id}/scenes", response_model=SceneRead, status_code=201)
def create_scene(project_id: int, payload: SceneCreate, db: Session = Depends(get_db)):
    _project(db, project_id)
    scene = Scene(project_id=project_id, **payload.model_dump())
    db.add(scene)
    db.commit()
    db.refresh(scene)
    return scene


@router.get("/projects/{project_id}/scenes", response_model=list[SceneRead])
def list_scenes(project_id: int, db: Session = Depends(get_db)):
    _project(db, project_id)
    return db.scalars(
        select(Scene).where(Scene.project_id == project_id).order_by(Scene.position)
    ).all()


@router.post("/projects/{project_id}/select-asset", response_model=SceneRead)
def select_asset(
    project_id: int, payload: SceneAssetSelection, db: Session = Depends(get_db)
):
    _project(db, project_id)
    scene = db.get(Scene, payload.scene_id)
    asset = _asset(db, payload.asset_id)
    if not scene or scene.project_id != project_id:
        raise HTTPException(status_code=404, detail="Scene not found in project")
    if asset.project_id != project_id or not asset.downloaded:
        raise HTTPException(status_code=400, detail="Asset must be downloaded into this project")
    scene.selected_asset_id = asset.id
    db.commit()
    db.refresh(scene)
    return scene


async def _search_and_record(db: Session, project_id: int, request: SearchRequest) -> SearchResponse:
    result = await discovery_engine.search(request)
    for provider, status in result.provider_status.items():
        record_usage(db, provider, "media_search", 1, "request", f"query={request.query};{status}")
    return result


@router.post("/projects/{project_id}/search", response_model=SearchResponse)
async def search_project_media(
    project_id: int, request: SearchRequest, db: Session = Depends(get_db)
):
    _project(db, project_id)
    expanded = expand_semantic_query(request.query)
    results = await asyncio.gather(
        *(_search_and_record(db, project_id, request.model_copy(update={"query": q})) for q in expanded)
    )
    unique: OrderedDict[str, Candidate] = OrderedDict()
    status: dict[str, str] = {}
    for result in results:
        status.update(result.provider_status)
        for candidate in result.candidates:
            unique.setdefault(candidate.original_media_url, candidate)
    return SearchResponse(query=request.query, candidates=list(unique.values()), provider_status=status)


@router.post("/projects/{project_id}/research", response_model=ResearchResponse)
async def research_project(
    project_id: int,
    per_provider: int = Query(default=8, ge=1, le=30),
    db: Session = Depends(get_db),
):
    project = _project(db, project_id)
    scene_queries: dict[int, list[str]] = {}
    requests = []
    for scene in sorted(project.scenes, key=lambda item: item.position):
        queries = list(dict.fromkeys([*scene.search_queries, scene.title, scene.narration[:180]]))
        queries = [query.strip() for query in queries if len(query.strip()) >= 3]
        scene_queries[scene.id] = queries
        for query in queries:
            requests.append(
                _search_and_record(
                    db,
                    project_id,
                    SearchRequest(query=query, per_provider=per_provider),
                )
            )
    results = await asyncio.gather(*requests) if requests else []
    unique: OrderedDict[str, Candidate] = OrderedDict()
    status: dict[str, str] = {}
    for result in results:
        status.update(result.provider_status)
        for candidate in result.candidates:
            unique.setdefault(candidate.original_media_url, candidate)
    candidates = list(unique.values())
    candidates.sort(
        key=lambda c: (
            {"native_4k_or_higher": 0, "full_hd": 1, "below_full_hd": 2, "unknown": 3}.get(
                c.quality_tier, 9
            ),
            -((c.width or 0) * (c.height or 0)),
        )
    )
    return ResearchResponse(
        query="project scene research",
        candidates=candidates,
        provider_status=status,
        scene_queries=scene_queries,
    )


@router.post("/projects/{project_id}/assets/download", response_model=AssetRead, status_code=201)
async def download_project_asset(
    project_id: int, request: DownloadRequest, db: Session = Depends(get_db)
):
    if request.project_id != project_id:
        raise HTTPException(status_code=400, detail="Project ID mismatch")
    try:
        asset = await download_asset(db, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_usage(db, asset.provider, "asset_download", 1, "asset", f"asset_id={asset.id}")
    return asset


@router.get("/projects/{project_id}/assets", response_model=list[AssetRead])
def list_project_assets(project_id: int, db: Session = Depends(get_db)):
    _project(db, project_id)
    return db.scalars(
        select(MediaAsset).where(MediaAsset.project_id == project_id).order_by(MediaAsset.id.desc())
    ).all()


@router.post("/projects/{project_id}/assets/import-local", response_model=AssetRead, status_code=201)
def import_asset_locally(
    project_id: int, request: LocalAssetImport, db: Session = Depends(get_db)
):
    try:
        asset = import_local_asset(db, project_id, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_usage(db, "local", "asset_import", 1, "asset", f"asset_id={asset.id}")
    return asset


@router.post("/projects/{project_id}/render", response_model=RenderJobRead, status_code=202)
def queue_render(project_id: int, request: RenderRequest, db: Session = Depends(get_db)):
    _project(db, project_id)
    try:
        job = render_queue.enqueue(db, project_id, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_usage(db, "ffmpeg", "render_queued", 1, "job", f"job_id={job.id};local_only=true")
    return job


@router.get("/projects/{project_id}/renders", response_model=list[RenderJobRead])
def list_renders(project_id: int, db: Session = Depends(get_db)):
    _project(db, project_id)
    return db.scalars(
        select(RenderJob).where(RenderJob.project_id == project_id).order_by(RenderJob.id.desc())
    ).all()


@router.get("/renders/{job_id}", response_model=RenderJobRead)
def get_render(job_id: int, db: Session = Depends(get_db)):
    job = db.get(RenderJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Render job not found")
    return job


@router.get("/renders/{job_id}/file")
def get_render_file(job_id: int, db: Session = Depends(get_db)):
    job = db.get(RenderJob, job_id)
    if not job or job.status != "completed" or not job.output_path:
        raise HTTPException(status_code=404, detail="Completed render file not found")
    return FileResponse(job.output_path, media_type="video/mp4", filename=f"render-{job.id}.mp4")


@router.get("/projects/{project_id}/credits")
def project_credits(project_id: int, db: Session = Depends(get_db)):
    try:
        return generate_asset_credits(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    projects = db.scalars(select(Project).order_by(Project.created_at.desc()).limit(20)).all()
    jobs = db.scalars(select(RenderJob).order_by(RenderJob.id.desc()).limit(20)).all()
    automation_jobs = db.scalars(
        select(AutomationJob).order_by(AutomationJob.id.desc()).limit(20)
    ).all()
    return {
        **cost_dashboard(db),
        "hardware": detect_hardware().__dict__,
        "stepfun": stepfun_status(),
        "youtube": youtube_status(db),
        "projects": [ProjectRead.model_validate(project).model_dump(mode="json") for project in projects],
        "render_jobs": [RenderJobRead.model_validate(job).model_dump(mode="json") for job in jobs],
        "automation_jobs": [
            AutomationRead.model_validate(job).model_dump(mode="json") for job in automation_jobs
        ],
        "server_time": datetime.now(UTC).isoformat(),
    }


@router.get("/stepfun/status")
def get_stepfun_status():
    return stepfun_status()


@router.post("/stepfun/open")
def open_stepfun():
    try:
        return open_stepfun_workspace()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/stepfun/quota")
def update_stepfun_quota(payload: StepFunQuotaUpdate, db: Session = Depends(get_db)):
    try:
        return record_stepfun_quota(db, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/automation", response_model=AutomationRead, status_code=202)
def create_automation_job(payload: AutomationCreate, db: Session = Depends(get_db)):
    job = automation_queue.enqueue(db, payload)
    record_usage(db, "automation", "topic_submitted", 1, "job", f"job_id={job.id};topic={job.topic}")
    return job


@router.get("/automation", response_model=list[AutomationRead])
def list_automation_jobs(db: Session = Depends(get_db)):
    return db.scalars(select(AutomationJob).order_by(AutomationJob.id.desc()).limit(100)).all()


@router.get("/automation/{job_id}", response_model=AutomationRead)
def get_automation_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(AutomationJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Automation job not found")
    return job


@router.get("/youtube/status")
def get_youtube_status(db: Session = Depends(get_db)):
    return youtube_status(db)
