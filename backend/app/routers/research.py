from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..ai.profile_analysis import NothingToAnalyze, analyze_contact
from ..ai.provider import AIBusy, AIError, AIUnavailable
from ..db import get_db
from .contact_detail import detail, load

router = APIRouter(prefix="/api/contacts", tags=["research"])


def to_http(e: AIError) -> HTTPException:
    if isinstance(e, AIBusy):
        return HTTPException(429, str(e))
    if isinstance(e, AIUnavailable):
        return HTTPException(503, str(e))
    return HTTPException(502, str(e))


class ResearchText(BaseModel):
    text: str = Field(max_length=20000)


class AnalyzeIn(BaseModel):
    text: str | None = Field(None, max_length=20000)


@router.put("/{contact_id}/research")
def save_text(contact_id: int, body: ResearchText, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    c.research_text = body.text.strip() or None
    db.commit()
    return detail(db, load(db, contact_id))


@router.post("/{contact_id}/analyze")
def analyze(contact_id: int, body: AnalyzeIn | None = None, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    if body is not None and body.text is not None:
        c.research_text = body.text.strip() or None
    try:
        analyze_contact(db, c)
    except NothingToAnalyze as e:
        raise HTTPException(400, str(e))
    except AIError as e:
        raise to_http(e)
    db.commit()
    return detail(db, load(db, contact_id))
