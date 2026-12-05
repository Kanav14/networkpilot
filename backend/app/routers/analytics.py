import math
import statistics
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..importer.parsers import norm_company
from ..models import CompanyBoard, CompanySignal, Contact, JobPosting, Message

router = APIRouter(prefix="/api", tags=["analytics"])
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
BLOCKS = [("Night", 0, 6), ("Morning", 6, 11), ("Midday", 11, 15), ("Afternoon", 15, 19), ("Evening", 19, 24)]
LEADERS = {"Recruiter", "Hiring Manager", "Engineering Leader", "Cloud/DevOps Leader"}


def local(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc).astimezone()


def block_of(hour: int) -> int:
    return next(i for i, (_, a, b) in enumerate(BLOCKS) if a <= hour < b)


@router.get("/analytics")
def analytics(db: Session = Depends(get_db)):
    month = func.strftime("%Y-%m", Contact.connected_on).label("m")
    growth = [{"month": m, "count": n} for m, n in db.execute(
        select(month, func.count()).where(Contact.connected_on.is_not(None)).group_by(month).order_by(month))]

    by_company: dict[str, dict] = {}
    for company, n in db.execute(select(Contact.company, func.count()).where(Contact.company.is_not(None)).group_by(Contact.company)):
        key = norm_company(company)
        if key:
            e = by_company.setdefault(key, {"name": company, "count": 0, "best": 0})
            e["count"] += n
            if n > e["best"]:
                e["name"], e["best"] = company, n
    companies = sorted(({"name": e["name"], "count": e["count"]} for e in by_company.values()), key=lambda x: -x["count"])[:15]

    cats = {(c or "Unscored"): n for c, n in db.execute(select(Contact.category, func.count()).group_by(Contact.category))}
    categories = sorted(({"name": k, "count": v} for k, v in cats.items()), key=lambda x: -x["count"])
    buckets = [0] * 11
    unscored = 0
    for (s,) in db.execute(select(Contact.relevance_score)):
        if s is None:
            unscored += 1
        else:
            buckets[min(10, s // 10)] += 1
    scores = [{"bucket": f"{i * 10}", "count": buckets[i]} for i in range(10)] + [{"bucket": "100", "count": buckets[10]}]

    mmonth = func.strftime("%Y-%m", Message.sent_at).label("m")
    monthly: dict[str, dict] = {}
    for m, direction, n in db.execute(select(mmonth, Message.direction, func.count()).where(Message.sent_at.is_not(None)).group_by(mmonth, Message.direction)):
        monthly.setdefault(m, {"month": m, "sent": 0, "received": 0})["sent" if direction == "out" else "received"] += n
    monthly_list = sorted(monthly.values(), key=lambda x: x["month"])[-36:]

    convs: dict[str, set] = {}
    for cid, direction, at in db.execute(select(Message.conversation_id, Message.direction, Message.sent_at).where(Message.sent_at.is_not(None))):
        convs.setdefault(cid or "", set()).add((at, direction))
    grid = [[{"sent": 0, "replied": 0} for _ in BLOCKS] for _ in DAYS]
    first_messages = replied = 0
    reply_hours: list[float] = []
    for events in convs.values():
        ordered = sorted(events)
        t0, d0 = ordered[0]
        if d0 != "out":
            continue
        first_messages += 1
        lt = local(t0)
        cell = grid[lt.weekday()][block_of(lt.hour)]
        cell["sent"] += 1
        reply = next((t for t, d in ordered[1:] if d == "in" and t - t0 <= timedelta(days=14)), None)
        if reply:
            replied += 1
            cell["replied"] += 1
            reply_hours.append((reply - t0).total_seconds() / 3600)
    grid_out = [{"day": DAYS[i], "blocks": [{"label": BLOCKS[j][0], "sent": c["sent"], "replied": c["replied"],
                                              "rate": round(100 * c["replied"] / c["sent"], 1) if c["sent"] else None}
                                             for j, c in enumerate(row)]} for i, row in enumerate(grid)]

    applied = {r[0] for r in db.execute(select(CompanySignal.company_norm).where(CompanySignal.kind == "applied"))}
    people: dict[str, list[int]] = {}
    for company, score, cat in db.execute(select(Contact.company, Contact.relevance_score, Contact.category).where(Contact.company.is_not(None))):
        key = norm_company(company)
        if key in applied:
            people.setdefault(key, []).append(score or 0 if cat not in LEADERS else max(score or 0, 45))
    coverage = {"applied_companies": len(applied), "with_contacts": len(people),
                "with_strong_contacts": sum(1 for v in people.values() if max(v) >= 45)}

    hiring = [{"name": name, "count": n} for name, n in db.execute(
        select(CompanyBoard.company, func.count()).join(JobPosting, JobPosting.board_id == CompanyBoard.id)
        .where(JobPosting.matches_target.is_(True), JobPosting.us_ok.is_(True), CompanyBoard.status.in_(("found", "confirmed")))
        .group_by(CompanyBoard.company).order_by(func.count().desc()).limit(10))]

    def wilson(k: int, n: int, z: float = 1.96):
        if n == 0:
            return None, None
        p = k / n
        d = 1 + z * z / n
        c = p + z * z / (2 * n)
        m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
        return round(100 * (c - m) / d, 1), round(100 * (c + m) / d, 1)

    def marginal(label: str, sent: int, rep: int) -> dict:
        low, high = wilson(rep, sent)
        return {"label": label, "sent": sent, "replied": rep, "rate": round(100 * rep / sent, 1) if sent else None, "low": low, "high": high}

    marginals = {
        "weekday": [marginal(DAYS[i], sum(c["sent"] for c in grid[i]), sum(c["replied"] for c in grid[i])) for i in range(7)],
        "block": [marginal(BLOCKS[j][0], sum(grid[i][j]["sent"] for i in range(7)), sum(grid[i][j]["replied"] for i in range(7)))
                  for j in range(len(BLOCKS))],
        "overall": round(100 * replied / first_messages, 1) if first_messages else None,
    }
    highlights = []
    overall = marginals["overall"]
    for kind, noun in (("weekday", "day"), ("block", "time of day")):
        rows = [r for r in marginals[kind] if r["sent"] >= 20 and r["low"] is not None]
        top = max(rows, key=lambda r: r["rate"], default=None)
        if top and overall is not None and top["low"] > overall:
            highlights.append(f"{top['label']} is your best {noun}: {top['rate']}% of conversations you started then got a reply, versus "
                              f"{overall}% overall ({top['sent']} sent, 95% range {top['low']} to {top['high']}%).")
    if first_messages and not highlights:
        highlights.append(f"No day or time of day clearly stands out yet. With {first_messages} conversations you started, the differences are within normal noise.")
    if first_messages:
        highlights.append(f"Across your LinkedIn history, {round(100 * replied / first_messages)}% of the conversations you started got a reply within two weeks.")
    if companies:
        highlights.append(f"Your biggest company cluster is {companies[0]['name']} with {companies[0]['count']} connections.")
    if coverage["applied_companies"]:
        highlights.append(f"{coverage['with_strong_contacts']} of the {coverage['applied_companies']} companies you applied to have a contact worth messaging.")

    return {
        "network": {"total": sum(c["count"] for c in categories), "growth": growth, "companies": companies,
                    "categories": categories, "scores": scores, "unscored": unscored},
        "conversations": {"monthly": monthly_list, "grid": grid_out, "marginals": marginals,
                          "outreach": {"first_messages": first_messages, "replied": replied,
                                       "reply_rate": round(100 * replied / first_messages, 1) if first_messages else None,
                                       "median_reply_hours": round(statistics.median(reply_hours), 1) if reply_hours else None}},
        "opportunities": {"hiring": hiring, "coverage": coverage}, "highlights": highlights,
    }
