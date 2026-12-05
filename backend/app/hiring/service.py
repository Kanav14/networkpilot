import logging
import threading
import time
from datetime import timedelta

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..ai.context import get_career, get_setting, set_setting
from ..db import SessionLocal
from ..importer.parsers import norm_company
from ..models import CompanyBoard, Contact, JobPosting, now
from ..scoring.engine import run_scoring
from ..scoring.rules import keywords, tokens
from .boards import FETCHERS, PROBE_VENDORS, expand_keywords, is_target, slug_candidates, us_ok

log = logging.getLogger("networkpilot.hiring")
POLITE_DELAY = 0.25
RECHECK_DAYS = 14
UA = "NetworkPilot/1.0 (personal job-search tool)"
STATE: dict = {"running": False, "done": 0, "total": 0, "error": None, "summary": None}
_lock = threading.Lock()
STOP = threading.Event()
PHRASES = {"devops": "devops", "sre": "site reliability", "platform": "platform engineer", "cloud": "cloud engineer",
           "infrastructure": "infrastructure engineer", "kubernetes": "kubernetes", "mlops": "mlops"}


def make_client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(8.0, connect=4.0), headers={"User-Agent": UA}, follow_redirects=True)


def target_keywords(db: Session) -> set[str]:
    c = get_career(db)
    extra = get_setting(db, "hiring.keywords", "") or ""
    return expand_keywords(keywords(c["focus_areas"] + c["target_roles"]) | tokens(extra))


def search_terms(kw: set[str]) -> list[str]:
    return [p for k, p in PHRASES.items() if k in kw][:4] or ["engineer"]


def _s(v, n: int) -> str | None:
    return str(v)[:n] if v else None


def store_jobs(db: Session, board: CompanyBoard, jobs: list[dict], kw: set[str]) -> None:
    existing = {p.external_id: p for p in db.scalars(select(JobPosting).where(JobPosting.board_id == board.id))}
    seen: set[str] = set()
    for j in jobs:
        ext = (j.get("id") or "")[:100]
        if not ext or ext in seen:
            continue
        seen.add(ext)
        title = (j.get("title") or "")[:300]
        loc = j.get("location") if isinstance(j.get("location"), str) else None
        fields = {"title": title, "location": _s(loc, 300), "department": _s(j.get("department"), 300),
                  "url": _s(j.get("url"), 600), "matches_target": is_target(title, kw), "us_ok": us_ok(loc),
                  "last_seen": now()}
        p = existing.get(ext)
        if p:
            for k, v in fields.items():
                setattr(p, k, v)
        else:
            db.add(JobPosting(board_id=board.id, company_norm=board.company_norm, external_id=ext, **fields))
    for ext, p in existing.items():
        if ext not in seen:
            db.delete(p)
    board.checked_at = now()


def rematch_all(db: Session) -> None:
    kw = target_keywords(db)
    for p in db.scalars(select(JobPosting)):
        p.matches_target = is_target(p.title, kw)
    db.commit()


def coverage(db: Session) -> dict:
    rows = db.execute(select(CompanyBoard.status, CompanyBoard.vendor, func.count())
                      .group_by(CompanyBoard.status, CompanyBoard.vendor)).all()
    by_vendor: dict[str, int] = {}
    found = not_found = rejected = 0
    for st, vendor, n in rows:
        if st in ("found", "confirmed"):
            found += n
            by_vendor[vendor] = by_vendor.get(vendor, 0) + n
        elif st == "not_found":
            not_found += n
        else:
            rejected += n
    jobs = db.scalar(select(func.count()).select_from(JobPosting)) or 0
    matching = db.scalar(select(func.count()).select_from(JobPosting).where(JobPosting.matches_target.is_(True))) or 0
    return {"found": found, "not_found": not_found, "rejected": rejected, "by_vendor": by_vendor,
            "jobs": jobs, "matching": matching}


def pick_companies(db: Session, limit: int) -> list[tuple[str, str]]:
    stats: dict[str, dict] = {}
    rows = db.execute(select(Contact.company, func.coalesce(func.max(Contact.relevance_score), 0), func.count())
                      .where(Contact.company.is_not(None)).group_by(Contact.company))
    for company, score, n in rows:
        norm = norm_company(company)
        if not norm:
            continue
        s = stats.setdefault(norm, {"display": company, "score": 0, "n": 0, "best": 0})
        s["n"] += n
        s["score"] = max(s["score"], score or 0)
        if n > s["best"]:
            s["display"], s["best"] = company, n
    skip = {r[0] for r in db.execute(select(CompanyBoard.company_norm).where(
        CompanyBoard.status.in_(("found", "confirmed", "rejected"))))}
    cutoff = now() - timedelta(days=RECHECK_DAYS)
    recent = {r[0] for r in db.execute(select(CompanyBoard.company_norm).where(
        CompanyBoard.status == "not_found", CompanyBoard.checked_at >= cutoff))}
    ranked = sorted(stats.items(), key=lambda kv: (-kv[1]["score"], -kv[1]["n"]))
    return [(k, v["display"]) for k, v in ranked if k not in skip and k not in recent][:limit]


def probe(db: Session, client: httpx.Client, norm: str, display: str, kw: set[str]) -> bool:
    """Network first, database second: the write lock is only held for the final short write."""
    found = None
    for vendor in PROBE_VENDORS:
        for slug in slug_candidates(display):
            if STOP.is_set():
                return False
            res = FETCHERS[vendor](client, slug)
            time.sleep(POLITE_DELAY)
            if res is not None and res[1]:
                found = (vendor, slug, res[0], res[1])
                break
        if found:
            break
    if STOP.is_set() and not found:
        return False
    db.execute(delete(CompanyBoard).where(CompanyBoard.company_norm == norm, CompanyBoard.status == "not_found"))
    if found:
        vendor, slug, name, jobs = found
        board = CompanyBoard(company_norm=norm, company=display, vendor=vendor, slug=slug, board_name=name,
                             status="found", verified=bool(name) and norm_company(name) == norm, checked_at=now())
        db.add(board)
        db.flush()
        store_jobs(db, board, jobs, kw)
        return True
    db.add(CompanyBoard(company_norm=norm, company=display, vendor="none", slug=None, status="not_found",
                        verified=False, checked_at=now()))
    return False


def refresh(db: Session, max_companies: int = 100, on_progress=None) -> dict:
    kw = target_keywords(db)
    terms = search_terms(kw)
    summary = {"boards_refreshed": 0, "companies_probed": 0, "boards_found": 0}
    known = list(db.scalars(select(CompanyBoard).where(CompanyBoard.status.in_(("found", "confirmed")))))
    todo = pick_companies(db, max_companies)
    total, done = len(known) + len(todo), 0
    with make_client() as client:
        for b in known:
            if STOP.is_set():
                break
            res = FETCHERS[b.vendor](client, b.slug, terms)
            time.sleep(POLITE_DELAY)
            if res is not None:
                if res[0]:
                    b.board_name = res[0]
                store_jobs(db, b, res[1], kw)
                summary["boards_refreshed"] += 1
            done += 1
            db.commit()
            if on_progress:
                on_progress(done, total)
        for norm, display in todo:
            if STOP.is_set():
                break
            summary["boards_found"] += int(probe(db, client, norm, display, kw))
            summary["companies_probed"] += 1
            done += 1
            db.commit()
            if on_progress:
                on_progress(done, total)
    summary["stopped"] = STOP.is_set()
    return summary


def start_refresh(max_companies: int) -> bool:
    with _lock:
        if STATE["running"]:
            return False
        STOP.clear()
        STATE.update(running=True, done=0, total=0, error=None, summary=None)
    threading.Thread(target=_run, args=(max_companies,), daemon=True).start()
    return True


def _run(max_companies: int) -> None:
    db = SessionLocal()
    try:
        summary = refresh(db, max_companies, lambda d, t: STATE.update(done=d, total=t))
        run_scoring(db)
        set_setting(db, "hiring.last_run", now().replace(tzinfo=None).isoformat())
        db.commit()
        STATE["summary"] = summary
    except Exception as e:
        log.error("hiring refresh failed: %s", type(e).__name__)
        STATE["error"] = f"{type(e).__name__} (see backend log)"
    finally:
        db.close()
        STATE["running"] = False
