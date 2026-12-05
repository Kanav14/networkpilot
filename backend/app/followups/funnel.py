import re
from collections import defaultdict

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Activity, Contact

STAGES = ["Drafted", "Message Sent", "Replied", "In Discussion", "Referral Opportunity"]
TYPE_STAGE = {"Message drafted": "Drafted", "Message sent": "Message Sent", "Follow-up sent": "Message Sent",
              "Reply received": "Replied", "Conversation update": "In Discussion",
              "Referral discussed": "Referral Opportunity"}
TO_STATUS = re.compile(r"^Status: .* -> (.+)$")


def funnel(db: Session) -> list[dict]:
    """Contacts that reached each stage at least once, using activity history plus current status."""
    reached: dict[int, set[str]] = defaultdict(set)
    rows = db.execute(select(Activity.contact_id, Activity.type, Activity.detail).where(
        or_(Activity.type.in_(list(TYPE_STAGE)), Activity.detail.like("Status: % -> %"))))
    for cid, kind, detail in rows:
        if kind in TYPE_STAGE:
            reached[cid].add(TYPE_STAGE[kind])
        m = TO_STATUS.match(detail or "")
        if m:
            reached[cid].add(m.group(1))
    for cid, status in db.execute(select(Contact.id, Contact.status).where(Contact.status.in_(STAGES))):
        reached[cid].add(status)
    for stages in reached.values():
        top = max((STAGES.index(s) for s in stages if s in STAGES), default=-1)
        stages.update(STAGES[:top + 1])
    out, prev = [], None
    for s in STAGES:
        n = sum(1 for st in reached.values() if s in st)
        out.append({"stage": s, "reached": n, "rate": round(100 * n / prev, 1) if prev else None})
        prev = n
    return out
