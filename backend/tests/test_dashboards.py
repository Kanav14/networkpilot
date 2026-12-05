from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.hiring import service
from app.main import app
from app.models import Contact, Message

RESUME = (b"Engineered reusable Terraform modules for AWS monitoring and logging, reducing onboarding time by 50%.\n"
          b"Worked on various tasks.\n"
          b"Migrated 120 services to Kubernetes on EKS with Argo CD, cutting deploy time by 70%.\n")


def test_hiring_stop_flag_halts_refresh():
    service.STOP.set()
    try:
        with SessionLocal() as db:
            summary = service.refresh(db, 50)
    finally:
        service.STOP.clear()
    assert summary["stopped"] is True and summary["companies_probed"] == 0 and summary["boards_refreshed"] == 0


def test_analytics_counts_first_messages_and_replies():
    def snap(c):
        return c.get("/api/analytics").json()["conversations"]["outreach"]

    with TestClient(app) as c:
        before = snap(c)
        with SessionLocal() as db:
            p = Contact(dedupe_key="t13:1", full_name="Stat Person", company="T13 Co")
            base = datetime(2025, 3, 3, 15, 0)
            p.messages += [
                Message(source_hash="t13-a1", conversation_id="t13-a", direction="out", sent_at=base, content="x"),
                Message(source_hash="t13-a2", conversation_id="t13-a", direction="in", sent_at=base + timedelta(hours=2), content="y"),
                Message(source_hash="t13-b1", conversation_id="t13-b", direction="out", sent_at=base + timedelta(days=1), content="z"),
            ]
            db.add(p)
            db.commit()
        try:
            after = snap(c)
            assert after["first_messages"] == before["first_messages"] + 2 and after["replied"] == before["replied"] + 1
            j = c.get("/api/analytics").json()
            assert len(j["conversations"]["grid"]) == 7 and "highlights" in j and "growth" in j["network"]
        finally:
            with SessionLocal() as db:
                for x in db.scalars(select(Contact).where(Contact.dedupe_key == "t13:1")):
                    db.delete(x)
                db.commit()


def test_profile_insights_rank_bullets_and_map_skills():
    with TestClient(app) as c:
        assert c.post("/api/settings/resume", files={"file": ("cv.txt", RESUME, "text/plain")}).status_code == 200
        j = c.get("/api/profile/insights").json()
        c.delete("/api/settings/resume")
    assert j["has_resume"] is True
    assert any("Terraform" in b for b in j["bullets"][:2]) and not any("various tasks" in b for b in j["bullets"])
    cats = {m["category"] for m in j["skill_map"]}
    assert "Infrastructure as code" in cats and "Containers and orchestration" in cats
    assert j["suggested_roles"] and j["ask_default"]
