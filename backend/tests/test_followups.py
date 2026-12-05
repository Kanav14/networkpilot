import json
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.followups.rules import plan
from app.main import app
from app.models import Contact
from sqlalchemy import select

D = date(2026, 12, 1)


def at(y, m, d):
    return datetime(y, m, d, 12)


def test_plan_waits_between_follow_ups():
    p = plan("Message Sent", [("Message sent", at(2026, 11, 28))], D)
    assert p["due_on"] == "2026-12-05" and not p["stop"]
    p = plan("Message Sent", [("Message sent", at(2026, 11, 20)), ("Follow-up sent", at(2026, 11, 27))], D)
    assert p["due_on"] == "2026-12-11"


def test_plan_overdue_is_clamped_to_today():
    assert plan("Message Sent", [("Message sent", at(2026, 10, 1))], D)["due_on"] == "2026-12-01"


def test_plan_stops_after_four_sends():
    sends = [("Message sent", at(2026, 10, 1)), ("Follow-up sent", at(2026, 10, 8)),
             ("Follow-up sent", at(2026, 10, 22)), ("Follow-up sent", at(2026, 11, 12))]
    p = plan("Follow-up Due", sends, D)
    assert p["stop"] and p["due_on"] is None


def test_reply_resets_the_count():
    acts = [("Message sent", at(2026, 10, 1)), ("Follow-up sent", at(2026, 10, 8)),
            ("Reply received", at(2026, 10, 9)), ("Follow-up sent", at(2026, 11, 28))]
    assert plan("Message Sent", acts, D)["due_on"] == "2026-12-05"


def test_status_rules():
    assert plan("To Approach", [], D)["due_on"] == "2026-12-03"
    assert plan("Drafted", [], D)["due_on"] == "2026-12-02"
    assert plan("Closed", [], D)["due_on"] is None
    assert plan("Reviewed", [], D)["due_on"] is None
    assert plan("Replied", [("Reply received", at(2026, 11, 30))], D)["due_on"] == "2026-12-02"


@pytest.fixture
def seeded():
    today = date.today()
    spec = [("1", "Over Due", "Message Sent", today - timedelta(days=3)), ("2", "Due Today", "Replied", today),
            ("3", "Due Soon", "In Discussion", today + timedelta(days=3)),
            ("4", "Due Later", "Reviewed", today + timedelta(days=20)), ("5", "No Date", "To Approach", None)]
    with SessionLocal() as db:
        for k, name, status, due in spec:
            db.add(Contact(dedupe_key=f"t07:{k}", full_name=name, company="T07 Co", status=status, next_follow_up=due))
        db.commit()
    yield
    with SessionLocal() as db:
        for c in db.scalars(select(Contact).where(Contact.dedupe_key.like("t07:%"))):
            db.delete(c)
        db.commit()


def cid(client, name):
    items = client.get("/api/contacts", params={"q": "t07"}).json()["items"]
    return next(i["id"] for i in items if i["full_name"] == name)


def names(rows):
    return {r["full_name"] for r in rows}


def test_followup_buckets_and_sweep(seeded):
    with TestClient(app) as c:
        j = c.get("/api/followups").json()
        assert "Over Due" in names(j["overdue"]) and "Due Today" in names(j["today"])
        assert "Due Soon" in names(j["week"]) and "Due Later" in names(j["later"])
        assert "No Date" not in names(j["overdue"] + j["today"] + j["week"] + j["later"])
        over = next(r for r in j["overdue"] if r["full_name"] == "Over Due")
        assert over["days_overdue"] == 3 and over["status"] == "Follow-up Due"


def test_snooze(seeded):
    with TestClient(app) as c:
        d = c.post(f"/api/contacts/{cid(c, 'Over Due')}/snooze", json={"days": 7}).json()
        assert d["next_follow_up"] == (date.today() + timedelta(days=7)).isoformat()
        assert c.post(f"/api/contacts/{cid(c, 'Over Due')}/snooze", json={"days": 0}).status_code == 422


def test_record_response_replied_schedules_next(seeded):
    with TestClient(app) as c:
        j = c.post(f"/api/contacts/{cid(c, 'Over Due')}/interactions",
                   json={"outcome": "replied", "notes": "Asked for my resume"}).json()
        assert j["status"] == "Replied"
        assert "Reply received" in [a["type"] for a in j["activities"]]
        assert j["next_follow_up"] == (date.today() + timedelta(days=2)).isoformat()


def test_record_response_close_explicit_date_and_bad_outcome(seeded):
    with TestClient(app) as c:
        closed = c.post(f"/api/contacts/{cid(c, 'Due Today')}/interactions", json={"outcome": "not_interested"}).json()
        assert closed["status"] == "Closed" and closed["next_follow_up"] is None
        want = (date.today() + timedelta(days=10)).isoformat()
        j = c.post(f"/api/contacts/{cid(c, 'Due Soon')}/interactions",
                   json={"outcome": "meeting", "next_follow_up": want}).json()
        assert j["next_follow_up"] == want
        assert c.post(f"/api/contacts/{cid(c, 'Due Soon')}/interactions", json={"outcome": "nope"}).status_code == 400


def test_pipeline_columns_and_move(seeded):
    with TestClient(app) as c:
        cols = c.get("/api/pipeline", params={"limit": 100}).json()
        assert [x["status"] for x in cols][0] == "Not Reviewed" and len(cols) == 11
        todo = next(x for x in cols if x["status"] == "To Approach")
        assert "No Date" in names(todo["items"]) and todo["count"] >= 1
        c.patch(f"/api/contacts/{cid(c, 'No Date')}", json={"status": "Drafted"})
        cols = c.get("/api/pipeline", params={"limit": 100}).json()
        assert "No Date" in names(next(x for x in cols if x["status"] == "Drafted")["items"])


def test_dashboard_funnel_counts_history(seeded):
    def reached(client):
        return {f["stage"]: f["reached"] for f in client.get("/api/dashboard").json()["funnel"]}

    with TestClient(app) as c:
        before = reached(c)
        who = cid(c, "No Date")
        c.patch(f"/api/contacts/{who}", json={"status": "Message Sent"})
        c.patch(f"/api/contacts/{who}", json={"status": "Replied"})
        after = reached(c)
        for stage in ("Drafted", "Message Sent", "Replied"):
            assert after[stage] == before[stage] + 1
        assert after["In Discussion"] == before["In Discussion"]


def test_followup_draft_is_plain_and_never_filler(seeded):
    with TestClient(app) as c:
        j = c.post(f"/api/contacts/{cid(c, 'Over Due')}/follow-up-draft")
        assert j.status_code == 200, j.text
        body = next(d["body"] for d in j.json()["drafts"] if d["approach"] == "Follow-up")
        assert body.startswith("Hi Over,") and "checking in" not in body.lower() and "!" not in body
