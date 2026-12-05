import json
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.db import SessionLocal
from app.main import app
from app.models import CompanySignal, Contact, Message, OwnPosition
from app.scoring.rules import Ctx, MsgStats, score_contact, strength

CTX = Ctx(keywords={"terraform", "kubernetes", "devops", "platform", "sre"},
          own_companies={"acme": "Acme"}, signals={"navy labs": ("applied", 3, "Navy Labs")}, schools=[])


def test_recruiter():
    r = score_contact(CTX, "Senior Technical Recruiter, Cloud", "Somewhere", None, None)
    assert r.category == "Recruiter" and r.parts[0]["points"] == 45


def test_platform_director_is_leader():
    r = score_contact(CTX, "Director of Platform Engineering", "Unknown Co", None, None)
    assert r.category == "Cloud/DevOps Leader" and r.score >= 42


def test_manager_at_applied_company_is_hiring_manager():
    r = score_contact(CTX, "Engineering Manager", "Navy Labs Inc", None, None)
    assert r.category == "Hiring Manager"
    assert any(p["label"] == "Employer signal" and p["points"] == 15 for p in r.parts)


def test_non_tech_is_low():
    r = score_contact(CTX, "Product Marketing Manager", "Whatever", None, None)
    assert r.category == "Other" and r.score < 20


def test_shared_employer_makes_former_colleague():
    r = score_contact(CTX, "Account Executive", "Acme Inc", None, None)
    assert r.category == "Former Colleague"
    assert any(p["label"] == "Shared employer" and p["points"] == 10 for p in r.parts)


def test_relationship_strength():
    today = date(2026, 12, 1)
    assert strength(None, today) == "none"
    assert strength(MsgStats(8, 4, 4, datetime(2026, 6, 1)), today) == "strong"
    assert strength(MsgStats(2, 1, 1, datetime(2020, 1, 1)), today) == "warm"
    assert strength(MsgStats(3, 3, 0, datetime(2026, 6, 1)), today) == "cold"


def test_domain_match_uses_keywords():
    r = score_contact(CTX, "DevOps Engineer: Terraform and Kubernetes", "X Corp", None, None)
    assert any(p["label"] == "Domain match" and p["points"] == 12 for p in r.parts)


@pytest.fixture
def seeded():
    with SessionLocal() as db:
        db.add_all([OwnPosition(company="T06 Own Co", title="Engineer"),
                    CompanySignal(kind="applied", company="T06 Target Inc", company_norm="t06 target", count=2)])
        people = [("1", "Rita Recruiter", "Technical Recruiter", "T06 Agency"),
                  ("2", "Dan Director", "Director of Infrastructure", "T06 Target Inc"),
                  ("3", "Cal Colleague", "Sales Associate", "T06 Own Co")]
        for k, name, pos, co in people:
            db.add(Contact(dedupe_key=f"t06:{k}", full_name=name, position=pos, company=co))
        db.flush()
        rita = db.scalar(select(Contact).where(Contact.dedupe_key == "t06:1"))
        for i in range(3):
            when = datetime.now() - timedelta(days=30 + i)
            rita.messages.append(Message(source_hash=f"t06-o{i}", direction="out", sent_at=when, content="x"))
            rita.messages.append(Message(source_hash=f"t06-i{i}", direction="in", sent_at=when, content="y"))
        db.commit()
    yield
    with SessionLocal() as db:
        for c in db.scalars(select(Contact).where(Contact.dedupe_key.like("t06:%"))):
            db.delete(c)
        db.execute(delete(OwnPosition).where(OwnPosition.company == "T06 Own Co"))
        db.execute(delete(CompanySignal).where(CompanySignal.company_norm == "t06 target"))
        db.commit()


def by_name(client):
    items = client.get("/api/contacts", params={"q": "t06"}).json()["items"]
    return {i["full_name"]: i for i in items}


def test_scoring_run_and_detail(seeded):
    with TestClient(app) as c:
        r = c.post("/api/scoring/run")
        assert r.status_code == 200 and r.json()["scored"] >= 3
        items = by_name(c)
        assert items["Rita Recruiter"]["category"] == "Recruiter"
        assert items["Rita Recruiter"]["relevance_score"] >= 60
        assert items["Dan Director"]["category"] == "Hiring Manager"
        assert items["Cal Colleague"]["category"] == "Former Colleague"
        d = c.get(f"/api/contacts/{items['Rita Recruiter']['id']}").json()
        assert d["score_parts"] and d["relationship_strength"] == "strong" and d["recommended_approach"]


def test_ai_refine_clamps_and_survives_rescoring(seeded, use_llm):
    use_llm([json.dumps({"hiring_influence": "high", "referral_potential": "medium",
                         "adjustment": 50, "reason": "Leads the platform team at the target company"})])
    with TestClient(app) as c:
        cid = by_name(c)["Dan Director"]["id"]
        assert c.put(f"/api/contacts/{cid}/research", json={"text": "Leads the platform team at Target."}).status_code == 200
        c.post("/api/scoring/run")
        before = c.get(f"/api/contacts/{cid}").json()["relevance_score"]
        r = c.post(f"/api/contacts/{cid}/score-ai")
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["relevance_score"] == min(100, before + 10)
        assert any(p["label"] == "AI adjustment" and p["points"] == 10 for p in j["score_parts"])
        c.post("/api/scoring/run")
        assert c.get(f"/api/contacts/{cid}").json()["relevance_score"] == j["relevance_score"]


def rita(client):
    return by_name(client)["Rita Recruiter"]["id"]


def test_generate_drafts_is_instant_deterministic_and_clean(seeded):
    with TestClient(app) as c:
        cid = rita(c)
        r = c.post(f"/api/contacts/{cid}/drafts/generate", json={"approach": "recruiter"})
        assert r.status_code == 200, r.text
        drafts = r.json()["drafts"]
        assert sorted(d["approach"] for d in drafts) == ["Recruiter", "Recruiter follow-up"]
        body = next(d["body"] for d in drafts if d["approach"] == "Recruiter")
        assert body.startswith("Hi Rita,")
        assert not any(t in body.lower() for t in ("hope", "excited", "!", "my proof point", "\u2014"))
        assert "Message drafted" in [a["type"] for a in r.json()["activities"]]
        seen = {d["id"] for d in drafts}
        more = c.post(f"/api/contacts/{cid}/drafts/generate", json={"approach": "recruiter", "variant": 1}).json()["drafts"]
        other = next(d["body"] for d in more if d["approach"] == "Recruiter" and d["id"] not in seen)
        assert other != body


def test_edit_mark_sent_and_delete(seeded):
    with TestClient(app) as c:
        cid = rita(c)
        drafts = c.post(f"/api/contacts/{cid}/drafts/generate").json()["drafts"]
        first = next(d["id"] for d in drafts if not d["approach"].endswith("follow-up"))
        edited = c.put(f"/api/contacts/{cid}/drafts/{first}", json={"body": "Edited text for Rita."}).json()
        assert any(d["body"] == "Edited text for Rita." for d in edited["drafts"])
        sent = c.post(f"/api/contacts/{cid}/drafts/{first}/mark-sent").json()
        assert sent["status"] == "Message Sent"
        assert sent["next_follow_up"] == (date.today() + timedelta(days=7)).isoformat()
        assert "Message sent" in [a["type"] for a in sent["activities"]]
        left = c.delete(f"/api/contacts/{cid}/drafts/{first}").json()["drafts"]
        assert all(d["id"] != first for d in left)


def test_polish_keeps_every_fact_or_is_refused(seeded, use_llm):
    with TestClient(app) as c:
        cid = rita(c)
        drafts = c.post(f"/api/contacts/{cid}/drafts/generate", json={"approach": "recruiter"}).json()["drafts"]
        original = next(d for d in drafts if d["approach"] == "Recruiter")
        use_llm([json.dumps({"message": original["body"] + " Thanks."}),
                 json.dumps({"message": "Hi Rita, I would like to talk about jobs sometime soon please."})])
        ok = c.post(f"/api/contacts/{cid}/drafts/{original['id']}/polish")
        assert ok.status_code == 200, ok.text
        assert any(d["approach"] == "Recruiter (polished)" for d in ok.json()["drafts"])
        bad = c.post(f"/api/contacts/{cid}/drafts/{original['id']}/polish")
        assert bad.status_code == 502 and "dropped" in bad.json()["detail"]
