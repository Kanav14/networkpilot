import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import Contact

RESUME = b"Built a Terraform module library across 40 AWS accounts. Cut EKS cluster cost by 30 percent."
KEYS = ("headline", "summary", "experience", "market", "target_roles", "key_skills", "focus_areas", "proof_points")


def test_resume_extraction_keeps_only_what_the_resume_says(use_llm):
    use_llm([json.dumps({"headline": "Platform engineer", "years_experience": "7+ years", "skills": ["Terraform", "COBOL"],
                         "proof_points": ["Built a Terraform module library across 40 AWS accounts.", "Won a Nobel prize in physics."]})])
    with TestClient(app) as c:
        assert c.post("/api/settings/resume", files={"file": ("cv.txt", RESUME, "text/plain")}).status_code == 200
        r = c.post("/api/settings/resume/extract")
        c.delete("/api/settings/resume")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["skills"] == ["Terraform"] and j["experience"] == ""
    assert j["proof_points"] == ["Built a Terraform module library across 40 AWS accounts."]


def test_reply_assist_proposes_without_changing_anything(use_llm):
    use_llm([json.dumps({"intent": "wants_resume", "summary": "They asked for my resume.",
                         "suggested_response": "Thanks for getting back to me. I will send my resume here now. Tell me if another format works better.",
                         "next_step_days": 3})])
    with SessionLocal() as db:
        person = Contact(dedupe_key="t12:r", full_name="Reply Person", company="T12 Co", status="Message Sent")
        db.add(person)
        db.commit()
        cid = person.id
    try:
        with TestClient(app) as c:
            r = c.post(f"/api/contacts/{cid}/reply-assist", json={"text": "Sure, send me your resume please."})
            assert r.status_code == 200, r.text
            j = r.json()
            assert j["proposed_outcome"] == "in_discussion" and j["proposed_status"] == "In Discussion"
            assert j["proposed_follow_up"] == (date.today() + timedelta(days=3)).isoformat()
            assert c.get(f"/api/contacts/{cid}").json()["status"] == "Message Sent"
            d = c.post(f"/api/contacts/{cid}/drafts", json={"approach": "Reply", "body": "Thanks, resume attached."}).json()
            assert "Reply" in [x["approach"] for x in d["drafts"]]
    finally:
        with SessionLocal() as db:
            for x in db.scalars(select(Contact).where(Contact.dedupe_key == "t12:r")):
                db.delete(x)
            db.commit()


def test_manual_contact_and_duplicates():
    with TestClient(app) as c:
        body = {"full_name": "Manual Person", "company": "T12 Co", "linkedin_url": "https://www.linkedin.com/in/manual-person-t12"}
        r = c.post("/api/contacts", json=body)
        assert r.status_code == 200, r.text
        assert c.post("/api/contacts", json=body).status_code == 409
        assert c.post("/api/contacts", json={"full_name": " "}).status_code == 422
        assert c.post("/api/contacts", json={"full_name": "Bad Email", "email": "nope"}).status_code == 422
        assert c.delete(f"/api/contacts/{r.json()['id']}").status_code == 200


def test_first_name_survives_a_settings_save_without_it():
    with TestClient(app) as c:
        j = c.get("/api/settings/career").json()
        body = {k: j[k] for k in KEYS}
        assert c.put("/api/settings/career", json={**body, "first_name": "Ravi"}).status_code == 200
        assert c.get("/api/settings/career").json()["first_name"] == "Ravi"
        c.put("/api/settings/career", json=body)
        assert c.get("/api/settings/career").json()["first_name"] == "Ravi"


@pytest.fixture
def queue_people():
    spec = [("a", "Q12 A", "T12 Same", 100, "Not Reviewed"), ("b", "Q12 B", "T12 Same", 99, "Not Reviewed"),
            ("c", "Q12 C", "T12 Same", 98, "Not Reviewed"), ("d", "Q12 D", "T12 Other", 97, "Reviewed"),
            ("e", "Q12 E", "T12 Third", 100, "Message Sent")]
    with SessionLocal() as db:
        for k, name, company, score, status in spec:
            db.add(Contact(dedupe_key=f"t12:q{k}", full_name=name, company=company, relevance_score=score, status=status))
        db.commit()
    yield
    with SessionLocal() as db:
        for x in db.scalars(select(Contact).where(Contact.dedupe_key.like("t12:q%"))):
            db.delete(x)
        db.commit()


def test_overview_queue_limits_per_company_and_skips_contacted(queue_people):
    with TestClient(app) as c:
        j = c.get("/api/overview").json()
        mine = [q["full_name"] for q in j["queue"] if q["full_name"].startswith("Q12")]
        assert mine == ["Q12 A", "Q12 B", "Q12 D"]
        assert len(j["metrics"]) == 6 and "first_name" in j
        assert "count" in c.get("/api/notifications").json()
