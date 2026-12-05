from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..ai.provider import AIError
from ..db import get_db
from ..followups.engine import activity_pairs, sweep_followups
from ..followups.rules import plan
from ..models import Activity, Contact
from ..outreach.followup import generate_followup
from ..scoring.rules import derived_priority
from .contact_detail import detail, load
from .research import to_http

router = APIRouter(prefix="/api", tags=["followups"])
CLOSED = ("Closed", "Not Relevant")
INTERACTION_TYPES = ("Message sent", "Follow-up sent", "Reply received", "Conversation update", "Meeting",
                     "Referral discussed")
OUTCOMES = {
    "replied": ("Reply received", "Replied"),
    "in_discussion": ("Conversation update", "In Discussion"),
    "referral": ("Referral discussed", "Referral Opportunity"),
    "followed_up": ("Follow-up sent", "Message Sent"),
    "meeting": ("Meeting", None),
    "not_interested": ("Contact closed", "Closed"),
}


class SnoozeIn(BaseModel):
    days: int = Field(ge=1, le=90)


class InteractionIn(BaseModel):
    outcome: str
    notes: str | None = Field(None, max_length=5000)
    next_follow_up: date | None = None
    clear_follow_up: bool = False


@router.get("/followups")
def followups(db: Session = Depends(get_db)):
    sweep_followups(db)
    today = date.today()
    cond = (Contact.next_follow_up.is_not(None), Contact.status.not_in(CLOSED))
    total = db.scalar(select(func.count()).select_from(Contact).where(*cond)) or 0
    contacts = list(db.scalars(select(Contact).where(*cond).order_by(Contact.next_follow_up, Contact.id).limit(400)))
    stats: dict[int, tuple] = {}
    ids = [c.id for c in contacts]
    if ids:
        rows = db.execute(
            select(Activity.contact_id, func.max(Activity.occurred_at),
                   func.sum(case((Activity.type.in_(INTERACTION_TYPES), 1), else_=0)))
            .where(Activity.contact_id.in_(ids)).group_by(Activity.contact_id))
        stats = {cid: (last, int(n or 0)) for cid, last, n in rows}

    def row(c: Contact) -> dict:
        last, n = stats.get(c.id, (None, 0))
        return {"id": c.id, "full_name": c.full_name, "company": c.company, "position": c.position,
                "status": c.status, "next_action": c.next_action, "next_follow_up": c.next_follow_up.isoformat(),
                "days_overdue": (today - c.next_follow_up).days, "last_activity": last.isoformat() if last else None,
                "interactions": n, "priority": c.priority or derived_priority(c.relevance_score)}

    buckets: dict[str, list] = {"overdue": [], "today": [], "week": [], "later": []}
    for c in contacts:
        d = c.next_follow_up
        key = "overdue" if d < today else "today" if d == today else "week" if d <= today + timedelta(days=7) else "later"
        buckets[key].append(row(c))
    buckets["later"] = buckets["later"][:50]
    return {**buckets, "total": total}


@router.post("/contacts/{contact_id}/snooze")
def snooze(contact_id: int, body: SnoozeIn, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    new = date.today() + timedelta(days=body.days)
    c.activities.append(Activity(type="Follow-up rescheduled", detail=f"{c.next_follow_up or 'none'} -> {new}"))
    c.next_follow_up = new
    db.commit()
    return detail(db, load(db, contact_id))


@router.post("/contacts/{contact_id}/interactions")
def record_interaction(contact_id: int, body: InteractionIn, db: Session = Depends(get_db)):
    if body.outcome not in OUTCOMES:
        raise HTTPException(400, "Unknown outcome")
    c = load(db, contact_id)
    kind, new_status = OUTCOMES[body.outcome]
    c.activities.append(Activity(type=kind, detail=(body.notes or "").strip() or None))
    if new_status and c.status != new_status:
        c.activities.append(Activity(type="Status changed", detail=f"Status: {c.status} -> {new_status}"))
        c.status = new_status
    db.flush()
    if body.clear_follow_up or new_status == "Closed":
        c.next_follow_up = None
    else:
        nxt = body.next_follow_up
        if nxt is None:
            due = plan(c.status, activity_pairs(db, c.id))["due_on"]
            nxt = date.fromisoformat(due) if due else c.next_follow_up
        if nxt and nxt != c.next_follow_up:
            c.activities.append(Activity(type="Follow-up scheduled", detail=nxt.isoformat()))
        c.next_follow_up = nxt
    db.commit()
    return detail(db, load(db, contact_id))


@router.get("/contacts/{contact_id}/follow-up-plan")
def follow_up_plan(contact_id: int, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    return plan(c.status, activity_pairs(db, c.id))


@router.post("/contacts/{contact_id}/follow-up-draft")
def follow_up_draft(contact_id: int, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    try:
        generate_followup(db, c)
    except AIError as e:
        raise to_http(e)
    db.commit()
    return detail(db, load(db, contact_id))
