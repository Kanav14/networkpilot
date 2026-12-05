from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import STATUSES, Contact

router = APIRouter(prefix="/api", tags=["pipeline"])


@router.get("/pipeline")
def pipeline(limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(Contact.status, func.count()).group_by(Contact.status)).all())
    columns = []
    for s in STATUSES:
        rows = db.scalars(
            select(Contact).where(Contact.status == s)
            .order_by(Contact.relevance_score.desc().nulls_last(), Contact.connected_on.desc().nulls_last(), Contact.id)
            .limit(limit))
        columns.append({"status": s, "count": counts.get(s, 0), "items": [{
            "id": c.id, "full_name": c.full_name, "company": c.company, "position": c.position,
            "relevance_score": c.relevance_score, "category": c.category,
            "next_follow_up": c.next_follow_up.isoformat() if c.next_follow_up else None} for c in rows]})
    return columns
