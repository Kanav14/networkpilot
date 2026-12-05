from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.context import get_setting, set_setting
from ..db import get_db
from ..importer.parsers import norm_company
from ..models import CompanySignal, Contact

router = APIRouter(prefix="/api/referrals", tags=["referrals"])
WEIGHT = {"applied": 30, "saved": 20, "followed": 10}
LEADER_CATS = {"Recruiter", "Hiring Manager", "Engineering Leader", "Cloud/DevOps Leader"}


class HideIn(BaseModel):
    company_norm: str = Field(max_length=300)
    hidden: bool = True


def hidden_set(db: Session) -> set[str]:
    return {x for x in (get_setting(db, "referrals.hidden", "") or "").split("|") if x}


@router.get("")
def referrals(kinds: str = "applied,saved", include_hidden: bool = False, db: Session = Depends(get_db)):
    wanted = {k for k in kinds.split(",") if k in WEIGHT}
    hidden = hidden_set(db)
    companies: dict[str, dict] = {}
    for s in db.scalars(select(CompanySignal)):
        info = companies.setdefault(s.company_norm, {"company": s.company, "applied": 0, "saved": 0, "followed": 0})
        info[s.kind] = s.count
    people: dict[str, list] = {}
    rows = db.execute(select(Contact.id, Contact.full_name, Contact.company, Contact.position,
                             Contact.relevance_score, Contact.category, Contact.status).where(Contact.company.is_not(None)))
    for cid, name, company, pos, score, cat, status in rows:
        key = norm_company(company)
        if key in companies:
            people.setdefault(key, []).append((score or 0, cid, name, pos, cat, status))
    items = []
    for key, info in companies.items():
        if key not in people or not any(info[w] for w in wanted):
            continue
        is_hidden = key in hidden
        if is_hidden and not include_hidden:
            continue
        ppl = sorted(people[key], reverse=True)
        best = [p[0] for p in ppl[:3]]
        actionable = sum(1 for p in ppl if p[0] >= 45 or p[4] in LEADER_CATS)
        signal = max((WEIGHT[w] for w in wanted if info[w]), default=0)
        rank = sum(best) / len(best) + signal + min(15, actionable * 3)
        items.append({"company": info["company"], "norm": key, "applied": info["applied"], "saved": info["saved"],
                      "followed": info["followed"], "connections": len(ppl), "actionable": actionable,
                      "rank": round(rank), "hidden": is_hidden,
                      "top": [{"id": p[1], "full_name": p[2], "position": p[3], "relevance_score": p[0],
                               "category": p[4], "status": p[5]} for p in ppl[:5]]})
    items.sort(key=lambda i: -i["rank"])
    return items[:100]


@router.post("/hide")
def hide(body: HideIn, db: Session = Depends(get_db)):
    if "|" in body.company_norm:
        raise HTTPException(400, "Invalid company")
    current = hidden_set(db)
    (current.add if body.hidden else current.discard)(body.company_norm)
    set_setting(db, "referrals.hidden", "|".join(sorted(current)))
    db.commit()
    return {"ok": True}
