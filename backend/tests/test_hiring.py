import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.db import SessionLocal
from app.hiring import service
from app.hiring.boards import FETCHERS, is_target, slug_candidates, us_ok
from app.main import app
from app.models import AppSetting, CompanyBoard, Contact


def test_slug_candidates():
    c = slug_candidates("Acme Cloud Inc.")
    assert "acmecloud" in c and "acme-cloud" in c and all("inc" not in s for s in c)
    assert "zed" in slug_candidates("Zed Labs")
    assert slug_candidates("???") == []


def test_us_filter_and_target_titles():
    assert us_ok("Remote - US") and us_ok("New York, NY") and us_ok("United States") and us_ok(None)
    assert not us_ok("London, UK") and not us_ok("Remote - EMEA") and not us_ok("Lausanne, Switzerland")
    kw = {"platform", "sre", "devops", "infrastructure"}
    assert is_target("Senior Platform Engineer", kw) and is_target("Staff SRE", kw)
    assert not is_target("Account Executive, Platform", kw) and not is_target("Technical Recruiter", kw)


def test_vendor_parsers():
    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if url.endswith("/v1/boards/g1"):
            return httpx.Response(200, json={"name": "G One"})
        if url.endswith("/v1/boards/g1/jobs"):
            return httpx.Response(200, json={"jobs": [{"id": 7, "title": "SRE", "location": {"name": "Remote"}, "absolute_url": "u"}]})
        if "lever.co" in url:
            return httpx.Response(200, json=[{"id": "a", "text": "DevOps", "categories": {"location": "Austin, TX", "team": "Eng"}, "hostedUrl": "u"}])
        if "ashbyhq.com" in url:
            return httpx.Response(200, json={"jobs": [{"id": "b", "title": "Platform", "location": "Remote", "isListed": True, "jobUrl": "u"},
                                                      {"id": "c", "title": "Hidden", "isListed": False}]})
        return httpx.Response(404, json={})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        name, jobs = FETCHERS["greenhouse"](c, "g1")
        assert name == "G One" and jobs[0]["title"] == "SRE" and jobs[0]["location"] == "Remote"
        assert FETCHERS["lever"](c, "x")[1][0]["department"] == "Eng"
        assert [j["title"] for j in FETCHERS["ashby"](c, "x")[1]] == ["Platform"]
        assert FETCHERS["greenhouse"](c, "missing") is None


def mock_handler(req: httpx.Request) -> httpx.Response:
    url = str(req.url)
    if url == "https://boards-api.greenhouse.io/v1/boards/acmecloud":
        return httpx.Response(200, json={"name": "Acme Cloud"})
    if url == "https://boards-api.greenhouse.io/v1/boards/acmecloud/jobs":
        return httpx.Response(200, json={"jobs": [
            {"id": 1, "title": "Senior Platform Engineer", "location": {"name": "Remote - US"}, "absolute_url": "https://example.com/1"},
            {"id": 2, "title": "Account Executive", "location": {"name": "New York, NY"}, "absolute_url": "https://example.com/2"},
            {"id": 3, "title": "SRE", "location": {"name": "London, UK"}, "absolute_url": "https://example.com/3"}]})
    if url == "https://api.lever.co/v0/postings/zedlabs?mode=json":
        return httpx.Response(200, json=[{"id": "z1", "text": "DevOps Engineer", "categories": {"location": "Austin, TX"}, "hostedUrl": "https://example.com/z1"}])
    return httpx.Response(404, json={})


@pytest.fixture
def hiring_data(monkeypatch):
    monkeypatch.setattr(service, "make_client", lambda: httpx.Client(transport=httpx.MockTransport(mock_handler)))
    monkeypatch.setattr(service, "POLITE_DELAY", 0)
    with SessionLocal() as db:
        db.add(Contact(dedupe_key="t09:1", full_name="Hire Tester", company="Acme Cloud Inc", position="Director of Platform Engineering"))
        db.add(Contact(dedupe_key="t09:2", full_name="Zed Manager", company="Zed Labs", position="Engineering Manager"))
        db.commit()
    yield
    with SessionLocal() as db:
        for c in db.scalars(select(Contact).where(Contact.dedupe_key.like("t09:%"))):
            db.delete(c)
        db.execute(delete(CompanyBoard))
        db.execute(delete(AppSetting).where(AppSetting.key.like("hiring.%")))
        db.commit()


def test_refresh_requires_opt_in(hiring_data):
    with TestClient(app) as c:
        assert c.post("/api/hiring/refresh", json={"max_companies": 10}).status_code == 409
        assert c.post("/api/hiring/boards/manual", json={"company": "X", "vendor": "lever", "slug": "x"}).status_code == 409


def test_refresh_scoring_confirmation_and_reject(hiring_data):
    with TestClient(app) as c:
        assert c.put("/api/hiring/settings", json={"enabled": True}).status_code == 200
        with SessionLocal() as db:
            summary = service.refresh(db, 50)
        assert summary["boards_found"] == 2

        items = {i["company"]: i for i in c.get("/api/hiring").json()}
        acme, zed = items["Acme Cloud Inc"], items["Zed Labs"]
        assert acme["verified"] is True and acme["match_count"] == 1 and acme["open_total"] == 3
        assert acme["top"][0]["full_name"] == "Hire Tester"
        assert zed["verified"] is False and zed["vendor"] == "lever"
        both = {i["company"]: i for i in c.get("/api/hiring", params={"us_only": "false"}).json()}
        assert both["Acme Cloud Inc"]["match_count"] == 2

        c.post("/api/scoring/run")
        people = {i["full_name"]: i for i in c.get("/api/contacts", params={"q": "t09"}).json()["items"]}
        hire = c.get(f"/api/contacts/{people['Hire Tester']['id']}").json()
        part = next(p for p in hire["score_parts"] if p["label"] == "Hiring signal")
        assert part["points"] == 6 and hire["category"] == "Hiring Manager"
        zed_before = c.get(f"/api/contacts/{people['Zed Manager']['id']}").json()
        assert next(p for p in zed_before["score_parts"] if p["label"] == "Hiring signal")["points"] == 0

        assert c.post(f"/api/hiring/boards/{zed['board_id']}/confirm").status_code == 200
        zed_after = c.get(f"/api/contacts/{people['Zed Manager']['id']}").json()
        assert next(p for p in zed_after["score_parts"] if p["label"] == "Hiring signal")["points"] == 6

        assert c.post(f"/api/hiring/boards/{acme['board_id']}/reject").status_code == 200
        assert "Acme Cloud Inc" not in {i["company"] for i in c.get("/api/hiring").json()}


def test_synonyms_and_careers_urls():
    from app.hiring.boards import expand_keywords, parse_careers_url
    kw = expand_keywords({"sre", "devops"})
    assert is_target("Site Reliability Engineer", kw) and is_target("DevSecOps Engineer", kw)
    assert parse_careers_url("https://boards.greenhouse.io/acme") == ("greenhouse", "acme")
    assert parse_careers_url("https://job-boards.greenhouse.io/embed/job_board?for=acme") == ("greenhouse", "acme")
    assert parse_careers_url("https://jobs.lever.co/acme/123") == ("lever", "acme")
    assert parse_careers_url("https://jobs.smartrecruiters.com/Acme/1-title") == ("smartrecruiters", "Acme")
    assert parse_careers_url("https://capitalone.wd12.myworkdayjobs.com/en-US/Capital_One") == (
        "workday", "capitalone.wd12.myworkdayjobs.com/Capital_One")
    assert parse_careers_url("https://example.com/careers") is None
    assert parse_careers_url("javascript:alert(1)") is None


def test_more_vendor_parsers():
    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "api.smartrecruiters.com" in url:
            return httpx.Response(200, json={"content": [{"id": "1", "name": "Platform Engineer", "department": {"label": "Eng"},
                                                          "location": {"city": "Austin", "region": "TX", "country": "us"}}]})
        if "apply.workable.com" in url:
            return httpx.Response(200, json={"name": "Acme", "jobs": [{"shortcode": "A1", "title": "SRE", "city": "Denver", "state": "CO", "url": "u"}]})
        if "recruitee.com" in url:
            return httpx.Response(200, json={"offers": [{"id": 5, "title": "DevOps Engineer", "location": "Remote", "status": "published", "careers_url": "u"}]})
        if "myworkdayjobs.com" in url and req.method == "POST":
            return httpx.Response(200, json={"jobPostings": [{"title": "Cloud Engineer", "externalPath": "/job/NY/Cloud-Engineer_R1", "locationsText": "New York, NY"}]})
        return httpx.Response(404, json={})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        assert FETCHERS["smartrecruiters"](c, "acme")[1][0]["location"] == "Austin, TX, US"
        assert FETCHERS["workable"](c, "acme")[0] == "Acme"
        assert FETCHERS["recruitee"](c, "acme")[1][0]["title"] == "DevOps Engineer"
        w = FETCHERS["workday"](c, "x.wd1.myworkdayjobs.com/Site", ["devops"])
        assert w[1][0]["url"] == "https://x.wd1.myworkdayjobs.com/en-US/Site/job/NY/Cloud-Engineer_R1"


def test_manual_board_from_careers_url(hiring_data):
    with TestClient(app) as c:
        c.put("/api/hiring/settings", json={"enabled": True})
        r = c.post("/api/hiring/boards/manual", json={"company": "Acme Cloud", "url": "https://boards.greenhouse.io/acmecloud"})
        assert r.status_code == 200, r.text
        assert c.post("/api/hiring/boards/manual", json={"company": "X", "url": "https://example.com"}).status_code == 400
        assert c.get("/api/hiring/status").json()["coverage"]["found"] >= 1
