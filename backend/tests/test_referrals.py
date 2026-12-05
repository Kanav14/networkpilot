import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.db import SessionLocal
from app.main import app
from app.models import AppSetting, CompanySignal, Contact


@pytest.fixture
def seeded():
    with SessionLocal() as db:
        db.add(CompanySignal(kind="applied", company="T11 Target Inc", company_norm="t11 target", count=3))
        db.add(Contact(dedupe_key="t11:1", full_name="Ref Alpha", company="T11 Target Inc", position="Technical Recruiter",
                       relevance_score=80, category="Recruiter"))
        db.add(Contact(dedupe_key="t11:2", full_name="Ref Beta", company="T11 Target", position="Analyst", relevance_score=30))
        db.commit()
    yield
    with SessionLocal() as db:
        for c in db.scalars(select(Contact).where(Contact.dedupe_key.like("t11:%"))):
            db.delete(c)
        db.execute(delete(CompanySignal).where(CompanySignal.company_norm == "t11 target"))
        db.execute(delete(AppSetting).where(AppSetting.key == "referrals.hidden"))
        db.commit()


def find(items):
    return next((i for i in items if i["company"] == "T11 Target Inc"), None)


def test_referrals_rank_people_and_can_hide(seeded):
    with TestClient(app) as c:
        item = find(c.get("/api/referrals").json())
        assert item and item["applied"] == 3 and item["connections"] == 2
        assert item["top"][0]["full_name"] == "Ref Alpha"
        assert c.post("/api/referrals/hide", json={"company_norm": "t11 target"}).status_code == 200
        assert find(c.get("/api/referrals").json()) is None
        assert find(c.get("/api/referrals", params={"include_hidden": "true"}).json())["hidden"] is True
        assert c.post("/api/referrals/hide", json={"company_norm": "a|b"}).status_code == 400
