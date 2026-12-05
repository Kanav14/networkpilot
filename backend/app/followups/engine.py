from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Activity, Contact


def activity_pairs(db: Session, contact_id: int) -> list[tuple[str, datetime | None]]:
    return [(a.type, a.occurred_at) for a in db.scalars(select(Activity).where(Activity.contact_id == contact_id))]


def sweep_followups(db: Session) -> int:
    """Message Sent -> Follow-up Due once the scheduled date arrives. The only automatic status change."""
    rows = list(db.scalars(select(Contact).where(
        Contact.status == "Message Sent", Contact.next_follow_up.is_not(None), Contact.next_follow_up <= date.today())))
    for c in rows:
        c.activities.append(Activity(type="Follow-up due", detail=f"Scheduled for {c.next_follow_up.isoformat()}"))
        c.status = "Follow-up Due"
    db.commit()
    return len(rows)
