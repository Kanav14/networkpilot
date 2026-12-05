import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import Contact
from app.outreach.drafts import AI_TELLS, BANNED, pick_hook, pick_proofs
from app.outreach.templates import compose, default_roles_phrase, proof_sentence
from app.scoring.rules import Ctx


@pytest.fixture
def person():
    with SessionLocal() as db:
        c = Contact(dedupe_key="t10:1", full_name="Tess Tester", company="T10 Co", position="Engineering Manager")
        db.add(c)
        db.commit()
        cid = c.id
    yield cid
    with SessionLocal() as db:
        for c in db.scalars(select(Contact).where(Contact.dedupe_key.like("t10:%"))):
            db.delete(c)
        db.commit()


def tctx(**over):
    base = {"first": "Tess", "company": "Acme", "roles": "DevOps and platform", "proof1": proof_sentence("Cut EKS cluster cost by a third."),
            "proof2": proof_sentence("Built a Terraform module library."), "sample_title": "Senior Platform Engineer",
            "note_sentence": "I enjoyed your Argo CD talk.", "experience": "7+ years"}
    base.update(over)
    return base


def test_pick_proofs_and_hooks():
    assert pick_proofs(["Built Terraform modules", "Cut EKS costs"], "Kubernetes EKS platform", 1) == ["Cut EKS costs"]
    c = Contact(full_name="A B", company="Acme", position="Director")
    ctx = Ctx(keywords=set(), own_companies={"acme": "Acme"}, signals={}, hiring={"acme": (2, "Platform Engineer")})
    assert pick_hook(c, ctx, None, None, "acme", "saw your talk") == ("your note", "saw your talk")
    assert pick_hook(c, ctx, None, None, "acme", None)[0] == "open role"
    ctx.hiring.clear()
    assert pick_hook(c, ctx, None, None, "acme", None)[0] == "shared employer"
    ctx.signals["acme"] = ("applied", 3, "Acme")
    assert pick_hook(c, ctx, None, None, "acme", None)[0] == "applied"


def test_templates_read_like_a_person_for_every_approach_and_hook():
    hooks = ["open role", "applied", "past conversation", "shared employer", "your note", "general"]
    for approach in ("recruiter", "hiring_manager", "engineering_leader", "former_colleague", "referral"):
        for hook in hooks:
            for v in range(4):
                for text in compose(approach, hook, tctx(), v):
                    low = text.lower()
                    assert text.startswith("Hi Tess,"), text
                    assert not any(t in low for t in BANNED + AI_TELLS), text
                    assert "{" not in text and "  " not in text and len(text) < 600, text
    no_proof = compose("recruiter", "general", tctx(proof1="", proof2="", company=""), 0)[0]
    assert "{" not in no_proof and no_proof.startswith("Hi Tess,")


def test_proof_sentences_and_role_phrase():
    assert proof_sentence("Engineered reusable Terraform modules, reducing onboarding time by ~50%").startswith("I engineered")
    assert proof_sentence("Terraform module library").startswith("From my background")
    assert default_roles_phrase(["Senior DevOps Engineer", "Senior Platform Engineer", "SRE", "Cloud Infrastructure Engineer"]) == "DevOps, Platform and SRE"
    assert default_roles_phrase([]) == "cloud and DevOps"


def test_note_and_hook_reach_the_draft(person):
    with TestClient(app) as c:
        r = c.post(f"/api/contacts/{person}/drafts/generate", json={"approach": "hiring_manager", "note": "I enjoyed your Argo CD talk"})
        assert r.status_code == 200, r.text
        body = next(d["body"] for d in r.json()["drafts"] if d["approach"] == "Hiring manager")
        assert "I enjoyed your Argo CD talk." in body and body.startswith("Hi Tess,")
        assert "hook: your note" in " ".join(a["detail"] or "" for a in r.json()["activities"])
