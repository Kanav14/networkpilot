from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from ..ai.context import get_career, set_setting
from ..importer.parsers import norm_company
from ..models import CompanyBoard, CompanySignal, Contact, JobPosting, Message, OwnEducation, OwnPosition
from .rules import APPROACH_TEXT, Ctx, MsgStats, derived_priority, dump_score, keywords, parse_score, score_contact

RANK = {"applied": 3, "saved": 2, "followed": 1}


def load_ctx(db: Session) -> Ctx:
    career = get_career(db)
    own = {norm_company(p.company): p.company for p in db.scalars(select(OwnPosition)) if norm_company(p.company)}
    schools = [e.school for e in db.scalars(select(OwnEducation)) if e.school]
    signals: dict[str, tuple[str, int, str]] = {}
    for s in db.scalars(select(CompanySignal)):
        cur = signals.get(s.company_norm)
        if cur is None or RANK[s.kind] > RANK[cur[0]]:
            signals[s.company_norm] = (s.kind, s.count, s.company)
    market = (career["market"] or "").strip().lower()
    cond = [JobPosting.matches_target.is_(True),
            or_(CompanyBoard.status == "confirmed", and_(CompanyBoard.status == "found", CompanyBoard.verified.is_(True)))]
    if "united states" in market or market in ("us", "usa"):
        cond.append(JobPosting.us_ok.is_(True))
    hiring: dict[str, tuple[int, str]] = {}
    for norm, title in db.execute(select(JobPosting.company_norm, JobPosting.title)
                                  .join(CompanyBoard, CompanyBoard.id == JobPosting.board_id)
                                  .where(*cond).order_by(JobPosting.id)):
        n, sample = hiring.get(norm, (0, title))
        hiring[norm] = (n + 1, sample)
    return Ctx(keywords(career["focus_areas"] + career["target_roles"]), own, signals, schools, hiring)


def _stats_query():
    return select(Message.contact_id, func.count(),
                  func.sum(case((Message.direction == "out", 1), else_=0)),
                  func.sum(case((Message.direction == "in", 1), else_=0)),
                  func.max(Message.sent_at))


def msg_stats_for(db: Session, contact_id: int) -> MsgStats | None:
    row = db.execute(_stats_query().where(Message.contact_id == contact_id).group_by(Message.contact_id)).first()
    return MsgStats(row[1], int(row[2] or 0), int(row[3] or 0), row[4]) if row else None


def run_scoring(db: Session) -> dict:
    ctx = load_ctx(db)
    stats = {r[0]: MsgStats(r[1], int(r[2] or 0), int(r[3] or 0), r[4])
             for r in db.execute(_stats_query().group_by(Message.contact_id))}
    levels, cats, n = Counter(), Counter(), 0
    for c in db.scalars(select(Contact)):
        res = score_contact(ctx, c.position, c.company, c.research_text, stats.get(c.id))
        ai = parse_score(c.score_reason)["ai"]
        total = max(0, min(100, res.score + (ai["points"] if ai else 0)))
        c.category, c.relevance_score = res.category, total
        c.score_reason = dump_score(res.summary, res.score, res.parts, ai)
        c.recommended_approach = APPROACH_TEXT[res.approach]
        c.relationship_strength = res.strength
        levels[derived_priority(total)] += 1
        cats[res.category] += 1
        n += 1
    set_setting(db, "scoring.last_run", datetime.now(timezone.utc).isoformat())
    db.commit()
    return {"scored": n, "high": levels["High"], "medium": levels["Medium"], "low": levels["Low"], "categories": dict(cats)}
