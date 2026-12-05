from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Contact, Message


@pytest.fixture
def contact():
    with SessionLocal() as db:
        c = Contact(dedupe_key="t04:1", full_name="Detail Tester", company="Test Co", position="Engineer")
        c.messages += [
            Message(source_hash="t04-a", direction="out", sent_at=datetime(2025, 1, 1, 9), content="first"),
            Message(source_hash="t04-b", direction="in", sent_at=datetime(2025, 1, 2, 9), content="second"),
        ]
        db.add(c)
        db.commit()
        cid = c.id
    yield cid
    with SessionLocal() as db:
        c = db.get(Contact, cid)
        if c:
            db.delete(c)
            db.commit()


def tiles(client):
    return client.get("/api/dashboard").json()["tiles"]


def test_detail_history_order(contact):
    with TestClient(app) as c:
        d = c.get(f"/api/contacts/{contact}").json()
        assert [m["content"] for m in d["messages"]] == ["first", "second"]
        assert d["message_total"] == 2
        assert c.get("/api/contacts/99999999").status_code == 404


def test_status_change_logs_and_counts(contact):
    with TestClient(app) as c:
        before = tiles(c)
        r = c.patch(f"/api/contacts/{contact}", json={"status": "Message Sent"})
        assert r.status_code == 200
        assert r.json()["status"] == "Message Sent"
        assert r.json()["activities"][0]["type"] == "Message sent"
        after = tiles(c)
        assert after["messages_sent"] == before["messages_sent"] + 1
        assert after["not_reviewed"] == before["not_reviewed"] - 1
        assert c.patch(f"/api/contacts/{contact}", json={"status": "Nope"}).status_code == 400
        assert c.patch(f"/api/contacts/{contact}", json={"priority": "Bogus"}).status_code == 400


def test_followups_and_planner(contact):
    today = date.today().isoformat()
    with TestClient(app) as c:
        body = {"next_follow_up": today, "next_action": "Ping", "notes": "n", "priority": "High"}
        d = c.patch(f"/api/contacts/{contact}", json=body).json()
        assert d["next_follow_up"] == today and d["notes"] == "n" and d["priority"] == "High"
        types = [a["type"] for a in d["activities"]]
        assert "Follow-up scheduled" in types and "Marked high priority" in types
        dash = c.get("/api/dashboard").json()
        assert any(f["id"] == contact for f in dash["followups"]["today"])
        assert c.patch(f"/api/contacts/{contact}", json={"next_follow_up": None}).json()["next_follow_up"] is None


def test_manual_activity_add_delete(contact):
    with TestClient(app) as c:
        d = c.post(f"/api/contacts/{contact}/activities", json={"type": "Call", "detail": "Intro call"}).json()
        a = d["activities"][0]
        assert a["type"] == "Call" and a["manual"] is True
        assert c.delete(f"/api/contacts/{contact}/activities/{a['id']}").status_code == 200
        left = c.get(f"/api/contacts/{contact}").json()["activities"]
        assert all(x["id"] != a["id"] for x in left)


def test_dashboard_shape():
    with TestClient(app) as c:
        d = c.get("/api/dashboard").json()
        assert len(d["outreach_weekly"]) == 8
        assert d["pipeline"][0]["status"] == "Not Reviewed"
        assert d["tiles"]["total_connections"] >= 0
