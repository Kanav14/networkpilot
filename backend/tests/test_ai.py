import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Contact

TEXT = "Senior SRE at Acme. Runs Kubernetes and Terraform on AWS."


class Fake:
    name = "fake"

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def generate_json(self, **kw):
        self.calls.append(kw)
        return self.replies.pop(0), {"eval_count": 10, "eval_seconds": 0.5, "total_seconds": 1.0}

    def health(self):
        return {"reachable": True, "version": "fake"}

    def list_models(self):
        return [{"name": "fake:1b", "size_gb": 0.1}]


def reply(**over):
    base = {"current_role": "Senior SRE", "current_company": "Acme", "seniority": "senior engineer",
            "background_summary": "Runs platform reliability.", "skills": ["Kubernetes", "Terraform", "COBOL"],
            "overlap": ["Kubernetes on AWS"], "why_approach": "Platform lead.",
            "evidence": ["Runs Kubernetes and Terraform on AWS", "invented quote"],
            "confidence": "high", "missing_info": []}
    base.update(over)
    return json.dumps(base)


def use(monkeypatch, replies):
    f = Fake(replies)
    monkeypatch.setattr("app.ai.structured.get_provider", lambda: f)
    return f


def make(key, **kw):
    with SessionLocal() as db:
        c = Contact(dedupe_key=key, full_name="AI Tester", **kw)
        db.add(c)
        db.commit()
        return c.id


def drop(cid):
    with SessionLocal() as db:
        c = db.get(Contact, cid)
        if c:
            db.delete(c)
            db.commit()


@pytest.fixture
def contact():
    cid = make("t05:1", research_text=TEXT, position="SRE", company="Acme")
    yield cid
    drop(cid)


def test_analysis_is_grounded(contact, monkeypatch):
    use(monkeypatch, [reply()])
    with TestClient(app) as c:
        r = c.post(f"/api/contacts/{contact}/analyze")
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["analysis"]["skills"] == ["Kubernetes", "Terraform"]
        assert j["analysis"]["evidence"] == ["Runs Kubernetes and Terraform on AWS"]
        assert j["analysis"]["confidence"] == "high"
        assert j["researched_at"] is not None
        assert "Profile researched" in [a["type"] for a in j["activities"]]


def test_unverified_evidence_lowers_confidence(contact, monkeypatch):
    use(monkeypatch, [reply(evidence=["totally made up"])])
    with TestClient(app) as c:
        a = c.post(f"/api/contacts/{contact}/analyze").json()["analysis"]
        assert a["evidence"] == [] and a["confidence"] == "low"


def test_retry_on_invalid_json(contact, monkeypatch):
    f = use(monkeypatch, ["not json", reply()])
    with TestClient(app) as c:
        assert c.post(f"/api/contacts/{contact}/analyze").status_code == 200
    assert len(f.calls) == 2


def test_gives_up_after_two_bad_replies(contact, monkeypatch):
    use(monkeypatch, ["bad", "bad"])
    with TestClient(app) as c:
        assert c.post(f"/api/contacts/{contact}/analyze").status_code == 502
        assert c.get(f"/api/contacts/{contact}").json()["analysis"] is None


def test_nothing_to_analyze(monkeypatch):
    use(monkeypatch, [reply()])
    cid = make("t05:2")
    try:
        with TestClient(app) as c:
            assert c.post(f"/api/contacts/{cid}/analyze").status_code == 400
    finally:
        drop(cid)


def test_career_roundtrip():
    with TestClient(app) as c:
        j = c.get("/api/settings/career").json()
        assert j["target_roles"] and j["focus_areas"] and j["market"]
        keys = ("headline", "summary", "experience", "market", "target_roles", "key_skills", "focus_areas")
        body = {k: j[k] for k in keys} | {"target_roles": ["Role A", "Role B"]}
        assert c.put("/api/settings/career", json=body).status_code == 200
        assert c.get("/api/settings/career").json()["target_roles"] == ["Role A", "Role B"]


def make_docx(text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>")
    return buf.getvalue()


def test_resume_upload_and_delete():
    with TestClient(app) as c:
        r = c.post("/api/settings/resume", files={"file": ("cv.txt", b"Platform Engineer with Terraform", "text/plain")})
        assert r.status_code == 200 and r.json()["resume"]["filename"] == "cv.txt"
        r = c.post("/api/settings/resume", files={"file": ("cv.docx", make_docx("Platform Engineer"), "application/octet-stream")})
        assert r.status_code == 200 and r.json()["resume"]["chars"] > 0
        assert c.delete("/api/settings/resume").json()["resume"] is None


def test_resume_rejects_bad_files():
    with TestClient(app) as c:
        assert c.post("/api/settings/resume", files={"file": ("evil.exe", b"MZ", "application/octet-stream")}).status_code == 400
        assert c.post("/api/settings/resume", files={"file": ("cv.pdf", b"not a pdf", "application/pdf")}).status_code == 400


def test_ai_status_and_model_switch(monkeypatch):
    monkeypatch.setattr("app.routers.app_settings.get_provider", lambda: Fake([]))
    with TestClient(app) as c:
        s = c.get("/api/settings/ai").json()
        assert s["reachable"] is True and s["installed"][0]["name"] == "fake:1b"
        assert c.put("/api/settings/ai", json={"model": "fake:1b"}).status_code == 200
        assert c.get("/api/settings/ai").json()["model"] == "fake:1b"
        assert c.put("/api/settings/ai", json={"model": "ghost:1b"}).status_code == 400


def test_ai_test_endpoint(monkeypatch):
    use(monkeypatch, ['{"answer": "hi"}'])
    with TestClient(app) as c:
        j = c.post("/api/settings/ai/test").json()
        assert j["ok"] is True and j["reply"] == "hi" and j["tokens_per_second"] == 20.0


def test_users_own_background_never_leaks_into_a_contact_analysis(monkeypatch):
    f = use(monkeypatch, [reply(background_summary="Led a telemedicine platform and has 10+ years of experience.",
                                skills=["Kubernetes"], evidence=[])])
    cid = make("t05:9", research_text=TEXT, position="SRE", company="Acme")
    try:
        with TestClient(app) as c:
            up = c.post("/api/settings/resume", files={"file": ("cv.txt", b"I built a telemedicine platform end to end", "text/plain")})
            assert up.status_code == 200
            r = c.post(f"/api/contacts/{cid}/analyze")
            assert r.status_code == 200, r.text
            assert "telemedicine" not in f.calls[0]["prompt"].lower()
            summary = r.json()["analysis"]["background_summary"].lower()
            assert "telemedicine" not in summary and "10+" not in summary
            c.delete("/api/settings/resume")
    finally:
        drop(cid)
