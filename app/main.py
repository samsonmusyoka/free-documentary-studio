from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .api import router
from .database import init_db
from .policy import FreeOnlyViolation, PaidServiceRequired
from .services.automation.queue import automation_queue
from .services.production.queue import render_queue


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield
    automation_queue.shutdown()
    render_queue.shutdown()


app = FastAPI(
    title="Free Documentary Studio",
    version="0.3.1",
    description="Local-first, zero-cost 4K documentary production.",
    lifespan=lifespan,
)
app.include_router(router)

BASE_DIR = Path(__file__).parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.exception_handler(PaidServiceRequired)
async def paid_service_handler(_request: Request, exc: PaidServiceRequired):
    return JSONResponse(status_code=402, content={"detail": str(exc), "free_only": True})


@app.exception_handler(FreeOnlyViolation)
async def free_only_handler(_request: Request, exc: FreeOnlyViolation):
    return JSONResponse(status_code=409, content={"detail": str(exc), "free_only": True})


@app.get("/", include_in_schema=False)
def dashboard_page(request: Request):
    return templates.TemplateResponse(request=request, name="dashboard.html", context={})


@app.get("/health")
def health():
    return {"status": "ok", "mode": "FREE_ONLY"}
