import json
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..db import get_db
from ..models import STATUSES, Activity, Contact, Draft, Message, now
from ..scoring.rules import derived_priority, parse_score
from .contacts import out

router = APIRouter(prefix="/api/contacts", tags=["contact"])

PRIORITIES = {"High", "Medium", "Low"}
STATUS_ACTIVITY = {"Message Sent": "Message sent", "Replied": "Reply received",
                   "Referral Opportunity": "Referral discussed", "Closed": "Contact closed"}


class ContactPatch(BaseModel):
    status: str | None = None
    priority: str | None = None
    next_action: str | None = Field(None, max_length=500)
    next_follow_up: date | None = None
    notes: str | None = Field(None, max_length=20000)


class ActivityIn(BaseModel):
    type: str = Field(min_length=1, max_length=60)
    detail: str | None = Field(None, max_length=5000)
    occurred_at: datetime | None = None


def load(db: Session, cid: int) -> Contact:
    c = db.scalar(select(Contact).where(Contact.id == cid).options(selectinload(Contact.tags)))
    if c is None:
        raise HTTPException(404, "Contact not found")
    return c


def iso(v):
    return v.isoformat() if v else None


def parse_analysis(raw):
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


def detail(db: Session, c: Contact) -> dict:
    total = db.scalar(select(func.count()).select_from(Message).where(Message.contact_id == c.id)) or 0
    msgs = list(db.scalars(
        select(Message).where(Message.contact_id == c.id)
        .order_by(Message.sent_at.desc().nulls_last(), Message.id.desc()).limit(500)))[::-1]
    acts = db.scalars(select(Activity).where(Activity.contact_id == c.id)
                      .order_by(Activity.occurred_at.desc(), Activity.id.desc()).limit(200))
    drafts = db.scalars(select(Draft).where(Draft.contact_id == c.id).order_by(Draft.created_at.desc()))
    last = max((m.sent_at for m in msgs if m.sent_at), default=None)
    d = out(c, last)
    score = parse_score(c.score_reason)
    d.update({
        "email": c.email, "skills": c.skills, "priority": c.priority,
        "relationship_strength": c.relationship_strength, "score_reason": score["summary"], "score_parts": score["parts"], "priority_effective": c.priority or derived_priority(c.relevance_score),
        "recommended_approach": c.recommended_approach, "next_action": c.next_action,
        "notes": c.notes, "research_text": c.research_text, "analysis": parse_analysis(c.research_summary), "researched_at": iso(c.researched_at),
        "message_total": total,
        "messages": [{"id": m.id, "direction": m.direction, "sent_at": iso(m.sent_at), "content": m.content}
                     for m in msgs],
        "activities": [{"id": a.id, "type": a.type, "detail": a.detail, "occurred_at": iso(a.occurred_at),
                        "manual": a.source_key is None} for a in acts],
        "drafts": [{"id": x.id, "approach": x.approach, "body": x.body, "created_at": iso(x.created_at)}
                   for x in drafts],
    })
    return d


@router.get("/{contact_id}")
def get_contact(contact_id: int, db: Session = Depends(get_db)):
    return detail(db, load(db, contact_id))


@router.patch("/{contact_id}")
def patch_contact(contact_id: int, body: ContactPatch, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    data = body.model_dump(exclude_unset=True)
    if "status" in data:
        s = data["status"]
        if s not in STATUSES:
            raise HTTPException(400, "Unknown status")
        if s != c.status:
            c.activities.append(Activity(type=STATUS_ACTIVITY.get(s, "Status changed"),
                                         detail=f"Status: {c.status} -> {s}"))
            c.status = s
    if "priority" in data:
        p = data["priority"] or None
        if p is not None and p not in PRIORITIES:
            raise HTTPException(400, "Unknown priority")
        if p == "High" and c.priority != "High":
            c.activities.append(Activity(type="Marked high priority"))
        c.priority = p
    if "next_action" in data:
        c.next_action = (data["next_action"] or "").strip() or None
    if "next_follow_up" in data:
        d = data["next_follow_up"]
        if d and d != c.next_follow_up:
            c.activities.append(Activity(type="Follow-up scheduled", detail=d.isoformat()))
        c.next_follow_up = d
    if "notes" in data:
        c.notes = data["notes"] or None
    db.commit()
    return detail(db, load(db, contact_id))


@router.post("/{contact_id}/activities")
def add_activity(contact_id: int, body: ActivityIn, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    at = body.occurred_at
    if at and at.tzinfo:
        at = at.astimezone(timezone.utc).replace(tzinfo=None)
    c.activities.append(Activity(type=body.type.strip(), detail=(body.detail or "").strip() or None,
                                 occurred_at=at or now()))
    db.commit()
    return detail(db, load(db, contact_id))


@router.delete("/{contact_id}/activities/{activity_id}")
def delete_activity(contact_id: int, activity_id: int, db: Session = Depends(get_db)):
    a = db.get(Activity, activity_id)
    if a is None or a.contact_id != contact_id:
        raise HTTPException(404, "Activity not found")
    if a.source_key is not None:
        raise HTTPException(400, "Imported activities cannot be deleted")
    db.delete(a)
    db.commit()
    return {"deleted": activity_id}


import re  # noqa: E402
import uuid  # noqa: E402

from pydantic import field_validator  # noqa: E402

from ..importer.parsers import slug_of  # noqa: E402


class NewContact(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    company: str | None = Field(None, max_length=200)
    position: str | None = Field(None, max_length=200)
    linkedin_url: str | None = Field(None, max_length=400)
    email: str | None = Field(None, max_length=200)

    @field_validator("full_name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v


def _valid_email(value: str) -> bool:
    """Simple linear-time check: one @, no spaces, and a dot inside the domain."""
    local, at, domain = value.partition("@")
    return bool(local and at and domain and "@" not in domain and not any(ch.isspace() for ch in value) and "." in domain[1:-1])


@router.post("")
def create_contact(body: NewContact, db: Session = Depends(get_db)):
    slug = slug_of(body.linkedin_url)
    key = f"in:{slug}" if slug else f"manual:{uuid.uuid4().hex}"
    if slug and db.scalar(select(Contact.id).where(Contact.dedupe_key == key)):
        raise HTTPException(409, "This LinkedIn profile is already in your contacts")
    email = (body.email or "").strip()
    if email and not _valid_email(email):
        raise HTTPException(422, "That email address does not look valid")
    c = Contact(dedupe_key=key, full_name=body.full_name, linkedin_url=(body.linkedin_url or "").strip() or None,
                email=email or None, company=(body.company or "").strip() or None,
                position=(body.position or "").strip() or None)
    c.activities.append(Activity(type="Contact added", detail="Added manually"))
    db.add(c)
    db.commit()
    return detail(db, load(db, c.id))
