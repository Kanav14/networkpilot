import time

import httpx
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import metrics
from ..backup import BACKUPS_DIR, list_backups
from ..config import settings
from ..db import get_db
from ..models import Contact

router = APIRouter(tags=["system"])


def app_state(db: Session) -> dict:
    from datetime import date
    contacts = db.scalar(select(func.count()).select_from(Contact)) or 0
    due = db.scalar(select(func.count()).select_from(Contact).where(
        Contact.next_follow_up.is_not(None), Contact.next_follow_up <= date.today(),
        Contact.status.not_in(("Closed", "Not Relevant")))) or 0
    backups = list_backups(BACKUPS_DIR)
    age = None
    if backups:
        from datetime import datetime, timezone
        age = max(0.0, (datetime.now(timezone.utc).replace(tzinfo=None) - datetime.fromisoformat(backups[0]["created_at"])).total_seconds())
    log = settings.data_dir / "logs" / "networkpilot.log"
    return {"contacts": contacts, "followups_due": due, "backups": len(backups), "backup_age_seconds": age,
            "log_mb": round(log.stat().st_size / 1e6, 2) if log.exists() else 0}


@router.get("/metrics")
def prometheus(db: Session = Depends(get_db)):
    s = app_state(db)
    metrics.CONTACTS.set(s["contacts"])
    metrics.FOLLOWUPS_DUE.set(s["followups_due"])
    if s["backup_age_seconds"] is not None:
        metrics.BACKUP_AGE.set(s["backup_age_seconds"])
    return Response(generate_latest(metrics.REGISTRY), media_type=CONTENT_TYPE_LATEST)


def ollama_info() -> dict:
    if settings.ai_provider == "mock":
        return {"reachable": True, "version": "mock", "loaded": []}
    base = settings.ollama_url.rstrip("/")
    try:
        version = httpx.get(base + "/api/version", timeout=2).json().get("version")
    except (httpx.HTTPError, ValueError):
        return {"reachable": False, "version": None, "loaded": []}
    try:
        models = httpx.get(base + "/api/ps", timeout=2).json().get("models", [])
    except (httpx.HTTPError, ValueError):
        models = []
    return {"reachable": True, "version": version,
            "loaded": [{"name": m.get("name"), "size_mb": round((m.get("size") or 0) / 1e6)} for m in models]}


@router.get("/api/system")
def system(db: Session = Depends(get_db)):
    current = metrics.sample_once()
    st = app_state(db)
    return {
        "ollama": ollama_info(), "model": settings.ollama_model, "resources": current,
        "series": {"requests": metrics.request_series(60), "resources": list(metrics.RES)[-120:]},
        "ai": {"summary": metrics.ai_summary(), "calls": list(metrics.AI_CALLS)[-25:][::-1]},
        "app": {**st, "db_mb": current["db_mb"]}, "slowest": metrics.slowest_routes(),
        "server_time": time.time(),
    }


@router.get("/api/system/logs")
def logs(lines: int = Query(100, ge=10, le=500)):
    path = settings.data_dir / "logs" / "networkpilot.log"
    if not path.exists():
        return {"lines": []}
    with path.open("rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 128_000))
        text = f.read().decode("utf-8", errors="replace")
    return {"lines": text.splitlines()[-lines:]}
