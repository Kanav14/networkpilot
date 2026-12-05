from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..ai.profile_analysis import NothingToAnalyze
from ..ai.provider import AIError
from ..db import get_db
from ..scoring.ai_refine import refine_contact
from ..scoring.engine import run_scoring
from .contact_detail import detail, load
from .research import to_http

router = APIRouter(prefix="/api", tags=["scoring"])


@router.post("/scoring/run")
def run(db: Session = Depends(get_db)):
    return run_scoring(db)


@router.post("/contacts/{contact_id}/score-ai")
def score_ai(contact_id: int, db: Session = Depends(get_db)):
    c = load(db, contact_id)
    try:
        refine_contact(db, c)
    except NothingToAnalyze as e:
        raise HTTPException(400, str(e))
    except AIError as e:
        raise to_http(e)
    db.commit()
    return detail(db, load(db, contact_id))
