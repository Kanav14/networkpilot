import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, or_, select, tuple_
from sqlalchemy.orm import Session, aliased, selectinload

from ..db import get_db
from ..models import CATEGORIES, STATUSES, Contact, Message, Tag, contact_tags

router = APIRouter(prefix="/api/contacts", tags=["contacts"])
MAX_IDS = 10_000

LAST_MSG = (select(func.max(Message.sent_at))
            .where(Message.contact_id == Contact.id).correlate(Contact).scalar_subquery())

SORTS = {
    "name": func.lower(Contact.full_name), "company": func.lower(Contact.company),
    "position": func.lower(Contact.position), "location": func.lower(Contact.location),
    "score": Contact.relevance_score, "category": func.lower(Contact.category),
    "status": func.lower(Contact.status), "last_interaction": LAST_MSG,
    "next_follow_up": Contact.next_follow_up, "connected_on": Contact.connected_on,
}


class Filters:
    def __init__(self, q: str | None = None, company: str | None = None, position: str | None = None,
                 location: str | None = None, category: list[str] = Query(default=[]),
                 status: list[str] = Query(default=[]), min_score: int | None = Query(None, ge=0, le=100),
                 max_score: int | None = Query(None, ge=0, le=100), unscored: bool = False,
                 followup_from: date | None = None, followup_to: date | None = None,
                 overdue: bool = False, tag: str | None = None, dupes: bool = False):
        self.q, self.company, self.position, self.location = q, company, position, location
        self.category, self.status = category, status
        self.min_score, self.max_score, self.unscored = min_score, max_score, unscored
        self.followup_from, self.followup_to, self.overdue = followup_from, followup_to, overdue
        self.tag, self.dupes = tag, dupes

    def conds(self):
        c = []
        for tok in (self.q or "").split():
            c.append(or_(*(col.contains(tok, autoescape=True) for col in
                           (Contact.full_name, Contact.company, Contact.position, Contact.location, Contact.dedupe_key))))
        for val, col in ((self.company, Contact.company), (self.position, Contact.position),
                         (self.location, Contact.location)):
            if val and val.strip():
                c.append(col.contains(val.strip(), autoescape=True))
        if self.status:
            c.append(Contact.status.in_(self.status))
        if self.category:
            named = [x for x in self.category if x != "Uncategorized"]
            parts = []
            if named:
                parts.append(Contact.category.in_(named))
            if "Uncategorized" in self.category:
                parts.append(Contact.category.is_(None))
            c.append(or_(*parts))
        if self.unscored:
            c.append(Contact.relevance_score.is_(None))
        if self.min_score is not None:
            c.append(Contact.relevance_score >= self.min_score)
        if self.max_score is not None:
            c.append(Contact.relevance_score <= self.max_score)
        if self.followup_from:
            c.append(Contact.next_follow_up >= self.followup_from)
        if self.followup_to:
            c.append(Contact.next_follow_up <= self.followup_to)
        if self.overdue:
            c.append(Contact.next_follow_up < date.today())
        if self.tag and self.tag.strip():
            c.append(Contact.tags.any(Tag.name == self.tag.strip().lower()))
        if self.dupes:
            c2 = aliased(Contact)
            key2 = (func.lower(c2.full_name), func.lower(func.coalesce(c2.company, "")))
            dup = select(*key2).where(c2.full_name != "(name hidden)").group_by(*key2).having(func.count() > 1)
            c.append(tuple_(func.lower(Contact.full_name), func.lower(func.coalesce(Contact.company, ""))).in_(dup))
        return c


def out(c: Contact, last=None) -> dict:
    return {
        "id": c.id, "full_name": c.full_name, "linkedin_url": c.linkedin_url, "company": c.company,
        "position": c.position, "location": c.location,
        "connected_on": c.connected_on.isoformat() if c.connected_on else None,
        "relevance_score": c.relevance_score, "category": c.category, "status": c.status,
        "last_interaction": last.isoformat() if last else None,
        "next_follow_up": c.next_follow_up.isoformat() if c.next_follow_up else None,
        "tags": sorted(t.name for t in c.tags),
    }


@router.get("")
def list_contacts(f: Filters = Depends(), sort: str = "connected_on",
                  direction: str = Query("desc", alias="dir"), page: int = Query(1, ge=1),
                  page_size: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    if sort not in SORTS:
        raise HTTPException(400, "Unknown sort column")
    col = SORTS[sort]
    order = col.asc().nulls_last() if direction == "asc" else col.desc().nulls_last()
    conds = f.conds()
    total = db.scalar(select(func.count()).select_from(Contact).where(*conds))
    rows = db.execute(
        select(Contact, LAST_MSG.label("last_interaction")).where(*conds)
        .options(selectinload(Contact.tags)).order_by(order, Contact.id)
        .limit(page_size).offset((page - 1) * page_size)
    ).all()
    return {"items": [out(c, last) for c, last in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/facets")
def facets(db: Session = Depends(get_db)):
    st = dict(db.execute(select(Contact.status, func.count()).group_by(Contact.status)).all())
    cat = dict(db.execute(select(Contact.category, func.count()).group_by(Contact.category)).all())
    tags = db.execute(
        select(Tag.name, func.count(contact_tags.c.contact_id))
        .outerjoin(contact_tags, contact_tags.c.tag_id == Tag.id).group_by(Tag.id).order_by(Tag.name)
    ).all()
    return {
        "statuses": [{"name": s, "count": st.get(s, 0)} for s in STATUSES],
        "categories": [{"name": c, "count": cat.get(c, 0)} for c in CATEGORIES]
                      + [{"name": "Uncategorized", "count": cat.get(None, 0)}],
        "tags": [{"name": n, "count": k} for n, k in tags],
    }


@router.get("/ids")
def ids(f: Filters = Depends(), db: Session = Depends(get_db)):
    rows = list(db.scalars(select(Contact.id).where(*f.conds()).order_by(Contact.id).limit(MAX_IDS + 1)))
    return {"ids": rows[:MAX_IDS], "truncated": len(rows) > MAX_IDS}


HEADER = ["Name", "LinkedIn URL", "Email", "Company", "Position", "Location", "Connected On",
          "Relevance Score", "Category", "Status", "Last Interaction", "Next Follow-up", "Tags"]


def safe(v) -> str:
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/export.csv")
def export(f: Filters = Depends(), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Contact, LAST_MSG.label("last_interaction")).where(*f.conds())
        .options(selectinload(Contact.tags)).order_by(Contact.full_name, Contact.id).limit(50_000)
    ).all()

    def gen():
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(HEADER)
        yield buf.getvalue()
        for c, last in rows:
            buf.seek(0)
            buf.truncate()
            w.writerow([safe(c.full_name), safe(c.linkedin_url), safe(c.email), safe(c.company),
                        safe(c.position), safe(c.location), c.connected_on or "",
                        c.relevance_score if c.relevance_score is not None else "", safe(c.category),
                        safe(c.status), last.isoformat() if last else "", c.next_follow_up or "",
                        safe("; ".join(sorted(t.name for t in c.tags)))])
            yield buf.getvalue()

    return StreamingResponse(gen(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="networkpilot-contacts.csv"'})


class BulkTag(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=MAX_IDS)
    add: list[str] = Field(default_factory=list, max_length=20)
    remove: list[str] = Field(default_factory=list, max_length=20)


def clean(names: list[str]) -> list[str]:
    return sorted({n.strip().lower()[:40] for n in names if n.strip()})


@router.post("/bulk-tag")
def bulk_tag(body: BulkTag, db: Session = Depends(get_db)):
    add, remove = clean(body.add), clean(body.remove)
    if not add and not remove:
        raise HTTPException(400, "No tags given")
    wanted = sorted(set(body.ids))
    ids: list[int] = []
    for k in range(0, len(wanted), 500):
        ids += db.scalars(select(Contact.id).where(Contact.id.in_(wanted[k:k + 500])))
    if add:
        have = {t.name: t for t in db.scalars(select(Tag).where(Tag.name.in_(add)))}
        for n in add:
            if n not in have:
                have[n] = Tag(name=n)
                db.add(have[n])
        db.flush()
        rows = [{"contact_id": i, "tag_id": have[n].id} for n in add for i in ids]
        for k in range(0, len(rows), 1000):
            db.execute(insert(contact_tags).prefix_with("OR IGNORE"), rows[k:k + 1000])
    if remove:
        tag_ids = list(db.scalars(select(Tag.id).where(Tag.name.in_(remove))))
        if tag_ids:
            for k in range(0, len(ids), 500):
                db.execute(delete(contact_tags).where(contact_tags.c.contact_id.in_(ids[k:k + 500]),
                                                      contact_tags.c.tag_id.in_(tag_ids)))
        db.execute(delete(Tag).where(Tag.id.not_in(select(contact_tags.c.tag_id))))
    db.commit()
    return {"updated": len(ids)}
