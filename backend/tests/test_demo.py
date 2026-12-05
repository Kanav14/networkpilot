from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.ai.mock import MockProvider
from app.ai.profile_analysis import ProfileAnalysis
from app.db import Base
from app.demo import seed_demo
from app.main import app
from app.models import Activity, Contact, Draft, Message
from app.outreach.drafts import Polished
from app.routers.app_settings import Ping, ResumeProfile
from app.routers.replies import ReplyAssist
from app.scoring.ai_refine import ScoreRefinement


def test_demo_seed_builds_a_realistic_workspace(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'demo.db'}")
    Base.metadata.create_all(eng)
    with Session(eng) as db:
        seed_demo(db)
        assert db.scalar(select(func.count()).select_from(Contact)) >= 400
        assert db.scalar(select(func.count()).select_from(Message)) > 100
        assert db.scalar(select(func.count()).select_from(Draft)) >= 5
        assert db.scalar(select(func.count()).select_from(Contact).where(Contact.relevance_score.is_not(None))) >= 400
        assert db.scalar(select(func.count(func.distinct(Activity.contact_id)))) >= 20
    eng.dispose()


def test_mock_provider_outputs_validate_for_every_schema():
    prompts = {
        ProfileAnalysis: "CONTACT DATA\nName: A\n\nPROFILE TEXT (about this contact)\nSenior SRE at Acme. Runs Kubernetes and Terraform on AWS.\n\nTASK\nx",
        ReplyAssist: "THEIR REPLY (pasted by me)\nSure, send me your resume please.\n\nTASK\nx",
        ScoreRefinement: "x",
        ResumeProfile: "RESUME TEXT\nBuilt a Terraform module library across 40 AWS accounts, cutting onboarding time by 50%.\n\nTASK\nx",
        Polished: "MESSAGE\nHi Sam, I'm looking for DevOps roles and wanted to write to you directly.\n\nTASK\nx",
        Ping: "x",
    }
    for model, prompt in prompts.items():
        text, _ = MockProvider().generate_json(model="mock:demo", system="", prompt=prompt, schema=model.model_json_schema())
        model.model_validate_json(text)


def test_demo_mode_blocks_imports_and_deletion(monkeypatch):
    with TestClient(app) as c:
        monkeypatch.setattr("app.main.settings.demo", True)
        assert c.post("/api/imports", files={"file": ("x.zip", b"x", "application/zip")}).status_code == 403
        assert c.post("/api/data/erase-all", json={"confirm": "DELETE"}).status_code == 403
        assert c.get("/api/health").json()["demo"] is True
