from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..ai.context import get_career
from ..db import get_db
from ..importer.parsers import norm_company
from ..models import Activity, Contact, Draft
from ..scoring.rules import parse_score
from .referrals import hidden_set

router = APIRouter(prefix="/api", tags=["overview"])
SENT = ("Message sent", "Follow-up sent")
CANDIDATES = ("Not Reviewed", "Reviewed", "To Approach")
ACTIVE = ("Replied", "In Discussion", "Referral Opportunity")
CLOSED = ("Closed", "Not Relevant")
RECENT_TYPES = ("Message sent", "Follow-up sent", "Reply received", "Message drafted", "Status changed", "Referral discussed",
                "Contact closed", "Meeting", "Conversation update", "Profile researched")


def pick_queue(db: Session, n: int = 5) -> list[Contact]:
    """Best people to contact next: highest score, not yet contacted, at most two per company, hidden companies skipped."""
    hidden = hidden_set(db)
    rows = db.scalars(select(Contact).where(Contact.status.in_(CANDIDATES), Contact.relevance_score.is_not(None))
                      .order_by(Contact.relevance_score.desc(), Contact.id).limit(150))
    out: list[Contact] = []
    per: dict[str, int] = {}
    for c in rows:
        key = norm_company(c.company)
        if key in hidden or per.get(key, 0) >= 2:
            continue
        per[key] = per.get(key, 0) + 1
        out.append(c)
        if len(out) == n:
            break
    return out


def why(c: Contact) -> str:
    parts = [p for p in parse_score(c.score_reason)["parts"] if p["points"] > 0]
    parts.sort(key=lambda p: -p["points"])
    return "; ".join(p["why"] for p in parts[:2])[:160]


def due_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Contact).where(
        Contact.next_follow_up.is_not(None), Contact.next_follow_up <= date.today(), Contact.status.not_in(CLOSED))) or 0


@router.get("/overview")
def overview(days: int = Query(7, ge=1, le=90), db: Session = Depends(get_db)):
    now_ = datetime.now(timezone.utc).replace(tzinfo=None)
    cur, prev = now_ - timedelta(days=days), now_ - timedelta(days=2 * days)

    def acts(types, a, b) -> int:
        return db.scalar(select(func.count()).select_from(Activity).where(
            Activity.type.in_(types), Activity.occurred_at >= a, Activity.occurred_at < b)) or 0

    def connected(a, b) -> int:
        return db.scalar(select(func.count()).select_from(Contact).where(
            Contact.connected_on > a.date(), Contact.connected_on <= b.date())) or 0

    def rate(r: int, s: int):
        return round(100 * r / s, 1) if s else None

    def cohort(a, b) -> tuple[int, int]:
        """People messaged in [a, b) and how many of them replied. Never above 100 percent."""
        ids = set(db.scalars(select(Activity.contact_id).where(Activity.type.in_(SENT), Activity.occurred_at >= a, Activity.occurred_at < b)))
        if not ids:
            return 0, 0
        replied = set(db.scalars(select(Activity.contact_id).where(
            Activity.type == "Reply received", Activity.contact_id.in_(ids), Activity.occurred_at >= a)))
        return len(ids), len(replied)

    sent, sent_p = acts(SENT, cur, now_), acts(SENT, prev, cur)
    rep, rep_p = acts(("Reply received",), cur, now_), acts(("Reply received",), prev, cur)
    sc, rc = cohort(cur, now_)
    sc_p, rc_p = cohort(prev, cur)
    active = db.scalar(select(func.count()).select_from(Contact).where(Contact.status.in_(ACTIVE))) or 0
    metrics = [
        {"key": "sent", "label": "Messages sent", "value": sent, "prev": sent_p, "unit": ""},
        {"key": "replies", "label": "Replies", "value": rep, "prev": rep_p, "unit": ""},
        {"key": "rate", "label": "Reply rate", "value": rate(rc, sc), "prev": rate(rc_p, sc_p), "unit": "%"},
        {"key": "new", "label": "New connections", "value": connected(cur, now_), "prev": connected(prev, cur), "unit": ""},
        {"key": "due", "label": "Follow-ups due", "value": due_count(db), "prev": None, "unit": ""},
        {"key": "active", "label": "Active conversations", "value": active, "prev": None, "unit": ""},
    ]

    people = pick_queue(db, 5)
    drafts: dict[int, Draft] = {}
    if people:
        for d in db.scalars(select(Draft).where(Draft.contact_id.in_([c.id for c in people]))
                            .order_by(Draft.created_at.desc(), Draft.id.desc())):
            if "follow-up" not in d.approach.lower() and d.contact_id not in drafts:
                drafts[d.contact_id] = d
    queue = [{"id": c.id, "full_name": c.full_name, "company": c.company, "position": c.position,
              "score": c.relevance_score, "category": c.category, "why": why(c), "linkedin_url": c.linkedin_url,
              "draft": drafts[c.id].body if c.id in drafts else None,
              "draft_id": drafts[c.id].id if c.id in drafts else None} for c in people]

    replies = [{"id": c.id, "full_name": c.full_name, "company": c.company, "position": c.position}
               for c in db.scalars(select(Contact).where(Contact.status == "Replied")
                                   .order_by(Contact.updated_at.desc()).limit(6))]
    recent = [{"type": a.type, "full_name": name, "contact_id": cid, "at": a.occurred_at.isoformat()}
              for a, name, cid in db.execute(
                  select(Activity, Contact.full_name, Contact.id).join(Contact, Contact.id == Activity.contact_id)
                  .where(Activity.type.in_(RECENT_TYPES)).order_by(Activity.occurred_at.desc()).limit(8))]
    return {"first_name": get_career(db)["first_name"], "period_days": days, "metrics": metrics,
            "queue": queue, "replies": replies, "recent": recent}


@router.get("/notifications")
def notifications(db: Session = Depends(get_db)):
    today = date.today()
    items = []
    due = db.scalars(select(Contact).where(Contact.next_follow_up.is_not(None), Contact.next_follow_up <= today,
                                           Contact.status.not_in(CLOSED)).order_by(Contact.next_follow_up).limit(5))
    for c in due:
        items.append({"kind": "followup", "title": f"Follow up with {c.full_name}",
                      "subtitle": "Due today" if c.next_follow_up == today else f"Overdue since {c.next_follow_up:%b %d}",
                      "href": f"/contacts/{c.id}"})
    for c in db.scalars(select(Contact).where(Contact.status == "Replied").order_by(Contact.updated_at.desc()).limit(5)):
        items.append({"kind": "reply", "title": f"{c.full_name} replied", "subtitle": "Waiting for your answer",
                      "href": f"/contacts/{c.id}#reply"})
    replied = db.scalar(select(func.count()).select_from(Contact).where(Contact.status == "Replied")) or 0
    return {"count": due_count(db) + replied, "items": items}
