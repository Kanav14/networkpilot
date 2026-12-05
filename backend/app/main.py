import logging
import time
import traceback
import urllib.request
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .backup import BACKUPS_DIR, DB_PATH, RESUME_DIR, ensure_recent_backup
from . import metrics
from .config import settings
from .db import SessionLocal, get_db, init_db
from .followups.engine import sweep_followups
from .logging_setup import setup_logging
from .models import Contact, ImportBatch
from .routers import (analytics, app_settings, backups, contact_detail, contacts, dashboard, data, drafts, followups,
                      hiring, imports, overview, pipeline, profile, referrals, replies, research, scoring, system)

log = logging.getLogger("networkpilot.app")
ORIGINS = [o.strip() for o in settings.allowed_origins.split(",") if o.strip()]
DEMO_BLOCKED = ("/api/imports", "/api/backups", "/api/data", "/api/settings/resume", "/api/hiring/refresh", "/api/hiring/boards/manual")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    metrics.start_sampler()
    init_db()
    if settings.demo:
        with SessionLocal() as db:
            if not db.scalar(select(func.count()).select_from(Contact)):
                from .demo import seed_demo
                seed_demo(db)
    with SessionLocal() as db:
        db.execute(update(ImportBatch).where(ImportBatch.status == "running")
                   .values(status="failed", error_log="Interrupted by a restart"))
        db.commit()
        sweep_followups(db)
    try:
        ensure_recent_backup(DB_PATH, BACKUPS_DIR, RESUME_DIR)
    except Exception as e:
        log.warning("automatic backup skipped: %s", type(e).__name__)
    yield


app = FastAPI(title="NetworkPilot", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[h.strip() for h in settings.allowed_hosts.split(",") if h.strip()])
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def block_cross_site_writes(request: Request, call_next):
    """A webpage on another origin must not be able to change or upload data into this local app."""
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and origin not in ORIGINS:
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def demo_guard(request: Request, call_next):
    """The public demo is read-mostly: no imports, backups, uploads or bulk deletion."""
    if settings.demo and request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path.startswith(DEMO_BLOCKED):
        return JSONResponse({"detail": "This action is disabled in the public demo."}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def observe(request: Request, call_next):
    start, status = time.perf_counter(), 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", None) or "unmatched"  # template, never the raw path
        if route != "/metrics":
            metrics.record_request(request.method, route, status, time.perf_counter() - start)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.error("unhandled %s on %s %s\n%s", type(exc).__name__, request.method, request.url.path,
              "".join(traceback.format_tb(exc.__traceback__)))
    return JSONResponse({"detail": "Internal error. See the backend log."}, status_code=500)


for module in (imports, contacts, contact_detail, dashboard, research, app_settings, scoring, drafts,
               followups, pipeline, backups, data, hiring, system, referrals, overview, replies, analytics, profile):
    app.include_router(module.router)


def ollama_up() -> bool:
    if settings.ai_provider == "mock":
        return True
    try:
        urllib.request.urlopen(settings.ollama_url, timeout=1)
        return True
    except Exception:
        return False


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    count = db.scalar(select(func.count()).select_from(Contact))
    return {"status": "ok", "contacts": count, "ollama": ollama_up(), "model": settings.ollama_model, "demo": settings.demo}
