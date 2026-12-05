from sqlalchemy.orm import Session

from ..ai.context import get_career
from ..models import Activity, Contact, Draft
from ..scoring.rules import APPROACH_KEY
from .drafts import first_name, pick_proofs
from .templates import compose_followup, default_roles_phrase, proof_sentence


def generate_followup(db: Session, c: Contact, variant: int = 0) -> Draft:
    """A follow-up that adds something new: it uses a different proof point from the first message."""
    key = APPROACH_KEY.get(c.category or "", "referral")
    career = get_career(db)
    ranked = pick_proofs(career["proof_points"], f"{c.position or ''} {c.company or ''}", 3)
    ctx = {"first": first_name(c), "company": c.company or "",
           "roles": career["ask_phrase"] or default_roles_phrase(career["target_roles"]),
           "proof1": "", "proof2": proof_sentence(ranked[1]) if len(ranked) > 1 else "",
           "sample_title": "", "note_sentence": "", "experience": career["experience"]}
    draft = Draft(contact_id=c.id, approach="Follow-up", body=compose_followup(key, ctx, variant))
    db.add(draft)
    c.activities.append(Activity(type="Message drafted", detail="Follow-up"))
    return draft
