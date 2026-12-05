from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from ..ai.context import get_setting, set_setting
from ..db import get_db
from ..hiring import service
from ..hiring.boards import FETCHERS, VENDORS, parse_careers_url, valid_slug
from ..importer.parsers import norm_company
from ..models import CompanyBoard, Contact, now
from ..scoring.engine import run_scoring

router = APIRouter(prefix="/api/hiring", tags=["hiring"])


class SettingsIn(BaseModel):
    enabled: bool


class KeywordsIn(BaseModel):
    keywords: str = Field("", max_length=300)


class RefreshIn(BaseModel):
    max_companies: int = Field(100, ge=10, le=300)


class ManualIn(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    url: str | None = Field(None, max_length=400)
    vendor: str | None = None
    slug: str | None = Field(None, max_length=120)


def enabled(db: Session) -> bool:
    return get_setting(db, "hiring.enabled") == "1"


def require_enabled(db: Session) -> None:
    if not enabled(db):
        raise HTTPException(409, "Hiring signals are turned off. Turn them on first.")


@router.get("/status")
def status(db: Session = Depends(get_db)):
    st = service.STATE
    return {"enabled": enabled(db), "running": st["running"], "done": st["done"], "total": st["total"],
            "error": st["error"], "summary": st["summary"], "last_run": get_setting(db, "hiring.last_run"),
            "keywords": get_setting(db, "hiring.keywords", "") or "", "coverage": service.coverage(db)}


@router.put("/settings")
def settings(body: SettingsIn, db: Session = Depends(get_db)):
    set_setting(db, "hiring.enabled", "1" if body.enabled else "0")
    db.commit()
    return {"enabled": body.enabled}


@router.put("/keywords")
def set_keywords(body: KeywordsIn, db: Session = Depends(get_db)):
    set_setting(db, "hiring.keywords", body.keywords.strip())
    db.commit()
    service.rematch_all(db)
    run_scoring(db)
    return {"ok": True}


@router.post("/refresh")
def refresh(body: RefreshIn | None = None, db: Session = Depends(get_db)):
    require_enabled(db)
    if not service.start_refresh(body.max_companies if body else 100):
        raise HTTPException(409, "A refresh is already running")
    return {"started": True}


def contacts_by_company(db: Session) -> dict[str, list]:
    out: dict[str, list] = {}
    rows = db.execute(select(Contact.id, Contact.full_name, Contact.company, Contact.position,
                             Contact.relevance_score, Contact.category).where(Contact.company.is_not(None)))
    for cid, name, company, pos, score, cat in rows:
        n = norm_company(company)
        if n:
            out.setdefault(n, []).append((cid, name, pos, score, cat))
    return out


@router.get("")
def hiring(us_only: bool = True, include_empty: bool = False, db: Session = Depends(get_db)):
    by_company = contacts_by_company(db)
    boards = db.scalars(select(CompanyBoard).where(CompanyBoard.status.in_(("found", "confirmed")))
                        .options(selectinload(CompanyBoard.postings)))
    items = []
    for b in boards:
        ok = lambda p: p.matches_target and (p.us_ok or not us_only)  # noqa: E731
        matches = [p for p in b.postings if ok(p)]
        if not matches and not include_empty:
            continue
        people = sorted(by_company.get(b.company_norm, []), key=lambda t: t[3] if t[3] is not None else -1, reverse=True)
        items.append({
            "board_id": b.id, "company": b.company, "vendor": b.vendor, "slug": b.slug, "status": b.status,
            "verified": b.verified or b.status == "confirmed", "board_name": b.board_name,
            "match_count": len(matches), "open_total": len(b.postings),
            "matches": [{"title": p.title, "location": p.location, "url": p.url, "us_ok": p.us_ok}
                        for p in sorted(matches, key=lambda p: p.title)[:8]],
            "other_titles": [p.title for p in b.postings if not ok(p)][:6],
            "connections": len(people),
            "top": [{"id": t[0], "full_name": t[1], "position": t[2], "relevance_score": t[3], "category": t[4]}
                    for t in people[:3]],
        })
    items.sort(key=lambda i: (-((i["top"][0]["relevance_score"] or 0) if i["top"] else 0), -i["match_count"]))
    return items


def set_board_status(db: Session, board_id: int, new_status: str) -> dict:
    b = db.get(CompanyBoard, board_id)
    if b is None:
        raise HTTPException(404, "Board not found")
    b.status = new_status
    if new_status == "confirmed":
        b.verified = True
    else:
        for p in list(b.postings):
            db.delete(p)
    db.commit()
    run_scoring(db)
    return {"ok": True}


@router.post("/boards/{board_id}/confirm")
def confirm(board_id: int, db: Session = Depends(get_db)):
    return set_board_status(db, board_id, "confirmed")


@router.post("/boards/{board_id}/reject")
def reject(board_id: int, db: Session = Depends(get_db)):
    return set_board_status(db, board_id, "rejected")


@router.post("/boards/manual")
def manual(body: ManualIn, db: Session = Depends(get_db)):
    require_enabled(db)
    vendor, slug = body.vendor, (body.slug or "").strip()
    if body.url:
        parsed = parse_careers_url(body.url)
        if not parsed:
            raise HTTPException(400, "Not a supported careers page. Supported: Greenhouse, Lever, Ashby, "
                                     "SmartRecruiters, Workable, Recruitee and Workday.")
        vendor, slug = parsed
    norm = norm_company(body.company)
    if vendor not in VENDORS or not valid_slug(vendor, slug) or not norm:
        raise HTTPException(400, "Check the company name and the careers address")
    kw = service.target_keywords(db)
    with service.make_client() as client:
        res = FETCHERS[vendor](client, slug, service.search_terms(kw))
    if res is None:
        raise HTTPException(400, "No public job board answered at that address")
    db.execute(delete(CompanyBoard).where(CompanyBoard.company_norm == norm, CompanyBoard.vendor.in_((vendor, "none"))))
    board = CompanyBoard(company_norm=norm, company=body.company.strip(), vendor=vendor, slug=slug,
                         board_name=res[0], status="confirmed", verified=True, checked_at=now())
    db.add(board)
    db.flush()
    service.store_jobs(db, board, res[1], kw)
    db.commit()
    run_scoring(db)
    return {"board_id": board.id, "jobs": len(res[1])}


@router.post("/stop")
def stop():
    service.STOP.set()
    return {"stopping": True}
