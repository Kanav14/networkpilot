from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..followups.funnel import funnel
from ..models import STATUSES, Activity, Contact, Draft, Message

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])
CLOSED = ("Closed", "Not Relevant")


@router.get("")
def dashboard(db: Session = Depends(get_db)):
    today = date.today()

    def contacts(*conds) -> int:
        return db.scalar(select(func.count()).select_from(Contact).where(*conds)) or 0

    def activities(kind: str) -> int:
        return db.scalar(select(func.count()).select_from(Activity).where(Activity.type == kind)) or 0

    tiles = {
        "total_connections": contacts(),
        "high_priority": contacts(or_(Contact.priority == "High", and_(Contact.priority.is_(None), Contact.relevance_score >= 70))),
        "not_reviewed": contacts(Contact.status == "Not Reviewed"),
        "ready_to_approach": contacts(Contact.status == "To Approach"),
        "messages_drafted": contacts(or_(Contact.status == "Drafted", Contact.id.in_(select(Draft.contact_id)))),
        "messages_sent": activities("Message sent") + activities("Follow-up sent"),
        "replies_received": activities("Reply received"),
        "followups_due": contacts(Contact.next_follow_up.is_not(None), Contact.status.not_in(CLOSED),
                                  Contact.next_follow_up <= today),
        "referral_opportunities": contacts(Contact.status == "Referral Opportunity"),
        "contacts_with_messages": db.scalar(select(func.count(func.distinct(Message.contact_id)))) or 0,
    }

    def due(*conds):
        rows = db.scalars(
            select(Contact).where(Contact.next_follow_up.is_not(None), Contact.status.not_in(CLOSED), *conds)
            .order_by(Contact.next_follow_up, Contact.id).limit(10)
        )
        return [{"id": c.id, "full_name": c.full_name, "company": c.company,
                 "next_follow_up": c.next_follow_up.isoformat(), "next_action": c.next_action,
                 "status": c.status} for c in rows]

    followups = {
        "overdue": due(Contact.next_follow_up < today),
        "today": due(Contact.next_follow_up == today),
        "week": due(Contact.next_follow_up > today, Contact.next_follow_up <= today + timedelta(days=7)),
    }

    by_status = dict(db.execute(select(Contact.status, func.count()).group_by(Contact.status)).all())
    pipeline = [{"status": s, "count": by_status.get(s, 0)} for s in STATUSES]

    start = today - timedelta(days=today.weekday()) - timedelta(weeks=7)
    buckets = {start + timedelta(weeks=i): {"sent": 0, "replies": 0} for i in range(8)}
    rows = db.execute(
        select(Activity.type, Activity.occurred_at)
        .where(Activity.type.in_(("Message sent", "Follow-up sent", "Reply received")),
               Activity.occurred_at >= datetime.combine(start, time.min))
    ).all()
    for kind, at in rows:
        week = at.date() - timedelta(days=at.date().weekday())
        if week in buckets:
            buckets[week]["replies" if kind == "Reply received" else "sent"] += 1
    weekly = [{"week": k.isoformat(), **v} for k, v in buckets.items()]

    sent, replies = tiles["messages_sent"], tiles["replies_received"]
    return {"tiles": tiles, "followups": followups, "pipeline": pipeline, "outreach_weekly": weekly,
            "reply_rate": round(100 * replies / sent, 1) if sent else None,
            "funnel": funnel(db)}
