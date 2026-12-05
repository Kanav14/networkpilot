import csv
import io
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.db import SessionLocal
from app.main import app
from app.models import Contact, Message, Tag

SEED = [
    ("1", "Ada Lovelace", "Analytical Engines", "Engineering Director", 90, "Engineering Leader", "To Approach", datetime(2025, 11, 6, 10)),
    ("2", "Grace Hopper", "Navy Labs", "Recruiter", 70, "Recruiter", "Reviewed", None),
    ("3", "Linus Example", "Kernel Org", "Maintainer", None, None, "Not Reviewed", datetime(2024, 1, 2, 9)),
    ("4", "=HYPERLINK(1)", "Evil Inc", "Engineer", None, None, "Not Reviewed", None),
    ("5", "ada lovelace", "analytical engines", "Director", None, None, "Not Reviewed", None),
]


@pytest.fixture
def seeded():
    with SessionLocal() as db:
        for k, name, company, position, score, category, status, msg in SEED:
            c = Contact(dedupe_key=f"t03:{k}", full_name=name, company=company, position=position,
                        location="Testville t03seed", relevance_score=score, category=category, status=status)
            if msg:
                c.messages.append(Message(source_hash=f"t03-{k}", direction="in", sent_at=msg, content="x"))
            db.add(c)
        db.commit()
    yield
    with SessionLocal() as db:
        for c in db.scalars(select(Contact).where(Contact.dedupe_key.like("t03:%"))):
            db.delete(c)
        db.execute(delete(Tag).where(Tag.name.like("t03%")))
        db.commit()


def get(client, **params):
    params.setdefault("q", "t03seed")
    r = client.get("/api/contacts", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_pagination(seeded):
    with TestClient(app) as c:
        r = get(c, page_size=2)
        assert r["total"] == 5 and len(r["items"]) == 2
        assert len(get(c, page_size=2, page=3)["items"]) == 1


def test_search_filters_sort(seeded):
    with TestClient(app) as c:
        assert get(c, q="t03seed ada")["total"] == 2
        assert get(c, company="navy")["total"] == 1
        assert get(c, status="Reviewed")["total"] == 1
        assert get(c, min_score=80)["total"] == 1
        assert get(c, unscored="true")["total"] == 3
        assert get(c, category="Uncategorized")["total"] == 3
        assert get(c, dupes="true")["total"] == 2
        names = [i["full_name"] for i in get(c, sort="last_interaction", dir="desc")["items"]]
        assert names[:2] == ["Ada Lovelace", "Linus Example"]
        assert c.get("/api/contacts", params={"sort": "nope"}).status_code == 400


def test_bulk_tag_and_export(seeded):
    with TestClient(app) as c:
        ids = [i["id"] for i in get(c)["items"]]
        assert c.post("/api/contacts/bulk-tag", json={"ids": ids, "add": ["T03-Target"]}).status_code == 200
        assert get(c, tag="t03-target")["total"] == 5
        c.post("/api/contacts/bulk-tag", json={"ids": ids[:2], "remove": ["t03-target"]})
        assert get(c, tag="t03-target")["total"] == 3
        rows = list(csv.reader(io.StringIO(c.get("/api/contacts/export.csv", params={"q": "t03seed"}).text)))
        assert rows[0][0] == "Name" and len(rows) == 6
        assert any(r[0] == "'=HYPERLINK(1)" for r in rows)
