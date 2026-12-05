from fastapi.testclient import TestClient

from app.main import app


def test_metrics_use_route_templates_not_raw_paths(use_llm):
    use_llm(['{"answer": "hi"}'])
    with TestClient(app) as c:
        c.get("/api/contacts/987654321")
        assert c.post("/api/settings/ai/test").status_code == 200
        text = c.get("/metrics").text
    assert 'route="/api/contacts/{contact_id}"' in text and "987654321" not in text
    assert 'networkpilot_ai_requests_total{outcome="ok",task="Ping"}' in text


def test_system_endpoint_shape(use_llm):
    use_llm(['{"answer": "hi"}'])
    with TestClient(app) as c:
        c.post("/api/settings/ai/test")
        j = c.get("/api/system").json()
        assert len(j["series"]["requests"]) == 60 and "ram_pct" in j["resources"]
        assert j["ai"]["summary"]["calls"] >= 1 and "content" not in j["ai"]["calls"][0]
        assert isinstance(c.get("/api/system/logs").json()["lines"], list)
