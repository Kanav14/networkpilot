import os
import tempfile

os.environ["NETWORKPILOT_DATA_DIR"] = tempfile.mkdtemp()
os.environ["NETWORKPILOT_ALLOWED_HOSTS"] = "localhost,127.0.0.1,testserver"

from app.db import init_db  # noqa: E402

init_db()


import pytest  # noqa: E402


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


@pytest.fixture
def use_llm(monkeypatch):
    def use(replies):
        f = Fake(replies)
        monkeypatch.setattr("app.ai.structured.get_provider", lambda: f)
        return f
    return use
