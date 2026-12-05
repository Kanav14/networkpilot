from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..ai.provider import AIError
from ..db import get_db
from ..followups.engine import activity_pairs
from ..followups.rules import plan
from ..models import Activity, Draft
from ..outreach.drafts import generate, polish
from .contact_detail import detail, load
from .research import to_http

router = APIRouter(prefix="/api/contacts", tags=["drafts"])
EARLY = {"Not Reviewed", "Reviewed", "To Approach", "Drafted", "Follow-up Due"}


class GenerateIn(BaseModel):
    approach: str | None = None
    note: str | None = Field(None, max_length=300)
    variant: int = Field(0, ge=0, le=50)


class DraftEdit(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


def get_draft(db: Session, contact_id: int, draft_id: int) -> Draft:
    d = db.get(Draft, draft_id)
    if d is None or d.contact_id != contact_id:
        raise HTTPException(404, "Draft not found")
    return d


@router.post("/{contact_id}/drafts/generate")
def generate_drafts(contact_id: int, body: GenerateIn | None = None, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    try:
        generate(db, c, body.approach if body else None, body.note if body else None, body.variant if body else 0)
    except AIError as e:
        raise to_http(e)
    db.commit()
    return detail(db, load(db, contact_id))


@router.put("/{contact_id}/drafts/{draft_id}")
def edit_draft(contact_id: int, draft_id: int, body: DraftEdit, db: Session = Depends(get_db)):
    get_draft(db, contact_id, draft_id).body = body.body.strip()
    db.commit()
    return detail(db, load(db, contact_id))


@router.delete("/{contact_id}/drafts/{draft_id}")
def delete_draft(contact_id: int, draft_id: int, db: Session = Depends(get_db)):
    db.delete(get_draft(db, contact_id, draft_id))
    db.commit()
    return detail(db, load(db, contact_id))


@router.post("/{contact_id}/drafts/{draft_id}/mark-sent")
def mark_sent(contact_id: int, draft_id: int, db: Session = Depends(get_db)):
    """Logs that YOU sent this message yourself. NetworkPilot never sends anything."""
    c = load(db, contact_id)
    d = get_draft(db, contact_id, draft_id)
    kind = "Follow-up sent" if "follow-up" in d.approach.lower() else "Message sent"
    c.activities.append(Activity(type=kind, detail=d.body[:200]))
    if c.status in EARLY:
        c.status = "Message Sent"
    db.flush()
    nxt = plan(c.status, activity_pairs(db, c.id))["due_on"]
    if nxt:
        c.next_follow_up = date.fromisoformat(nxt)
        c.activities.append(Activity(type="Follow-up scheduled", detail=nxt))
    db.commit()
    return detail(db, load(db, contact_id))


class ManualDraft(BaseModel):
    approach: str = Field(min_length=1, max_length=60)
    body: str = Field(min_length=1, max_length=2000)


@router.post("/{contact_id}/drafts")
def add_draft(contact_id: int, body: ManualDraft, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    db.add(Draft(contact_id=c.id, approach=body.approach.strip(), body=body.body.strip()))
    c.activities.append(Activity(type="Message drafted", detail=f"{body.approach.strip()} · written by you"))
    db.commit()
    return detail(db, load(db, contact_id))


@router.post("/{contact_id}/drafts/{draft_id}/polish")
def polish_draft(contact_id: int, draft_id: int, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    d = get_draft(db, contact_id, draft_id)
    try:
        polish(db, c, d)
    except AIError as e:
        raise to_http(e)
    db.commit()
    return detail(db, load(db, contact_id))
